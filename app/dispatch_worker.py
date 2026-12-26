"""Run a bounded supplied-text task with quota admission and durable review state."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error

from paths import ROOT, TASKS, WORKSPACES, ensure_directories
from task_store import OutputClaim, TaskStore, timestamp
from usage_guard import Guard, file_lock
from execution_limits import inactivity_for_task, timeout_for_task
from worker_execution import WorkerInterrupted, invoke_cloud, persist_buffered_answer
from antigravity_boundary import boundary_error, BoundaryHeld
from cli_updates import gemini_admission_error
import scoped_routes
import worker_worktree
from scoped_routes import ScopedHeld
import image_routes
from image_routes import ImageHeld
from storage_budget import StorageBudget, StorageLimitError
from task_activity import PhaseTracker
from memory_usage import recall_plan, contract_fields
from jev_profiles import PROFILES
from claude_models import select_model
from orchestration_context import (OperatingContextError, load_operating_context, load_worker_guide,
                                   verify_run_startup, verify_request_context, selected_run)

PROVIDERS = {'gemini': 'antigravity', 'grok': 'grok', 'claude': 'claude', 'vscode-copilot': 'vscode-copilot',
             'codex': 'codex'}
PREFIX = ('You are a specialist worker reporting to the lead orchestrator. Use only the supplied brief. '
          'Return your answer; do not use tools, read files, or delegate.\n\n')


def advisory_mode(guard):
    return isinstance(guard.policy, dict) and guard.policy.get('quota_admission_mode') == 'advisory'


def queue_usage_refresh(guard, provider, result, stage):
    # Collector launch failures are measurement warnings, never task failures.
    if provider == 'vscode-copilot':
        result.setdefault('background_quota_refresh', {})[stage] = {
            'status': 'unavailable', 'reason': 'VS Code does not expose account allowance through the model API.'}
        return
    try:
        receipt = guard.request_refresh(provider)
    except Exception as exc:
        receipt = {'status': 'error', 'error': type(exc).__name__}
    result.setdefault('background_quota_refresh', {})[stage] = receipt


def confirmed_quota_rejection(completed):
    """Recognize terminal quota errors, not numbers or quoted worker answers."""
    evidence = [completed.stderr or '']
    try:
        payload = json.loads(completed.stdout)
        if completed.returncode == 0 and (not isinstance(payload, dict) or not (
                payload.get('is_error') is True or payload.get('status') in ('error', 'failed'))):
            return False
        if isinstance(payload, dict):
            error = payload.get('error')
            # A current structured error is authoritative. Earlier stderr retry
            # messages cannot turn an authentication or other final failure into
            # a quota rejection and authorize another worker.
            if payload.get('type') == 'result' or isinstance(error, (dict, str)):
                evidence = []
            if isinstance(error, dict):
                if error.get('code') == 429 or error.get('status') == 429:
                    return True
                evidence.extend(str(error.get(key, '')) for key in ('code', 'status', 'type', 'message'))
            elif isinstance(error, str):
                evidence.append(error)
            if payload.get('is_error') is True and isinstance(payload.get('errors'), list):
                evidence.extend(item for item in payload['errors'] if isinstance(item, str))
    except (ValueError, TypeError):
        if completed.returncode == 0:
            return False
    pattern = (r'^\s*429\s+(?:rate[ _-]limit|too many requests)\b|'
               r'\b(?:HTTP(?:/\d(?:\.\d)?)?\s*[:=]?\s*429|API Error\s*:\s*429|'
               r'status(?: code)?\s*[:=]?\s*429)\b|'
               r'\brate[ _-]limit(?:[ _-](?:exceeded|reached|error))\b|'
               r'\bquota[ _-](?:exceeded|exhausted)\b|\bresource_exhausted\b|\btoo many requests\b')
    return any(re.search(pattern, text, flags=re.I) for text in evidence)


def _record_quota_rejection(guard, worker, result):
    result['failure_kind'] = 'quota_exhausted'
    try:
        guard.block(worker)
    except Exception as exc:
        # The terminal rejection stands even if saving the local cooldown fails.
        result['cleanup_errors'].append({'step': 'quota_block', 'error': type(exc).__name__})


def worker_environment():
    env = os.environ.copy()
    exact = {'XAI_API_KEY', 'GROK_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY',
             'GOOGLE_GENAI_USE_VERTEXAI', 'GOOGLE_APPLICATION_CREDENTIALS',
             'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC'}
    for name in list(env):
        if name in exact or name.startswith(('ANTHROPIC_', 'CLAUDE_CODE_USE_')):
            env.pop(name, None)
    env['DISABLE_AUTOUPDATER'] = '1'
    return env


def cloud_command(worker, prompt, work, claude_model=None, claude_effort='medium', *, preflight=False,
                  codex_model=None, codex_effort='medium', timeout_seconds=None,
                  grok_model='grok-4.6', grok_effort='low', gemini_model=None, idle_timeout=False):
    # Readiness checks must not prepare a stale provider input before admission.
    if preflight and prompt:
        raise ValueError('Transport preflight does not accept task or memory text')
    if worker == 'codex':
        import codex_worker
        path = codex_worker.executable() or 'codex-unavailable'
        if preflight:
            return [path], None
        return codex_worker.command_for(path, work, codex_model, codex_effort), PREFIX + prompt
    if worker == 'vscode-copilot':
        from vscode_bots import select_bridge
        try:
            bridge = select_bridge()
        except ValueError as exc:
            raise BoundaryHeld(str(exc)) from exc
        supplied = PREFIX + prompt
        if len(supplied.encode('utf-8')) > 32768:
            raise BoundaryHeld('The VS Code brief exceeds 32 KB; split it into smaller tasks.')
        command = [sys.executable, str(Path(__file__).with_name('vscode_worker.py')),
                   '--endpoint', bridge['endpoint'], '--model-id', bridge['model']['id'],
                   '--output-format', 'stream-json']
        if idle_timeout and bridge.get('timeout_policy') == 'inactivity':
            command.append('--idle-timeout')
        return command, None if preflight else supplied
    if worker == 'gemini':
        if preflight:
            from antigravity_boundary import EXE
            return [str(EXE)], None
        from antigravity_boundary import command_for, MODEL
        return command_for(PREFIX + prompt, work, worker_environment(), timeout_seconds,
                           model=gemini_model or MODEL, idle_timeout=idle_timeout), None
    if worker == 'grok':
        from model_tiers import validate_selection
        verified, reason = validate_selection('grok', grok_model, grok_effort)
        if not verified:
            raise BoundaryHeld(reason)
        task_file = work / 'task.txt'
        if not preflight:
            task_file.write_bytes((PREFIX + prompt).encode('utf-8'))
        command = [str(Path.home() / '.grok/bin/grok.exe'), '--no-auto-update',
                 '--prompt-file', str(task_file), '--model', grok_model,
                 '--reasoning-effort', grok_effort,
                 '--output-format', 'json', '--max-turns', '2', '--no-subagents',
                 '--verbatim', '--no-memory', '--no-plan', '--disable-web-search',
                 '--tools', 'read_file', '--disallowed-tools', 'read_file,Agent',
                 '--permission-mode', 'dontAsk']
        # Empty --tools is not an empty capability set in the installed CLI.
        # Select a nonempty allowlist, remove its sole tool, and deny retained
        # MCP meta-tools explicitly. dontAsk alone auto-allows some reads.
        for rule in ('Read', 'Grep', 'Bash', 'Edit', 'Write', 'WebFetch', 'MCPTool'):
            command.extend(['--deny', rule])
        return command, None
    claude_model = select_model(requested=claude_model)
    executable = Path.home() / 'AppData/Roaming/npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
    return ([str(executable), '-p', '--safe-mode', '--no-chrome', '--strict-mcp-config',
             '--tools=', '--permission-mode', 'dontAsk', '--output-format', 'stream-json',
             '--verbose', '--include-partial-messages',
             '--max-turns', '2', '--model', claude_model, '--effort', claude_effort,
             '--settings', '{"remoteControlAtStartup":false}'], None if preflight else PREFIX + prompt)


def local_request(prompt, *, timeout_seconds=120):
    from http.client import HTTPException

    import manage_local
    from ollama_chat_stream import OllamaStreamInterrupted, read_chat_stream

    manage_local.start()
    try:
        return manage_local.request('chat', {'model': 'codex-chat-light', 'think': False,
            'stream': True, 'keep_alive': '2m', 'messages': [{'role': 'user', 'content': prompt}],
            'options': {'num_ctx': 4096, 'num_predict': 512, 'num_thread': 4}},
            timeout=timeout_seconds, read_response=read_chat_stream)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f'Local Ollama rejected the request with HTTP {exc.code}') from exc
    except OllamaStreamInterrupted as exc:
        raise WorkerInterrupted(str(exc)) from exc
    except (OSError, HTTPException) as exc:
        # urllib wraps connection failures/timeouts in URLError. The server may
        # already be generating, so losing the connection is not completion.
        raise WorkerInterrupted('local_transport_error') from exc


def unresolved_repeat(guard, store, worker, prompt_sha256, job_id):
    """Job ID of an unfinished reservation for the same brief on this worker, if any."""
    lookup = getattr(guard, 'open_reservation_jobs', None)
    open_jobs = lookup(worker) if callable(lookup) else []
    if not isinstance(open_jobs, (list, tuple, set)):
        return None
    for open_job in open_jobs:
        if not re.fullmatch(r'[a-f0-9]{32}', str(open_job)) or open_job == job_id:
            continue
        try:
            earlier = json.loads((store.directory(open_job) / 'record.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if earlier.get('worker') == worker and earlier.get('prompt_sha256') == prompt_sha256:
            return open_job
    return None


def delivery_evidence_check(brain, recalled, fingerprints=None):
    """Check the prepared evidence locally; never rerun retrieval or inference."""
    from brain_jev import _snapshot
    from brain_store import now
    started = time.monotonic()
    current, changed = {}, []
    with file_lock(brain.lock), brain._connection() as con:
        sources, excluded = {}, {}
        at = now()
        for item in recalled['results']:
            row = con.execute('SELECT * FROM memories WHERE id=?', (item['id'],)).fetchone()
            valid = (row is not None and row['project_id'] == recalled['project_id']
                     and row['user_id'] == recalled['user_id']
                     and brain._current(row, at, sources, excluded))
            if valid:
                public = brain._public(row)
                content = item['content']
                content_matches = (public['content'] == content or
                    (item.get('truncated') and content and public['content'].startswith(content[:-1])))
                valid = content_matches and all(public[key] == item[key] for key in
                    ('project_id', 'user_id', 'kind', 'title', 'episode', 'source', 'valid_from', 'valid_to'))
            if valid:
                fingerprint = _snapshot(row)
                valid = fingerprints is None or fingerprints.get(item['id']) == fingerprint
            if valid:
                current[item['id']] = fingerprint
            else:
                changed.append(item['id'])
    return current, {'status': 'stale' if changed else 'current', 'checked_at': at,
        'checked_count': len(recalled['results']), 'changed_ids': changed,
        'elapsed_ms': round((time.monotonic() - started) * 1000, 3)}


def image_request(args, scoped):
    """Check an image task before anything is recorded; return its contract fields.

    Image mode gives codex or gemini image generation and nothing else
    (docs/image-workers.md). Recall stays off because recalled memory can name
    local files, and Codex's image tool can read any local image it is pointed at.
    """
    if args.worker not in image_routes.ROUTES:
        raise ValueError('Image tasks run only on codex or gemini.')
    if scoped:
        raise ValueError('An image task cannot also be a scoped worktree task.')
    if getattr(args, 'memory_query', None):
        raise ValueError('Image tasks run without memory recall; drop --memory-query.')
    if getattr(args, 'skill_plan', None):
        raise ValueError('Image tasks take no skill plan.')
    args.no_memory = True
    supplied = getattr(args, 'image_ref', None) or []
    if len(supplied) > image_routes.MAX_REFERENCES:
        raise ValueError(f'An image task takes at most {image_routes.MAX_REFERENCES} reference images.')
    return {'references': [image_routes.reference_identity(path) for path in supplied]}


def _dispatch(args, *, guard_factory=Guard, store=None, workspaces=None):
    """Return a summary; successful execution always requires a separate review."""
    claude_model = codex_model = model_tier = tier_reason = None
    previous_claude_effort = None
    claude_effort = getattr(args, 'claude_effort', None) or 'medium'
    codex_effort = getattr(args, 'codex_effort', None) or 'medium'
    grok_model, grok_effort = 'grok-4.6', 'low'
    if args.worker in ('codex', 'claude', 'grok', 'gemini'):
        # Tier precedence: --tier, explicit model flag, run mix, global mix, best.
        # An unverified or paused model holds before any reservation.
        from model_tiers import resolve_request
        try:
            explicit = args.worker in ('claude', 'codex', 'gemini')
            selection = resolve_request(
                args.worker, getattr(args, 'tier', None),
                model=getattr(args, args.worker + '_model', None) if explicit else None,
                effort=getattr(args, args.worker + '_effort', None) if explicit else None,
                run_dir=selected_run(args), size=args.size)
            model_tier = {key: selection[key] for key in ('tier', 'model', 'effort', 'source')}
            tier_reason = selection['reason']
            if not selection['verified']:
                raise ValueError(tier_reason or 'This model tier is not verified for its route')
            if args.worker == 'claude':
                claude_model, claude_effort = select_model(requested=selection['model']), selection['effort']
                previous_claude_effort = selection.get('previous_effort')
            elif args.worker == 'codex':
                from codex_worker import select_codex_model
                codex_model, codex_effort = select_codex_model(selection['model']), selection['effort']
            elif args.worker == 'grok':
                grok_model, grok_effort = selection['model'], selection['effort']
        except ValueError as exc:
            return dict(status='held', execution_status='held', worker=args.worker,
                        reason=str(exc), cleanup_errors=[], export_status='unclaimed',
                        reservation_id=None, assignment_reused=False,
                        model_tier=model_tier, model_tier_reason=tier_reason)
    elif getattr(args, 'tier', None) is not None:
        return dict(status='held', execution_status='held', worker=args.worker,
                    reason='This worker has no model tier ladder', cleanup_errors=[],
                    export_status='unclaimed', reservation_id=None, assignment_reused=False)
    override=getattr(args,'timeout_seconds',None)
    effective_timeout=timeout_for_task(args.size,override)
    idle_timeout = args.worker in ('claude', 'codex', 'gemini', 'grok', 'local-chat')
    if idle_timeout:
        effective_timeout = inactivity_for_task(args.worker, args.size, override,
                                                model=model_tier['model'] if args.worker == 'gemini' else None)
    if args.worker=='local-chat' and override is not None:
        raise ValueError('The hosted-worker deadline override does not apply to local models')
    ensure_directories()
    store = store or TaskStore(TASKS)
    workspaces = Path(workspaces or WORKSPACES)
    from brief_check import inspect_brief
    if args.prompt_file.stat().st_size > 256 * 1024:
        raise ValueError('Worker brief exceeds 256 KiB; provide a bounded source excerpt')
    raw_prompt = args.prompt_file.read_bytes()
    try:
        prompt = raw_prompt.decode('utf-8-sig')
        brief_report = inspect_brief(prompt, args.worker)
        encoding_error = False
    except UnicodeDecodeError:
        prompt = ''
        encoding_error = True
        brief_report = inspect_brief('', args.worker)
        brief_report['errors'].append('The brief must be saved as UTF-8 text.')
    require_brief = getattr(args, 'require_brief_check', False)
    metadata = dict(worker=args.worker, task=args.task, size=args.size,
                    category=getattr(args, 'category', 'general'),
                    prompt_sha256=hashlib.sha256(raw_prompt).hexdigest(),
                    prompt_bytes=len(raw_prompt), requested_output=str(args.output.absolute()),
                    brief_check=brief_report, require_brief_check=require_brief)
    metadata.update(requested_timeout_seconds=override,timeout_policy='explicit' if override is not None else 'size-default')
    if override is not None and effective_timeout != override:
        metadata.update(timeout_policy='legacy-override',
                        timeout_advice=f'Retired {override}s limit. Using {effective_timeout}s of inactivity.')
    elif args.worker == 'gemini' and override is not None:
        default_window = inactivity_for_task(args.worker, args.size, model=model_tier['model'])
        if override < default_window:
            metadata['timeout_advice'] = (f'Using the explicit {override}s inactivity limit. '
                                          f'This model can be quiet before its first answer. '
                                          f'Omit --timeout-seconds for the {default_window}s default.')
    # Scoped mode edits a disposable worktree of this repository through file tools only.
    scoped = None
    if getattr(args, 'worktree_from', None):
        scoped = {'repo': str(Path(args.worktree_from).resolve()), 'ref': getattr(args, 'worktree_ref', None) or 'HEAD'}
        metadata['scoped'] = scoped
    image = None
    if getattr(args, 'image_task', False):
        image = metadata['image'] = image_request(args, scoped)
    elif getattr(args, 'image_ref', None):
        raise ValueError('--image-ref needs --image-task')
    prefix = image_routes.PREFIX if image else scoped_routes.PREFIX if scoped else PREFIX
    if getattr(args, 'handoff_from_job_id', None):
        metadata.update(handoff_from_job_id=args.handoff_from_job_id,
                        handoff_reason=getattr(args, 'handoff_reason', 'Confirmed allowance limit'))
    project_id = getattr(args, 'project', None)
    assignment_id = getattr(args, 'assignment_id', None)
    revision_of = getattr(args, 'revision_of', None)
    skill_plan = getattr(args, 'skill_plan', None)
    if skill_plan:
        if not project_id or not assignment_id:
            raise ValueError('Reviewed skill delivery needs a project and assignment identity.')
        from skill_flow import get_plan
        plan = get_plan(store.root.parent.parent if store.root.parent.name == 'runs' else store.root.parent,
                        project_id, skill_plan)
        metadata['skill_plan_binding'] = {'plan_id': skill_plan,
            'context_sha256': (plan.get('review') or {}).get('context_sha256')}
    memory_plan = recall_plan(args)
    memory_query = memory_plan['query']
    metadata.update(memory_lookup_requested=memory_plan['enabled'],
                    memory_policy=memory_plan['policy'], memory_user_id=memory_plan['user_id'],
                    memory_profile=memory_plan['profile'], memory_budget=memory_plan['budget'])
    if bool(project_id) != bool(assignment_id) or (revision_of and not assignment_id):
        raise ValueError('Use --project and --assignment-id together; revisions need both.')
    auto_identity = getattr(args, 'automatic_assignment_id_added', None)
    if auto_identity is None:
        auto_identity = (getattr(args, 'automatic_fallbacks_applied', False)
                         and isinstance(assignment_id, str) and assignment_id.startswith('auto-'))
    if model_tier is not None:
        metadata.update(model_tier=model_tier, model_tier_reason=tier_reason)
    check_repeat = args.worker in PROVIDERS and (not assignment_id or auto_identity)
    if assignment_id:
        from assignment_receipts import AssignmentReceipts, AssignmentConflict, AssignmentIncomplete
        contract = {key: metadata[key] for key in ('worker', 'prompt_sha256', 'size', 'category')}
        contract.update(claude_model=claude_model,
                        claude_effort=claude_effort if args.worker == 'claude' else None,
                        require_brief_check=require_brief)
        if args.worker == 'codex':
            contract.update(codex_model=codex_model, codex_effort=codex_effort)
        # Claude and Codex already bind model and effort; Grok and Gemini add a
        # field only when they leave their pre-tier configuration.
        if args.worker == 'grok' and (grok_model, grok_effort) != ('grok-4.6', 'low'):
            contract['model_tier'] = {'model': grok_model, 'effort': grok_effort}
        if args.worker == 'gemini' and model_tier['model'] != 'gemini-3.8-flash-high':
            contract['model_tier'] = {'model': model_tier['model'], 'effort': None}
        contract.update(contract_fields(memory_plan))
        if scoped:
            contract['scoped'] = scoped
        if image:
            contract['image'] = image
        if skill_plan:
            contract['skill_plan_binding'] = metadata['skill_plan_binding']
        if override is not None:
            contract['timeout_seconds']=override
        try:
            prior_contract = (dict(contract, claude_effort=previous_claude_effort)
                              if previous_claude_effort else None)
            record, reused = AssignmentReceipts(store).claim(
                project_id, assignment_id, contract, metadata, revision_of, prior_contract=prior_contract)
        except (AssignmentConflict, AssignmentIncomplete) as exc:
            return dict(status='held', execution_status='held', worker=args.worker,
                        reason=str(exc), assignment_reused=False, export_status='unclaimed',
                        cleanup_errors=[], assignment_id=assignment_id, assignment_project_id=project_id)
        if reused:
            repeated = dict(record, assignment_reused=True,
                            repeated_requested_output=str(args.output.absolute()))
            repeated['reuse_state'] = 'final' if record.get('finalized_at') else 'incomplete'
            if repeated['reuse_state'] == 'incomplete':
                repeated['export_status'] = 'unclaimed'
                repeated['reason'] = (f"This assignment's earlier attempt has not finished (status {record['status']}). "
                    'Nothing new was sent. If it stopped before any provider call, start it again under a new --assignment-id.')
            elif args.output.resolve() == Path(record['requested_output']).resolve():
                repeated['export_status'] = 'original'
            else:
                export_claim = None
                try:
                    export_claim = OutputClaim(args.output, record['job_id'])
                    repeated['export_status'] = 'written'
                    export_claim.write(repeated)
                except Exception as exc:
                    repeated['export_status'] = 'failed'
                    repeated['export_error'] = type(exc).__name__
                finally:
                    if export_claim is not None:
                        try:
                            export_claim.close()
                        except Exception as exc:
                            repeated['export_status'] = 'failed'
                            repeated['export_error'] = type(exc).__name__
            return repeated
    else:
        record = store.create(**metadata)
    job_id = record['job_id']
    result = dict(record)
    result.update(cleanup_errors=[], export_status='unclaimed', reservation_id=None)
    if model_tier is not None:
        result.update(model_tier=model_tier, model_tier_reason=tier_reason)
    if args.worker == 'claude':
        result.update(requested_model=claude_model,
                      requested_effort=claude_effort)
    elif args.worker == 'gemini':
        result['requested_model'] = model_tier['model']
    elif args.worker == 'grok':
        result.update(requested_model=grok_model, requested_effort=grok_effort)
        result['execution_configuration'] = {'model': grok_model, 'reasoning_effort': grok_effort}
    elif args.worker == 'codex':
        from codex_worker import configuration
        result.update(requested_model=codex_model, requested_effort=codex_effort,
                      execution_configuration=configuration(codex_model, codex_effort))
    guard = claim = storage_token = None
    storage_root = store.root.parent.parent if store.root.parent.name == 'runs' else store.root.parent
    storage_budget = None
    provider = PROVIDERS.get(args.worker)
    uncertain = False
    execution_started = False
    recalled = brain = None
    memory_fingerprints = {}
    activity = PhaseTracker(store.root / job_id)
    activity.set('preparing')
    try:
        storage_budget = StorageBudget(storage_root)
        # Budget admission precedes worker workspace creation and any model calls.
        # Worst-case allowance covers bounded prompt/output/progress and canonical copies.
        storage_token = storage_budget.reserve(64 * 1024**2, kind='task', key='job:' + job_id)
        result['storage_reservation_id'] = storage_token
        # Open exclusively now, before a quota refresh, reservation, or inference.
        claim = OutputClaim(args.output, job_id)
        result['export_status'] = 'claimed'
        if encoding_error or (require_brief and not brief_report['ok']):
            result.update(status='held', execution_status='held',
                          reason='The brief needs correction before this task can start. Read brief_check for the missing sections or errors.')
        elif scoped and (held_reason := scoped_routes.proof_error(args.worker)):
            result.update(status='held', execution_status='held', reason=held_reason)
        elif image and (held_reason := image_routes.brief_path_error(prompt, [])):
            # Checked again on the full request when the references are staged.
            result.update(status='held', execution_status='held', reason=held_reason)
        elif image and (held_reason := image_routes.proof_error(
                args.worker, codex_model if args.worker == 'codex' else model_tier['model'])):
            result.update(status='held', execution_status='held', reason=held_reason)
        elif args.worker == 'gemini' and (held_reason := gemini_admission_error(
                boundary=lambda: boundary_error(model_tier['model']), model=model_tier['model'])):
            result.update(status='held', execution_status='held', reason=held_reason)
        elif args.worker == 'local-chat' and len(prompt) > 10000:
            raise ValueError('Local brief exceeds the small chat profile; split the task')
        else:
            operating = load_operating_context()
            binding = verify_run_startup(args, operating)
            # The coordinator guide binds the run; the worker receives only its own duties.
            worker_guide = load_worker_guide()
            result['orchestration_context'] = dict(operating, execution_requested=False,
                worker_guide={key: worker_guide[key] for key in ('revision', 'sha256', 'chars', 'source')})
            if binding:
                result.update(run_id=binding['run_id'], orchestration_startup=binding)
                # A worker request can surface the lead's quota but cannot yield its
                # session. Only the owner's checkpoint command initiates a handoff.
                from coordinator_handoff import Coordinator
                guard = guard_factory()
                try:
                    readiness = Coordinator(binding['run_path']).readiness(guard=guard)
                except (OSError, ValueError, RuntimeError):
                    readiness = dict(owner=binding['coordinator']['owner'], status='unknown',
                                     remaining_pct=None, threshold_pct=5)
                result['lead_readiness'] = {key: readiness[key] for key in
                                            ('owner', 'status', 'remaining_pct', 'threshold_pct')}
                if readiness['status'] == 'handoff_due':
                    result['lead_readiness']['next_action'] = (
                        'Save lead checkpoint for this run with the current owner, session and generation '
                        'before the next assignment. It launches the runner-up when admission permits.')
            prompt = worker_guide['context'] + '\n\n## Assigned task\n' + prompt
            if skill_plan:
                from skill_flow import delivery
                selected = delivery(storage_root, project_id, skill_plan)
                result['skill_context'] = selected
                prompt += '\n\n## Lead-reviewed task skills\n' + selected['text']
            from memory_delivery import BYTE_LIMITS, fit as fit_memory, heading as memory_heading
            byte_limit = BYTE_LIMITS.get(args.worker)
            if byte_limit and len(((prefix if provider else '') + prompt).encode('utf-8')) > byte_limit:
                raise BoundaryHeld('The operating guide and task exceed this worker transport; split the task before recall.')
            if provider:
                readiness, _ = cloud_command(args.worker, '', workspaces / 'tasks' / job_id,
                    claude_model, claude_effort, preflight=True, codex_model=codex_model,
                    codex_effort=codex_effort, grok_model=grok_model, grok_effort=grok_effort)
                if not Path(readiness[0]).is_file():
                    raise ValueError('Configured official worker executable is unavailable')
                if args.worker == 'codex':
                    import codex_worker
                    if not codex_worker.plan_signin(readiness[0]):
                        raise BoundaryHeld('The Codex worker runs only on a ChatGPT plan sign-in (included allowance). '
                                           'Sign in to Codex with ChatGPT; API-key sign-in would bill per call.')
            if memory_query:
                activity.set('memory_lookup')
                from brain_store import BrainStore
                profile_options = ({'profile': memory_plan['profile']}
                                   if memory_plan['profile'] != 'general' else {})
                if memory_plan['budget']['depth'] != 'compact':
                    profile_options['depth'] = memory_plan['budget']['depth']
                if memory_plan.get('force_jev'):
                    profile_options['jev'] = True
                brain = BrainStore(storage_root)
                recalled = brain.search(memory_query, project_id, **profile_options)
                recalled = fit_memory(recalled, worker=args.worker, base_prompt=prompt,
                                      prefix=prefix if provider else '', profile=memory_plan['profile'])
                if recalled['context']:
                    prompt += memory_heading(memory_plan['profile']) + recalled['context']
                result['memory_context'] = {'ids': [r['id'] for r in recalled['results']],
                    'sha256': hashlib.sha256(recalled['context'].encode()).hexdigest(),
                    'context':recalled['context'],'execution_requested':False,
                    'recall_incomplete':recalled.get('recall_incomplete',False),
                    'query': memory_query, 'project_id': recalled['project_id'],
                    'profile': memory_plan['profile'], 'budget': memory_plan['budget'],
                    'user_id': recalled['user_id'], 'trace_id': recalled.get('trace_id'),
                    'lookup_ms': recalled.get('lookup_ms'), 'elapsed_ms': recalled.get('elapsed_ms'),
                    'retrieval':recalled.get('retrieval'),'trace_status':recalled.get('trace_status'),
                    'context_chars':recalled.get('context_chars'), 'delivery':recalled.get('delivery')}
                memory_fingerprints, validation = delivery_evidence_check(brain, recalled)
                result['memory_context']['delivery_validation'] = validation
                if validation['status'] != 'current':
                    raise BoundaryHeld('Memory changed while preparing the request; reload evidence in a new assignment.')
                if args.worker=='local-chat' and len(prompt)>10000:
                    raise ValueError('Local brief and recalled memory exceed the small chat profile')
            if args.worker == 'local-chat' and len(prompt) > 10000:
                raise ValueError('Local brief and operating guidance exceed the small chat profile')
            supplied = (prefix if provider else '') + prompt
            result['orchestration_context']['request_sha256'] = hashlib.sha256(supplied.encode('utf-8')).hexdigest()
            result['orchestration_context']['request_chars'] = len(supplied)
            work = workspaces / 'tasks' / job_id
            work.mkdir(parents=True)
            command = stdin = None
            if guard is None:
                guard = guard_factory()
            earlier = unresolved_repeat(guard, store, args.worker, metadata['prompt_sha256'], job_id) if check_repeat else None
            if earlier:
                # A caller-chosen assignment ID is deliberate new work and skips this check.
                result.update(status='held', execution_status='held', unresolved_repeat_of=earlier,
                    reason=f'An earlier run of this brief on {args.worker} (job {earlier}) is still unresolved and may still be running at the provider. Reconcile it before sending the brief again, or give deliberately new work its own --assignment-id.')
            elif provider and provider != 'vscode-copilot' and not advisory_mode(guard):
                activity.set('quota_refresh')
                refreshed = guard.refresh(provider)
                if not refreshed.get(provider, {}).get('ok'):
                    result.update(status='held', execution_status='held',
                        reason='A fresh official quota reading is required', quota_refresh=refreshed)
            if result['execution_status'] != 'held':
                activity.set('quota_reservation')
                decision = None
                if advisory_mode(guard) and getattr(args, 'handoff_has_alternate', False):
                    from task_handoff import prefer_alternate_decision
                    checked = guard.check(args.worker, args.size)
                    decision = checked if not checked['allowed'] else prefer_alternate_decision(checked)
                if decision is None:
                    decision = guard.check(args.worker, args.size, reserve=True,
                                           task=f'{args.task} [job:{job_id}]')
                result['quota_before'] = decision
                if provider and advisory_mode(guard):
                    queue_usage_refresh(guard, provider, result, 'before')
                if not decision['allowed']:
                    result.update(status='held', execution_status='held', reason='Quota admission refused')
                else:
                    result['reservation_id'] = decision['reservation_id']
                    verify_request_context(args, operating, binding, worker_guide)
                    if skill_plan:
                        fresh_skills = delivery(storage_root, project_id, skill_plan)
                        if fresh_skills != result['skill_context']:
                            raise BoundaryHeld('Reviewed skills changed during preparation; nothing was sent.')
                    if recalled is not None:
                        _, validation = delivery_evidence_check(brain, recalled, memory_fingerprints)
                        result['memory_context']['delivery_validation'] = validation
                        if validation['status'] != 'current':
                            raise BoundaryHeld('Memory changed during preparation; nothing was sent. Reload evidence in a new assignment.')
                    if scoped:
                        # Created only after admission, so a held task leaves no worktree.
                        try:
                            result['scoped'] = dict(scoped, worktree=worker_worktree.create(
                                scoped['repo'], scoped['ref'], work / 'tree'))
                        except worker_worktree.WorktreeError as exc:
                            raise BoundaryHeld(f'The scoped worktree could not be created: {exc}') from exc
                        invocation = scoped_routes.prepare(args.worker, prompt, work, work / 'tree',
                            worker_environment(), model=codex_model if args.worker == 'codex' else claude_model,
                            effort=codex_effort if args.worker == 'codex' else claude_effort,
                            timeout_seconds=effective_timeout, idle_timeout=idle_timeout)
                        command, stdin = invocation['command'], invocation['stdin']
                        if args.worker == 'grok':
                            command[command.index('--model') + 1] = grok_model
                            command[command.index('--reasoning-effort') + 1] = grok_effort
                        if args.worker == 'gemini' and invocation['expected_model'] != model_tier['model']:
                            raise BoundaryHeld('The scoped file-tool route is not verified for the selected Gemini model.')
                        result['execution_configuration'] = dict(result.get('execution_configuration') or {},
                            scoped_file_tools=True, worktree_repo=scoped['repo'], worktree_ref=scoped['ref'])
                    elif image:
                        # References are copied into the job folder only after admission.
                        invocation = image_routes.prepare(args.worker, prompt, work, worker_environment(),
                            references=[Path(item['path']) for item in image['references']],
                            model=codex_model if args.worker == 'codex' else model_tier['model'],
                            effort=codex_effort, timeout_seconds=effective_timeout, idle_timeout=idle_timeout)
                        staged = invocation['references']
                        if [item['sha256'] for item in staged] != [item['sha256'] for item in image['references']]:
                            raise ImageHeld('A reference image changed after the assignment was recorded; nothing was sent.')
                        command, stdin = invocation['command'], invocation['stdin']
                        supplied = image_routes.PREFIX + prompt + image_routes.reference_section(staged)
                        result['orchestration_context'].update(
                            request_sha256=hashlib.sha256(supplied.encode('utf-8')).hexdigest(),
                            request_chars=len(supplied))
                        result['image'] = dict(image, staged=[{key: item[key] for key in
                                                               ('path', 'sha256', 'bytes', 'format')} for item in staged])
                        result['execution_configuration'] = dict(result.get('execution_configuration') or {},
                            image_tool=True, references=len(staged))
                    elif provider:
                        command, stdin = cloud_command(args.worker, prompt, work,
                            claude_model, claude_effort,
                            codex_model=codex_model, codex_effort=codex_effort,
                            grok_model=grok_model, grok_effort=grok_effort,
                            gemini_model=model_tier['model'] if args.worker == 'gemini' else None,
                            timeout_seconds=effective_timeout, idle_timeout=True)
                        if args.worker == 'vscode-copilot':
                            idle_timeout = '--idle-timeout' in command
                            if idle_timeout:
                                effective_timeout = inactivity_for_task(args.worker, args.size, override)
                            command.extend(['--timeout-seconds', str(effective_timeout)])
                            result.update(requested_model=command[command.index('--model-id') + 1],
                                          execution_configuration={'transport': 'vscode-language-model-api', 'tools': []})
                        if not Path(command[0]).is_file():
                            raise ValueError('Configured official worker executable is unavailable')
                    if args.worker == 'gemini':
                        from antigravity_boundary import verify_prepared
                        verify_prepared(work, scoped_routes.agy_hook_config((work / 'tree').resolve()) if scoped
                                        else invocation['hook'] if image else None, model=model_tier['model'])
                    result.update(reservation_id=decision['reservation_id'], status='running',
                                  execution_status='running', started_at=timestamp(),
                                  execution_timeout_policy='inactivity' if idle_timeout else 'wall-clock',
                                  timeout_seconds=effective_timeout)
                    if provider:
                        result.update(execution_progress_path=str(work / 'execution-progress.json'),
                                      partial_response_path=str(work / 'partial-response.txt'))
                    result['orchestration_context']['execution_requested'] = True
                    if 'memory_context' in result:
                        result['memory_context']['execution_requested'] = True
                    if 'skill_context' in result:
                        result['skill_context']['execution_requested'] = True
                    store.save(job_id, result)
                    activity.set('provider_execution')
                    execution_started = True
                    if args.worker == 'local-chat':
                        payload = local_request(prompt, timeout_seconds=effective_timeout)
                        result['provider_result'] = payload
                        response = payload['message']['content']
                        result.update(model=payload.get('model'), usage={key: payload.get(key)
                            for key in ('prompt_eval_count', 'eval_count')})
                    else:
                        env = worker_environment()
                        options = {}
                        if args.worker == 'gemini':
                            from antigravity_boundary import child_environment
                            env = child_environment(env)
                            options = {'protocol': 'antigravity', 'expected_model': model_tier['model']}
                        elif args.worker == 'codex':
                            import codex_worker
                            env = codex_worker.environment(env)
                            options = {'protocol': 'codex', 'expected_model': codex_model}
                        if scoped or image:
                            options = {key: invocation[key] for key in ('protocol', 'parser', 'cwd')}
                            options['expected_model'] = invocation.get('expected_model')
                            env = invocation['env']
                        image_since = time.time()
                        completed = invoke_cloud(command, stdin, work, env,
                                                 timeout_seconds=effective_timeout, idle_timeout=idle_timeout,
                                                 **options)
                        result['process_pid'] = getattr(completed, 'process_pid', None)
                        result['execution_progress'] = getattr(completed, 'progress', None)
                        progress = result['execution_progress']
                        verified_terminal = progress is not None and progress.get('terminal_received') is True
                        if completed.returncode and not verified_terminal:
                            if (args.worker == 'codex' and progress is not None
                                    and not progress.get('turn_started')):
                                # Codex exited before starting a model turn, so nothing was requested.
                                raise RuntimeError(f'Codex exited {completed.returncode} before starting the task; '
                                                   'inspect private-stderr.txt in the job workspace')
                            if args.worker in ('claude', 'vscode-copilot', 'codex') and progress is not None:
                                raise WorkerInterrupted('missing_terminal_result', True,
                                                        result['process_pid'], result['execution_progress'])
                            if confirmed_quota_rejection(completed):
                                _record_quota_rejection(guard, args.worker, result)
                            raise RuntimeError(f'Worker exited {completed.returncode}; inspect the recorded failure kind and handoff receipt')
                        if completed.returncode:
                            # The protocol validated a terminal result before the wrapper exited.
                            result['transport_exit_code'] = completed.returncode
                        payload = json.loads(completed.stdout)
                        if not isinstance(payload, dict):
                            raise ValueError('Worker result must be a JSON object')
                        payload.pop('thought', None)
                        result['provider_result'] = payload
                        result.update(usage=payload.get('usage'), modelUsage=payload.get('modelUsage'),
                                      model=payload.get('model'))
                        if payload.get('is_error') or str(payload.get('status', '')).lower() in ('error', 'failed'):
                            if confirmed_quota_rejection(completed):
                                _record_quota_rejection(guard, args.worker, result)
                            raise RuntimeError('Worker reported an unsuccessful task')
                        if args.worker in ('gemini', 'grok', 'claude', 'codex'):
                            from model_tiers import model_evidence
                            evidence = model_evidence(args.worker, result['requested_model'], payload)
                            result['model_evidence'] = evidence
                            if evidence['status'] == 'mismatch':
                                result['failure_kind'] = 'model_mismatch'
                                raise ValueError('The provider reported a different model from the selected route.')
                        response = payload.get('text') or payload.get('response') or payload.get('result')
                        if image:
                            # Collected before the answer check, so a made image is kept either way.
                            try:
                                collected = image_routes.collect(args.worker, payload, store.root / job_id / 'images',
                                                                 since=image_since, env=env)
                            except (ImageHeld, OSError, KeyError) as exc:
                                raise RuntimeError(f'The image files could not be collected: {exc}') from exc
                            result['image']['images'] = collected
                            if not collected:
                                raise ValueError('The image task finished without an image file.')
                    if not isinstance(response, str) or not response.strip():
                        raise ValueError('Worker returned no answer')
                    progress = result.get('execution_progress') or {}
                    if args.worker == 'grok' and progress.get('output_mode') == 'buffered-json':
                        try:
                            result['execution_progress'] = persist_buffered_answer(work, progress, response)
                        except OSError as exc:
                            result['cleanup_errors'].append({'step': 'answer_preview', 'error': type(exc).__name__})
                    result.update(status='awaiting_review', execution_status='succeeded',
                                  review_status='pending', response=response)
    except (BoundaryHeld, ScopedHeld, ImageHeld, StorageLimitError, OperatingContextError) as exc:
        result.update(status='held', execution_status='held', reason=str(exc))
    except WorkerInterrupted as exc:
        uncertain = True
        result.update(status='recovery_required', execution_status='uncertain', error=exc.cause,
                      local_process_terminated=exc.process_terminated,
                      process_pid=exc.process_pid,
                      execution_progress=exc.progress,
                      recovery_note='Confirm provider execution stopped before manually finishing this reservation.')
    except (KeyboardInterrupt, subprocess.TimeoutExpired, TimeoutError) as exc:
        uncertain = execution_started
        result.update(status='recovery_required' if uncertain else 'failed',
                      execution_status='uncertain' if uncertain else 'failed', error=type(exc).__name__)
        if uncertain:
            result['recovery_note'] = 'Provider execution may continue; reservation remains active pending reconciliation.'
    except Exception as exc:
        result.update(status='failed', execution_status='failed',
                      error=str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__)
    finally:
        result['ended_at'] = timestamp()
        activity.set('saving_result')
        # Canonical output is independent of the user-selected export destination.
        def persist():
            try:
                store.save(job_id, result)
            except Exception as exc:
                result['cleanup_errors'].append({'step': 'canonical_save', 'error': type(exc).__name__})
        persist()
        if guard is not None:
            activity.set('quota_reconciliation')
            actions = []
            token = result.get('reservation_id')
            if token and not uncertain:
                reported = {'usage': result.get('usage'), 'modelUsage': result.get('modelUsage')}
                actions.append(('finish', lambda: guard.finish(token, result['execution_status'], reported)))
                if provider:
                    if advisory_mode(guard):
                        actions.append(('refresh', lambda: queue_usage_refresh(guard, provider, result, 'after')))
                    elif provider != 'vscode-copilot':
                        actions.append(('refresh', lambda: guard.refresh(provider)))
            elif token and provider and result.get('error') == 'idle_timeout' and advisory_mode(guard):
                actions.append(('refresh', lambda: queue_usage_refresh(guard, provider, result, 'after')))
            actions.extend([('dashboard', guard.dashboard), ('alerts', guard.alerts)])
            for label, action in actions:
                try:
                    action()
                except Exception as exc:
                    result['cleanup_errors'].append({'step': label, 'error': type(exc).__name__})
        if result.get('reservation_id'):
            result['reservation_state'] = ('held_for_reconciliation' if uncertain else
                'cleanup_failed' if any(e['step'] == 'finish' for e in result['cleanup_errors'])
                else 'finished_pending_fresh_quota')
        if claim is not None:
            activity.set('exporting')
            try:
                result['export_status'] = 'written'
                claim.write(result)
            except Exception as exc:
                result['export_status'] = 'failed'
                result['export_error'] = type(exc).__name__
            finally:
                try:
                    claim.close()
                except Exception as exc:
                    result['cleanup_errors'].append({'step': 'export_close', 'error': type(exc).__name__})
        if storage_token:
            # Unknown provider execution can still create recovery evidence; retain its slot.
            if uncertain:
                result['storage_reservation_state'] = 'held_for_reconciliation'
            else:
                try:
                    storage_budget.release(storage_token)
                    result['storage_reservation_state'] = 'released'
                except Exception as exc:
                    result['cleanup_errors'].append({'step':'storage_release','error':type(exc).__name__})
            persist()
        receipt = activity.set(result['status'] if result['status'] in ('awaiting_review', 'held', 'failed', 'recovery_required') else 'failed')
        result['phase_durations_ms'] = receipt['phase_durations_ms']
        if activity.error:
            result['cleanup_errors'].append({'step': 'activity_save', 'error': activity.error})
        # Publish review eligibility only once every dispatcher write is done.
        # Otherwise a reviewer can accept a task while a late save restores pending.
        if (scoped_tree := (result.get('scoped') or {}).get('worktree')):
            # The patch is collected into the task folder for review; the worktree goes.
            try:
                if execution_started:
                    result['scoped']['collected'] = worker_worktree.collect(scoped_tree, store.root / job_id / 'scoped')
                worker_worktree.remove(scoped_tree)
                result['scoped']['worktree_removed'] = True
            except (worker_worktree.WorktreeError, OSError) as exc:
                result['cleanup_errors'].append({'step': 'scoped_worktree', 'error': str(exc)[:200]})
            persist()
        result['finalized_at'] = timestamp()
        persist()
    return result


def select_auto_worker(args, *, root=ROOT):
    """Resolve `run auto` to the least-used eligible non-lead family of the run."""
    from team_balance import select_worker
    run = selected_run(args)
    if run is None:
        return {'worker': None, 'eligible': [], 'ineligible': {},
                'reason': 'run auto needs --run or an --output inside a run folder.'}
    report = select_worker(root, run, args.size)
    if report['worker'] is None:
        reasons = '; '.join(f'{worker}: {why}' for worker, why in report['ineligible'].items())
        report['reason'] = 'No non-lead worker is eligible now. ' + (reasons or 'Check the run policy.')
    return report


def dispatch(args, *, guard_factory=Guard, store=None, workspaces=None):
    result = _dispatch(args, guard_factory=guard_factory, store=store, workspaces=workspaces)
    from dispatch_invocations import record_invocation
    try:
        result['invocation_receipt'] = record_invocation(store or TaskStore(TASKS), result)
    except (OSError, ValueError):
        result['invocation_receipt_error'] = 'Invocation receipt could not be saved; inspect the original task before retrying.'
    return result


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == 'review':
        parser = argparse.ArgumentParser(description='Review a completed worker answer; this never runs a model.')
        parser.add_argument('action')
        parser.add_argument('job_id')
        parser.add_argument('--decision', choices=['accepted', 'rejected'], required=True)
        parser.add_argument('--reviewer', required=True)
        parser.add_argument('--note', required=True)
        parser.add_argument('--contributions-file', type=Path, help='Reviewed work allocation ledger; usage comes from the saved task')
        parser.add_argument('--remember-file', type=Path, help='Use this curated memory instead of the automatic compact review episode')
        args = parser.parse_args(argv)
        allocation = json.loads(args.contributions_file.read_text(encoding='utf-8')) if args.contributions_file else None
        payload = None
        if args.remember_file:
            if args.remember_file.stat().st_size > 16384:
                raise ValueError('Memory candidate exceeds 16 KiB')
            payload = json.loads(args.remember_file.read_text(encoding='utf-8-sig'))
            if not isinstance(payload, dict):
                raise ValueError('Curated memory must be an object')
        reviewed = TaskStore(TASKS).review(args.job_id, args.decision, args.reviewer, args.note,
                                         contributions=allocation, curated_payload=payload)
        outcome = reviewed.get('memory_outcome') or {}
        memory_error = outcome.get('error') if outcome.get('status') == 'error' else None
        dashboard_error = None
        try:
            Guard().dashboard()
        except Exception as exc:
            dashboard_error = type(exc).__name__
        print(json.dumps({'job_id': args.job_id, 'status': reviewed['status'], 'dashboard_error': dashboard_error,
                          'contribution_audit': reviewed.get('contribution_audit'),
                          'remembered_memory_id': outcome.get('memory_id'), 'memory_error': memory_error,
                          'memory_outcome': outcome or None}))
        return 2 if memory_error else 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('worker', choices=['auto', 'gemini', 'grok', 'claude', 'codex', 'local-chat', 'vscode-copilot'],
                        help='auto uses the saved run policy and team mix to select an eligible worker')
    parser.add_argument('--prompt-file', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New JSON file; claimed before any model call')
    parser.add_argument('--size', choices=['tiny', 'small', 'medium', 'large'], default='small')
    parser.add_argument('--memory-depth', choices=['auto','compact','balanced','deep'], default='auto',
                        help='Recall budget; auto uses task size, with up to 6/12/24 memories.')
    parser.add_argument('--task', required=True)
    parser.add_argument('--category', default='general', help='Work category, e.g. coding, research, design, narration or review')
    parser.add_argument('--tier', choices=['best', 'balanced', 'economy'],
                        help='Model tier for codex, claude, grok or gemini; defaults to the run/global team mix')
    parser.add_argument('--gemini-model', choices=['gemini-4-neon-xhigh', 'gemini-4-carbon-high', 'gemini-3.8-flash-high'],
                        help='Exact verified Antigravity model when no tier is given')
    parser.add_argument('--claude-model', choices=['sonnet', 'opus', 'haiku', 'fable', 'claude-fable-5'],
                        default=None, help='Override the configured Claude worker model; paused families remain held')
    from worker_models import CODEX_REQUESTS, EFFORTS
    parser.add_argument('--claude-effort', choices=EFFORTS['claude'], default=None,
                        help='Override the tier effort for Claude')
    parser.add_argument('--codex-model', choices=tuple(CODEX_REQUESTS), default=None,
                        help='Explicit Codex model when no --tier is given; defaults to the team-mix tier')
    parser.add_argument('--codex-effort', choices=EFFORTS['codex'], default=None,
                        help='Override the tier effort for Codex')
    parser.add_argument('--require-brief-check', action='store_true', help='Hold incomplete briefs before reserving allowance or calling a worker')
    parser.add_argument('--project', help='Stable project identifier, used with --assignment-id')
    parser.add_argument('--run', type=Path, help='Exact orchestration run; requires current startup context (also inferred from an output inside a run)')
    parser.add_argument('--assignment-id', help='Stable assignment key; repeated requests reuse the original task')
    parser.add_argument('--expected-lead', type=json.loads, help='Require this exact recorded owner, session and generation')
    parser.add_argument('--revision-of', help='Previous job ID for a deliberate revision under a new assignment key')
    parser.add_argument('--skill-plan', help='Exact project-scoped, lead-reviewed skill plan; loads instructions only for this task')
    memory = parser.add_mutually_exclusive_group()
    memory.add_argument('--memory-query', help='Override task-label recall with this bounded query in --project')
    memory.add_argument('--no-memory', action='store_true', help='Disable default reviewed-memory recall for this assignment')
    parser.add_argument('--memory-jev', action='store_true',
                        help='Request configured paid Jev ranking even for a direct memory match')
    parser.add_argument('--memory-profile', choices=PROFILES,
                        help='Evidence needs for the task role; defaults to the work category, independently of worker identity')
    parser.add_argument('--timeout-seconds',type=int,help='Silence window (30..1800 seconds). Gemini Neon defaults to 1800s. Legacy 540s silence requests use 1800s. Older VS Code bridges use a fixed deadline.')
    parser.add_argument('--fallback-worker', action='append', choices=['claude', 'grok', 'codex', 'gemini', 'local-chat'], default=[],
                        help='Suitable approved alternate for confirmed quota limits; repeat to set the order')
    parser.add_argument('--worktree-from', type=Path,
                        help='Scoped mode: the worker edits a disposable worktree of this repository with file tools only')
    parser.add_argument('--worktree-ref', default='HEAD', help='Commit or ref for the scoped worktree (default HEAD)')
    parser.add_argument('--image-task', action='store_true',
                        help='Image mode (codex or gemini): the worker may only generate images; needs a current '
                             'image proof. Images are collected into the task folder. See docs/image-workers.md')
    parser.add_argument('--image-ref', action='append', type=Path,
                        help='Reference image for --image-task, copied into the job folder (repeat, at most 8)')
    parser.add_argument('--no-auto-fallback', action='store_true',
                        help='Disable configured alternates for a task with narrower provider scope')
    from task_handoff import apply_automatic_fallbacks, dispatch_with_handoff
    args = parser.parse_args(argv)
    if args.image_task:
        # Only the image routes can take over an image task, and only when named.
        if args.worker not in image_routes.ROUTES:
            parser.error('--image-task needs the codex or gemini worker')
        if any(worker not in image_routes.ROUTES for worker in args.fallback_worker):
            parser.error('an image task can fall back only to codex or gemini')
        args.no_auto_fallback = True
    selection = None
    if args.worker == 'auto':
        selection = select_auto_worker(args)
        if selection['worker'] is None:
            print(json.dumps({'status': 'held', 'execution_status': 'held', 'worker': 'auto',
                              'reason': selection['reason'], 'balanced_selection': selection}))
            return 2
        args.worker = selection['worker']
    project_default = None
    project_file = ROOT / '.orchestration' / 'project.json'
    if Path.cwd().resolve() == ROOT.resolve() and project_file.is_file() and project_file.stat().st_size <= 16384:
        project_default = json.loads(project_file.read_text(encoding='utf-8')).get('project_id')
    apply_automatic_fallbacks(args, Guard().policy, project_default=project_default)
    result = dispatch_with_handoff(args, dispatch_fn=dispatch, store=TaskStore(TASKS))
    summary = {key: result.get(key) for key in ('job_id', 'status', 'execution_status',
        'review_status', 'worker', 'canonical_result', 'requested_output', 'export_status', 'export_error',
        'reservation_id', 'reservation_state', 'reason', 'error', 'cleanup_errors', 'contribution_audit',
        'assignment_id', 'assignment_project_id', 'assignment_reused', 'reuse_state', 'repeated_requested_output', 'brief_check',
        'handoff_chain', 'handoff_from_job_id', 'handoff_reason', 'failure_kind', 'image', 'timeout_advice')}
    if result.get('brief_check'):
        summary['brief_check'] = {key: result['brief_check'].get(key)
                                  for key in ('ok', 'missing', 'errors', 'warnings', 'character_count')}
    if selection is not None:
        summary['balanced_selection'] = {key: selection[key] for key in ('worker', 'eligible', 'ineligible')}
    if result.get('lead_readiness'):
        summary['lead_readiness'] = result['lead_readiness']
    # A Claude Code lead hears each finished worker through OpenWhispr; best effort only.
    from worker_readback import announce_worker_result
    summary['readback'] = announce_worker_result(result)
    print(json.dumps(summary))
    if result.get('assignment_reused'):
        if result.get('reuse_state') == 'incomplete':
            return 2
        if result.get('export_status') == 'failed':
            return 1
        if result['status'] == 'held':
            return 2
        return 0 if result['status'] in ('awaiting_review', 'accepted', 'rejected') else 1
    if result['status'] == 'held':
        return 2
    critical = any(e['step'] in ('canonical_save', 'finish', 'export_close') for e in result['cleanup_errors'])
    return 0 if result['status'] == 'awaiting_review' and result['export_status'] == 'written' and not critical else 1


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({'status': 'failed', 'error': str(exc)}))
        raise SystemExit(1)
