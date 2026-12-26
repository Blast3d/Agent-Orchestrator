"""Open the exact Antigravity coordinator selected for an existing run."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from antigravity_boundary import EXE, interactive_environment
from antigravity_models import MODELS, require_available
from coordinator_handoff import Coordinator, FINISHED_RUN_STATUSES, read_object
from paths import ROOT
from task_store import write_json, timestamp
from usage_guard import Guard, file_lock


def command_for(coordinator, owner, session, generation, handoff_id=None, executable=None):
    if owner not in MODELS:
        raise ValueError('This run needs a Neon or Carbon owner.')
    model = MODELS[owner][0]
    require_available(model)
    from coordinator_transfer import additional_directories, continuation_commands
    instructions = {'role': 'Antigravity lead', 'model': model, 'owner': owner, 'session': session,
                    'generation': generation, 'run': str(coordinator.run), 'application': str(ROOT / 'orchestrator.py'),
                    **continuation_commands(coordinator, owner, session, generation, handoff_id),
                    'instructions': 'Verify the exact run and model, then resume its startup packet. '
                    'Run the supplied command as arguments to the local Python CLI. '
                    'Save progress in lead checkpoint and check ownership before shared edits or dispatch. '
                    'The local usage monitor may suspend your coordination authority; stop coordinating if ownership changes. '
                    'Use the recorded permissions, team mix and included quota for all assignments. '
                    'Include app/assets/worker-guide.md and the relevant authorized recall in every native delegation. '
                    'Use the helpers command for nested large assignments and review their results.'}
    if handoff_id:
        instructions.update(handoff_id=handoff_id, first_step='Run claim_command before resume_command. Stop if it fails.')
    directories = [str(coordinator.workspace), *additional_directories(coordinator, claude=False)]
    return [str(executable or EXE), '--model', model, '--sandbox', '--settings',
            json.dumps({'useG1Credits': False, 'toolPermission': 'request-review',
                        'permissions': {'allow': ['mcp(openwhispr-orchestrator/openwhispr_status)',
                                                  'mcp(openwhispr-orchestrator/orchestrator_models)']}}),
            *[arg for directory in directories for arg in ('--add-dir', directory)],
            '--prompt-interactive', json.dumps(instructions)]


def launch(command, workspace):
    from dispatch_worker import worker_environment
    process = subprocess.Popen(command, cwd=workspace, env=interactive_environment(worker_environment()),
                               creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))
    return {'status': 'submitted', 'pid': process.pid, 'viewer': 'opened'}


def install_mcp(workspace):
    """Register this installation without changing other workspace MCP servers."""
    workspace = Path(workspace).resolve(strict=True)
    folder = workspace / '.agents'
    path = folder / 'mcp_config.json'
    if not workspace.is_dir() or path.resolve() != path:
        raise ValueError('Choose a local workspace with a regular MCP configuration.')
    folder.mkdir(exist_ok=True)
    with file_lock(folder / 'mcp_config.lock'):
        config = read_object(path) if path.exists() else {}
        servers = config.setdefault('mcpServers', {})
        if not isinstance(servers, dict):
            raise ValueError('The workspace MCP configuration needs a mcpServers object.')
        settings = {'command': sys.executable, 'args': [str(ROOT / 'app' / 'antigravity_mcp.py')]}
        if servers.get('openwhispr-orchestrator') != settings:
            servers['openwhispr-orchestrator'] = settings
            write_json(path, config)
    return {'workspace': str(workspace), 'config': str(path), 'server': 'openwhispr-orchestrator'}


def open_active(run, expected=None):
    coordinator = Coordinator(run)
    state = coordinator.read()
    identity = (state['owner'], state['session'], state['generation'])
    if expected and expected != identity:
        raise ValueError('The lead changed before Antigravity could open.')
    if identity[0] not in MODELS:
        raise ValueError('This run needs a Neon or Carbon owner.')
    # Reserve the watcher before trying the launch. A source at zero might
    # be unable to open its own CLI, which is when the watcher matters most.
    from lead_usage_monitor import arm
    monitor = arm(coordinator.run, *identity)
    return dict(_open_active(coordinator, identity), lead_usage_monitor=monitor)


def _open_active(coordinator, expected):
    with file_lock(coordinator.lock):
        state = coordinator.read()
        owner, session, generation = (state[key] for key in ('owner', 'session', 'generation'))
        if expected and expected != (owner, session, generation):
            raise ValueError('The lead changed before Antigravity could open.')
        if owner not in MODELS:
            raise ValueError('This run needs a Neon or Carbon owner.')
        if str(read_object(coordinator.run / 'run.json').get('status')).lower() in FINISHED_RUN_STATUSES:
            raise ValueError('This run has finished.')
        coordinator.require_owner(state, owner, session, generation)
        handoff = state.get('handoff') or {}
        prior_launch = handoff.get('launch') or {}
        if handoff.get('to') == owner and prior_launch.get('session') == session and prior_launch.get('status'):
            return prior_launch
        receipt = coordinator.run / 'antigravity-launch.json'
        if receipt.exists():
            prior = json.loads(receipt.read_text(encoding='utf-8'))
            if prior.get('session') == session and prior.get('owner') == owner:
                return prior
        command = command_for(coordinator, owner, session, generation)
        guard = Guard()
        decision = guard.check('gemini', size='small', reserve=True, lead_threshold=5,
                               task='Antigravity lead ' + coordinator.run.name)
        if not decision.get('allowed'):
            raise ValueError('The Gemini quota guard held this launch.')
        intent = {'owner': owner, 'session': session, 'generation': generation, 'model': MODELS[owner][0],
                  'at': timestamp(), 'status': 'launching', 'reservation_id': decision['reservation_id']}
        try:
            write_json(receipt, intent)
        except OSError:
            guard.finish(decision['reservation_id'], 'failed')
            raise
        try:
            submitted = launch(command, coordinator.workspace)
        except OSError:
            guard.finish(decision['reservation_id'], 'failed')
            receipt.unlink()
            raise
        result = {**intent, **submitted}
        write_json(receipt, result)
        # The admission covers startup. Subsequent worker jobs reserve independently,
        # and quota observations track usage throughout the interactive session.
        guard.finish(decision['reservation_id'], 'submitted')
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--run', type=Path, help='Open the selected run in Antigravity')
    action.add_argument('--install-mcp', type=Path, metavar='WORKSPACE',
                        help='Register the local Antigravity bridge in a workspace')
    args = parser.parse_args()
    print(json.dumps(install_mcp(args.install_mcp) if args.install_mcp else open_active(args.run)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
