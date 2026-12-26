"""Keep bounded, reviewed model outcomes in Brain without copying task content."""

from collections import defaultdict
import json
from pathlib import Path
import re
import statistics

from brain_store import BrainStore, digest, scope
from memory_bundle import read_json
from provider_policy import family_for_worker
from task_index import MAX_INDEX_BYTES
from team_mix import FAMILIES
from usage_guard import file_lock

MIN_RUNS = 3
MIN_PROJECTS = 2
MAX_RUNS = 24
MAX_TASKS_PER_RUN = 32
MAX_OBSERVATIONS = 2000
MAX_CANONICAL_BYTES = 8 * 1024**2
MAX_CANONICAL_SCAN_BYTES = 32 * 1024**2
JOB_ID = re.compile(r'[a-f0-9]{32}')
MODEL_ID = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,127}')
DECISIONS = ('accepted', 'rejected')

_SCHEMA = '''
CREATE TABLE IF NOT EXISTS routing_outcomes (
    job_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    profile TEXT NOT NULL,
    family TEXT NOT NULL,
    model TEXT NOT NULL,
    worker TEXT NOT NULL,
    decision TEXT NOT NULL,
    result_sha256 TEXT NOT NULL,
    recorded_at TEXT NOT NULL
)
'''


def _object(path, root, maximum):
    value = read_json(path, root, maximum)
    if not isinstance(value, dict):
        raise ValueError('Routing evidence must be a JSON object')
    return value


def _closeout(run_dir, project):
    manifest = _object(run_dir / 'run.json', run_dir, 512 * 1024)
    closeout = _object(run_dir / 'closeout.json', run_dir, 2 * 1024**2)
    stamp = closeout.get('checked_at')
    if (
        run_dir.parent.name != '.orchestration'
        or manifest.get('schema_version') != 1
        or manifest.get('run_id') != run_dir.name
        or (manifest.get('project_id') or run_dir.name) != project
        or manifest.get('status') != 'completed'
        or not isinstance(stamp, str)
        or not stamp
        or len(stamp) > 50
        or manifest.get('completed_utc') != stamp
        or closeout.get('schema_version') != 1
        or closeout.get('status') != 'completed'
        or closeout.get('run_id') != run_dir.name
        or closeout.get('project_id') != project
    ):
        raise ValueError('Routing learning requires the current verified run closeout')
    checks = closeout.get('checks')
    if not isinstance(checks, list) or not checks or any(
        not isinstance(check, dict)
        or not isinstance(check.get('check'), str)
        or check.get('status') != 'passed'
        for check in checks
    ):
        raise ValueError('Routing learning requires passed closeout checks')
    passed = {check.get('check'): check.get('detail') for check in checks}
    if len(passed) != len(checks) or not {
        'startup_context', 'provider_family_coverage', 'final_evidence'
    } <= passed.keys():
        raise ValueError('Routing learning requires authoritative verification checks')
    return stamp, passed


def _task_run(task):
    binding = task.get('orchestration_startup')
    path = binding.get('run_path') if isinstance(binding, dict) else None
    if not isinstance(path, str) or not Path(path).is_absolute():
        return None
    return Path(path).resolve()


def _evidence(task, run_dir, project, job_id, decision):
    if (
        task.get('job_id') != job_id
        or task.get('run_id') != run_dir.name
        or _task_run(task) != run_dir
        or task.get('assignment_project_id') != project
        or task.get('status') != decision
        or task.get('review_status') != decision
        or task.get('execution_status') != 'succeeded'
        or not task.get('review')
        or not task.get('started_at')
        or not task.get('finalized_at')
        or task.get('synthetic_input') is True
        or task.get('count_as_build_worker') is False
        or task.get('imported_completed_artifact') is True
    ):
        return None
    worker = task.get('worker')
    usage = task.get('modelUsage')
    metered = set(usage) if isinstance(usage, dict) else set()
    reported = task.get('model')
    evidence = task.get('model_evidence')
    evidence = evidence if isinstance(evidence, dict) else {}
    state = evidence.get('status')
    if state == 'observed' and reported == evidence.get('reported'):
        # A positively verified primary model remains attributable when the
        # provider reports separate usage for supporting models.
        model = reported
    elif state == 'metered' and len(metered) == 1 and not reported:
        model = next(iter(metered))
        if evidence.get('metered_models') != [model]:
            return None
    elif not evidence and isinstance(reported, str) and reported and metered <= {reported}:
        # Older records and VS Code's exact-model bridge can report a result
        # model directly without the newer guarded-dispatch evidence object.
        model = reported
    else:
        return None
    if not isinstance(model, str) or not MODEL_ID.fullmatch(model) or not re.search(r'[0-9]', model):
        return None
    family = family_for_worker(worker, (model,))
    if family is None:
        return None
    return family, model, worker


def observation_for_task(task, run_dir, project):
    """Extract one candidate from the canonical result being checked at closeout."""
    if not isinstance(task, dict):
        return None
    job_id, decision = task.get('job_id'), task.get('review_status')
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id) or decision not in DECISIONS:
        return None
    identity = _evidence(task, Path(run_dir).resolve(), project, job_id, decision)
    if identity is None:
        return None
    family, model, worker = identity
    return {'job_id': job_id, 'family': family, 'model': model, 'worker': worker, 'decision': decision}


def _active_memory(con, project, job_id, detail):
    identifiers = detail.get('memory_ids')
    if (
        not isinstance(identifiers, list)
        or not 1 <= len(identifiers) <= 24
        or any(not isinstance(item, str) or not JOB_ID.fullmatch(item) for item in identifiers)
    ):
        return False
    return any(con.execute(
        '''SELECT 1 FROM memories
        WHERE id=? AND project_id=? AND user_id='local' AND status='active'
          AND julianday(valid_from) <= julianday('now')
          AND (valid_to IS NULL OR julianday(valid_to)>julianday('now'))
          AND json_extract(source,'$.type')='task'
          AND json_extract(source,'$.job_id')=?''',
        (identifier, project, job_id),
    ).fetchone() for identifier in identifiers)


def record_completed_run(root, run_dir, project_id, profile, observations):
    """Project canonical reviewed outcomes after closeout commits the run."""
    root = Path(root).resolve()
    run_dir = Path(run_dir).resolve()
    project, profile = scope(project_id), scope(profile, 'Routing profile')
    stamp, checks = _closeout(run_dir, project)
    if not isinstance(observations, (list, tuple)) or len(observations) > MAX_OBSERVATIONS:
        raise ValueError('Routing observations exceed their bounded input')
    candidates = {}
    skipped = 0
    budget = MAX_CANONICAL_SCAN_BYTES
    ordered = sorted(observations, key=lambda row: str(row.get('job_id')) if isinstance(row, dict) else '')
    for row in ordered:
        if len(candidates) >= MAX_TASKS_PER_RUN:
            skipped += 1
            continue
        job_id = row.get('job_id') if isinstance(row, dict) else None
        decision = row.get('decision') if isinstance(row, dict) else None
        if (
            not isinstance(job_id, str)
            or not JOB_ID.fullmatch(job_id)
            or decision not in DECISIONS
            or row.get('synthetic') is True
            or job_id in candidates
        ):
            skipped += 1
            continue
        detail = checks.get('task:' + job_id)
        if not isinstance(detail, dict) or detail.get('decision') != decision:
            skipped += 1
            continue
        file = root / 'runs/tasks' / job_id / 'result.json'
        try:
            task = _object(file, root, min(MAX_CANONICAL_BYTES, budget))
            budget -= file.stat().st_size
            identity = _evidence(task, run_dir, project, job_id, decision)
        except (OSError, ValueError):
            identity = None
        if identity != (row.get('family'), row.get('model'), row.get('worker')):
            skipped += 1
            continue
        candidates[job_id] = (
            (job_id, run_dir.name, project, profile, *identity, decision, digest(task), stamp), detail,
        )
    brain = BrainStore(root)
    with brain._write() as con:
        con.execute(_SCHEMA)
        con.execute('CREATE INDEX IF NOT EXISTS routing_outcomes_profile_run ON routing_outcomes(profile,run_id,recorded_at)')
        previous = con.execute('SELECT DISTINCT project_id FROM routing_outcomes WHERE run_id=?', (run_dir.name,))
        if any(row['project_id'] != project for row in previous):
            raise ValueError('A routing run identifier is bound to a different project')
        con.execute('DELETE FROM routing_outcomes WHERE run_id=?', (run_dir.name,))
        written = 0
        for values, detail in candidates.values():
            job_id, _, _, _, _, _, _, decision, _, _ = values
            if decision == 'accepted' and not _active_memory(con, project, job_id, detail):
                skipped += 1
                continue
            cursor = con.execute('INSERT OR IGNORE INTO routing_outcomes VALUES (?,?,?,?,?,?,?,?,?,?)', values)
            written += cursor.rowcount
            skipped += 1 - cursor.rowcount
        con.execute('''DELETE FROM routing_outcomes WHERE job_id IN (
          SELECT job_id FROM routing_outcomes ORDER BY recorded_at DESC, job_id LIMIT -1 OFFSET ?
        )''', (MAX_OBSERVATIONS,))
    return {'status': 'recorded' if written else 'no_verified_outcomes', 'stored': written, 'skipped': skipped}


def _score(runs, run_projects):
    accepted = sum(results.count('accepted') for results in runs.values())
    rejected = sum(results.count('rejected') for results in runs.values())
    projects = len({run_projects[run_id] for run_id in runs})
    eligible = len(runs) >= MIN_RUNS and projects >= MIN_PROJECTS
    return {
        'accepted': accepted,
        'rejected': rejected,
        'runs': len(runs),
        'projects': projects,
        'eligible': eligible,
        'quality': statistics.mean(
            results.count('accepted') / len(results) for results in runs.values()
        ) if eligible else None,
    }


def _empty_summary(profile):
    return {
        'profile': profile,
        'min_runs': MIN_RUNS,
        'min_projects': MIN_PROJECTS,
        'families': {family: dict(_score({}, {}), models={}) for family in FAMILIES},
    }


def summary(root, profile):
    """Read recent cross-project outcomes as aggregate statistics only."""
    root = Path(root).resolve()
    profile = scope(profile, 'Routing profile')
    result = _empty_summary(profile)
    if not (root / 'runtime/brain/memory.sqlite').is_file():
        return result
    brain = BrainStore(root, read_only=True)
    families = defaultdict(lambda: defaultdict(list))
    routes = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    verified_runs = {}
    run_projects = {}
    budget = MAX_CANONICAL_SCAN_BYTES
    with file_lock(brain.lock), brain._connection() as con:
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='routing_outcomes'").fetchone() is None:
            return result
        rows = con.execute('''
            WITH recent AS (
                SELECT run_id, MAX(recorded_at) AS stamp FROM routing_outcomes WHERE profile=?
                GROUP BY run_id ORDER BY stamp DESC, run_id LIMIT ?
            )
            SELECT outcomes.* FROM routing_outcomes AS outcomes JOIN recent USING (run_id)
            WHERE profile=? ORDER BY stamp DESC, run_id, job_id
        ''', (profile, MAX_RUNS, profile))
        for row in rows:
            job_id, run_id, project = row['job_id'], row['run_id'], row['project_id']
            family, model, worker, decision = (row[key] for key in ('family', 'model', 'worker', 'decision'))
            try:
                directory = root / 'runs/tasks' / job_id
                # Discover the exact run in the bounded index, even for an external workspace.
                index = _object(directory / 'record.json', root, MAX_INDEX_BYTES)
                run_dir = _task_run(index)
                if run_dir is None or run_dir.name != run_id:
                    continue
                key = (run_dir, project)
                if key not in verified_runs:
                    verified_runs[key] = _closeout(run_dir, project)[1]
                detail = verified_runs[key].get('task:' + job_id)
                if not isinstance(detail, dict) or detail.get('decision') != decision:
                    continue
                if decision == 'accepted' and not _active_memory(con, project, job_id, detail):
                    continue
                file = directory / 'result.json'
                task = _object(file, root, min(MAX_CANONICAL_BYTES, budget))
                budget -= file.stat().st_size
                if digest(task) != row['result_sha256'] or _evidence(task, run_dir, project, job_id, decision) != (family, model, worker):
                    continue
            except (OSError, ValueError):
                continue
            run_projects[run_id] = project
            families[family][run_id].append(decision)
            routes[family][(model, worker)][run_id].append(decision)
    result['families'] = {
        family: dict(
            _score(families[family], run_projects),
            models={
                model: dict(_score(runs, run_projects), worker=worker)
                for (model, worker), runs in routes[family].items()
                if sum(other_model == model for other_model, _ in routes[family]) == 1
            },
        ) for family in FAMILIES
    }
    return result
