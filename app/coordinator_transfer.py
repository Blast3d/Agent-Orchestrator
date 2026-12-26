"""One-shot lead handoff with a durable intent before either CLI is launched."""
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

from coordinator_handoff import (MONITORED_QUOTA_MAX_AGE, OWNERS, advisory_usage, digest,
                                 queue_advisory_refresh, quota_reader, read_object, validate_checkpoint)
from paths import ROOT
from task_store import timestamp
from usage_guard import Guard, file_lock
from claude_models import select_model, require_model_allowed

CLAUDE = Path.home() / 'AppData/Roaming/npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
HIDDEN = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
BACKGROUND_ID = re.compile(r'\b[0-9a-f]{8}\b')


def additional_directories(coordinator, *, claude=True):
    """Grant only existing application, recorded project and installed skill folders."""
    record = read_object(coordinator.run / 'run.json')
    home = Path.home().resolve()
    candidates = [ROOT]
    if claude:
        candidates.append(home / '.claude/skills/multi-model-orchestrator')
    candidates.extend(record[field] for field in ('source_workspace', 'implementation_workspace')
                      if isinstance(record.get(field), str) and record[field].strip())
    # The launch cwd already covers the run. Never infer grants from checkpoint
    # prose or widen a missing project path to an existing parent directory.
    covered = [coordinator.workspace.resolve()]
    directories = []
    for value in candidates:
        try:
            path = Path(value)
            if not path.is_absolute():
                continue
            path = path.resolve(strict=True)
            if (not path.is_dir() or path == home or path in home.parents
                    or path == Path(path.anchor)):
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        if any(path.is_relative_to(parent) for parent in covered):
            continue
        covered.append(path)
        directories.append(str(path))
    return directories


def continuation_commands(coordinator, owner, session, generation, handoff_id=None):
    """Supply exact startup arguments and, for pending handoffs, the preceding claim."""
    cli = [sys.executable, str(ROOT / 'orchestrator.py')]
    run = str(coordinator.run)
    startup_generation = generation + 1 if handoff_id else generation
    commands = {
        'resume_command': [*cli, 'start', '--run', run, '--owner', owner,
                           '--session', session, '--generation', str(startup_generation), '--no-memory'],
    }
    if handoff_id:
        commands['claim_command'] = [*cli, 'lead', 'claim', '--run', run, '--handoff-id', handoff_id,
                                     '--session', session, '--generation', str(generation)]
    return commands


def launch_command(coordinator, session, handoff_id, executable=None, *, generation):
    model = select_model('coordinator')
    executable = Path(executable) if executable else CLAUDE
    if not executable.is_file():
        raise ValueError('The configured Claude executable is unavailable; lead was not yielded')
    # Only this receiving session edits the existing checkout. A new worktree
    # would omit the outgoing lead's uncommitted files. Auto reviews routine
    # actions; explicit approval rules still apply. Settings are session-only.
    settings = json.dumps({'worktree': {'bgIsolation': 'none'}, 'remoteControlAtStartup': False,
                           'permissions': {'additionalDirectories': additional_directories(coordinator)}})
    instructions = {
        'role': 'Claude receiving coordinator, not a specialist worker',
        'requested_model': model,
        'coordinator_owner_key': 'fable',
        'run_directory': str(coordinator.run), 'handoff_id': handoff_id,
        'receiving_session': session, 'generation': generation, 'application': str(ROOT / 'orchestrator.py'),
        **continuation_commands(coordinator, 'fable', session, generation, handoff_id),
        'steps': [
            'The recorded handoff has suspended the outgoing lead’s coordination authority. The outgoing process may still be running.',
            'Read coordinator.json and verify this handoff ID and launch session. Do not start a second session.',
            'The fable owner key is the legacy Claude coordinator slot, not the selected model. Use the saved launch model and current model-pause policy; never resume a paused model.',
            'Reserve the manual /orchestrator-takeover skill for explicit user recovery.',
            'Run claim_command as arguments to the local Python CLI before coordinating. If it fails, stop.',
            'After a successful claim, run resume_command and read the returned startup packet before any edits or dispatch.',
            'Read the installed multi-model-orchestrator skill and its coordinator-handoff reference, then reconcile the saved checkpoint and original run/task records.',
            'The outgoing coordinator remains a project worker. Reconcile its in-flight assignments, preserve file ownership, and give it bounded work while its provider allows. It reports results to you and cannot independently dispatch or integrate shared work.',
            'Use lead role with each session identity to confirm duties. Exhaustion pauses that worker; quota reset never returns leadership. The role ledger does not automatically message or resume the outgoing conversation.',
            'No new source disclosure, paid routes, commits, pushes, merges or permission bypasses are authorized by this transfer.',
            'Save checkpoints and check owner/session before each dispatch or integration. Preserve dirty files and existing worker ownership.',
            'Use the user-authorized Auto permission mode for routine actions within the recorded scope. Honor explicit ask/deny rules and any remaining permission prompts. Report final results and update the same run ledger.',
        ],
    }
    label = 'Claude ' + model.removeprefix('claude-').split('-')[0].title()
    return [str(executable), '--bg', '--model', model, '--session-id', session,
            '--name', label + ' coordinator ' + handoff_id[:8], '--permission-mode', 'auto',
            '--settings', settings, json.dumps(instructions, ensure_ascii=False)]


def list_agents(executable, workspace, env):
    """Machine-readable session listing from the installed CLI; no model calls."""
    completed = subprocess.run([str(executable), 'agents', '--json'], cwd=workspace, env=env,
                               capture_output=True, text=True, encoding='utf-8', errors='replace',
                               timeout=20, creationflags=HIDDEN)
    try:
        listing = json.loads(completed.stdout)
    except ValueError:
        return []
    return listing if isinstance(listing, list) else []


def background_id(stdout, listing, name):
    """Resolve the daemon id `claude attach` takes: the named listing row, else the id --bg printed."""
    rows = [row for row in listing if isinstance(row, dict) and row.get('kind') == 'background'
            and row.get('name') == name and row.get('id')]
    if rows:
        return max(rows, key=lambda row: row.get('startedAt') or 0)['id']
    found = BACKGROUND_ID.search(stdout or '')
    return found.group(0) if found else None


def open_viewer(executable, identifier, workspace, env):
    """Show the receiving session in its own console. Detaching or closing it leaves the session running."""
    if os.name != 'nt':
        return 'unavailable'
    subprocess.Popen([str(executable), 'attach', identifier], cwd=workspace, env=env,
                     creationflags=subprocess.CREATE_NEW_CONSOLE)
    return 'opened'


def launch_fable(command, workspace, *, run=subprocess.run, agents=list_agents, viewer=open_viewer):
    # Retain the import name for existing callers; model selection is explicit.
    require_model_allowed(command[command.index('--model') + 1])
    from dispatch_worker import worker_environment
    env = worker_environment()
    completed = run(command, cwd=workspace, env=env, capture_output=True, text=True,
                    encoding='utf-8', errors='replace', timeout=45, creationflags=HIDDEN)
    # Do not print provider stdout, paths or prompts. CLI exit is submission
    # evidence only; the receiving session's successful claim confirms takeover.
    outcome = {'status': 'submitted' if completed.returncode == 0 else 'uncertain',
               'exit_code': completed.returncode}
    if completed.returncode != 0:
        return outcome
    # --bg returns before the session shows anything, and its permission prompts
    # wait invisibly. Attach a visible console so the user sees the switchover and
    # can answer them; a viewer problem never changes the submission receipt.
    try:
        executable, name = command[0], command[command.index('--name') + 1]
        identifier = background_id(completed.stdout, agents(executable, workspace, env), name)
        outcome['background_id'] = identifier
        outcome['viewer'] = viewer(executable, identifier, workspace, env) if identifier else 'unresolved'
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        outcome['viewer'] = 'failed:' + type(exc).__name__
    return outcome


def codex_command(coordinator, target, session, handoff_id, generation, executable=None):
    import codex_worker
    from lead_selection import LEADS
    executable = executable or codex_worker.executable()
    if not executable or not Path(executable).is_file() or not codex_worker.plan_signin(str(executable)):
        raise ValueError('Receiving Codex CLI needs an installed executable and a ChatGPT plan sign-in')
    if not hasattr(subprocess, 'CREATE_NEW_CONSOLE'):
        raise ValueError('Interactive Codex coordinator launch requires a Windows console')
    command = [str(executable), '--model', LEADS[target]['model'], '--cd', str(coordinator.workspace),
               '--sandbox', 'workspace-write', '--ask-for-approval', 'on-request',
               '-c', 'model_provider="openai"', '-c', 'forced_login_method="chatgpt"',
               '-c', 'check_for_update_on_startup=false']
    for path in additional_directories(coordinator, claude=False):
        command.extend(['--add-dir', path])
    command.append(json.dumps({
        'role': 'Receiving Codex coordinator', 'owner': target, 'run': str(coordinator.run),
        'application': str(ROOT / 'orchestrator.py'), 'handoff_id': handoff_id,
        'receiving_session': session, 'generation': generation,
        **continuation_commands(coordinator, target, session, generation, handoff_id),
        'steps': [
            'Verify coordinator.json matches this exact pending handoff. Run claim_command as arguments '
            'to the local Python CLI before coordinating. If it fails, stop.',
            'After a successful claim, run resume_command and read the returned startup packet. '
            'Reconcile the checkpoint, jobs, reservations and dirty work before any edits or dispatch.',
            'Continue the recorded objective within its existing authorization. The outgoing lead is a worker. '
            'No new disclosure, spending, publishing or permission bypass is authorized.',
        ]}))
    return command


def launch_codex(command, workspace):
    from codex_worker import environment
    from dispatch_worker import worker_environment
    # The native Codex thread chooses its own UUID. The handoff pins the distinct
    # coordinator session passed in the prompt, just like a manually claimed run.
    env = environment(worker_environment())
    env.pop('CODEX_THREAD_ID', None)
    process = subprocess.Popen(command, cwd=workspace, env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)
    return {'status': 'submitted', 'pid': process.pid, 'viewer': 'opened'}


def receiving_owner(owner):
    if owner == 'fable':
        from lead_selection import describe
        selection = describe()
        return selection.get('alternate_lead', selection['codex_lead'])
    return 'fable'


def receiving_command(coordinator, owner, session, handoff_id, generation, executable):
    target = receiving_owner(owner)
    if target != 'fable':
        if target in ('neon', 'carbon'):
            from antigravity_lead import command_for
            command = command_for(coordinator, target, session, generation, handoff_id, executable)
        else:
            command = codex_command(coordinator, target, session, handoff_id, generation, executable)
        return target, command, target.upper() + ' coordinator ' + handoff_id[:8]
    command = launch_command(coordinator, session, handoff_id, executable, generation=generation)
    return 'fable', command, command[command.index('--name') + 1]


def transfer(coordinator, checkpoint, owner, session, generation, *, guard=None,
             launcher=None, executable=None, threshold=5, manual=False, checkpoint_milestone=False,
             monitored=False):
    if monitored and (manual or checkpoint_milestone):
        raise ValueError('A usage monitor may only transfer the current saved checkpoint')
    checkpoint = validate_checkpoint(checkpoint)
    session = session.strip()
    request_id = digest({'run': coordinator.run.name, 'owner': owner, 'session': session,
                         'generation': generation, 'checkpoint': checkpoint,
                         'threshold': threshold, 'manual': manual})
    # Serialize the admission/intent for this run. No model is invoked while
    # this lock is held. A crash after intent must never cause a launch retry.
    with file_lock(coordinator.lock):
        state = coordinator.read()
        previous = state.get('handoff', {}).get('launch', {})
        if previous.get('request_id') == request_id:
            return dict(state, transfer_reused=True)
        coordinator.require_owner(state, owner, session, generation)
        if monitored and checkpoint != state['checkpoint']:
            raise ValueError('The saved checkpoint changed before the usage monitor could transfer')
        if checkpoint_milestone:
            # Save progress even if quota collection or the receiving CLI fails.
            # Keep the run locked through intent so no competing checkpoint slips in.
            state.update(checkpoint=checkpoint, checkpoint_at=timestamp(), generation=generation + 1)
            coordinator.save(state)
        guard = guard or Guard()
        if not manual:
            readiness = (coordinator.readiness(threshold, guard, refresh=False,
                                               fresh_for=MONITORED_QUOTA_MAX_AGE)
                         if monitored else coordinator.readiness(threshold, guard))
            if readiness['status'] != 'handoff_due':
                if checkpoint_milestone:
                    return dict(state, transfer_readiness=readiness)
                return dict(state, transfer_held=True, transfer_readiness=readiness)
        else:
            readiness = {'status': 'explicit_manual_transfer', 'threshold_pct': threshold}
        handoff_id = uuid.uuid4().hex
        receiving_session = str(uuid.uuid4())
        try:
            target, command, name = receiving_command(coordinator, owner, receiving_session,
                                                      handoff_id, generation + 1, executable)
        except ValueError as exc:
            if checkpoint_milestone or monitored:
                return dict(state, transfer_held=True, transfer_reason=str(exc), transfer_readiness=readiness)
            raise
        if launcher is None and target in ('carbon', 'neon'):
            from antigravity_lead import launch
            launcher = launch
        launcher = launcher or (launch_fable if target == 'fable' else launch_codex)
        model = command[command.index('--model') + 1]
        worker = OWNERS[target]
        refresh_receipt = queue_advisory_refresh(guard, worker) if advisory_usage(guard) else None
        if refresh_receipt is None and not guard.refresh(quota_reader(worker)).get(quota_reader(worker), {}).get('ok'):
            return dict(state, transfer_held=True, transfer_reason='Receiving quota refresh failed')
        admission = guard.check(worker, 'small', reserve=True, task='Coordinator handoff ' + handoff_id,
                                lead_threshold=None if manual else threshold)
        if not admission.get('allowed') or not admission.get('reservation_id'):
            held = dict(state, transfer_held=True, transfer_reason='Receiving coordinator allowance is held',
                        transfer_quota=admission, transfer_readiness=readiness)
            if refresh_receipt is not None:
                held['transfer_quota_refresh'] = refresh_receipt
            return held
        handoff = {'id': handoff_id, 'from': owner, 'from_session': session, 'to': target,
                   'receiving_model': model,
                   'reason': 'manual' if manual else 'near-zero',
                   'evidence': ('fresh account usage triggered the run monitor' if monitored
                                else 'current lead yielded its own session'),
                   'prepared_at': timestamp(), 'checkpoint_at': state['checkpoint_at'] if monitored else timestamp(),
                   'checkpoint_sha256': digest(checkpoint), 'previous_lead_stopped': not monitored,
                   'outgoing_role': 'worker', 'leadership_relinquished': True,
                   'outgoing_session_stopped': False,
                   'yielded_by_lead': not monitored, 'readiness': readiness,
                   'launch': {'request_id': request_id, 'session': receiving_session,
                              'model': model, 'name': name, 'status': 'launching',
                              'reservation_id': admission['reservation_id'], 'intent_at': timestamp()}}
        if refresh_receipt is not None:
            handoff['launch'].update(quota_refresh=refresh_receipt, quota_at_launch=admission)
        state.update(checkpoint=deepcopy(checkpoint), checkpoint_at=handoff['checkpoint_at'],
                     handoff=handoff, status='handoff_ready', generation=generation + 1)
        state['history'].append(deepcopy(handoff))
        try:
            coordinator.save(state)
        except BaseException:
            # No process start was attempted. Only this admission may be marked
            # failed; every prior/uncertain job remains reserved.
            try:
                guard.finish(admission['reservation_id'], 'failed')
            except Exception:
                pass  # Preserve an unresolved admission for explicit recovery.
            raise
    try:
        outcome = launcher(command, coordinator.workspace)
        if not isinstance(outcome, dict) or outcome.get('status') not in ('submitted', 'uncertain'):
            outcome = {'status': 'uncertain', 'error': 'Unrecognized launch result'}
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        outcome = {'status': 'uncertain', 'error': type(exc).__name__}
    with file_lock(coordinator.lock):
        current = coordinator.read()
        if current.get('handoff', {}).get('id') != handoff_id:
            # A very fast receiver may already have completed and yielded again.
            # Do not overwrite its newer handoff with this launch result.
            return dict(current, previous_launch_outcome=outcome)
        current['handoff']['launch'].update(outcome, observed_at=timestamp())
        coordinator.save(current)
        return current


def reserved_claim_check(guard, worker, launch):
    """Evaluate admission without charging the already-held lead reservation twice."""
    token = launch.get('reservation_id')
    with guard.state() as data:
        reservation = data.get('reservations', {}).get(token)
        if not reservation or reservation.get('worker') != worker or reservation.get('finished_at'):
            raise ValueError('Launch reservation is missing or finished; inspect the pending handoff')
        evaluation = deepcopy(data)
        evaluation['reservations'].pop(token)
        return guard.evaluate(evaluation, worker, 'small')
