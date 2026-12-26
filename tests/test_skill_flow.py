"""Exercise scoped skill review, delivery and feedback without a provider."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import skill_flow as flow
from task_store import TaskStore, timestamp


class SkillFlowTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.catalog = {'manifest_sha256': 'a' * 64, 'packs': [{
            'id': 'engineering', 'label': 'Engineering', 'description': 'Debug and verify',
            'skills': [{'id': 'debug', 'name': 'Debugging', 'pack_id': 'engineering',
                        'description': 'Investigate a failing test', 'sha256': 'b' * 64}]}]}
        self.loaded = {'text': 'Read evidence before diagnosing a failure.',
                       'skills': self.catalog['packs'][0]['skills'], 'bytes': 43,
                       'sha256': hashlib.sha256(b'Read evidence before diagnosing a failure.').hexdigest(),
                       'manifest_sha256': self.catalog['manifest_sha256']}
        for target, value in [('skill_flow.catalog', self.catalog), ('skill_flow.load_selected', self.loaded)]:
            p = patch(target, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def test_exclusions_do_not_boost_unrelated_skills_in_the_shortlist(self):
        candidates = [
            {'id': 'a', 'name': 'Planning', 'description': 'Draft a proposal. Not for: Blender animation.'},
            {'id': 'b', 'name': 'Blender', 'description': 'Keyframe a camera.'},
        ]
        self.assertEqual(flow._shortlist('Blender animation', candidates)[0]['id'], 'b')

    def plan(self):
        return flow.recommend(self.root, 'openwhispr', 'Investigate a failing test', jev=False)

    def reviewed(self):
        plan = self.plan()
        return flow.review(self.root, 'openwhispr', plan['id'], ['debug'],
                           plan['manifest_sha256'], 'Lead', 'Read the instructions and checked their fit for this task.')

    def test_manual_mode_never_calls_jev(self):
        with patch('skill_flow.evaluate') as call:
            plan = self.plan()
        call.assert_not_called()
        self.assertEqual(plan['recommendation']['status'], 'manual')
        self.assertIsNone(plan['context'])

    def test_cli_preview_and_ordered_review_share_the_context_digest(self):
        import io
        import skill_cli
        plan = self.plan()
        options = ['--project', 'openwhispr', '--plan', plan['id'], '--skill', 'debug',
                   '--manifest', plan['manifest_sha256']]

        def invoke(action, extra, code):
            with patch('sys.stdout', new_callable=io.StringIO) as output:
                self.assertEqual(skill_cli.main(['--root', str(self.root), action, *options, *extra]), code)
            return json.loads(output.getvalue())

        preview = invoke('preview', [], 0)
        review = ['--reviewer', 'Lead', '--note', 'I checked the exact skill selection.', '--context']
        self.assertIn('changed', invoke('review', review + ['0' * 64], 1)['error'])
        self.assertIsNone(flow.get_plan(self.root, 'openwhispr', plan['id'])['review'])
        saved = invoke('review', review + [preview['sha256']], 0)
        self.assertEqual(saved['context']['text'], preview['text'])

    def test_full_plan_storage_rejects_before_billed_recommendation(self):
        self.plan()
        with patch('skill_flow.MAX_PLANS', 1), patch('skill_flow.evaluate') as provider:
            with self.assertRaisesRegex(ValueError, 'storage is full'):
                flow.recommend(self.root, 'openwhispr', 'Investigate a failing test', jev=True)
        provider.assert_not_called()

    def test_low_confidence_keeps_manual_selection_and_does_not_load(self):
        answer = {'status': 'ok', 'answers': {'skills_selection': {
            'type': 'choice', 'choice': 'engineering', 'confidence': .4}}, 'provider_calls': 1}
        with patch('skill_flow.evaluate', return_value=answer) as call:
            plan = flow.recommend(self.root, 'openwhispr', 'Investigate a failing test', jev=True)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(plan['recommendation']['status'], 'low_confidence')
        self.assertIsNone(plan['context'])

    def test_large_pack_and_catalog_obey_the_decision_builders_limit(self):
        packs = self.catalog['packs']
        oversized = dict(packs[0]['skills'][0], id='aaa', loadable=False)
        packs[0]['skills'].append(oversized)
        packs.append(dict(packs[0], id='aaa-pack', skills=[oversized]))
        for i in range(flow.MAX_CATALOGUE + 3):
            extra = {'id': 'aux' + str(i), 'name': 'Extra', 'description': 'Other task'}
            packs[0]['skills'].append(extra)
            packs.append(dict(extra, label='Unrelated', skills=[extra]))
        def decision(choice):
            return {'status': 'ok', 'answers': {'skills_selection': {
                'type': 'choice', 'choice': choice, 'confidence': .99}}}
        with patch('skill_flow.evaluate', side_effect=[decision('engineering'), decision('debug')]) as provider:
            plan = flow.recommend(self.root, 'openwhispr', 'Debug a failing test', jev=True)
        self.assertEqual(provider.call_count, 2)
        self.assertEqual(plan['recommendation']['skill_id'], 'debug')
        self.assertIsNone(plan['review'])
        for i, call in enumerate(provider.call_args_list):
            ids = [candidate['id'] for candidate in call.args[3]['catalogue']]
            self.assertEqual(len(ids), flow.MAX_CATALOGUE)
            self.assertNotIn('aaa' if i else 'aaa-pack', ids)
            self.assertEqual(plan['decisions'][i]['shortlist_ids'], ids)

    def test_oversized_second_stage_retains_first_receipt_and_manual_review(self):
        skills = self.catalog['packs'][0]['skills']
        skills[:] = [dict(skills[0], id=f'skill{i}', description='界' * 300) for i in range(flow.MAX_CATALOGUE)]
        receipt = {'status': 'ok', 'provider_calls': 1, 'answers': {'skills_selection': {
            'type': 'choice', 'choice': 'engineering', 'confidence': .99}}}
        with patch('skill_flow.evaluate', return_value=receipt) as provider:
            plan = flow.recommend(self.root, 'openwhispr', '界' * 3000, jev=True)
        provider.assert_called_once()
        self.assertEqual(plan['recommendation']['status'], 'invalid_request')
        self.assertEqual([d['provider_calls'] for d in plan['decisions']], [1, 0])
        self.assertEqual(plan['status'], 'proposed')
        self.assertIsNone(plan['context'])

    def test_exact_openwhispr_run_reference_in_separate_workspace(self):
        run = 'sample-run'
        home = self.root / 'home'
        path = home / 'openwhispr/.orchestration' / run / 'run.json'
        path.parent.mkdir(parents=True)
        with patch('skill_flow.Path.home', return_value=home):
            path.write_text(json.dumps({'run_id': run, 'project_id': 'other'}), encoding='utf-8')
            with self.assertRaises(ValueError):
                flow.recommend(self.root, 'openwhispr', 'Check test', run_id=run)
            path.write_text(json.dumps({'run_id': run, 'project_id': 'openwhispr'}), encoding='utf-8')
            plan = flow.recommend(self.root, 'openwhispr', 'Check test', run_id=run)
            self.assertEqual(plan['run_id'], run)
            duplicate = self.root / '.orchestration' / run / 'run.json'
            duplicate.parent.mkdir(parents=True)
            duplicate.write_bytes(path.read_bytes())
            with self.assertRaisesRegex(ValueError, 'one exact'):
                flow.recommend(self.root, 'openwhispr', 'Check test', run_id=run)

    def test_review_and_delivery_are_exact_and_project_scoped(self):
        plan = self.reviewed()
        context = flow.delivery(self.root, 'openwhispr', plan['id'])
        self.assertEqual(context['sha256'], self.loaded['sha256'])
        self.assertFalse(context['execution_requested'])
        self.assertEqual(context['plan_id'], plan['id'])
        with self.assertRaises(ValueError):
            flow.delivery(self.root, 'agent-orchestrator', plan['id'])

    def test_unreviewed_and_stale_plans_cannot_be_delivered(self):
        with self.assertRaises(ValueError):
            flow.delivery(self.root, 'openwhispr', self.plan()['id'])
        plan = self.reviewed()
        with patch('skill_flow.load_selected', side_effect=ValueError('Skill changed')):
            with self.assertRaises(ValueError):
                flow.delivery(self.root, 'openwhispr', plan['id'])

    def test_feedback_requires_accepted_answer_and_matching_delivery(self):
        plan = self.reviewed()
        context = flow.delivery(self.root, 'openwhispr', plan['id'])
        context['execution_requested'] = True
        store = TaskStore(self.root / 'runs/tasks')
        result = store.create(assignment_project_id='openwhispr', task='Diagnose a test', worker='claude')
        result.update(status='awaiting_review', execution_status='succeeded', finalized_at=timestamp(),
                      response='The observed exception was caused by the missing fixture.', skill_context=context)
        store.save(result['job_id'], result)
        with self.assertRaises(ValueError):
            flow.use_evidence(self.root, 'openwhispr', result['job_id'])
        result.update(status='accepted', review_status='accepted', review={
            'reviewer': 'Lead', 'note': 'Reproduced the missing fixture and verified the corrected result.',
            'reviewed_at': timestamp()})
        store.save(result['job_id'], result)
        evidence = flow.use_evidence(self.root, 'openwhispr', result['job_id'])
        with self.assertRaises(ValueError):
            flow.feedback(self.root, 'openwhispr', result['job_id'], 'helped', 'Lead',
                          'The evidence-first procedure identified the missing fixture.', '0' * 64,
                          evidence['context_sha256'])
        with patch('skill_flow._remember_feedback', return_value={'status': 'remembered', 'memory_id': 'example'}):
            saved = flow.feedback(self.root, 'openwhispr', result['job_id'], 'helped', 'Lead',
                                  'The evidence-first procedure identified the missing fixture.',
                                  evidence['source_sha256'], evidence['context_sha256'])
        self.assertEqual(saved['memory_outcome']['status'], 'remembered')
        self.assertEqual(flow.use_evidence(self.root, 'openwhispr', result['job_id'])['feedback']['rating'], 'helped')

    def test_invalid_input_does_not_create_plans(self):
        for task in ('', None, ['task'], 'x' * 4001):
            with self.assertRaises(ValueError):
                flow.recommend(self.root, 'openwhispr', task, jev=False)

    def test_repeated_execute_does_not_start_a_second_worker(self):
        plan = self.reviewed()
        self.addCleanup(lambda: flow._release(plan['id']))
        with patch('skill_flow.Thread') as thread:
            first = flow.execute(self.root, 'openwhispr', plan['id'], 'claude',
                                 expected_context_sha256=plan['context']['sha256'])
            second = flow.execute(self.root, 'openwhispr', plan['id'], 'claude')
        self.assertEqual(first['execution']['status'], 'starting')
        self.assertEqual(second['id'], first['id'])
        self.assertEqual(thread.call_count, 1)

    def test_saved_inflight_execution_is_uncertain_after_restart(self):
        plan = self.reviewed()
        plan['execution'] = {'status': 'running', 'worker': 'claude'}
        flow._save(self.root, plan)
        self.assertEqual(flow.get_plan(self.root, 'openwhispr', plan['id'])['execution']['status'], 'uncertain')
        summary = flow.plans(self.root, 'openwhispr')['plans'][0]
        self.assertEqual(summary['execution']['status'], 'uncertain')

    def test_full_canonical_answer_and_context_are_checked_before_acceptance(self):
        plan = self.reviewed()
        context = flow.delivery(self.root, 'openwhispr', plan['id'])
        context['execution_requested'] = True
        store = TaskStore(self.root / 'runs/tasks')
        result = store.create(assignment_project_id='openwhispr', task='Diagnose a test', worker='codex')
        answer = 'Long answer. ' * 2000 + 'Final limitation.'
        result.update(status='awaiting_review', execution_status='succeeded', finalized_at=timestamp(),
                      run_id='separate-run', response=answer, skill_context=context)
        store.save(result['job_id'], result)
        execution = {'status': 'finished', 'job_id': result['job_id'], 'run_id': result['run_id']}
        plan['execution'] = execution
        for fields in ({'response': answer[:12000]},
                       {'response_sha256': hashlib.sha256(answer.encode()).hexdigest()}):
            plan['execution'] = dict(execution, **fields)
            flow._save(self.root, plan)
            current = flow.dashboard_plan(self.root, 'openwhispr', plan['id'])
            self.assertEqual(current['execution']['response'], answer)
        for changes in ({'response': answer + 'changed'}, {'skill_context': dict(context, text='changed')}):
            store.save(result['job_id'], dict(result, **changes))
            current = flow.dashboard_plan(self.root, 'openwhispr', plan['id'])
            self.assertEqual(current['execution']['status'], 'uncertain')
            self.assertNotIn('response', current['execution'])
            with self.assertRaises(ValueError):
                flow.accept(self.root, 'openwhispr', plan['id'], 'Lead', 'I checked the entire answer.')
        store.save(result['job_id'], result)
        with patch('automatic_memory.record_accepted_outcome', return_value={'status': 'remembered'}) as remember:
            accepted = flow.accept(self.root, 'openwhispr', plan['id'], 'Lead', 'I checked the entire answer.')
        remember.assert_called_once()
        self.assertEqual(accepted['execution']['response'], answer)
        self.assertEqual(accepted['execution']['review_status'], 'accepted')
        self.assertEqual(accepted['execution']['closeout']['status'], 'not_requested')
        evidence = flow.use_evidence(self.root, 'openwhispr', result['job_id'])
        from brain_store import BrainStore
        saved = flow.feedback(self.root, 'openwhispr', result['job_id'], 'neutral', 'Lead',
                              'The full answer lacked independent verification.',
                              evidence['source_sha256'], evidence['context_sha256'])
        self.assertEqual(saved['closeout']['status'], 'not_requested')
        self.assertEqual(saved['memory_outcome']['status'], 'remembered')
        brain = BrainStore(self.root)
        source = brain.export('openwhispr')['memories'][0]['source']
        self.assertEqual(source['skill_context_sha256'], evidence['context_sha256'])
        path = store.directory(result['job_id']) / 'result.json'
        recorded = json.loads(path.read_text(encoding='utf-8'))
        recorded['skill_context']['text'] = 'A different set of instructions.'
        store.save(recorded['job_id'], recorded)
        self.assertFalse(brain.export('openwhispr')['memories'])
        with self.assertRaisesRegex(ValueError, 'delivery'):
            flow.use_evidence(self.root, 'openwhispr', result['job_id'])

    def test_hosted_closeout_preserves_held_status_without_copying_inbox(self):
        report = {'status': 'held', 'checks': [{'check': 'provider_family_coverage', 'status': 'held'}],
                  'relay_inbox': {'messages': ['Outside this plan']}}
        with patch('skill_flow._hosted_report', return_value=report):
            result = flow._close_hosted(self.root, 'skill-run', {})
        self.assertEqual(result, {'status': 'held', 'held_checks': ['provider_family_coverage']})
        with patch('skill_flow._hosted_report', side_effect=OSError()):
            self.assertEqual(flow._close_hosted(self.root, 'skill-run', {})['status'], 'held')

    def test_long_task_keeps_full_prompt_with_bounded_startup_query(self):
        task = ('Investigate a failing test. ' * 40).strip()
        plan = flow.recommend(self.root, 'openwhispr', task, jev=False)
        flow.review(self.root, 'openwhispr', plan['id'], ['debug'], plan['manifest_sha256'],
                    'Lead', 'Read the instructions and checked this longer task.')
        run = self.root / '.orchestration' / 'skill-task-fixture'
        (run / 'drafts').mkdir(parents=True)
        (run / 'run.json').write_text(json.dumps({'objective': task}), encoding='utf-8')
        with patch('skill_flow.Thread'):
            flow.execute(self.root, 'openwhispr', plan['id'], 'codex')
        self.addCleanup(lambda: flow._release(plan['id']))

        def dispatch(command, **kwargs):
            self.assertNotIn('timeout', kwargs)
            prompt = Path(command[command.index('--prompt-file') + 1]).read_text(encoding='utf-8')
            self.assertIn(task, prompt)
            self.assertEqual(command[command.index('--run') + 1], str(run))
            Path(command[command.index('--output') + 1]).write_text(json.dumps({
                'job_id': 'fixture-job', 'execution_status': 'succeeded',
                'review_status': 'pending', 'response': 'Evidence-first plan.'}), encoding='utf-8')
            return type('Completed', (), {'returncode': 0})()

        with patch('orchestration_lifecycle.start_run', return_value={'run': str(run)}) as startup, \
                patch('subprocess.run', side_effect=dispatch):
            flow._execute(self.root, 'openwhispr', plan['id'], 'codex')
        self.assertEqual(startup.call_args.kwargs['objective'], task)
        self.assertEqual(startup.call_args.kwargs['query'], task[:500])
        self.assertEqual(flow.get_plan(self.root, 'openwhispr', plan['id'])['execution']['status'], 'finished')


if __name__ == '__main__':
    unittest.main()
