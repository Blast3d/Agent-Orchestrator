"""Read-only local projection for OpenWhispr Home. No viewer or workers are started."""
from __future__ import annotations

import sys
if __name__ == '__main__':
    sys.dont_write_bytecode = True

import argparse
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3

from brain_store import digest, safe_path
from contribution_tasks import task_ledger
from lead_selection import CODEX_LEADS, LEADS, lead_for_owner
from paths import ROOT
from task_index import MAX_INDEX_BYTES
from task_performance import number, seconds, snapshot as measured
from task_progress_view import _read_progress, stale_execution
from team_balance import _read_object
from usage_report import summaries
from viewer_runs import ViewerRuns

RUN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,159}')
JOB = re.compile(r'[a-f0-9]{32}')
ENDED = {'completed', 'complete', 'closed', 'cancelled', 'canceled', 'abandoned', 'failed', 'archived'}
STATUS = {
    'accepted': 'done', 'completed': 'done', 'complete': 'done', 'done': 'done',
    'awaiting_review': 'review', 'review': 'review', 'pending_review': 'review',
    'recovery_required': 'blocked', 'held': 'blocked', 'blocked': 'blocked', 'uncertain': 'blocked',
    'failed': 'failed', 'rejected': 'rejected', 'cancelled': 'failed', 'failed-timeout': 'timeout',
    'running': 'working', 'in_progress': 'working', 'working': 'working', 'active': 'working',
    'preparing': 'queued', 'pending': 'queued', 'queued': 'queued', 'assigned': 'queued',
}
BAD_DATA = (OSError, ValueError, KeyError, AttributeError, IndexError, TypeError, OverflowError,
            RecursionError, sqlite3.Error)
MIB = 1024 * 1024


def _text(value, limit=220):
    return value.strip()[:limit] if isinstance(value, str) else ''


def _items(value):
    return value if isinstance(value, list) else []


def _obj(value):
    return value if isinstance(value, dict) else {}


def _time(value):
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return stamp.astimezone(timezone.utc).isoformat() if stamp.tzinfo else ''
    except BAD_DATA:
        return ''


def _folders(parent, pattern, limit, warnings):
    """Each traversal starts at an approved root and rejects links and junctions."""
    try:
        entries = []
        with os.scandir(parent) as scan:
            for entry in scan:
                if pattern.fullmatch(entry.name) and entry.is_dir(follow_symlinks=False):
                    path = Path(entry.path)
                    if not getattr(path, 'is_junction', lambda: False)():
                        entries.append(path)
                        if len(entries) > limit:
                            warnings.append(f'Only {limit} folders in {parent.name} were checked.')
                            break
        return entries[:limit]
    except OSError:
        return []


def _discover(roots, warnings, *, registered=(), preferred=None):
    found, duplicates = {}, set()
    paths = list(registered)
    for root in dict.fromkeys(roots):
        try:
            parent = safe_path(root, root / '.orchestration')
        except BAD_DATA:
            continue
        paths.extend(_folders(parent, RUN, 500, warnings))
    for path in dict.fromkeys(paths):
        try:
            manifest = _read_object(path / 'run.json', MIB)
            state = _read_object(path / 'coordinator.json', MIB)
            if manifest.get('run_id') != path.name or state.get('run_id') != path.name:
                continue
            checkpoint = _obj(state.get('checkpoint'))
            objective = _text(checkpoint.get('objective') or manifest.get('objective'), 1600)
            status = _text(manifest.get('status')) or 'unknown'
            updated = max(_time(state.get('checkpoint_at')), _time(manifest.get('created_utc')),
                          _time(manifest.get('completed_utc')))
            group = _text(manifest.get('project_id'), 100) or path.name
            def steps(key):
                return [_text(v, 400) for v in _items(checkpoint.get(key)) if _text(v)][:40]
            info = dict(id=path.name, title=_text(manifest.get('display_name'), 160)
                        or _text(objective.split('\n')[0], 160) or path.name,
                        project=group, lead=LEADS[lead_for_owner(state['owner'])]['label'],
                        status=status, updated=updated, objective=objective,
                        completed=steps('completed'), next=steps('next_steps'))
            if path.name in found:
                duplicates.add(path.name)
            found[path.name] = (info, path, manifest, state)
        except BAD_DATA:
            # A directory can predate the coordinator or be in the process of creation.
            continue
    for name in duplicates:
        del found[name]
    if duplicates:
        warnings.append('Ambiguous run IDs were excluded.')
    now = datetime.now(timezone.utc).isoformat()
    def order(row):
        info, _, manifest, state = row
        active = (state.get('status') == 'active' and info['status'] not in ENDED
                  and not manifest.get('experiment_parent_run_id'))
        # Prefer a recent run owned by the selected lead. A stale planning
        # record must not pin the dashboard to that lead indefinitely.
        age = seconds(info['updated'], now)
        recent = age is not None and age <= 3600 and not manifest.get('experiment_parent_run_id')
        preferred_now = recent and active and state['owner'] == preferred
        return recent, active, preferred_now, info['updated'], info['id']
    return sorted(found.values(), key=order, reverse=True)


def _usage(root):
    payload = _read_object(safe_path(root, root / 'runtime/usage-status.json'), MIB)
    labels = {'codex': 'OpenAI', 'claude': 'Anthropic', 'gemini': 'Google', 'grok': 'xAI'}
    # A provider-block gate can contain 100% when no allowance was measured.
    for worker in payload.get('workers', []):
        worker['windows'] = [w for w in _items(worker.get('windows'))
                             if isinstance(w, dict) and not _text(w.get('id')).endswith('provider-block')]
    by_id = {row['id']: row for row in summaries(payload)}
    result = []
    for key, label in labels.items():
        row = by_id.get(key, {})
        value = number(row.get('remaining_pct'))
        observed = _time(row.get('observed_at'))
        result.append(dict(name=label, asOf=observed,
                           remaining=value if observed and value is not None and value <= 100 else None))
    return result


def _questions(voice_home, project):
    path = safe_path(voice_home, voice_home / 'voice-jobs.sqlite')
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=0.1)) as db:
        return db.execute("SELECT count(*) FROM requests WHERE project_id=? AND status='question'",
                          (project,)).fetchone()[0]


def _belongs(record, path, explicit):
    # An explicit different run always wins, even over a stale manifest entry.
    if record.get('run_id'):
        return record['run_id'] == path.name
    if record.get('job_id') in explicit or record.get('assignment_project_id') == path.name:
        return True
    output = record.get('requested_output')
    if not isinstance(output, str) or not output:
        return False
    target = Path(output)
    if not target.is_absolute():
        target = path.parent.parent / target
    return target.is_relative_to(path) and '..' not in target.parts


def _dependencies(*rows):
    ids = {}
    for row in rows:
        for key in ('dependencies', 'depends_on', 'dependsOn'):
            values = row.get(key, [])
            for value in [values] if isinstance(values, str) else _items(values):
                if isinstance(value, str) and RUN.fullmatch(value):
                    ids[value] = None
        for key in ('revision_of', 'handoff_from_job_id'):
            value = row.get(key)
            if isinstance(value, str) and JOB.fullmatch(value):
                ids[value] = None
    return list(ids)[:64]


def _model(row):
    names = dict.fromkeys([_text(key, 96) for key in _obj(row.get('modelUsage'))])
    names[_text(row.get('model'), 96)] = None
    return ', '.join(name for name in names if name)[:240] or 'unknown'


def _outcome(row):
    """Do not conflate a review decision or a pre-start hold with a worker error."""
    status = STATUS.get(row.get('status'), 'blocked')
    execution = row.get('execution_status')
    if execution == 'held':
        return 'blocked'
    if execution == 'uncertain' or status == 'blocked':
        cause = _obj(row.get('execution_progress')).get('process_status')
        if row.get('error') == 'idle_timeout' or cause == 'idle_timeout':
            return 'timeout'
        return 'blocked'
    if execution == 'failed':
        return 'failed'
    if status == 'rejected' and not (execution == 'succeeded' and row.get('review_status') == 'rejected'
                                      and _time(row.get('finalized_at'))):
        return 'blocked'
    return status


def _history(row):
    perf = measured(row)
    supplied = perf['memories_supplied']
    if supplied is None and row.get('memory_lookup_requested') is False and not row.get('memory_context'):
        supplied = 0
    status = _outcome(row)
    final = row.get('execution_status') == 'succeeded' and row.get('finalized_at')
    review = row.get('review_status')
    accepted = (review == 'accepted' if final and review in ('accepted', 'rejected')
                and review == row.get('status') else None)
    return dict(id=row['job_id'], title=_text(row.get('task')), worker=_text(row.get('worker'), 50),
                model=_model(row), category=_text(row.get('category'), 80), status=status,
                created=_time(row.get('created_at')), elapsed=perf['execution_seconds'],
                cost=perf['provider_reported_cost_usd'], recall=supplied,
                corrections=number(row.get('corrections')), accepted=accepted)


def _revision_depth(job, revisions):
    """A recorded revision can change scope. Do not infer that it corrects an error."""
    visited = set()
    while job in revisions and job not in visited:
        visited.add(job)
        job = revisions[job]
        if job is None:
            return len(visited) - 1
        if not isinstance(job, str) or not JOB.fullmatch(job):
            break
    return None


def _task(row, meta, root, now):
    job = row['job_id']
    status = _outcome(row)
    review = _obj(row.get('review'))
    updated = max(_time(row.get(k)) for k in ('created_at', 'started_at', 'ended_at', 'finalized_at'))
    updated = max(updated, _time(review.get('reviewed_at')))
    progress = _text(row.get('status'), 40).replace('_', ' ').capitalize()
    elapsed = measured(row)['execution_seconds']
    model = _model(row)
    if status == 'rejected':
        progress = 'Review did not accept the finished work.'
    elif status == 'timeout':
        limit = number(row.get('timeout_seconds'))
        progress = 'No final reply before timeout.'
        if limit and row.get('status') != 'failed-timeout':
            duration = f'{limit / 60:g} min' if limit % 60 == 0 else f'{limit:g} s'
            progress = f'No final reply after {duration} of inactivity.'
        progress += ' Check before retrying.'
    elif row.get('execution_status') == 'held' and not row.get('started_at'):
        progress = 'This job is held and has not started.'
    elif row.get('execution_status') == 'uncertain':
        progress = 'Outcome unconfirmed. Check the original task before retrying.'
    elif status == 'review':
        progress = 'An answer is ready and waiting for review.'
    if status in ('working', 'queued'):
        workspaces = safe_path(root, root / 'runtime/workspaces')
        detail = _read_progress(job, workspaces, [])
        updated = max(updated, _time(detail.get('saved_at')))
        elapsed = seconds(row.get('started_at'), now)
        if detail.get('present'):
            if model == 'unknown':
                model = _text(detail.get('model'), 96) or model
            progress = _text(detail.get('state')).capitalize() or progress
            if number(detail.get('event_count')) is not None:
                progress += f" · {detail['event_count']} events"
        stale = stale_execution(row, detail, datetime.fromisoformat(now))
        if stale:
            status = 'stale'
            elapsed, progress = stale
        elif detail.get('terminal_received') is True:
            progress = 'Final response reported. Waiting for the saved result.'
    return dict(id=job, title=_text(row.get('task')) or job, worker=_text(row.get('worker'), 50),
                model=model, status=status, updated=updated, elapsed=elapsed, progress=progress,
                dependencies=_dependencies(row, meta))


def _native_rows(metadata, updated):
    for key, row in metadata.items():
        if JOB.fullmatch(key) or not RUN.fullmatch(key) or row.get('kind') == 'memory-curation':
            continue
        label = _text(row.get('agent') or row.get('worker') or row.get('provider'), 50)
        if not label:
            continue
        title = _text(row.get('task') or row.get('assignment') or row.get('role') or row.get('scope'))
        status = _text(row.get('status'), 40)
        yield dict(id=key, title=title or label, worker=label, model=_text(row.get('model')) or 'unknown',
                   updated=_time(row.get('updated_at')) or updated,
                   status=STATUS.get(status, 'blocked'), elapsed=number(row.get('elapsed_seconds')),
                   dependencies=_dependencies(row), progress=status.replace('_', ' ').capitalize())


def _tasks(root, selected, warnings):
    info, path, manifest, state = selected
    jobs = _items(manifest.get('tasks')) + _items(_obj(state.get('checkpoint')).get('open_jobs'))
    meta = {}
    for entry in jobs:
        data = _obj(entry)
        key = data.get('job_id') or data.get('id') or data.get('agent') or entry
        if isinstance(key, str) and RUN.fullmatch(key):
            meta[key] = {**meta.get(key, {}), **data}
    rows, history, canonical = list(_native_rows(meta, info['updated'])), [], {}
    revisions = {}
    folders = safe_path(root, root / 'runs/tasks')
    limit = 16 * MIB
    result_limit = 64 * MIB
    now = datetime.now(timezone.utc).isoformat()
    skipped = 0
    for folder in _folders(folders, JOB, 2000, warnings):
        try:
            record = _read_object(folder / 'record.json', MAX_INDEX_BYTES)
            job = folder.name
            if record.get('job_id') != job:
                continue
            limit -= (folder / 'record.json').stat().st_size
            if limit < 0:
                warnings.append('Task index scan reached the byte limit.')
                break
            in_run = _belongs(record, path, meta)
            in_project = record.get('assignment_project_id') == info['project']
            if not in_run and not in_project:
                continue
            source = folder / 'result.json'
            has_result = source.exists()
            if has_result:
                result_limit -= source.stat().st_size
                if result_limit < 0:
                    warnings.append('Task results reached the byte limit.')
                    break
                record = _read_object(source, 8 * MIB)
                if record.get('job_id') != job or (in_run and not _belongs(record, path, meta)):
                    continue
            elif record.get('status') not in ('running', 'preparing', 'queued'):
                # The index locates an assignment. Only a canonical record proves a saved result.
                skipped += 1
                continue
            if in_run:
                if has_result:
                    canonical[job] = record
                if not record.get('imported_completed_artifact'):
                    rows.append(_task(record, meta.get(job, {}), root, now))
            if (has_result and record.get('assignment_project_id') == info['project']
                    and not record.get('imported_completed_artifact')
                    and not record.get('synthetic_input') and record.get('count_as_build_worker') is not False
                    and record.get('status') in ('accepted', 'rejected', 'failed', 'awaiting_review')):
                history.append(_history(record))
                if 'revision_of' in record:
                    revisions[job] = record['revision_of']
        except BAD_DATA:
            skipped += 1
    if skipped:
        warnings.append(f'{skipped} task indexes could not be verified.')
    rows.sort(key=lambda row: (row['status'] in ('working', 'queued'), row['updated']), reverse=True)
    history.sort(key=lambda row: row['created'], reverse=True)
    for row in history:
        row['revisions'] = _revision_depth(row['id'], revisions)
    if len(rows) > 300 or len(history) > 500:
        warnings.append('Showing at most 300 run tasks and 500 recent project jobs.')
    return rows[:300], history[:500], canonical


def _mix(root, selected, canonical, warnings):
    """Reuse the closeout allocation rules. Never infer contribution weight from job counts."""
    from orchestration_lifecycle import _native_capture
    from provider_policy import _alloc_family, _delegation_map, _percent_sum, _positive, _retained, plan
    from team_mix import _validate_run
    from decimal import Decimal
    info, path, _, state = selected
    mix = _validate_run(_read_object(path / 'team-mix.json', MIB), path)['current']
    result = dict(targets=mix['shares'], weights={}, tolerance=mix['tolerance'])
    ledger = _read_object(path / 'contributions-ledger.json', 2 * MIB)
    if ledger.get('scope_id') != path.name:
        raise ValueError('Different ledger scope')
    native = False
    hosted = {}
    for job, record in canonical.items():
        if not (record.get('assignment_project_id') == info['project'] and
                record.get('status') == record.get('review_status') == 'accepted'
                and record.get('execution_status') == 'succeeded' and record.get('finalized_at')):
            continue
        try:
            if record.get('imported_completed_artifact'):
                receipt = _read_object(root / 'runs/tasks' / job / 'memory-outcome.json', 96 * 1024)
                fields = ('job_id', 'assignment_project_id', 'response', 'review', 'finalized_at')
                if (receipt.get('status') == 'remembered' and receipt.get('job_id') == job
                        and receipt.get('project_id') == info['project']
                        and receipt.get('source_sha256') == digest({k: record.get(k) for k in fields})):
                    native = native or _native_capture(root, path, record, receipt)
            else:
                observed = task_ledger(record)
                actor = next(a for a in observed['contributors'] if a['id'] == 'worker:' + record['worker'])
                event = next(e for e in observed['activity'] if e['kind'] == 'delegation')
                hosted[job] = dict(actor=actor, event=event, synthetic=bool(record.get('synthetic_input'))
                                   or record.get('count_as_build_worker') is False)
        except BAD_DATA + (StopIteration,):
            continue
    lead = plan(state['owner'])['lead_family']
    actors = {actor['id']: actor for actor in _items(ledger.get('contributors'))}
    delegates = _delegation_map(ledger, hosted)
    hosted_ids = {value['actor']['id'] for value in hosted.values()}
    hosted_ids.update(agent for ids in delegates.values() for agent in ids)
    weights = {name: Decimal(0) for name in mix['shares']}
    unknown = Decimal(0)
    for item in _items(ledger.get('work_items')):
        if not _retained(item):
            continue
        weight = Decimal(str(item['weight']))
        total = _percent_sum(item)
        if not total:
            unknown += weight
            continue
        for allocation in _items(item.get('allocations')):
            if not isinstance(allocation, dict) or not _positive(allocation.get('percent')):
                continue
            key = item.get('id')
            family = _alloc_family(key, hosted.get(key), allocation, delegates, actors, hosted_ids, native, lead)
            part = weight * Decimal(str(allocation['percent'])) / total
            if family in weights:
                weights[family] += part
            else:
                unknown += part
    if unknown:
        warnings.append('Some contribution weight is unverified. Check Run review before forecasting.')
        result['unverified'] = float(unknown)
    result['weights'] = {name: float(weight) for name, weight in weights.items()}
    return result


def _conversation(selected, home):
    """Use explicit, owner-bound viewer history only. Never infer a binding from timing lineage."""
    from coordinator_viewer import ViewerStore, history_page
    _, path, _, state = selected
    if state.get('status') == 'handoff_ready' or not state.get('session'):
        return []
    viewer = ViewerStore(path.parent.parent, home=home, collector=lambda: [], async_listing=False)
    if state['owner'] in CODEX_LEADS:
        binding = viewer._binding(state)
        if binding.get('provider') != 'codex':
            return []
        provider = {'format': 'codex', 'session_id': binding.get('session_id')}
    elif state['owner'] == 'fable':  # Persisted Claude owner slot; saved metadata only.
        provider = viewer._claude(state)
    else:
        return []
    transcript = viewer._transcript(provider)
    if not transcript:
        return []
    return history_page(transcript, provider['format'], limit=80)['messages']


def _search(query, payload, selected, canonical, home):
    query = query.strip().casefold()
    if not query:
        return []
    if len(query) > 240:
        raise ValueError('Query too long')
    groups = []
    def collect(kind, pairs):
        matches = []
        for title, content in pairs:
            content = _text(content, 100_000)
            index = content.casefold().find(query)
            if index == -1 and query not in title.casefold():
                continue
            start = max(index - 80, 0)
            matches.append(dict(kind=kind, title=title, text=content[start:start + 480]))
            if len(matches) == 15:
                break
        groups.append(matches)
    collect('Project', ((run['title'], run['project'] + ' · ' + run['id']) for run in payload['runs']))
    collect('Task', ((item['title'], ' '.join([item['worker'], item['model'], item['id'],
                      _text(canonical.get(item['id'], {}).get('response'), 96_000)]))
                     for item in payload['tasks']))
    collect('Memory', ((m['title'], m['content'] + ' ' + ' '.join(m['tags'])) for m in payload['memories']))
    try:
        messages = _conversation(selected, home)
    except BAD_DATA:
        messages = []
        payload['warnings'].append('The bound conversation could not be read.')
    collect('Conversation', ((_text(m.get('role')).title(), m.get('text')) for m in reversed(messages)))
    return [hit for group in groups for hit in group][:50]


_PATTERN_PROJECTS = ('openwhispr', 'agent-orchestrator')
_PROBLEM = re.compile(
    r'errors?|fails?|failed|failures?|fix(?:ed|es)?|timeouts?|regressions?|restore[sd]?|'
    r'repair(?:ed|s)?|invalid|missing|stale|blocking|blocked|hangs?|crash(?:es|ed)?|retry|'
    r'incorrect|wrong|defect|duplicate|outage|prevent(?:ed|s)?|avoid(?:ed|s)?|flaky|broken|'
    r'conflicts?|lost|recovery|race|mismatch(?:es)?|refuse[sd]?|stopped|corrupt(?:ed)?')
_REMEDY = {'recover', 'restore', 'revalidate', 'rebuild', 'invalidate', 'reconnect', 'replace',
           'rollback', 'repair', 'resolve', 'recovering', 'guard', 'recoverable', 'reset'}
_GENERIC = set("""accepted actual agent agents app audit behavior billing byte cases checks charges code confirmed
    corrected corrective existing handling issue issues page preserve regression regressions restored
    controls current details documentation duration evidence example execution final fixture focused
    hosted implementation input lead live local manual measured model native notes open openwhispr
    orchestrator original output passed pass performance power project provider real recorded records
    report reports result results retained review sample scope shell skipped source sources supplied
    suite task tasks test tested testing tests time timing tokens unknown usage user users verification
    verified whispr windows""".split())


def _issue_phrases(note):
    """Only adjacent terms close to a concrete symptom or a procedural remedy can match."""
    from brain_match_text import review_evidence
    from brain_rare_pairs import PART, STOPWORDS, WORD
    title = note['title'].removeprefix('Accepted review: ')
    body = review_evidence(note['content'])
    signature = frozenset(re.findall(r'[a-z]{3,}', body.casefold()))
    hits = set()
    if not signature:
        return hits, signature
    for sentence in re.split(r'[.;!\n]', title + '. ' + body):
        words = [piece.lower() for m in WORD.finditer(sentence) for piece in PART.findall(m[0][:48])]
        for position, term in enumerate(words):
            if not (_PROBLEM.fullmatch(term) or (note['kind'] == 'procedure' and term in _REMEDY)):
                continue
            for index in range(max(0, position - 2), min(len(words) - 1, position + 2)):
                left, right = words[index:index+2]
                if left == right or any(len(w) < 3 or not w.isalpha() or w in STOPWORDS or w in _GENERIC
                                        for w in (left, right)):
                    continue
                phrase = left + ' ' + right
                # A nearby error somewhere in a long note is weak evidence. Keep
                # a pair only if it names the symptom/repair, or touches the cue.
                if phrase != 'fail closed':
                    hits.add(phrase)
    return hits, signature


def _patterns(project, records):
    """Suggest shared checks, never expose the other project's titles, source IDs or excerpts."""
    if project not in _PATTERN_PROJECTS:
        return []
    topics = defaultdict(list)
    for note in records:
        if note['project'] not in _PATTERN_PROJECTS or note['source'] == 'memory_reference':
            continue
        phrases, signature = _issue_phrases(note)
        for topic in phrases:
            topics[topic].append((note, signature))
    groups = {}
    for topic, rows in topics.items():
        if not 2 <= len(rows) <= 20:
            continue
        # A reference, duplicated note or several notes from the same canonical review
        # cannot independently establish that an issue happened twice.
        seen, signatures, examples, projects = set(), [], [], set()
        for note, sig in rows:
            key = note['source'] if JOB.fullmatch(note['source']) else note['id']
            if key in seen or any(len(sig & prev) >= 0.8 * len(sig | prev) for prev in signatures):
                continue
            seen.add(key)
            signatures.append(sig)
            projects.add(note['project'])
            if note['project'] == project and note['title'] not in examples:
                examples.append(note['title'])
        if len(projects) != 2 or not examples:
            continue
        names_issue = any(_PROBLEM.fullmatch(w) or w in _REMEDY for w in topic.split())
        if not names_issue and len(seen) < 3:
            continue
        # Several adjacent phrases often describe exactly the same cases.
        key = frozenset(seen)
        order = (names_issue, len(topic), topic)
        if key in groups and groups[key][0] >= order:
            continue
        suggestion = f'Compare how both projects handle {topic}. If the cause matches, add a shared regression check.'
        if any(t in topic.split() for t in ('retry', 'timeout', 'recovery', 'reconnect')):
            suggestion = f'Test {topic} with an interrupted request. Check for lost work or duplicate submissions.'
        groups[key] = (order, dict(topic=topic, projects=list(_PATTERN_PROJECTS), count=len(seen),
                                   suggestion=suggestion, examples=examples[:3]))
    return sorted((value[1] for value in groups.values()), key=lambda r: (-r['count'], r['topic']))[:10]


def snapshot(root=ROOT, *, home=None, voice_home=None, run=None, search='', patterns=False):
    root = Path(root).resolve()
    home = Path(home or Path.home()).resolve()
    if voice_home is None:
        voice_home = Path(os.environ.get('LOCALAPPDATA') or home / 'AppData/Local') / 'Agent-Orchestrator'
    warnings = []
    data = dict(runs=[], tasks=[], usage=[], brain=dict(total=None, helped=None),
                mix=dict(targets={}, weights={}, tolerance=0), results=[], warnings=warnings,
                history=[], memories=[], questions=None, patterns=[])
    roots = [root]
    try:
        roots.append(safe_path(home, home / 'openwhispr'))
    except BAD_DATA:
        warnings.append('Could not verify the OpenWhispr workspace.')
    try:
        config = _read_object(safe_path(root, root / 'config/workers.json'), MIB)
        preferred = LEADS[config['coordinator_handoff']['lead']]['owner']
    except BAD_DATA:
        preferred = None
    runs = _discover(roots, warnings, registered=ViewerRuns(root, home).registered(), preferred=preferred)
    data['runs'] = [{key: info[key] for key in ('id', 'title', 'project', 'lead')} for info, *_ in runs]
    try:
        data['usage'] = _usage(root)
    except BAD_DATA:
        warnings.append('Saved provider readings are unavailable.')
    if not runs:
        warnings.append('No local runs found.')
        return data
    selected = runs[0] if run in (None, '') else next((item for item in runs if item[0]['id'] == run), None)
    if not selected:
        warnings.append('That run is no longer available. Select another run.')
        return data
    info = data['run'] = selected[0]
    canonical = {}
    try:
        data['tasks'], data['history'], canonical = _tasks(root, selected, warnings)
    except BAD_DATA:
        warnings.append('Saved tasks are unavailable.')
    try:
        data['mix'] = _mix(root, selected, canonical, warnings)
    except FileNotFoundError:
        pass  # Legacy runs do not have a weighted plan.
    except BAD_DATA:
        warnings.append('Team mix evidence could not be verified.')
    try:
        from mission_memory import reviewed
        data['brain'], data['memories'] = reviewed(root, home, info['project'], warnings, search)
    except BAD_DATA:
        warnings.append('Project memory is unavailable.')
    if patterns is True and info['project'] in _PATTERN_PROJECTS and data['memories']:
        other = next(p for p in _PATTERN_PROJECTS if p != info['project'])
        try:
            # Do not merge or link the other workspace's notes into this run or its search results.
            foreign_warnings = []
            _, comparison = reviewed(root, home, other, foreign_warnings)
            data['patterns'] = _patterns(info['project'], data['memories'] + comparison)
            if foreign_warnings:
                warnings.append('Repeat detection used a partial sample of reviewed memories.')
        except BAD_DATA:
            warnings.append('Cross-project repeat detection is unavailable.')
    try:
        data['questions'] = _questions(Path(voice_home), info['project'])
    except BAD_DATA:
        warnings.append('Voice questions could not be counted.')
    if search:
        try:
            data['results'] = _search(search, data, selected, canonical, home)
        except BAD_DATA:
            warnings.append('Search is unavailable. Use a shorter query.')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run')
    parser.add_argument('--search', default='')
    parser.add_argument('--stdin', action='store_true', help='Read a bounded UTF-8 JSON request instead.')
    args = parser.parse_args()
    patterns = False
    if args.stdin:
        try:
            raw = sys.stdin.buffer.read(4097)
            request = json.loads(raw.decode('utf-8'))
            if (len(raw) > 4096 or not isinstance(request, dict)
                    or set(request) - {'run', 'search', 'patterns'} or args.run is not None or args.search
                    or not isinstance(request.get('patterns', False), bool)
                    or any(not isinstance(request.get(k, ''), str) for k in ('run', 'search'))):
                raise ValueError('Invalid request')
            args.run, args.search = request.get('run'), request.get('search', '')
            patterns = request.get('patterns', False)
        except BAD_DATA:
            parser.error('Expected optional run and search strings and a patterns boolean.')
    print(json.dumps(snapshot(run=args.run, search=args.search, patterns=patterns), ensure_ascii=True,
                     allow_nan=False, separators=(',', ':')))


if __name__ == '__main__':
    main()
