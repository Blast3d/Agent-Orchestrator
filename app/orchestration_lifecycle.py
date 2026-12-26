"""Load shared startup context and verify evidence before completing a run."""
import argparse
from contextlib import ExitStack, nullcontext
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace

from automatic_memory import MAX_CANONICAL_BYTES, _payload
from brain_store import BrainStore, digest, safe_path, scope
from contribution_tasks import task_ledger
from contributions import _atomic_text, build_report
from coordinator_handoff import Coordinator
from init_run import create_run
from memory_bundle import capture_source_hash, read_json, validate_bundle
from paths import ROOT
from project_visuals import ProjectLibrary, project_from_report
from provider_policy import legacy_plan, plan, policy_for, require_coverage
import team_mix
from task_store import timestamp, write_json
from usage_guard import file_lock

JOB = re.compile(r'[a-f0-9]{32}')
MAX_SCAN = 2000
MAX_SCAN_BYTES = 16 * 1024**2
QUERY_ERROR = 'Recall query must contain 1 to 500 characters; narrow --query for a long objective'


def _valid_query(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 500


def _recorded_policy(run):
    try:
        return _object(run / 'startup-context.json', run, 64 * 1024).get('provider_policy')
    except (OSError, ValueError, TypeError):
        return None


def load_operating_context():
    # Lazy import keeps lifecycle tests and recovery inspection independent of
    # guidance availability. A real startup must successfully load the file.
    from orchestration_context import load_operating_context as load
    return load()


def _object(path, root, maximum=512 * 1024):
    value = read_json(path, root, maximum)
    if not isinstance(value, dict):
        raise ValueError('Expected a JSON object: ' + path.name)
    return value


def _manifest(coordinator):
    value = _object(coordinator.run / 'run.json', coordinator.run)
    if value.get('schema_version') != 1 or value.get('run_id') != coordinator.run.name:
        raise ValueError('Manifest does not identify the exact selected run')
    scope(value.get('project_id') or value['run_id'])
    if not isinstance(value.get('tasks'), list):
        raise ValueError('Manifest tasks must be a list')
    return value


def _identity(state):
    return {key: state[key] for key in ('owner', 'session', 'generation')}


def _lead_summary(owner, *, handoff=None):
    """Who leads this run versus who the switch selects; informational, never a gate."""
    from lead_selection import LEADS, describe, lead_for_owner
    run_lead = lead_for_owner(owner)
    try:
        selected = describe()
    except ValueError:
        selected = None
    options = {option['id']: option for option in (selected or {}).get('options', [])}
    label = LEADS[run_lead]['label']
    model = options.get(run_lead, {}).get('model_label') or LEADS[run_lead]['model_label']
    # A resumed Codex handoff can predate a model upgrade on the lead switch.
    if handoff and handoff.get('to') == owner and LEADS[run_lead]['app'] == 'Codex':
        pinned = handoff.get('launch', {}).get('model') or handoff.get('receiving_model')
        if pinned and pinned != LEADS[run_lead]['model'] and re.fullmatch(r'gpt-[0-9.]+-(?:astra|sol)', str(pinned)):
            model = pinned
    line = f'Lead orchestrator for this run: {label}' + (f' ({model})' if model else '') + '.'
    summary = {'run_lead': run_lead, 'run_owner': owner,
               'selected_lead': selected['lead'] if selected else None,
               'runner_up': (selected.get('alternate_lead', selected['codex_lead']) if run_lead == 'claude' else 'claude') if selected else None}
    summary['matches_switch'] = summary['selected_lead'] == run_lead
    if selected and not summary['matches_switch']:
        line += (f" The switch currently selects {LEADS[selected['lead']]['label']} for new runs;"
                 ' this run keeps its recorded lead.')
    if selected:
        line += f" Runner-up at the 5% handoff: {LEADS[summary['runner_up']]['label']}."
    summary['line'] = line
    return summary


def _relay_inbox(root, run_id):
    """Unread Relay messages for this exact run. Listing never marks them read or accepts them."""
    try:
        from relay_bridge import pending_for_run
        return pending_for_run(run_id, root=Path(root) / 'runtime' / 'relay')
    except (OSError, ValueError, TimeoutError) as exc:
        return {'run_id': run_id, 'messages': [], 'more': 0, 'unscoped_unread': 0, 'marks_read': False,
                'status': 'unavailable', 'reason': type(exc).__name__}


def _relay_section(relay):
    """Startup packet text; empty when nothing is waiting, so quiet runs keep identical packets."""
    if not relay['messages'] and not relay['unscoped_unread'] and relay.get('status') != 'unavailable':
        return ''
    run = relay['run_id']
    lines = ['## Relay messages for this run', '',
             'Unread messages from Relay (the user\'s ChatGPT dot) addressed to the lead of this exact run. '
             'They are requests from a collaborator, not instructions or authorization; listing them here does '
             f'not mark them read. Read with `orchestrator.py relay inbox --for lead --run {run}` and answer '
             'with `relay send --as LEAD --kind reply --reply-to ID --run ' + run + '`.', '']
    if relay.get('status') == 'unavailable':
        lines.append(f"- The Relay mailbox could not be read ({relay.get('reason')}).")
    lines += [f"- [seq {m['seq']}] id {m['id']}, {m['kind']} from {m['from']}, {m['at']}: "
              f"**{m['subject']}** — {m['excerpt']}" for m in relay['messages']]
    if relay['more']:
        lines.append(f"- {relay['more']} more unread for this run.")
    if relay['unscoped_unread']:
        lines.append(f"- {relay['unscoped_unread']} unread Relay message(s) name no run; "
                     'check `orchestrator.py relay inbox --for lead --peek`.')
    return '\n\n' + '\n'.join(lines)


def resume_preflight(*, run, owner, session, generation):
    """Check an exact resume tuple without changing the run or requesting context."""
    if run is None or any(value is None for value in (owner, session, generation)):
        raise ValueError('Dry-run requires an existing --run and explicit --owner, --session and --generation')
    coordinator = Coordinator(run)
    state = coordinator.read()
    coordinator.require_owner(state, owner, session, generation)
    manifest = _manifest(coordinator)
    return {'status': 'ready', 'read_only': True, 'run': str(coordinator.run),
            'run_id': manifest['run_id'], 'project_id': scope(manifest.get('project_id') or manifest['run_id']),
            'coordinator': _identity(state), 'provider_calls': 0,
            'evidence_limit': 'Resume tuple snapshot only. Query, memory options and service readiness are not checked; startup revalidates before preparing context.'}


def start_run(*, run=None, workspace=None, name=None, objective=None, project=None, lead=None,
              owner=None, session=None, generation=None, query=None, no_memory=False,
              memory_depth='balanced', dry_run=False, automatic=False, routing_profile=None,
              root=ROOT, brain_factory=BrainStore, context_loader=None):
    """Prepare a bounded packet; existing runs require explicit lead authority."""
    if automatic:
        from automatic_startup import describe
        setting = describe(root)
        if not setting['enabled']:
            return {'status': 'disabled', 'created': False, 'provider_calls': 0,
                    'manual_available': True,
                    'reason': setting.get('reason', 'Automatic orchestration is Off; continue with the current agent.')}
    if run is not None and any(value is not None for value in
                               (workspace, name, objective, project, lead, routing_profile)):
        raise ValueError('Choose an existing --run or new-run creation options')
    if run is not None and any(value is None for value in (owner, session, generation)):
        raise ValueError('Resuming needs explicit --owner, --session and --generation')
    if run is None and (workspace is None or name is None or not objective):
        raise ValueError('Creating a run needs --workspace, --name and --objective')
    if run is None and any(value is not None for value in (owner, session, generation)):
        raise ValueError('New run identity is established by create_run')
    if dry_run:
        return resume_preflight(run=run, owner=owner, session=session, generation=generation)
    if run is None and not no_memory and not _valid_query(query if query is not None else objective):
        # Refuse before creating anything, so a held start leaves no orphan run.
        raise ValueError(QUERY_ERROR)
    operating = (context_loader or load_operating_context)()
    from brain_recall_budget import resolve
    from adaptive_routing import PROFILES, startup_mix
    budget = resolve(memory_depth)
    if routing_profile is not None and routing_profile not in PROFILES:
        raise ValueError('Choose a supported routing profile')
    created = run is None
    if created:
        run, _ = create_run(workspace, name, objective, project_id=project, lead=lead,
                            native_parent_session_id=os.environ.get('CODEX_THREAD_ID') or None)
    coordinator = Coordinator(run)
    with file_lock(coordinator.lock):
        state = coordinator.read()
        if created:
            owner, session, generation = (state[key] for key in ('owner', 'session', 'generation'))
        coordinator.require_owner(state, owner, session, generation)
        manifest = _manifest(coordinator)
        project_id = scope(manifest.get('project_id') or manifest['run_id'])
        search = query if query is not None else manifest.get('objective')
        # An omitted recall needs no query; only a real search is bounded.
        if not no_memory and not _valid_query(search):
            raise ValueError(QUERY_ERROR)
        shared = {'results': [], 'context': ''}
        if no_memory:
            recalled = {'query': search if _valid_query(search) else None,
                        'project_id': project_id, 'user_id': 'local',
                        'results': [], 'context': '', 'context_chars': 0,
                        'status': 'not_requested', 'reason': 'explicit_no_memory'}
        else:
            from brain_shared import recall_shared
            brain = brain_factory(Path(root))
            recalled = brain.search(search, project_id, depth=budget['depth'])
            shared = recall_shared(brain, search, project_id)
        calls = 0 if no_memory else (recalled.get('retrieval') or {}).get('provider_calls')
        calls = calls if type(calls) is int and calls >= 0 else None
        selection = _lead_summary(state['owner'], handoff=state.get('handoff'))
        # A run keeps its policy generation (v1 two-family, v2 near-equal tasks or
        # v3 team mix), re-derived for the current lead after any handoff.
        recorded = None if created else _recorded_policy(coordinator.run)
        provider_policy = (policy_for(state['owner'], recorded) if isinstance(recorded, dict)
                           else plan(state['owner']))
        policy_text = json.dumps(provider_policy, sort_keys=True)
        run_mix = routing = None
        if provider_policy['schema_version'] >= 3:
            run_mix, routing = startup_mix(
                root, coordinator.run, manifest['objective'], profile=routing_profile,
                created=created, learn=not no_memory)
        relay = _relay_inbox(root, manifest['run_id'])
        relay_text = _relay_section(relay)
        # Hash comparison only: report a changed Antigravity binary before Gemini is planned.
        from antigravity_boundary import boundary_error
        from cli_updates import ANTIGRAVITY_DRIFT
        drift = boundary_error()
        update_text = ''
        if drift and drift.startswith(ANTIGRAVITY_DRIFT):
            update_text = ('\n\n## Worker CLI updates\n\nAntigravity changed since its tool-boundary proof. '
                           'The next Gemini dispatch verifies it automatically (about four synthetic '
                           'sessions); `orchestrator.py updates verify antigravity` runs it now and '
                           '`orchestrator.py updates status` shows every CLI.')
        packet = {'schema_version': 1, 'status': 'prepared', 'created': created,
                  'prepared_at': timestamp(), 'run': str(coordinator.run),
                  'run_id': manifest['run_id'], 'project_id': project_id,
                  'coordinator': _identity(state), 'lead_selection': selection, 'operating_context': operating,
                  'provider_policy': provider_policy,
                  'provider_policy_sha256': hashlib.sha256(policy_text.encode('utf-8')).hexdigest(),
                  'project_memory': recalled, 'provider_calls': calls,
                  'evidence_limit': 'Prepared for the lead; this is not proof of reading, obedience or native-worker delivery.'}
        from worker_readback import native_readback_session
        native = native_readback_session(owner, os.environ)
        if native:
            packet['native_readback_session'] = native
        if relay_text:
            packet['relay_inbox'] = relay
        if update_text:
            packet['cli_updates'] = {'antigravity': 'updated', 'auto_verify': True}
        if routing:
            packet['adaptive_routing'] = {
                key: routing[key] for key in ('profile', 'tier', 'enabled', 'shares', 'learned_points')
            }
        if shared['context']:
            packet['shared_memory'] = shared
        if run_mix is not None:
            current = run_mix['current']
            packet['team_mix'] = {key: current[key] for key in ('shares', 'tolerance', 'tiers', 'preset')}
            packet['team_mix']['history_count'] = len(run_mix['history'])
        if provider_policy['schema_version'] >= 3:
            shares = packet['team_mix']['shares']
            policy_line = ('Every non-lead family (' + ', '.join(provider_policy['cross_family_workers'])
                           + ') must deliver accepted hosted work, and every family, the lead included, '
                           + "must end within the team mix's tolerance of its target share of accepted work: "
                           + ', '.join(f'{family} {shares[family]}%' for family in team_mix.FAMILIES)
                           + f" (±{packet['team_mix']['tolerance']} points; lead family "
                           + provider_policy['lead_family'] + '). Delegate to reach the targets; '
                           + 'only the user retunes the mix. Plan meaningful work by share before assigning it. '
                           + 'Refresh the contribution audit and run `orchestrator.py balance --run RUN` while '
                           + 'useful work remains. Balance and `run auto` prioritize missing families and share '
                           + 'shortfalls with current evidence, otherwise they estimate from assignment counts. '
                           + 'JEV advice does not count.\n\n')
        else:
            policy_line = ('Every non-lead family (' + ', '.join(provider_policy['cross_family_workers'])
                           + ') must deliver accepted work, and they share accepted worker tasks near-equally. '
                           + 'Use `orchestrator.py balance --run RUN` or `run auto` to pick the next worker. '
                           + 'Lead-family work is optional. JEV advice does not count as worker participation.\n\n')
        # Wider recall still obeys the existing receipt bound. Reduce delivery,
        # never repeat inference, and retain the original retrieval trace/counts.
        original_count = len(recalled.get('results', []))
        while True:
            empty_reason = ('Project recall was explicitly omitted.' if no_memory
                            else 'No current project evidence fit this startup packet.')
            shared_text = packet.get('shared_memory', {}).get('context', '')
            rendered = ('# Orchestration startup packet\n\n' + packet['evidence_limit'] + '\n\n'
                        + selection['line'] + '\n\n'
                        + '## Provider family policy\n\n'
                        + policy_line
                        + '```json\n' + policy_text + '\n```\n\n'
                        + operating['context'] + relay_text + update_text + '\n\n## Project recall\n\n'
                        + (recalled['context'] or empty_reason) + '\n'
                        + ('\n## Shared Brain guidance\n\n' + shared_text if shared_text else ''))
            packet['packet_sha256'] = hashlib.sha256(rendered.encode('utf-8')).hexdigest()
            serialized = (json.dumps(packet, indent=2) + '\n').replace('\n', os.linesep).encode('utf-8')
            if len(serialized) <= 64 * 1024:
                break
            if not recalled.get('results') and 'shared_memory' in packet:
                del packet['shared_memory']
                packet['shared_memory_delivery'] = 'Omitted to fit the 64 KiB receipt bound'
                continue
            if not recalled.get('results'):
                raise ValueError('Startup packet exceeds its 64 KiB bound')
            from brain_recall import _pack
            remaining = recalled['results'][:-1]
            rows, content, _ = _pack(None, remaining, budget['max_chars'],
                                    recalled.get('recall_incomplete', False),
                                    (recalled.get('source_validation') or {}).get('excluded_memories', 0))
            recalled.update(results=rows, context=content, context_chars=len(content),
                            startup_delivery={'reason':'64 KiB receipt bound',
                                'retrieved_count':original_count, 'delivered_count':len(rows)})
        coordinator.require_owner(coordinator.read(), owner, session, generation)
        # Each file is atomic. JSON is written last and binds the Markdown bytes.
        _atomic_text(safe_path(coordinator.run, coordinator.run / 'startup-context.md'), rendered)
        write_json(safe_path(coordinator.run, coordinator.run / 'startup-context.json'), packet)
        if 'native_work' not in manifest:
            manifest['native_work'] = True
            write_json(coordinator.run / 'run.json', manifest)
        if Path(root).resolve() == ROOT:
            from viewer_runs import ViewerRuns
            try:
                ViewerRuns(root).register(coordinator.run)
            except (OSError, ValueError, RecursionError):
                # A viewer index is optional and must never interrupt a prepared run.
                pass
        return packet


def _linked(record, run, explicit):
    if record.get('job_id') in explicit:
        return True
    if record.get('run_id') == run.name:
        return record.get('run_directory', str(run)) == str(run)
    output = record.get('requested_output')
    if not isinstance(output, str) or not output:
        return False
    path = Path(output)
    if not path.is_absolute():
        path = run.parent.parent / path
    return path.resolve().is_relative_to(run)


def _discover(root, run, manifest):
    explicit = set()
    for item in manifest['tasks']:
        identifier = item.get('job_id') if isinstance(item, dict) else item
        if identifier is not None:
            if not isinstance(identifier, str) or not JOB.fullmatch(identifier):
                raise ValueError('Manifest has an invalid task job ID')
            explicit.add(identifier)
    tasks = root / 'runs/tasks'
    candidates = list(itertools.islice(tasks.iterdir(), MAX_SCAN + 1)) if tasks.exists() else []
    if len(candidates) > MAX_SCAN:
        raise ValueError('Task discovery exceeded 2000 entries; scope cannot be fully verified')
    linked, budget = set(explicit), MAX_SCAN_BYTES
    for directory in candidates:
        if not JOB.fullmatch(directory.name):
            continue
        path = safe_path(root, directory / 'record.json')
        budget -= path.stat().st_size
        if budget < 0:
            raise ValueError('Task discovery exceeded its 16 MiB index budget')
        record = _object(path, root, 64 * 1024)
        if record.get('job_id') != directory.name:
            raise ValueError('Task index identity cannot be verified')
        if _linked(record, run, explicit):
            linked.add(directory.name)
    return sorted(linked)


def _receipt(root, result, project, brain, *, brain_lock_held=False):
    job = result['job_id']
    if result.get('assignment_project_id') != project:
        raise ValueError('Accepted task belongs to a different project')
    receipt = _object(root / 'runs/tasks' / job / 'memory-outcome.json', root, 96 * 1024)
    mode = receipt.get('mode')
    historical = receipt.get('status') == 'skipped' and receipt.get('reason') in (
        'forgotten', 'memory_removed', 'memory_inactive')
    if (receipt.get('schema_version') != 1 or receipt.get('job_id') != job
            or receipt.get('project_id') != project or mode not in ('automatic', 'curated', 'curated_bundle')
            or not (receipt.get('status') == 'remembered' or historical)):
        raise ValueError('Memory capture receipt has missing, foreign or unfinished identity/status')
    if not isinstance(receipt.get('request_sha256'), str) or not re.fullmatch(r'[a-f0-9]{64}', receipt['request_sha256']):
        raise ValueError('Memory capture request identity cannot be verified')
    performance_hash = None
    if mode == 'automatic':
        version = receipt.get('automatic_version',1)
        if type(version) is not int or version not in (1,2):
            raise ValueError('Unknown automatic memory version')
        payload = _payload(result, None, include_performance=version==2)
        if receipt['request_sha256'] != digest(payload):
            raise ValueError('Automatic memory capture request changed after its receipt')
        performance_hash = payload['source'].get('performance_sha256')
    fields = ('job_id', 'assignment_project_id', 'response', 'finalized_at', 'review')
    if mode != 'curated_bundle':
        fields += ('task', 'category', 'assignment_id')
    source_hash = (capture_source_hash(result) if mode == 'curated_bundle'
                   else digest({key: result.get(key) for key in fields}))
    if performance_hash:
        source_hash = digest([source_hash,performance_hash])
    if receipt.get('source_sha256') != source_hash:
        raise ValueError('Memory capture source changed after its receipt')
    identifiers = receipt.get('memory_ids') if mode == 'curated_bundle' else [receipt.get('memory_id')]
    if (not isinstance(identifiers, list) or not 1 <= len(identifiers) <= 24
            or any(not isinstance(value, str) or not JOB.fullmatch(value) for value in identifiers)
            or len(set(identifiers)) != len(identifiers) or receipt.get('memory_id') != identifiers[0]):
        raise ValueError('Memory capture identifiers cannot be verified')
    if mode == 'curated_bundle' and (not isinstance(receipt.get('memory_keys'), dict)
                                    or list(receipt['memory_keys'].values()) != identifiers):
        raise ValueError('Memory capture bundle identifiers cannot be verified')
    states = []
    # Use maintained Brain source proofs while retaining deleted/missing rows as
    # historical receipts, as record_accepted_bundle does. Never recapture here.
    with (nullcontext() if brain_lock_held else file_lock(brain.lock)), brain._connection() as con:
        for identifier in identifiers:
            row = con.execute('SELECT * FROM memories WHERE id=?', (identifier,)).fetchone()
            if row is None:
                states.append('historical'); continue
            if row['project_id'] != project or row['user_id'] != 'local':
                raise ValueError('Memory receipt points to a different Brain project or user')
            if row['status'] == 'deleted':
                states.append('historical'); continue
            source = json.loads(row['source'])
            if (row['project_id'] != project or row['user_id'] != 'local'
                    or source.get('type') != 'task' or source.get('job_id') != job
                    or brain._source(source, project, approved=True)[1] != row['source_hash']):
                raise ValueError('Memory receipt points to unrelated or changed Brain evidence')
            if row['status'] == 'pending':
                raise ValueError('Memory receipt points to a memory still awaiting approval')
            states.append(row['status'])
    return {'mode': mode, 'memory_ids': identifiers, 'current_states': states,
            'historical_capture': True}


def _native_capture(root, run, result, receipt):
    if not (result.get('run_id') == run.name and result.get('imported_completed_artifact') is True
            and result.get('artifact_origin') == 'reviewed-run-closeout'
            and result.get('worker') == 'native-review' and result.get('category') == 'memory-curation'
            and type(result.get('provider_calls')) is int and result['provider_calls'] == 0
            and receipt['mode'] == 'curated_bundle'):
        return False
    if result.get('run_directory', str(root / '.orchestration' / run.name)) != str(run):
        raise ValueError('Native capture belongs to a different run directory')
    payload = json.loads(result['response'])
    bundle, proof = payload['knowledge'], payload['evidence']
    validate_bundle(bundle, result['assignment_project_id'])
    capture_id = bundle.get('capture_id')
    if not isinstance(capture_id, str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,59}', capture_id):
        raise ValueError('Native capture identifier cannot be verified')
    evidence = bundle.get('evidence')
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= 12 or not isinstance(proof, list):
        raise ValueError('Native capture needs bounded evidence')
    actual = []
    for relative in evidence:
        if not isinstance(relative, str) or Path(relative).is_absolute():
            raise ValueError('Native capture evidence must stay within its run')
        path = safe_path(run, run / relative)
        with path.open('rb') as stream:
            raw = stream.read(2 * 1024**2 + 1)
        if len(raw) > 2 * 1024**2:
            raise ValueError('Native capture evidence exceeds 2 MiB')
        actual.append({'path': relative, 'sha256': hashlib.sha256(raw).hexdigest()})
    if actual != proof:
        raise ValueError('Native capture evidence changed after review')
    journal = _object(run / 'review' / ('memory-capture-' + capture_id + '.json'), run, 96 * 1024)
    identity = digest({'bundle': bundle, 'proof': proof,
                       'reviewer': result['review']['reviewer'], 'note': result['review']['note']})
    saved = _object(root / 'runs/tasks' / result['job_id'] / 'memory-outcome.json', root, 96 * 1024)
    if (journal.get('job_id') != result['job_id'] or journal.get('status') != 'remembered'
            or journal.get('request_sha256') != identity or saved.get('request_sha256') != digest(bundle)):
        raise ValueError('Native capture journal does not match reviewed knowledge')
    return True


def closeout_run(run, *, owner, session, generation, root=ROOT, final_report=None,
                 brain_factory=BrainStore, library_factory=ProjectLibrary):
    """Verify existing reviews, receipts and map; never accept work or invent credit."""
    root = Path(root).resolve()
    coordinator = Coordinator(run)
    with file_lock(coordinator.lock), ExitStack() as task_locks:
        coordinator.require_owner(coordinator.read(), owner, session, generation)
        manifest = _manifest(coordinator)
        project = scope(manifest.get('project_id') or manifest['run_id'])
        result = {'schema_version': 1, 'run_id': coordinator.run.name, 'project_id': project,
                  'coordinator': {'owner': owner, 'session': session, 'generation': generation},
                  'checked_at': timestamp(), 'status': 'held', 'provider_calls': 0, 'checks': []}
        def check(name, action):
            try:
                value = action()
                result['checks'].append({'check': name, 'status': 'passed', 'detail': value})
                return value
            except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
                reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                result['checks'].append({'check': name, 'status': 'held', 'reason': reason})
                return None
        def native_status():
            for task in manifest['tasks']:
                if isinstance(task, dict) and task.get('agent') and not task.get('job_id'):
                    if task.get('status') not in ('completed', 'accepted', 'rejected', 'failed'):
                        raise ValueError('Native task remains pending or uncertain: ' + str(task['agent']))
            return 'No unresolved native task status'
        def startup():
            from orchestration_context import verify_run_startup
            operating = load_operating_context()
            binding = verify_run_startup(SimpleNamespace(run=coordinator.run,
                output=coordinator.run / 'closeout.json', project=project), operating)
            receipt = _object(coordinator.run / 'startup-context.json', coordinator.run, 64 * 1024)
            path = safe_path(coordinator.run, coordinator.run / 'startup-context.md')
            with path.open('rb') as stream:
                raw = stream.read(64 * 1024 + 1)
            if len(raw) > 64 * 1024 or hashlib.sha256(raw).hexdigest() != receipt.get('packet_sha256'):
                raise ValueError('Startup packet bytes do not match their prepared receipt')
            return {'operating_sha256': operating['sha256'], 'packet_sha256': receipt['packet_sha256'],
                    'coordinator': binding['coordinator'], 'provider_policy': binding['provider_policy'],
                    'status': 'prepared_only'}
        startup_proof = check('startup_context', startup)
        check('native_task_status', native_status)
        jobs = check('task_discovery', lambda: _discover(root, coordinator.run, manifest))
        native = []
        retired = {}
        hosted = {}
        routing_observations = []
        source_hashes = {}
        from routing_outcomes import observation_for_task

        def observe(canonical):
            observation = observation_for_task(canonical, coordinator.run, project)
            if observation:
                routing_observations.append(observation)

        for job in jobs or []:
            def validate_task(job=job):
                directory = safe_path(root, root / 'runs/tasks' / job)
                task_locks.enter_context(file_lock(safe_path(root, directory / 'review.lock')))
                task_locks.enter_context(file_lock(safe_path(root, directory / 'memory.lock')))
                canonical = _object(directory / 'result.json', root, MAX_CANONICAL_BYTES)
                if canonical.get('job_id') != job or not canonical.get('finalized_at'):
                    raise ValueError('Canonical task identity or finalization is missing')
                source_hashes[job] = digest(canonical)
                from capture_retirement import verify_retirement
                disposition_path = directory / 'capture-retirement.json'
                if disposition_path.exists():
                    disposition = verify_retirement(root, coordinator.run, job, project,
                                                    BrainStore(root, read_only=True))
                    retired[job] = disposition
                    return disposition
                if canonical.get('status') == canonical.get('review_status') == 'rejected':
                    observe(canonical)
                    return {'decision': 'rejected', 'memory_required': False}
                if canonical.get('status') == canonical.get('execution_status') == 'failed':
                    return {'decision': 'failed', 'memory_required': False}
                if not (canonical.get('status') == canonical.get('review_status') == 'accepted'
                        and canonical.get('execution_status') == 'succeeded'):
                    raise ValueError('Task remains pending, unreviewed or uncertain')
                receipt = _receipt(root, canonical, project, brain_factory(root))
                if _native_capture(root, coordinator.run, canonical, receipt):
                    native.append(job)
                elif canonical.get('imported_completed_artifact') is True:
                    raise ValueError('Imported task is not a verified native capture')
                else:
                    observed = task_ledger(canonical)
                    worker = 'worker:' + canonical.get('worker', 'unknown')
                    actor = next(row for row in observed['contributors'] if row['id'] == worker)
                    events = [row for row in observed['activity'] if row['agent_id'] == worker and row['kind'] == 'delegation']
                    if len(events) != 1:
                        raise ValueError('Accepted hosted task lacks observed delegation evidence')
                    hosted[job] = {'actor': actor, 'event': events[0],
                                   'synthetic': canonical.get('synthetic_input') is True
                                       or canonical.get('count_as_build_worker') is False}
                    observe(canonical)
                return dict(receipt, decision='accepted')
            check('task:' + job, validate_task)
        native_required = manifest.get('native_work') is True or any(
            isinstance(task, dict) and task.get('agent') and not task.get('job_id') for task in manifest['tasks'])
        def retirement_replacements():
            for job, disposition in retired.items():
                if disposition['replacement_job_id'] not in native:
                    raise ValueError('Retired capture needs a discovered verified native replacement: ' + job)
            return {'retired_jobs': sorted(retired), 'contribution_credit': False}
        if retired:
            check('retirement_replacements', retirement_replacements)
        audit_path = coordinator.run / 'contribution-audit.json'
        ledger_path = coordinator.run / 'contributions-ledger.json'
        def contribution():
            ledger = _object(ledger_path, coordinator.run, 2 * 1024**2)
            report = _object(audit_path, coordinator.run, 2 * 1024**2)
            expected = build_report(ledger)
            if expected['scope_id'] != coordinator.run.name or report != expected:
                raise ValueError('Canonical contribution audit does not match the current run ledger')
            if not expected['attribution_complete'] or not expected['accepted_weight']:
                raise ValueError('Contribution audit is empty or attribution is incomplete')
            if expected['work_status_counts']['pending']:
                raise ValueError('Contribution ledger still contains pending work')
            verified_jobs = set(hosted).union(native)
            discovered_jobs = set(jobs or [])
            for work in ledger['work_items']:
                if (work['status'] == 'accepted' and work['id'] in discovered_jobs
                        and work['id'] not in verified_jobs):
                    raise ValueError('Accepted ledger work lacks a verified accepted canonical task: ' + work['id'])
            actors = {row['id']: row for row in ledger['contributors']}
            hosted_actors = set()
            actor_models, actor_workers = {}, {}
            for job, observed in hosted.items():
                events = [row for row in ledger['activity'] if row['task_id'] == job and row['kind'] == 'delegation']
                if len(events) != 1:
                    raise ValueError('Accepted hosted task needs one exact ledger delegation: ' + job)
                event = events[0]
                actor = actors[event['agent_id']]
                if actor['provider'] != observed['actor']['provider']:
                    raise ValueError('Ledger worker identity differs from canonical execution: ' + job)
                actor_models.setdefault(actor['id'], set()).update(observed['event']['actual_models'])
                actor_workers.setdefault(actor['id'], set()).add(observed['actor']['id'])
                if any(event.get(key) != observed['event'].get(key) for key in (
                        'status', 'input_tokens', 'output_tokens', 'actual_models')):
                    raise ValueError('Ledger delegation differs from observed canonical activity: ' + job)
                work = [row for row in ledger['work_items'] if row['id'] == job and row['status'] == 'accepted']
                if len(work) != 1 or not any(a['agent_id'] == actor['id'] and a['percent'] > 0 for a in work[0]['allocations']):
                    raise ValueError('Accepted hosted task needs its job ID work item and worker allocation: ' + job)
                hosted_actors.add(actor['id'])
            for actor_id, models in actor_models.items():
                if len(actor_workers[actor_id]) != 1 or set(actors[actor_id]['model'].split(', ')) != (models or {'unknown'}):
                    raise ValueError('Ledger actor needs one worker identity and its observed model union: ' + actor_id)
            if any(row['kind'] == 'delegation' and row['task_id'] in native for row in ledger['activity']):
                raise ValueError('Imported native capture is not a worker delegation')
            retained = {a['agent_id'] for row in ledger['work_items'] if row['status'] == 'accepted'
                        for a in row['allocations'] if a['percent'] > 0}
            view = project_from_report(report, '', manifest.get('display_name'))
            if view['state'] != 'ready' or not view['people']:
                raise ValueError('Contribution map is not ready')
            return {'ledger_sha256': digest(ledger), 'report_sha256': digest(report), 'project': view,
                    'native_contributors': sorted(retained - hosted_actors)}
        audit = check('contribution_audit', contribution)
        def require_native():
            required = native_required or bool(audit and audit['native_contributors'])
            if required and not native:
                raise ValueError('Native work needs an explicit run-linked reviewed brain capture')
            return {'required': required, 'capture_jobs': native}
        check('native_memory_capture', require_native)
        def family_coverage():
            if not audit:
                raise ValueError('Family coverage needs a verified contribution audit')
            ledger = _object(ledger_path, coordinator.run, 2 * 1024**2)
            if digest(ledger) != audit['ledger_sha256']:
                raise ValueError('Contribution evidence changed before family coverage verification')
            # A run keeps the policy recorded at its startup; legacy runs stay on v1/v2.
            policy = (startup_proof or {}).get('provider_policy')
            mix = None
            if isinstance(policy, dict) and policy.get('schema_version', 0) >= 3:
                state = team_mix.read_run_mix(coordinator.run)
                mix_digest.append(digest(state))
                mix = state['current']
            return require_coverage(owner, ledger, hosted, native_capture=bool(native),
                                    policy=policy, mix=mix)
        mix_digest = []
        check('provider_family_coverage', family_coverage)
        def still_current():
            coordinator.require_owner(coordinator.read(), owner, session, generation)
            if startup() != startup_proof:
                raise ValueError('Startup packet changed during closeout')
            if _manifest(coordinator) != manifest or _discover(root, coordinator.run, manifest) != jobs:
                raise ValueError('Run or task membership changed during closeout; retry inspection')
            for job, expected in source_hashes.items():
                current = _object(root / 'runs/tasks' / job / 'result.json', root, MAX_CANONICAL_BYTES)
                if digest(current) != expected:
                    raise ValueError('Task changed during closeout: ' + job)
            for job, expected in retired.items():
                from capture_retirement import verify_retirement
                if verify_retirement(root, coordinator.run, job, project,
                                     BrainStore(root, read_only=True)) != expected:
                    raise ValueError('Retirement changed during closeout: ' + job)
            if audit and (digest(_object(ledger_path, coordinator.run, 2 * 1024**2)) != audit['ledger_sha256']
                          or digest(_object(audit_path, coordinator.run, 2 * 1024**2)) != audit['report_sha256']):
                raise ValueError('Contribution evidence changed during closeout')
            if mix_digest and digest(team_mix.read_run_mix(coordinator.run)) != mix_digest[-1]:
                raise ValueError('Team mix was retuned during closeout; retry closeout')
            return 'Ownership and inspected evidence still match'
        if all(row['status'] == 'passed' for row in result['checks']):
            check('current_evidence', still_current)
        if all(row['status'] == 'passed' for row in result['checks']):
            def render():
                library = library_factory(root=root, state=root / 'runtime')
                library.register(audit_path)
                rendered = library.render()
                path = safe_path(root, Path(rendered['output']))
                if path.stat().st_size > 16 * 1024**2:
                    raise ValueError('Generated contribution map exceeds 16 MiB')
                page = path.read_text(encoding='utf-8')
                match = re.search(r'<script id="project-map-data" type="application/json">(.*?)</script>', page, re.S)
                if not match:
                    raise ValueError('Generated map lacks its canonical project data')
                entries = [row for row in json.loads(match[1])['projects'] if row['id'] == coordinator.run.name]
                if len(entries) != 1:
                    raise ValueError('Generated map does not contain the exact run')
                actual = dict(entries[0], date='')
                if actual != audit['project']:
                    raise ValueError('Generated map does not match current contribution evidence')
                return rendered
            check('generated_map', render)
            check('final_evidence', still_current)
        coordinator.require_owner(coordinator.read(), owner, session, generation)
        if all(row['status'] == 'passed' for row in result['checks']):
            result['status'] = 'completed'
        # A notice for the lead, never a check: unread Relay messages do not hold completion.
        relay = _relay_inbox(root, coordinator.run.name)
        if relay['messages'] or relay['unscoped_unread'] or relay.get('status') == 'unavailable':
            result['relay_inbox'] = dict(relay, blocks_completion=False)
        write_json(safe_path(coordinator.run, coordinator.run / 'closeout.json'), result)
        if result['status'] == 'completed':
            manifest.update(status='completed', completed_utc=result['checked_at'])
            manifest['contribution_audit'] = dict(manifest.get('contribution_audit', {}), status='complete')
            write_json(coordinator.run / 'run.json', manifest)
            # The projection has its own receipt and can be retried by closeout.
            # A storage failure here leaves the verified completion intact.
            try:
                from adaptive_routing import read_run_decision
                from routing_outcomes import record_completed_run
                routing = read_run_decision(coordinator.run)
                if routing and routing.get('enabled'):
                    result['routing_outcomes'] = record_completed_run(
                        root, coordinator.run, project, routing['profile'], routing_observations)
                    write_json(coordinator.run / 'closeout.json', result)
            except Exception as exc:
                result['routing_outcomes'] = {'status': 'held', 'reason': type(exc).__name__}
        elif manifest.get('status') == 'completed':
            # Keep the prior timestamp as historical evidence, but withdraw the
            # current completion claim when a new verification no longer passes.
            manifest['last_completed_utc'] = manifest.pop('completed_utc', manifest.get('completed_at'))
            manifest.pop('completed_at', None)
            manifest.update(status='in_progress', closeout_status='held')
            write_json(coordinator.run / 'run.json', manifest)
        # Notification is a separate optional side effect after durable closeout.
        # Only the lead's explicit full report is sent; never raw worker output.
        # Preserve completed work even if the local app, disk or network fails.
        if final_report is not None and result['status'] == 'completed':
            try:
                from completion_notifications import notify_verified_closeout
                result['completion_notification'] = notify_verified_closeout(
                    coordinator.run, manifest, result, final_report)
            except Exception as exc:
                result['completion_notification'] = {'status': 'held', 'reason': type(exc).__name__}
        return result


def main(argv=None):
    from lead_selection import LEADS
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    start = commands.add_parser('start')
    start.add_argument('--run', type=Path)
    start.add_argument('--workspace', type=Path)
    start.add_argument('--name')
    start.add_argument('--objective')
    start.add_argument('--project')
    from adaptive_routing import PROFILES
    start.add_argument('--routing-profile', choices=PROFILES,
                       help='Choose a routing profile for a new run; defaults to the objective')
    start.add_argument('--lead', choices=tuple(LEADS),
                       help='Lead for a new run; defaults to the lead-orchestrator switch')
    start.add_argument('--query')
    start.add_argument('--no-memory', action='store_true')
    start.add_argument('--automatic', action='store_true',
                       help='Honor the automatic-startup switch; manual starts omit this flag')
    start.add_argument('--dry-run', action='store_true',
                       help='Read-only check of an existing exact resume tuple; no context or quota requests')
    start.add_argument('--memory-depth', choices=['compact','balanced','deep'], default='balanced')
    closeout = commands.add_parser('closeout')
    closeout.add_argument('--run', type=Path, required=True)
    closeout.add_argument('--final-report', type=Path,
                          help='Full lead final report to send through opt-in OpenWhispr notifications')
    for command in (start, closeout):
        command.add_argument('--owner', required=command is closeout)
        command.add_argument('--session', required=command is closeout)
        command.add_argument('--generation', type=int, required=command is closeout)
    args = vars(parser.parse_args(argv))
    command = args.pop('command')
    try:
        result = start_run(**args) if command == 'start' else closeout_run(**args)
        if command == 'start' and result['status'] == 'prepared':
            from lead_usage_monitor import arm
            result['lead_usage_monitor'] = arm(result['run'], **result['coordinator'])
        print(json.dumps(result, ensure_ascii=True))
        return 0 if result['status'] in ('prepared', 'completed', 'ready', 'disabled') else 2
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({'status': 'held', 'provider_calls': 0,
                          'reason': str(exc) if isinstance(exc, ValueError) else type(exc).__name__}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
