"""A saved run can transfer on an independent quota observation."""
from datetime import timedelta
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from coordinator_handoff import Coordinator, OWNERS, quota_reader, read_object
from init_run import create_run
from lead_usage_monitor import arm, check_once, monitor_paths, watch
from task_store import write_json
from usage_guard import Guard, now, stamp


class LeadUsageMonitorTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.guard = Guard(self.root / 'quota')
        self.guard.policy['quota_admission_mode'] = 'advisory'
        self.executable = self.root / 'test-launcher.exe'
        self.executable.touch()
        patches = ExitStack()
        self.addCleanup(patches.close)
        self.refresh = patches.enter_context(patch('lead_usage_monitor.request_refresh',
                                                   return_value={'status': 'queued'}))
        patches.enter_context(patch.object(self.guard, 'request_refresh',
                                           return_value={'status': 'queued'}))
        patches.enter_context(patch.object(self.guard, 'refresh',
                                           side_effect=AssertionError('Must not block on quota CLI')))
        patches.enter_context(patch('coordinator_transfer.CLAUDE', self.executable))
        patches.enter_context(patch('codex_worker.executable', return_value=str(self.executable)))
        patches.enter_context(patch('codex_worker.plan_signin', return_value=True))
        patches.enter_context(patch('antigravity_lead.require_available'))
        patches.enter_context(patch.object(subprocess, 'CREATE_NEW_CONSOLE', 16, create=True))
        self.launches = [patches.enter_context(patch(name, return_value={'status': 'submitted'}))
                         for name in ('coordinator_transfer.launch_fable',
                                      'coordinator_transfer.launch_codex', 'antigravity_lead.launch')]

    def run_for(self, lead):
        path, _ = create_run(self.root, 'watch-' + lead, 'Synthetic saved checkpoint', lead=lead)
        return Coordinator(path)

    def observe(self, owner, remaining, *, age=0, reset=600):
        provider = quota_reader(OWNERS[owner])
        pools = {'antigravity': ['agy:gemini-5h', 'agy:gemini-weekly'],
                 'claude': ['claude-five-hour', 'claude-seven-day'],
                 'codex': ['codex-weekly']}[provider]
        self.guard.observe([{'id': pool, 'remaining_pct': remaining, 'source': 'synthetic',
                            'observed_at': stamp(now() - timedelta(seconds=age)),
                            'reset_at': stamp(now() + timedelta(seconds=reset)),
                            'max_age_seconds': 600} for pool in pools],
                           provider, memberships={OWNERS[owner]: pools})

    def test_change_cadence_at_twenty_and_keep_ownership_above_five(self):
        coordinator = self.run_for('carbon')
        for remaining, interval in ((20.01, 300), (20, 120), (5.01, 120)):
            self.observe('carbon', remaining)
            with patch('lead_usage_monitor.transfer') as transfer:
                result = check_once(coordinator, coordinator.read(), self.guard)
                transfer.assert_not_called()
            self.assertEqual(result['refresh_seconds'], interval)
            self.refresh.assert_any_call(self.guard.root, 'antigravity', min_interval_seconds=interval)
            self.assertEqual(coordinator.read()['status'], 'active')

    def test_stale_and_reset_low_readings_never_launch(self):
        coordinator = self.run_for('neon')
        for sample in ({'age': 61}, {'reset': -1}):
            self.observe('neon', 0, **sample)
            self.assertEqual(check_once(coordinator, coordinator.read(), self.guard)['status'], 'watching')
        self.assertEqual(sum(launch.call_count for launch in self.launches), 0)

    def test_provider_rejection_does_not_mask_a_fresh_zero_or_replace_quota_evidence(self):
        coordinator = self.run_for('carbon')
        self.guard.block('gemini', seconds=300)
        self.assertEqual(check_once(coordinator, coordinator.read(), self.guard)['status'], 'watching')
        self.observe('carbon', 0)
        self.observe('fable', 80)
        self.assertEqual(check_once(coordinator, coordinator.read(), self.guard)['status'], 'awaiting_claim')
        self.launches[0].assert_called_once()

    def test_generation_change_between_usage_poll_and_transfer_never_launches(self):
        coordinator = self.run_for('carbon')
        state = coordinator.read()
        self.observe('carbon', 0)
        self.observe('fable', 80)
        coordinator.checkpoint(state['checkpoint'], state['owner'], state['session'], state['generation'])
        result = check_once(coordinator, state, self.guard)
        self.assertEqual(result['status'], 'held')
        self.assertEqual(coordinator.read()['generation'], 2)
        self.assertEqual(sum(launch.call_count for launch in self.launches), 0)

    def test_receiver_claim_before_launch_returns_is_reported_as_claimed(self):
        coordinator = self.run_for('carbon')
        self.observe('carbon', 5)
        self.observe('fable', 80)

        def launch_and_claim(command, workspace):
            pending = coordinator.read()
            handoff = pending['handoff']
            coordinator.claim(handoff['id'], handoff['launch']['session'],
                              pending['generation'], self.guard)
            return {'status': 'submitted'}

        self.launches[0].side_effect = launch_and_claim
        result = check_once(coordinator, coordinator.read(), self.guard)
        current = coordinator.read()
        self.assertEqual(result['status'], 'claimed')
        self.assertEqual(result['handoff_id'], current['handoff']['id'])
        self.assertEqual(result['next_owner'], current['owner'])
        self.assertEqual(result['launch'], 'submitted')
        self.launches[0].assert_called_once()

    def test_all_configured_leads_use_same_saved_checkpoint_and_pinned_claim(self):
        directions = [('astra', 'fable'), ('sol', 'fable'), ('neon', 'fable'), ('carbon', 'fable'),
                      ('claude', 'astra'), ('claude', 'sol'), ('claude', 'neon'), ('claude', 'carbon')]
        for source, receiver in directions:
            with self.subTest(source=source, receiver=receiver):
                coordinator = self.run_for(source)
                state = coordinator.read()
                self.observe(state['owner'], 5)
                self.observe(receiver, 80)
                alternate = receiver if receiver != 'fable' else 'sol'
                calls = sum(launch.call_count for launch in self.launches)
                with patch('lead_selection.describe', return_value={'codex_lead': 'sol', 'alternate_lead': alternate}):
                    result = check_once(coordinator, state, self.guard)
                    self.assertEqual(result['status'], 'awaiting_claim')
                    self.assertEqual(check_once(coordinator, state, self.guard)['status'], 'handoff_pending')
                self.assertEqual(sum(launch.call_count for launch in self.launches), calls + 1)
                pending = coordinator.read()
                handoff = pending['handoff']
                self.assertEqual((handoff['to'], pending['checkpoint']), (receiver, state['checkpoint']))
                self.assertEqual(pending['checkpoint_at'], state['checkpoint_at'])
                self.assertFalse(handoff['yielded_by_lead'])
                self.assertFalse(handoff['previous_lead_stopped'])
                self.assertFalse(coordinator.role(state['owner'], state['session'])['can_coordinate'])
                with self.assertRaisesRegex(ValueError, 'pinned'):
                    coordinator.claim(handoff['id'], 'unrelated-session', pending['generation'], self.guard)
                claimed = coordinator.claim(handoff['id'], handoff['launch']['session'],
                                            pending['generation'], self.guard)
                self.assertEqual(claimed['owner'], receiver)
                self.assertIn('claim_confirmed_at', claimed['handoff']['launch'])

    def test_arm_is_pinned_and_refuses_finished_runs(self):
        coordinator = self.run_for('carbon')
        state = coordinator.read()
        identity = (state['owner'], state['session'], state['generation'])
        with patch('lead_usage_monitor.subprocess.Popen', return_value=Mock(pid=321)) as spawn:
            self.assertEqual(arm(coordinator.run, *identity)['status'], 'submitted')
            args = spawn.call_args.args[0]
            self.assertIn(str(coordinator.run), args)
            self.assertIn(state['session'], args)
            self.assertEqual(arm(coordinator.run, 'astra', state['session'], 1)['status'], 'unavailable')
            write_json(coordinator.run / 'run.json', {'status': 'completed'})
            self.assertEqual(arm(coordinator.run, *identity)['status'], 'run_finished')
            spawn.assert_called_once()

    def test_finished_watcher_retains_source_failure_and_transfer_attempt_after_restart(self):
        coordinator = self.run_for('claude')
        state = coordinator.read()
        owner, session = state['owner'], state['session']
        _, receipt = monitor_paths(coordinator, owner, session)
        self.observe(owner, 5)
        self.observe('neon', 5)
        setup_error = 'Claude needs interactive setup, account authorization or isolated-folder trust.'
        polls = []

        def after_poll(_seconds):
            polls.append(read_object(receipt))
            if len(polls) == 1:
                self.guard._refresh_failure('claude', RuntimeError(setup_error))
                self.guard._refresh_failure('antigravity', RuntimeError('Quota command failed'))
            else:
                raise InterruptedError('Simulated process restart')

        with patch('lead_usage_monitor.Guard', return_value=self.guard), \
                patch('lead_selection.describe', return_value={'alternate_lead': 'neon', 'codex_lead': 'astra'}), \
                patch('lead_usage_monitor.time.sleep', side_effect=after_poll):
            with self.assertRaises(InterruptedError):
                watch(coordinator.run, owner, session)
            write_json(coordinator.run / 'run.json', {'status': 'completed'})
            watch(coordinator.run, owner, session)

        finished = read_object(receipt)
        self.assertEqual(finished['status'], 'run_finished')
        self.assertEqual(finished['last_source_observation']['readiness'], 'unknown')
        self.assertEqual(finished['last_source_observation']['source_reading_status'], 'cached')
        self.assertEqual(finished['last_source_observation']['checked_at'], polls[-1]['checked_at'])
        self.assertEqual(finished['last_source_refresh_error'], polls[-1]['source_refresh_error'])
        self.assertEqual(finished['last_source_refresh_error']['error'], setup_error)
        self.assertEqual(finished['last_attempt']['status'], 'held')
        self.assertEqual(finished['last_attempt']['checked_at'], polls[0]['checked_at'])
