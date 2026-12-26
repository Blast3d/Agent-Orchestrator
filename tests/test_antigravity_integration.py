"""Workspace MCP, lead launch and nested assignment checks using isolated fixtures."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import antigravity_lead as leads
import antigravity_mcp as mcp
import helper_team
from coordinator_handoff import Coordinator, read_object
from task_store import TaskStore, write_json


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve()
        self.run = self.workspace / '.orchestration' / 'nested-test'
        self.run.mkdir(parents=True)
        write_json(self.run / 'run.json', {'objective': 'Synthetic nested review', 'project_id': 'fixture'})
        self.coordinator = Coordinator(self.run)
        self.coordinator.initialize('carbon', 'session-one')
        self.identity = {'owner': 'carbon', 'session': 'session-one', 'generation': 1}
        self.plan = {'id': 'design', 'size': 'large', 'coordinator': self.identity, 'parent': 'gemini',
                     'brief': 'Check the sample design.',
                     'selected_children': ['review', 'check'],
                     'children': [{'id': 'review', 'worker': 'gemini', 'task': 'Review', 'brief': 'Inspect sample A.'},
                                  {'id': 'check', 'worker': 'claude', 'task': 'Check', 'brief': 'Inspect sample B.'}]}
        self.store = TaskStore(self.workspace / 'tasks')
        self.replies = {'child-review': 'Answer A',
                        'child-check': 'Answer B', 'synthesis': 'Combined answer'}
        self.job_ids = {}
        self.calls = []

    def dispatch(self, command, **kwargs):
        def value(flag):
            return command[command.index(flag) + 1]
        stage = Path(value('--output')).stem
        self.assertEqual(json.loads(value('--expected-lead')), self.identity)
        self.assertEqual(value('--tier'), 'best')
        self.assertEqual(value('--size'), 'large')
        self.assertEqual(value('--project'), 'fixture')
        self.assertEqual(value('--run'), str(self.run))
        self.assertIn('--no-memory', command)
        self.assertIn('--no-auto-fallback', command)
        folder = self.run / 'helper-teams' / self.plan['id']
        self.assertEqual(Path(value('--output')), folder / (stage + '.json'))
        self.assertEqual(Path(value('--prompt-file')), folder / (stage + '.txt'))
        self.calls.append((stage, command[3], Path(value('--prompt-file')).read_text(encoding='utf-8')))
        key = value('--assignment-id')
        material = f'{self.run.name}/{self.plan["id"]}/{stage}'.encode()
        self.assertEqual(key, 'team-' + hashlib.sha256(material).hexdigest()[:32])
        if key not in self.job_ids:
            record = self.store.create(worker=command[3], run_id=self.run.name, assignment_id=key)
            record.update(execution_status='succeeded', review_status='pending', response=self.replies[stage],
                          orchestration_startup={'run_path': str(self.run), 'coordinator': self.identity})
            write_json(Path(record['canonical_result']), record)
            self.job_ids[key] = record['job_id']
        return subprocess.CompletedProcess(command, 0, json.dumps({'job_id': self.job_ids[key]}), '')

    def execute(self):
        return helper_team.run_team(self.run, self.plan, invoke=self.dispatch, tasks=self.store.root)

    def test_lead_selects_same_and_cross_family_and_reuses_assignments(self):
        self.plan['selected_children'] = ['check', 'review']
        result = self.execute()
        self.assertEqual(result['selected_children'], ['check', 'review'])
        self.assertEqual([row['stage'] for row in result['jobs']], ['child-check', 'child-review', 'synthesis'])
        self.assertEqual([row['worker'] for row in result['jobs']], ['claude', 'gemini', 'gemini'])
        self.assertEqual(self.calls[0][2], 'Inspect sample B.')
        self.assertEqual(self.calls[1][2], 'Inspect sample A.')
        self.assertIn('Answer A', self.calls[-1][2])
        self.assertIn('Answer B', self.calls[-1][2])
        self.assertEqual(self.execute(), result)
        self.assertEqual(len(self.job_ids), 3)
        self.assertEqual(mcp.call_tool('orchestrator_helper_status', {'run_id': self.run.name, 'plan_id': 'design'},
                                       [self.workspace]), result)

    def test_unicode_result_round_trips_through_redirected_windows_stdout(self):
        saved = {'response': '1–3 instructions, ≤ 24 KiB. 日本語'}
        output = io.TextIOWrapper(io.BytesIO(), encoding='cp1252', errors='strict')
        args = ['helpers', '--run', str(self.run), '--plan', str(self.run / 'run.json')]
        with patch.object(sys, 'argv', args), patch.object(sys, 'stdout', output), \
                patch.object(helper_team, 'run_team', return_value=saved) as dispatch:
            self.assertEqual(helper_team.main(), 0)
            dispatch.assert_called_once()
        output.seek(0)
        self.assertEqual(json.load(output), saved)

    def test_only_selected_briefs_are_dispatched_and_answers_cannot_recruit_workers(self):
        self.plan['selected_children'] = ['review']
        self.replies['child-review'] = '["check"]'
        self.replies['synthesis'] = '["check"]'
        self.execute()
        self.assertEqual([stage for stage, _, _ in self.calls], ['child-review', 'synthesis'])
        self.assertNotIn('Inspect sample B.', self.calls[-1][2])
        self.assertNotIn('Answer B', self.calls[-1][2])
        self.assertFalse((self.run / 'helper-teams/design/child-check.txt').exists())
        self.plan['selected_children'] = ['check']
        with self.assertRaisesRegex(ValueError, 'different plan'):
            self.execute()
        self.assertEqual(len(self.calls), 2)
        self.plan['id'] = 'declined'
        self.plan['selected_children'] = []
        self.assertEqual([job['stage'] for job in self.execute()['jobs']], ['synthesis'])

    def test_legacy_menu_is_readable_but_cannot_authorize_calls(self):
        del self.plan['selected_children']
        folder = self.run / 'helper-teams/design'
        folder.mkdir(parents=True)
        (self.run / 'helper-plans').mkdir()
        receipt = {'jobs': [{'stage': 'selection'}], 'review_status': 'pending'}
        write_json(folder / 'plan.json', self.plan)
        write_json(folder / 'team-result.json', receipt)
        write_json(self.run / 'helper-plans/design.json', self.plan)
        args = {'run_id': self.run.name, 'plan_id': 'design'}
        with self.assertRaisesRegex(ValueError, 'selected_children'):
            self.execute()
        with patch.object(helper_team.subprocess, 'Popen') as launch:
            with self.assertRaisesRegex(ValueError, 'selected_children'):
                mcp.call_tool('orchestrator_helper_team', args, [self.workspace])
            launch.assert_not_called()
        self.assertEqual(self.calls, [])
        self.assertEqual(mcp.call_tool('orchestrator_helper_status', args, [self.workspace]), receipt)
        self.assertEqual(read_object(folder / 'plan.json'), self.plan)

    def test_child_list_must_be_an_exact_unique_subset(self):
        for invalid in (None, False, 'review', {'review': True}, [None], [[]], ['unlisted'],
                        ['review', 'review'], ['review', 'CHECK']):
            self.plan['selected_children'] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.execute()
        self.plan['selected_children'] = ['review']
        self.plan['children'][1]['id'] = 'Review'
        with self.assertRaisesRegex(ValueError, 'unique ID'):
            self.execute()
        self.assertEqual(self.calls, [])
        self.assertFalse((self.run / 'helper-teams').exists())

    def test_changed_queued_plan_cannot_replace_the_leads_decision(self):
        with patch.object(helper_team.subprocess, 'Popen', return_value=Mock(pid=123)) as launch:
            helper_team.start_team(self.run, self.plan)
        argv = launch.call_args.args[0][1:]
        folder = self.run / 'helper-teams/design'
        write_json(folder / 'plan.json', dict(self.plan, selected_children=[]))
        with patch.object(sys, 'argv', argv), patch.object(helper_team, 'run_team') as execute:
            self.assertEqual(helper_team.main(), 1)
            execute.assert_not_called()
        self.assertEqual(read_object(folder / 'status.json')['status'], 'held')

    def test_mcp_dispatches_the_saved_selection_only_once(self):
        (self.run / 'helper-plans').mkdir()
        self.plan['selected_children'] = ['check']
        write_json(self.run / 'helper-plans/design.json', self.plan)
        args = {'run_id': self.run.name, 'plan_id': 'design'}
        with patch.object(helper_team.subprocess, 'Popen', return_value=Mock(pid=456)) as launch:
            for _ in range(2):
                status = mcp.call_tool('orchestrator_helper_team', args, [self.workspace])
                self.assertEqual(status['status'], 'running')
            launch.assert_called_once()
        execute = helper_team.run_team
        def isolated(run, plan):
            return execute(run, plan, invoke=self.dispatch, tasks=self.store.root)
        with patch.object(sys, 'argv', launch.call_args.args[0][1:]), patch.object(helper_team, 'run_team', isolated):
            self.assertEqual(helper_team.main(), 0)
        result = mcp.call_tool('orchestrator_helper_status', args, [self.workspace])
        self.assertEqual(result['selected_children'], ['check'])
        self.assertEqual([job['stage'] for job in result['jobs']], ['child-check', 'synthesis'])

    def test_plan_change_during_child_work_stops_subsequent_calls(self):
        def rewrite(*args, **kwargs):
            result = self.dispatch(*args, **kwargs)
            write_json(self.run / 'helper-teams/design/plan.json', dict(self.plan, selected_children=[]))
            return result
        with self.assertRaisesRegex(ValueError, 'plan changed'):
            helper_team.run_team(self.run, self.plan, invoke=rewrite, tasks=self.store.root)
        self.assertEqual([stage for stage, _, _ in self.calls], ['child-review'])

    def test_lead_generation_change_stops_remaining_stages(self):
        def turnover(*args, **kwargs):
            result = self.dispatch(*args, **kwargs)
            self.coordinator.checkpoint(self.coordinator.read()['checkpoint'], **self.identity)
            return result
        with self.assertRaisesRegex(ValueError, 'Stale'):
            helper_team.run_team(self.run, self.plan, invoke=turnover, tasks=self.store.root)
        self.assertEqual([stage for stage, _, _ in self.calls], ['child-review'])
        self.assertFalse((self.run / 'helper-teams/design/team-result.json').exists())

    def test_native_worker_profiles_cannot_start_other_workers(self):
        folder = Path(__file__).resolve().parents[1] / '.agents/agents'
        for name in ('orchestrator-helper', 'orchestrator-reviewer'):
            profile = (folder / (name + '.md')).read_text(encoding='utf-8')
            self.assertIn('tools: []', profile.split('---')[1])
            self.assertNotIn('invoke_subagent', profile)

    def test_current_owner_and_canonical_review_required(self):
        self.execute()
        path = self.store.directory(next(iter(self.job_ids.values()))) / 'result.json'
        record = read_object(path)
        write_json(path, dict(record, review_status='rejected'))
        with self.assertRaisesRegex(ValueError, 'successful matching result'):
            self.execute()
        self.coordinator.checkpoint(self.coordinator.read()['checkpoint'], **self.identity)
        with self.assertRaisesRegex(ValueError, 'Stale'):
            self.execute()

    def test_google_lead_handoff_model_and_scope(self):
        with patch.object(leads, 'require_available') as available:
            command = leads.command_for(self.coordinator, 'carbon', 'new-session', 2, 'handoff-id')
        available.assert_called_once_with('gemini-4-carbon-high')
        self.assertEqual(command[command.index('--model') + 1], 'gemini-4-carbon-high')
        instructions = json.loads(command[-1])
        self.assertEqual(instructions['handoff_id'], 'handoff-id')
        cli = [sys.executable, str(leads.ROOT / 'orchestrator.py')]
        self.assertEqual(instructions['claim_command'],
                         [*cli, 'lead', 'claim', '--run', str(self.run), '--handoff-id', 'handoff-id',
                          '--session', 'new-session', '--generation', '2'])
        self.assertEqual(instructions['resume_command'],
                         [*cli, 'start', '--run', str(self.run), '--owner', 'carbon',
                          '--session', 'new-session', '--generation', '3', '--no-memory'])
        self.assertIn(str(leads.ROOT), [command[i + 1] for i, part in enumerate(command)
                                       if part == '--add-dir'])
        self.assertFalse(json.loads(command[command.index('--settings') + 1])['useG1Credits'])
        with self.assertRaisesRegex(ValueError, 'lead changed'):
            leads.open_active(self.run, ('neon', 'wrong', 2))

    def test_opening_an_active_google_lead_uses_its_existing_generation(self):
        with patch.object(leads, 'require_available'):
            command = leads.command_for(self.coordinator, 'carbon', 'session-one', 1)
        instructions = json.loads(command[-1])
        self.assertNotIn('claim_command', instructions)
        self.assertEqual(instructions['resume_command'][-3:], ['--generation', '1', '--no-memory'])

    def test_google_handoff_uses_antigravity_quota_and_claims_frozen_model(self):
        guard = Mock(policy={})
        guard.refresh.return_value = {'antigravity': {'ok': True}}
        guard.check.return_value = {'allowed': True}
        pending = self.coordinator.prepare('neon', 'manual', 1, owner='carbon', session='session-one', yield_lead=True)
        handoff = pending['handoff']
        self.assertEqual(handoff['receiving_model'], 'gemini-4-neon-xhigh')
        handoff['receiving_model'] = 'gemini-4-carbon-high'
        self.coordinator.save(pending)
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.coordinator.claim(handoff['id'], 'session-two', 2, guard)
        guard.refresh.assert_not_called()
        handoff['receiving_model'] = 'gemini-4-neon-xhigh'
        self.coordinator.save(pending)
        active = self.coordinator.claim(handoff['id'], 'session-two', 2, guard)
        self.assertEqual((active['owner'], active['generation']), ('neon', 3))
        guard.refresh.assert_called_once_with('antigravity')
        guard.check.assert_called_once_with('gemini', 'small')

    def test_opening_an_exhausted_google_lead_still_arms_handoff_watch(self):
        with patch('lead_usage_monitor.arm', return_value={'status': 'submitted'}) as arm, \
                patch.object(leads, 'command_for', return_value=['test']), \
                patch.object(leads, 'Guard') as guard, \
                patch.object(leads, 'launch') as launch:
            guard.return_value.check.return_value = {'allowed': False}
            with self.assertRaisesRegex(ValueError, 'quota guard held'):
                leads.open_active(self.run)
            arm.assert_called_once_with(self.run, 'carbon', 'session-one', 1)
            launch.assert_not_called()

    def test_workspace_registration_preserves_other_servers_and_validates_tools(self):
        folder = self.workspace / '.agents'
        folder.mkdir()
        config = folder / 'mcp_config.json'
        write_json(config, {'mcpServers': {'existing': {'command': 'unchanged'}}})
        leads.install_mcp(self.workspace)
        before = config.read_bytes()
        leads.install_mcp(self.workspace)
        self.assertEqual(before, config.read_bytes())
        self.assertEqual(set(read_object(config)['mcpServers']), {'existing', 'openwhispr-orchestrator'})
        with patch.object(mcp, 'desktop') as desktop:
            with self.assertRaises(mcp.relay_mcp.ToolError):
                mcp.call_tool('openwhispr_note', {'id': 0}, [])
            desktop.assert_not_called()
            desktop.return_value = {'id': 42, 'title': 'Test'}
            self.assertEqual(mcp.call_tool('openwhispr_save_note', {'title': 'Test', 'content': 'Sample'}, [])['id'], 42)
            desktop.assert_called_once_with('/v1/notes/create', {'title': 'Test', 'content': 'Sample'})


if __name__ == '__main__':
    unittest.main()
