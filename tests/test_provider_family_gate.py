"""Real local startup and closeout family checks; no model/provider requests."""
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_orchestration_lifecycle as fixture
from contributions import write_report
from memory_bundle import capture_run
from orchestration_context import OperatingContextError, verify_run_startup
from orchestration_lifecycle import start_run
from provider_policy import legacy_plan, plan, plan_v2
from task_store import write_json
import team_mix


class ProviderFamilyGateTests(unittest.TestCase):
    # Schema-2 regression suite: every non-lead family must contribute, near-equally.
    # New runs record schema 3; see TeamMixGateTests below.
    policy_factory = staticmethod(plan_v2)
    setUp = fixture.LifecycleTests.setUp
    read = fixture.LifecycleTests.read
    manifest = fixture.LifecycleTests.manifest
    task = fixture.LifecycleTests.task
    audit = fixture.LifecycleTests.audit
    close = fixture.LifecycleTests.close
    held = fixture.LifecycleTests.held

    def hosted(self, worker='claude', model='claude-opus-5', **changes):
        return self.task(worker=worker, model=model, **changes)

    def family_check(self, result):
        return next(row for row in result['checks'] if row['check'] == 'provider_family_coverage')

    def native_capture(self):
        (self.run / 'review/family-evidence.md').write_text(
            'Native lead verified retained policy behavior with local checks.', encoding='utf-8')
        bundle = {'capture_id': 'native-family-review', 'project_id': 'alpha',
                  'evidence': ['review/family-evidence.md'],
                  'memories': [{'key': 'family-gate', 'kind': 'procedure',
                                'title': 'Review canonical family evidence',
                                'content': 'Canonical accepted model-family work determines coverage.'}]}
        outcome = capture_run(self.root, self.run.name, bundle, **self.identity,
                              reviewer='Tester', note='Verified retained native policy review and evidence locally.')
        self.assertEqual(outcome['memory_outcome']['status'], 'remembered')
        return outcome

    def append_native_credit(self, family='OpenAI'):
        path = self.run / 'contributions-ledger.json'
        ledger = self.read(path)
        identifier = 'native:' + family
        ledger['contributors'].append({'id': identifier, 'name': 'Native ' + family,
                                       'provider': family, 'model': 'native'})
        ledger['work_items'].append({'id': identifier, 'label': 'Native retained review',
                                    'category': 'review', 'status': 'accepted', 'weight': 1,
                                    'allocations': [{'agent_id': identifier, 'percent': 100,
                                                     'evidence': 'Verified retained native review'}]})
        write_json(path, ledger)
        write_report(self.run, ledger)

    def replace_receipt_policy_and_recompute_hash(self):
        path = self.run / 'startup-context.json'
        receipt = self.read(path)
        receipt['provider_policy']['cross_family_workers'].reverse()
        policy_text = json.dumps(receipt['provider_policy'], sort_keys=True)
        receipt['provider_policy_sha256'] = hashlib.sha256(policy_text.encode('utf-8')).hexdigest()
        self.assertNotIn(policy_text, (self.run / 'startup-context.md').read_text(encoding='utf-8'))
        write_json(path, receipt)

    def test_recomputed_policy_hash_cannot_replace_prepared_packet_policy_at_dispatch(self):
        self.replace_receipt_policy_and_recompute_hash()
        args = SimpleNamespace(output=self.run / 'drafts/answer.json', project='alpha')
        with self.assertRaises(OperatingContextError):
            verify_run_startup(args, fixture.operating())

    def test_recomputed_policy_hash_cannot_replace_prepared_packet_policy_at_closeout(self):
        self.hosted()
        self.hosted(worker='grok', model='grok-4.6-build')
        self.audit()
        self.replace_receipt_policy_and_recompute_hash()
        self.held(self.close(), 'startup_context')

    def test_start_provides_policy_in_bound_receipt_and_worker_packet(self):
        result = start_run(run=self.run, root=self.root, **self.identity)
        policy = result['provider_policy']
        self.assertEqual(policy['schema_version'], 2)
        self.assertEqual(policy['minimum_families'], 3)
        self.assertEqual(policy['preferred_families'], 4)
        self.assertEqual(policy['lead_family'], 'OpenAI')
        self.assertEqual(policy['required_worker_families'], ['Anthropic', 'xAI', 'Google'])
        self.assertEqual(self.read(self.run / 'startup-context.json')['provider_policy'], policy)
        packet = (self.run / 'startup-context.md').read_text(encoding='utf-8')
        self.assertIn('family', packet.lower())
        for worker in ('claude', 'grok', 'gemini'):
            self.assertIn(worker, packet.lower())

    def test_single_hosted_family_holds_even_if_lead_is_another_family(self):
        self.hosted()
        self.audit()
        self.held(self.close(), 'provider_family_coverage')

    def test_native_only_holds_with_genuine_capture_and_multiple_openai_agents(self):
        self.audit()
        self.native_capture()
        self.append_native_credit()
        result = self.close()
        self.held(result, 'provider_family_coverage')
        self.assertIn('gemini (Google)', self.family_check(result)['reason'])

    def test_two_hosted_families_hold_until_gemini_contributes(self):
        self.hosted()
        self.hosted(worker='grok', model='grok-4.6-build')
        self.audit()
        result = self.close()
        self.held(result, 'provider_family_coverage')
        self.assertIn('assign accepted work to gemini (Google)', self.family_check(result)['reason'])

    def test_three_hosted_families_complete_and_only_suggest_lead_work(self):
        self.hosted()
        self.hosted(worker='grok', model='grok-4.6-build')
        self.hosted(worker='gemini', model='gemini-3.8-flash-high')
        self.audit()
        result = self.close()
        self.assertEqual(result['status'], 'completed', result)
        detail = self.family_check(result)['detail']
        self.assertEqual(detail['family_count'], 3)
        self.assertTrue(detail['balance']['balanced'])
        self.assertEqual(detail['warnings'], ['Prefer retained lead-family work from OpenAI.'])

    def test_unbalanced_worker_shares_hold_closeout(self):
        for _ in range(3):
            self.hosted()
        self.hosted(worker='grok', model='grok-4.6-build')
        self.hosted(worker='gemini', model='gemini-3.8-flash-high')
        self.audit()
        result = self.close()
        self.held(result, 'provider_family_coverage')
        self.assertIn('worker task balance unmet', self.family_check(result)['reason'])

    def test_native_lead_and_every_other_family_complete_without_warnings(self):
        self.hosted()
        self.hosted(worker='grok', model='grok-4.6-build')
        self.hosted(worker='gemini', model='gemini-3.8-flash-high')
        self.audit()
        self.native_capture()
        self.append_native_credit()
        result = self.close()
        self.assertEqual(result['status'], 'completed', result)
        detail = self.family_check(result)['detail']
        self.assertEqual(detail['families'], ['Anthropic', 'Google', 'OpenAI', 'xAI'])
        self.assertTrue(detail['preferred_met'])
        self.assertEqual(detail['warnings'], [])

    def test_runs_started_before_policy_v2_keep_the_two_family_minimum(self):
        # Simulate a run first started under the two-family rule (no receipt yet).
        (self.run / 'startup-context.json').unlink()
        with patch('orchestration_lifecycle.plan', side_effect=legacy_plan):
            start_run(run=self.run, root=self.root, **self.identity)
        # Resuming under the current code keeps the run's recorded policy generation.
        start_run(run=self.run, root=self.root, **self.identity)
        self.assertEqual(self.read(self.run / 'startup-context.json')['provider_policy'], legacy_plan('astra'))
        self.hosted()
        self.hosted(worker='grok', model='grok-4.6-build')
        self.audit()
        result = self.close()
        self.assertEqual(result['status'], 'completed', result)
        self.assertEqual(self.family_check(result)['detail']['families'], ['Anthropic', 'xAI'])

    def test_fabricated_native_anthropic_label_cannot_supply_other_family(self):
        self.audit()
        self.native_capture()
        self.append_native_credit('Anthropic')
        self.held(self.close(), 'provider_family_coverage')

    def test_copilot_gpt_and_codex_count_as_one_actual_family(self):
        self.hosted(worker='codex', model='gpt-6-sol')
        self.hosted(worker='vscode-copilot', model='gpt-6')
        self.audit()
        self.held(self.close(), 'provider_family_coverage')

    def test_synthetic_success_cannot_supply_another_family(self):
        self.hosted(worker='codex', model='gpt-6-sol')
        self.hosted(synthetic_input=True)
        self.audit()
        self.held(self.close(), 'provider_family_coverage')

    def test_synthetic_remapped_hosted_actor_cannot_become_native_lead_work(self):
        synthetic, _ = self.hosted(worker='codex', model='gpt-6-sol', synthetic_input=True)
        self.hosted()
        self.audit()
        self.native_capture()
        path = self.run / 'contributions-ledger.json'
        ledger = self.read(path)
        old, new = 'worker:codex', 'reviewer:ASTRA'
        next(row for row in ledger['contributors'] if row['id'] == old)['id'] = new
        next(row for row in ledger['activity'] if row['task_id'] == synthetic['job_id'])['agent_id'] = new
        next(row for row in ledger['work_items'] if row['id'] == synthetic['job_id'])['allocations'][0]['agent_id'] = new
        write_json(path, ledger)
        write_report(self.run, ledger)
        self.held(self.close(), 'provider_family_coverage')

    def test_jev_execution_and_typesafe_label_cannot_supply_another_family(self):
        self.hosted(worker='codex', model='gpt-6-sol')
        self.hosted(worker='jev', model='TypeSafe')
        self.audit()
        self.held(self.close(), 'provider_family_coverage')

    def test_missing_or_downgraded_startup_policy_holds_closeout(self):
        self.hosted()
        self.hosted(worker='grok', model='grok-4.6-build')
        self.audit()
        path = self.run / 'startup-context.json'
        original = self.read(path)
        for change in ('missing', 'minimum', 'preferred', 'family', 'reordered'):
            with self.subTest(change=change):
                receipt = json.loads(json.dumps(original))
                if change == 'missing':
                    receipt.pop('provider_policy', None)
                else:
                    policy = receipt.setdefault('provider_policy', {'schema_version': 1,
                        'minimum_families': 2, 'preferred_families': 3, 'lead_family': 'OpenAI',
                        'cross_family_workers': ['claude', 'grok', 'gemini']})
                    if change == 'reordered':
                        policy['cross_family_workers'] = list(reversed(policy['cross_family_workers']))
                    else:
                        policy[{'minimum': 'minimum_families', 'preferred': 'preferred_families',
                                'family': 'lead_family'}[change]] = {'minimum': 1, 'preferred': 2,
                                                                  'family': 'Anthropic'}[change]
                write_json(path, receipt)
                self.held(self.close(), 'startup_context')


class TeamMixGateTests(unittest.TestCase):
    """Schema 3: closeout follows the run's team mix, the lead included."""
    policy_factory = staticmethod(plan)
    setUp = fixture.LifecycleTests.setUp
    read = fixture.LifecycleTests.read
    manifest = fixture.LifecycleTests.manifest
    task = fixture.LifecycleTests.task
    audit = fixture.LifecycleTests.audit
    close = fixture.LifecycleTests.close
    held = fixture.LifecycleTests.held
    hosted = ProviderFamilyGateTests.hosted
    family_check = ProviderFamilyGateTests.family_check
    native_capture = ProviderFamilyGateTests.native_capture
    append_native_credit = ProviderFamilyGateTests.append_native_credit

    def every_family_once(self):
        # Claude, Grok and Gemini hosted work plus native ASTRA work, one weight each.
        self.hosted()
        self.hosted(worker='grok', model='grok-4.6-build')
        self.hosted(worker='gemini', model='gemini-3.8-flash-high')
        self.audit()
        self.native_capture()
        self.append_native_credit()

    def test_start_records_v3_and_a_run_copy_of_the_default_mix(self):
        receipt = self.read(self.run / 'startup-context.json')
        self.assertEqual(receipt['provider_policy']['schema_version'], 3)
        state = team_mix.read_run_mix(self.run)
        self.assertEqual(state['current']['shares'], team_mix.PRESETS['balanced'])
        self.assertEqual([row['source'] for row in state['history']], ['startup'])
        self.assertEqual(receipt['team_mix']['shares'], team_mix.PRESETS['balanced'])
        self.assertIn('OpenAI 25%', (self.run / 'startup-context.md').read_text(encoding='utf-8'))
        team_mix.retune_run(self.run, preset='code', source='viewer')
        start_run(run=self.run, root=self.root, **self.identity)
        self.assertEqual(team_mix.read_run_mix(self.run)['current']['preset'], 'code')
        self.assertEqual(self.read(self.run / 'startup-context.json')['team_mix']['preset'], 'code')
        self.assertEqual(self.read(self.run / 'startup-context.json')['provider_policy']['schema_version'], 3)

    def test_matching_mix_completes(self):
        self.every_family_once()
        result = self.close()
        self.assertEqual(result['status'], 'completed', result)
        participation = self.family_check(result)['detail']['participation']
        self.assertTrue(participation['met'])
        self.assertEqual(participation['actual'], dict.fromkeys(team_mix.FAMILIES, 25.0))

    def test_balance_uses_closeout_shares_and_keeps_eligibility(self):
        from team_balance import balance_report, render
        self.every_family_once()
        path = self.run / 'contributions-ledger.json'
        ledger = self.read(path)
        # Each worker completed one task. Grok's share is much smaller than its target.
        weights = {'worker:claude': 40, 'worker:grok': 5, 'worker:gemini': 25, 'native:OpenAI': 30}
        for item in ledger['work_items']:
            item['weight'] = weights[item['allocations'][0]['agent_id']]
        write_json(path, ledger)
        write_report(self.run, ledger)

        def preview(hold=None):
            return balance_report(self.root, self.run, check=lambda w, _: {'allowed': w != hold},
                                  boundary=lambda: None)

        report = preview()
        self.assertEqual(report['selection_basis'], 'accepted_shares', report)
        self.assertEqual(report['worker'], 'grok')
        self.assertEqual(report['participation']['actual']['xAI'], 5)
        self.assertIn('Outside tolerance', render(report))
        self.assertNotEqual(preview('grok')['worker'], 'grok')
        self.held(self.close(), 'provider_family_coverage')
        ledger['work_items'][0]['weight'] += 1
        write_json(path, ledger)
        self.assertEqual(preview()['selection_basis'], 'dispatch_counts')

    def test_incomplete_review_does_not_steer_balance_by_stale_shares(self):
        from team_balance import select_worker
        self.every_family_once()
        self.task(worker='grok', capture=False, status='awaiting_review', review_status='pending')
        report = select_worker(self.root, self.run, check=lambda *_: {'allowed': True}, boundary=lambda: None)
        self.assertEqual(report['selection_basis'], 'dispatch_counts')
        self.assertIn('outstanding', report['preview_note'])

    def test_lead_over_its_slider_holds_until_the_mix_is_retuned(self):
        self.every_family_once()
        team_mix.retune_run(self.run, shares={'OpenAI': 5, 'Anthropic': 35, 'xAI': 30, 'Google': 30},
                            source='viewer')
        result = self.close()
        self.held(result, 'provider_family_coverage')
        self.assertIn('OpenAI actual share 25.0 exceeds target 5.0', self.family_check(result)['reason'])
        self.assertIn('delegate more', self.family_check(result)['reason'])
        team_mix.retune_run(self.run, preset='balanced', source='viewer')
        self.assertEqual(self.close()['status'], 'completed')
        self.assertEqual(len(team_mix.read_run_mix(self.run)['history']), 3)

    def test_every_non_lead_family_still_needs_hosted_work(self):
        self.hosted()
        self.hosted(worker='grok', model='grok-4.6-build')
        self.audit()
        result = self.close()
        self.held(result, 'provider_family_coverage')
        self.assertIn('assign accepted work to gemini (Google)', self.family_check(result)['reason'])

    def test_startup_reports_a_changed_antigravity_binary(self):
        drift = 'Antigravity executable or permission handler changed; revalidation is required.'
        with patch('antigravity_boundary.boundary_error', return_value=drift):
            packet = start_run(run=self.run, root=self.root, **self.identity)
        self.assertEqual(packet['cli_updates'], {'antigravity': 'updated', 'auto_verify': True})
        self.assertIn('## Worker CLI updates', (self.run / 'startup-context.md').read_text(encoding='utf-8'))
        with patch('antigravity_boundary.boundary_error', return_value=None):
            packet = start_run(run=self.run, root=self.root, **self.identity)
        self.assertNotIn('cli_updates', packet)

    def test_v2_receipts_resume_as_v2_without_a_mix(self):
        (self.run / 'startup-context.json').unlink()
        (self.run / 'team-mix.json').unlink()
        with patch('orchestration_lifecycle.plan', side_effect=plan_v2):
            start_run(run=self.run, root=self.root, **self.identity)
        start_run(run=self.run, root=self.root, **self.identity)
        receipt = self.read(self.run / 'startup-context.json')
        self.assertEqual(receipt['provider_policy'], plan_v2('astra'))
        self.assertNotIn('team_mix', receipt)
        self.assertFalse((self.run / 'team-mix.json').exists())


if __name__ == '__main__':
    unittest.main()
