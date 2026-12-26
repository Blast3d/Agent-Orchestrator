"""Run the lead's exact child assignments and send their results to the named parent."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from coordinator_handoff import Coordinator, read_object
from automatic_memory import _canonical
from paths import ROOT, TASKS
from task_store import TaskStore, write_json
from usage_guard import file_lock

WORKERS = ('codex', 'claude', 'grok', 'gemini')
ID = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}')


def identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError('Use a short alphanumeric assignment ID.')
    return value


def validate(plan):
    if not isinstance(plan, dict) or plan.get('size') != 'large' or plan.get('parent') not in WORKERS:
        raise ValueError('A helper team needs a large assignment and an explicit parent worker.')
    identifier(plan.get('id'))
    if not isinstance(plan.get('brief'), str) or not plan['brief'].strip():
        raise ValueError('The parent brief is required.')
    children = plan.get('children')
    if not isinstance(children, list) or not 1 <= len(children) <= 12:
        raise ValueError('A large assignment supports 1 to 12 candidate subagents.')
    known = {}
    names = set()
    for row in children:
        if not isinstance(row, dict) or row.get('worker') not in WORKERS:
            raise ValueError('Each child needs an explicit worker.')
        key = identifier(row.get('id'))
        # Stage filenames share a case-insensitive directory on Windows.
        if key.casefold() in names or any(not isinstance(row.get(k), str) or not row[k].strip() for k in ('task', 'brief')):
            raise ValueError('Each child needs a unique ID, task and authorized brief.')
        names.add(key.casefold())
        known[key] = row
    # Legacy children were a menu. Their presence alone never authorized a call.
    selected = plan.get('selected_children')
    if not isinstance(selected, list):
        raise ValueError('The lead must explicitly list selected_children. Use [] for synthesis alone.')
    if (any(not isinstance(key, str) or key not in known for key in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError('The lead selected an unknown or duplicate child.')
    return {key: known[key] for key in selected}


def plan_digest(plan):
    return hashlib.sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def prepare(run, plan):
    children = validate(plan)
    coordinator = Coordinator(run)
    identity = plan.get('coordinator')
    if (not isinstance(identity, dict) or set(identity) != {'owner', 'session', 'generation'}
            or type(identity.get('generation')) is not int):
        raise ValueError('Bind the helper plan to the current owner, session and generation.')

    coordinator.require_owner(coordinator.read(), **identity)
    manifest = read_object(coordinator.run / 'run.json')
    project = manifest.get('project_id') or coordinator.run.name
    folder = coordinator.run / 'helper-teams' / plan['id']
    if folder.resolve() != folder:
        raise ValueError('Helper team path redirects outside the selected run.')
    folder.mkdir(parents=True, exist_ok=True)
    with file_lock(folder / 'plan.lock'):
        saved = folder / 'plan.json'
        if saved.exists() and read_object(saved) != plan:
            raise ValueError('This helper-team ID already belongs to a different plan.')
        if not saved.exists():
            write_json(saved, plan)
    return coordinator, project, folder, children


def start_team(run, plan):
    coordinator, _, folder, _ = prepare(run, plan)
    status_file = folder / 'status.json'
    with file_lock(folder / 'queue.lock'):
        if status_file.exists():
            return read_object(status_file)
        status = {'run': coordinator.run.name, 'plan': plan['id'], 'status': 'starting'}
        write_json(status_file, status)
        try:
            proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--run', str(coordinator.run),
                                     '--plan', str(folder / 'plan.json'), '--queued', plan_digest(plan)],
                                    cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError:
            status_file.unlink()
            raise
        status.update(status='running', pid=proc.pid)
        write_json(status_file, status)
        return status


def run_team(run, plan, *, invoke=subprocess.run, tasks=TASKS):
    coordinator, project, folder, children = prepare(run, plan)
    identity = plan['coordinator']
    jobs = []

    def assignment(stage, worker, task, brief):
        coordinator.require_owner(coordinator.read(), **identity)
        prompt = folder / (stage + '.txt')
        output = folder / (stage + '.json')
        with file_lock(folder / 'plan.lock'):
            if read_object(folder / 'plan.json') != plan:
                raise ValueError('The saved helper plan changed. The lead must prepare a new plan.')
            if prompt.exists() and prompt.read_text(encoding='utf-8') != brief:
                raise ValueError('The contents of an existing helper assignment changed.')
            if not prompt.exists():
                prompt.write_text(brief, encoding='utf-8')
        key = hashlib.sha256(f'{coordinator.run.name}/{plan["id"]}/{stage}'.encode()).hexdigest()[:32]
        command = [sys.executable, str(ROOT / 'orchestrator.py'), 'run', worker,
                   '--run', str(coordinator.run), '--project', project, '--expected-lead', json.dumps(identity),
                   '--assignment-id', 'team-' + key, '--tier', 'best', '--size', 'large', '--no-memory',
                   '--no-auto-fallback', '--task', task, '--prompt-file', str(prompt), '--output', str(output)]
        completed = invoke(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if completed.returncode or not completed.stdout.strip():
            raise ValueError(f'Helper stage {stage} did not complete. Inspect its dispatch receipt before retrying.')
        summary = json.loads(completed.stdout.strip().splitlines()[-1])
        job_id = summary.get('job_id')
        if not isinstance(job_id, str):
            raise ValueError(f'Helper stage {stage} returned no job ID.')
        record = _canonical(tasks, TaskStore(tasks).directory(job_id), job_id)
        binding = record.get('orchestration_startup') or {}
        if (record.get('job_id') != job_id or record.get('run_id') != coordinator.run.name
                or binding.get('run_path') != str(coordinator.run) or binding.get('coordinator') != identity
                or record.get('execution_status') != 'succeeded' or record.get('review_status') == 'rejected'
                or record.get('assignment_id') != 'team-' + key
                or record.get('worker') != worker or not isinstance(record.get('response'), str)):
            raise ValueError(f'Helper stage {stage} has no successful matching result.')
        jobs.append({'stage': stage, 'worker': worker, 'job_id': record['job_id'],
                     'requested_model': record.get('requested_model'),
                     'observed_model': (record.get('model_evidence') or {}).get('reported'),
                     'model_evidence': record.get('model_evidence')})
        return record['response']

    evidence = []
    for key, row in children.items():
        response = assignment('child-' + key, row['worker'], row['task'], row['brief'])
        evidence.append({'id': key, 'worker': row['worker'], 'response': response})
    answer = assignment('synthesis', plan['parent'], 'Integrate subagent results for ' + plan['id'],
                        plan['brief'] + '\n\nReview the following subagent responses as evidence for your answer.\n'
                        + json.dumps(evidence, ensure_ascii=False))
    result = {'run': coordinator.run.name, 'plan': plan['id'], 'coordinator': identity, 'jobs': jobs,
              'selected_children': list(children), 'response': answer, 'review_status': 'pending'}
    with file_lock(coordinator.lock):
        coordinator.require_owner(coordinator.read(), **identity)
        write_json(folder / 'team-result.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--queued', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.queued is not None:
        key = identifier(args.plan.parent.name)
        folder = args.run.resolve() / 'helper-teams' / key
        if folder.resolve() != folder or args.plan.resolve() != folder / 'plan.json':
            raise ValueError('Queued work must use the exact saved plan.')
        try:
            plan = read_object(args.plan)
            if plan.get('id') != key or args.queued != plan_digest(plan):
                raise ValueError('The saved helper plan changed after the lead submitted it.')
            run_team(args.run, plan)
            status = {'status': 'awaiting_review'}
        except Exception as exc:
            status = {'status': 'held', 'reason': str(exc)[:1024]}
        with file_lock(folder / 'queue.lock'):
            write_json(folder / 'status.json', {**status, 'run': args.run.name, 'plan': key})
        return 0 if status['status'] == 'awaiting_review' else 1
    # Redirected Windows stdout can use cp1252. JSON escapes round-trip Unicode
    # without turning a saved success into a failed CLI invocation.
    print(json.dumps(run_team(args.run, read_object(args.plan)), ensure_ascii=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
