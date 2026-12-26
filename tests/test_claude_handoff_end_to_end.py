"""Exercise the Claude quota reader through a simulated Neon handoff."""
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from antigravity_models import NEON
from coordinator_handoff import Coordinator
from lead_usage_monitor import check_once
from orchestration_lifecycle import start_run
import quota_tui
from usage_guard import Guard, now, stamp


class RenderedScreen:
    def __init__(self, *_):
        self.display = []

    def feed(self, rendered_frame):
        self.display = rendered_frame.splitlines()


class ClaudeHandoffEndToEndTests(unittest.TestCase):
    def read_fixture_allowance(self, root, guard):
        executable = root / 'AppData/Roaming/npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe'
        executable.parent.mkdir(parents=True)
        executable.touch()
        (root / 'claude').mkdir()
        warning = 'warning: Your login expires in 3 days \xb7 run /login to renew'
        ready = f'Claude Code v2.1.288\n{warning}\n? for shortcuts'
        loaded = (f'{ready}\nUsage: 0 input, 0 output, 0 cache read, 0 cache write\n'
                  'Current session\n95% used\nResets 1am (America/Denver)\n'
                  'Current week (all models)\n12% used\nResets Dec 8, 8am (America/Denver)')
        frames = iter(zip((2.1, 2.2, 2.3, 2.8), (ready, ready + '\nLoading usage...', loaded, loaded)))
        tick = 0.0
        process = Mock(fileobj=object())

        def pump(*_, **__):
            nonlocal tick
            tick, frame = next(frames)
            process.read.return_value = frame
            return [process.fileobj], [], []

        def run(command, **_):
            if command == [str(executable), '--version']:
                return subprocess.CompletedProcess(command, 0, stdout='2.1.288 (Claude Code)\n')
            self.assertEqual(command[2:], ['--provider', 'claude'])
            self.assertEqual(Path(command[1]).name, 'quota_tui.py')
            with patch.object(sys, 'argv', command[1:]), redirect_stdout(StringIO()) as out:
                exit_code = quota_tui.main()
            return subprocess.CompletedProcess(command, exit_code, stdout=out.getvalue())

        modules = {'pyte': SimpleNamespace(Screen=RenderedScreen, Stream=lambda screen: screen),
                   'winpty': SimpleNamespace(Backend=SimpleNamespace(ConPTY='fixture'),
                                            PtyProcess=SimpleNamespace(spawn=Mock(return_value=process)))}
        with (patch.dict(sys.modules, modules), patch.object(Path, 'home', return_value=root),
              patch.object(quota_tui, 'WORKSPACES', root), patch.object(subprocess, 'run', side_effect=run),
              patch.object(subprocess, 'CREATE_NO_WINDOW', 0, create=True),
              patch.object(quota_tui.select, 'select', side_effect=pump),
              patch.object(quota_tui.time, 'monotonic', side_effect=lambda: tick)):
            result = guard.refresh('claude')['claude']
        self.assertTrue(result['ok'], result)
        process.write.assert_any_call('/usage\r')

    def test_expiring_login_warning_at_five_percent_hands_saved_run_to_neon(self):
        selection = {'lead': 'neon', 'alternate_lead': 'neon', 'codex_lead': 'astra'}
        with TemporaryDirectory() as directory, patch('lead_selection.describe', return_value=selection):
            root = Path(directory).resolve()
            guard = Guard(root / 'quota')
            guard.policy['quota_admission_mode'] = 'advisory'
            initial = start_run(workspace=root, name='quota-replay', objective='Replay a saved handoff',
                                lead='claude', no_memory=True, root=root)
            coordinator = Coordinator(initial['run'])
            saved = coordinator.read()
            self.read_fixture_allowance(root, guard)
            guard.observe([{'id': 'agy:gemini-weekly', 'remaining_pct': 80, 'source': 'fixture',
                            'observed_at': stamp(), 'reset_at': stamp(now() + timedelta(hours=1)),
                            'max_age_seconds': 600}], 'antigravity',
                          memberships={'gemini': ['agy:gemini-weekly']})

            queued = {'status': 'queued'}
            with (patch('lead_usage_monitor.request_refresh', return_value=queued),
                  patch.object(guard, 'request_refresh', return_value=queued),
                  patch('antigravity_lead.require_available'),
                  patch('antigravity_lead.launch', return_value={'status': 'submitted'}) as launch):
                result = check_once(coordinator, saved, guard)
                self.assertEqual(result['status'], 'awaiting_claim', result)
                self.assertEqual(result['remaining_pct'], 5)
                launch.assert_called_once()
                command = launch.call_args.args[0]
                self.assertEqual(command[command.index('--model') + 1], NEON)
                instructions = json.loads(command[command.index('--prompt-interactive') + 1])
                pending = coordinator.read()
                self.assertEqual(pending['checkpoint'], saved['checkpoint'])
                self.assertEqual(pending['checkpoint_at'], saved['checkpoint_at'])
                self.assertFalse(coordinator.role(saved['owner'], saved['session'])['can_coordinate'])

                claim = instructions['claim_command']
                handoff_id = claim[claim.index('--handoff-id') + 1]
                session = claim[claim.index('--session') + 1]
                generation = int(claim[claim.index('--generation') + 1])
                with self.assertRaisesRegex(ValueError, 'pinned'):
                    coordinator.claim(handoff_id, 'different-receiver', generation, guard)
                claimed = coordinator.claim(handoff_id, session, generation, guard)

            resume = instructions['resume_command']
            packet = start_run(run=resume[resume.index('--run') + 1], owner=resume[resume.index('--owner') + 1],
                               session=resume[resume.index('--session') + 1],
                               generation=int(resume[resume.index('--generation') + 1]),
                               no_memory=True, root=root)
            self.assertEqual(packet['coordinator'], {'owner': 'neon', 'session': claimed['session'],
                                                    'generation': claimed['generation']})
            self.assertEqual(packet['provider_calls'], 0)
