"""The user's lead-orchestrator switch: Claude, ASTRA or Sol. No model calls."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import claude_models
import lead_selection
from coordinator_handoff import Coordinator, OWNERS
from init_run import create_run
from orchestration_lifecycle import start_run

CONFIG = {
    'policy': {'paused_claude_model_families': ['fable']},
    'workers': [{'id': 'claude', 'requested_model': 'opus'}],
    'coordinator_handoff': {'default': 'astra', 'backup': 'fable', 'backup_model': 'claude-opus-5-5'},
    'unrelated': {'kept': True},
}


class LeadSelectionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = self.root / 'config/workers.json'
        self.config.parent.mkdir()
        self.write(CONFIG)
        for module in (lead_selection, claude_models):
            patched = patch.object(module, 'ROOT', self.root)
            patched.start()
            self.addCleanup(patched.stop)

    def write(self, value):
        self.config.write_text(json.dumps(value, indent=2), encoding='utf-8')

    def saved(self):
        return json.loads(self.config.read_text(encoding='utf-8'))

    def test_default_is_astra_and_lists_all_leads_with_models(self):
        described = lead_selection.describe()
        self.assertEqual(described['lead'], 'astra')
        self.assertEqual(described['runner_up'], 'claude')
        options = {option['id']: option for option in described['options']}
        self.assertEqual(sorted(options), ['astra', 'carbon', 'claude', 'neon', 'sol'])
        self.assertEqual(options['astra']['model'], 'gpt-6.3-astra')
        self.assertEqual(options['astra']['model_label'], 'GPT-6.3-Astra')
        self.assertEqual(options['sol']['model'], 'gpt-6.2-sol')
        self.assertEqual(options['claude']['model'], 'claude-opus-5-5')
        self.assertEqual(options['claude']['model_label'], 'Opus 5.5')
        self.assertEqual(options['claude']['owner'], 'fable')
        self.assertEqual(options['sol']['quota_worker'], 'codex')
        self.assertEqual(described['model_calls'], 0)

    def test_selecting_sol_persists_and_preserves_other_settings(self):
        result = lead_selection.select_lead('sol')
        self.assertEqual(result['lead'], 'sol')
        self.assertEqual(result['runner_up'], 'claude')
        saved = self.saved()
        self.assertEqual(saved['coordinator_handoff']['lead'], 'sol')
        self.assertEqual(saved['coordinator_handoff']['codex_lead'], 'sol')
        self.assertIn('lead_selected_at', saved['coordinator_handoff'])
        self.assertEqual(saved['coordinator_handoff']['backup_model'], 'claude-opus-5-5')
        self.assertEqual(saved['unrelated'], {'kept': True})
        self.assertEqual(lead_selection.describe()['lead'], 'sol')

    def test_claude_lead_offers_and_saves_opus_and_sonnet_5_6(self):
        claude = {o['id']: o for o in lead_selection.describe()['options']}['claude']
        self.assertEqual([(m['model'], m['model_label'], m['available']) for m in claude['models']],
                         [('claude-opus-5-6', 'Opus 5.6', True), ('claude-sonnet-5-6', 'Sonnet 5.6', True),
                          ('claude-opus-5-5', 'Opus 5.5', True)])
        for model, label in (('claude-opus-5-6', 'Opus 5.6'), ('claude-sonnet-5-6', 'Sonnet 5.6')):
            with self.subTest(model=model):
                result = lead_selection.select_lead('claude', model)
                claude = {o['id']: o for o in result['options']}['claude']
                self.assertEqual((result['lead'], result['owner'], claude['model'], claude['model_label']),
                                 ('claude', 'fable', model, label))
                self.assertEqual(claude_models.select_model('coordinator'), model)
                self.assertEqual(self.saved()['coordinator_handoff']['backup_display_name'], 'Claude ' + label)
        # Selecting Claude again without naming a model keeps the saved one.
        lead_selection.select_lead('astra')
        lead_selection.select_lead('claude')
        self.assertEqual(self.saved()['coordinator_handoff']['backup_model'], 'claude-sonnet-5-6')

    def test_claude_model_choice_rejects_other_leads_unknown_and_paused_models(self):
        before = self.config.read_bytes()
        for choice, model in (('astra', 'claude-opus-5-6'), ('claude', 'claude-fable-5'),
                              ('claude', 'gpt-6.2-sol'), ('claude', '')):
            with self.subTest(choice=choice, model=model), self.assertRaises(ValueError):
                lead_selection.select_lead(choice, model)
        self.assertEqual(self.config.read_bytes(), before)
        paused = deepcopy(self.saved())
        paused['policy']['paused_claude_model_families'].append('sonnet')
        self.write(paused)
        with self.assertRaisesRegex(ValueError, 'paused'):
            lead_selection.select_lead('claude', 'claude-sonnet-5-6')
        rows = {o['id']: o for o in lead_selection.describe()['options']}['claude']['models']
        self.assertEqual([m['available'] for m in rows], [True, False, True])

    def test_claude_runner_up_is_the_last_selected_codex_lead(self):
        lead_selection.select_lead('sol')
        self.assertEqual(lead_selection.select_lead('claude')['runner_up'], 'sol')
        lead_selection.select_lead('astra')
        self.assertEqual(lead_selection.select_lead('claude')['runner_up'], 'astra')
        self.assertEqual(self.saved()['coordinator_handoff']['codex_lead'], 'astra')

    def test_invalid_or_paused_choices_leave_the_saved_selection_unchanged(self):
        lead_selection.select_lead('sol')
        before = self.config.read_bytes()
        for choice in ('fable', 'gpt-6.2-sol', '', None, 'SOL'):
            with self.subTest(choice=choice):
                with self.assertRaises(ValueError):
                    lead_selection.select_lead(choice)
        paused = deepcopy(self.saved())
        paused['coordinator_handoff']['backup_model'] = 'claude-fable-5'
        self.write(paused)
        before = self.config.read_bytes()
        with self.assertRaisesRegex(ValueError, 'paused'):
            lead_selection.select_lead('claude')
        self.assertEqual(self.config.read_bytes(), before)

    def test_unknown_saved_value_falls_back_to_astra_without_rewriting(self):
        broken = deepcopy(CONFIG)
        broken['coordinator_handoff']['lead'] = 'fable'
        self.write(broken)
        self.assertEqual(lead_selection.describe()['lead'], 'astra')
        self.assertEqual(self.saved()['coordinator_handoff']['lead'], 'fable')

    def test_owner_mapping_covers_every_lead(self):
        self.assertEqual(OWNERS['sol'], 'codex')
        for lead, option in lead_selection.LEADS.items():
            self.assertIn(option['owner'], OWNERS)
            self.assertEqual(lead_selection.lead_for_owner(option['owner']), lead)


class LeadSelectionRunTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / 'config').mkdir()
        (self.root / 'config/workers.json').write_text(json.dumps(CONFIG), encoding='utf-8')
        for module in (lead_selection, claude_models):
            patched = patch.object(module, 'ROOT', self.root)
            patched.start()
            self.addCleanup(patched.stop)
        self.workspace = self.root / 'project'
        self.workspace.mkdir()

    def test_new_runs_start_with_the_selected_lead(self):
        for choice, owner in (('sol', 'sol'), ('claude', 'fable'), ('astra', 'astra')):
            with self.subTest(choice=choice):
                lead_selection.select_lead(choice)
                run, _ = create_run(self.workspace, 'lead-' + choice, 'Synthetic objective')
                self.assertEqual(Coordinator(run).read()['owner'], owner)

    def test_explicit_lead_overrides_the_switch_for_one_run(self):
        lead_selection.select_lead('claude')
        run, _ = create_run(self.workspace, 'explicit', 'Synthetic objective', lead='sol')
        self.assertEqual(Coordinator(run).read()['owner'], 'sol')
        with self.assertRaises(ValueError):
            create_run(self.workspace, 'bad-lead', 'Synthetic objective', lead='fable')

    def test_start_packet_names_the_run_lead_and_selected_lead(self):
        lead_selection.select_lead('sol')
        packet = start_run(workspace=self.workspace, name='packet', objective='Synthetic objective',
                           lead='claude', no_memory=True, root=self.root)
        self.assertEqual(packet['coordinator']['owner'], 'fable')
        self.assertEqual(packet['lead_selection']['run_lead'], 'claude')
        self.assertEqual(packet['lead_selection']['selected_lead'], 'sol')
        self.assertFalse(packet['lead_selection']['matches_switch'])
        self.assertEqual(packet['lead_selection']['runner_up'], 'sol')
        markdown = (Path(packet['run']) / 'startup-context.md').read_text(encoding='utf-8')
        self.assertIn('Lead orchestrator for this run: Claude', markdown)

    def test_astra_handoff_pins_the_selected_version_and_keeps_older_handoffs(self):
        from orchestration_lifecycle import _lead_summary
        from workspace_navigation import lead_label
        lead_selection.select_lead('astra')
        self.assertEqual(lead_label(), 'ASTRA · GPT-6.3-Astra')
        run, _ = create_run(self.workspace, 'to-astra', 'Synthetic objective', lead='claude')
        coordinator = Coordinator(run)
        state = coordinator.read()
        prepared = coordinator.prepare('astra', 'manual', 1, owner='fable', session=state['session'], yield_lead=True)
        self.assertEqual(prepared['handoff']['receiving_model'], 'gpt-6.3-astra')
        self.assertIn('Receiving Codex model: gpt-6.3-astra', coordinator.render(prepared))
        self.assertIn('GPT-6.3-Astra', _lead_summary('astra', handoff=prepared['handoff'])['line'])
        older = dict(prepared['handoff'], receiving_model='gpt-6-astra')
        self.assertIn('ASTRA (gpt-6-astra)', _lead_summary('astra', handoff=older)['line'])

    def test_sol_can_receive_and_hand_off_leadership(self):
        run, _ = create_run(self.workspace, 'handoff', 'Synthetic objective', lead='astra')
        coordinator = Coordinator(run)
        state = coordinator.read()
        prepared = coordinator.prepare('sol', 'manual', 1, owner='astra', session=state['session'], yield_lead=True)
        self.assertEqual(prepared['handoff']['receiving_model'], 'gpt-6.2-sol')
        self.assertIn('Receiving Codex model: gpt-6.2-sol', coordinator.render(prepared))

        class Guard:
            policy = {'quota_admission_mode': 'advisory'}
            def request_refresh(self, worker):
                return {'status': 'queued'}
            def check(self, worker, size):
                self.worker = worker
                return {'allowed': True, 'worker': worker}
        guard = Guard()
        claimed = coordinator.claim(prepared['handoff']['id'], 'sol-session', 2, guard)
        self.assertEqual(guard.worker, 'codex')
        self.assertEqual((claimed['owner'], claimed['session']), ('sol', 'sol-session'))
        self.assertEqual(coordinator.role('astra', state['session'])['role'], 'worker')
        self.assertTrue(coordinator.role('sol', 'sol-session')['can_coordinate'])


if __name__ == '__main__':
    unittest.main()
