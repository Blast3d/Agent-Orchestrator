"""Exercise reviewed routing outcomes against an isolated Brain database."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from brain_store import BrainStore
from routing_outcomes import observation_for_task, record_completed_run, summary
from task_index import project_task_index
from task_store import write_json


class RoutingOutcomeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.brain = BrainStore(self.root)
        self.sequence = 0

    def closed_run(self, name, project, decisions):
        # Put every run in a different workspace to check external run resolution.
        run_dir = self.root / 'workspaces' / project / '.orchestration' / name
        run_dir.mkdir(parents=True)
        stamp = '2026-11-20T00:00:00Z'
        write_json(run_dir / 'run.json', {
            'schema_version': 1,
            'run_id': name,
            'project_id': project,
            'status': 'completed',
            'completed_utc': stamp,
        })
        checks = [
            {'check': label, 'status': 'passed'}
            for label in ('startup_context', 'provider_family_coverage', 'final_evidence')
        ]
        observations = []
        for decision in decisions:
            self.sequence += 1
            job_id = f'{self.sequence:032x}'
            directory = self.root / 'runs/tasks' / job_id
            directory.mkdir(parents=True)
            canonical = {
                'job_id': job_id,
                'run_id': name,
                'orchestration_startup': {'run_id': name, 'run_path': str(run_dir)},
                'assignment_project_id': project,
                'status': decision,
                'review_status': decision,
                'execution_status': 'succeeded',
                'review': {'reviewer': 'Test lead', 'note': 'Review contained a private note'},
                'started_at': stamp,
                'finalized_at': stamp,
                'worker': 'gemini',
                'model': 'gemini-4-neon-xhigh',
                'model_evidence': {'status': 'observed', 'reported': 'gemini-4-neon-xhigh'},
                'response': 'A private project answer',
            }
            write_json(directory / 'result.json', canonical)
            write_json(directory / 'record.json', project_task_index(canonical))
            detail = {'decision': decision}
            if decision == 'accepted':
                memory = self.brain.propose({
                    'project_id': project,
                    'kind': 'fact',
                    'title': 'Fixture outcome',
                    'content': 'Canonical review supplied this project result.',
                    'source': {'type': 'task', 'job_id': job_id},
                })
                self.brain.approve(memory['id'], 'Test lead', 'Reviewed the fixture canonical outcome.')
                detail['memory_ids'] = [memory['id']]
            checks.append({'check': 'task:' + job_id, 'status': 'passed', 'detail': detail})
            observations.append({
                'job_id': job_id,
                'family': 'Google',
                'model': 'gemini-4-neon-xhigh',
                'worker': 'gemini',
                'decision': decision,
            })
        write_json(run_dir / 'closeout.json', {
            'schema_version': 1,
            'run_id': name,
            'project_id': project,
            'status': 'completed',
            'checked_at': stamp,
            'checks': checks,
        })
        return run_dir, observations

    def test_task_volume_does_not_outvote_distinct_runs(self):
        for name, decisions in (
            ('a', ['accepted'] * 6),
            ('b', ['rejected']),
            ('c', ['accepted', 'rejected']),
        ):
            run, observations = self.closed_run(name, name, decisions)
            receipt = record_completed_run(self.root, run, name, 'research', observations)
            self.assertEqual(receipt['stored'], len(decisions))
            record_completed_run(self.root, run, name, 'research', observations)
        output = summary(self.root, 'research')
        google = output['families']['Google']
        self.assertEqual((google['accepted'], google['rejected'], google['runs']), (7, 2, 3))
        self.assertEqual(google['quality'], .5)
        model = google['models']['gemini-4-neon-xhigh']
        self.assertEqual((model['quality'], model['worker']), (.5, 'gemini'))
        self.assertIsNone(summary(self.root, 'visual')['families']['Google']['quality'])
        self.assertNotIn('private', json.dumps(output))

    def test_unverified_closeout_or_identity_cannot_enter_learning(self):
        run, observations = self.closed_run('a', 'alpha', ['accepted'])
        false_attribution = dict(observations[0], family='xAI', worker='grok')
        receipt = record_completed_run(self.root, run, 'alpha', 'coding', [false_attribution])
        self.assertEqual(receipt['stored'], 0)
        result_path = self.root / 'runs/tasks' / observations[0]['job_id'] / 'result.json'
        result = json.loads(result_path.read_text())
        write_json(result_path, dict(result, synthetic_input=True))
        receipt = record_completed_run(self.root, run, 'alpha', 'coding', observations)
        self.assertEqual(receipt['stored'], 0)
        closeout = run / 'closeout.json'
        write_json(closeout, dict(json.loads(closeout.read_text()), status='held'))
        with self.assertRaisesRegex(ValueError, 'current verified run closeout'):
            record_completed_run(self.root, run, 'alpha', 'coding', observations)

    def test_many_runs_in_one_project_stay_neutral_across_projects(self):
        for name in ('a', 'b', 'c'):
            run, observations = self.closed_run(name, 'alpha', ['accepted'])
            record_completed_run(self.root, run, 'alpha', 'research', observations)
        google = summary(self.root, 'research')['families']['Google']
        self.assertEqual((google['runs'], google['projects']), (3, 1))
        self.assertIsNone(google['quality'])

    def test_retracted_evidence_stops_counting(self):
        run, observations = self.closed_run('a', 'alpha', ['accepted', 'accepted', 'rejected'])
        record_completed_run(self.root, run, 'alpha', 'research', observations)
        self.assertEqual(summary(self.root, 'research')['families']['Google']['accepted'], 2)
        memory = self.brain.list_memories('alpha', status='active')[0]
        self.brain.forget(memory['id'], 'Test lead', 'Retracted this fixture memory.')
        google = summary(self.root, 'research')['families']['Google']
        self.assertEqual(google['accepted'], 1)
        self.assertIsNone(google['quality'])
        closeout = run / 'closeout.json'
        write_json(closeout, dict(json.loads(closeout.read_text()), status='held'))
        google = summary(self.root, 'research')['families']['Google']
        self.assertEqual(google['runs'], 0)

    def test_altered_canonical_result_stops_counting(self):
        run, observations = self.closed_run('a', 'alpha', ['rejected'])
        record_completed_run(self.root, run, 'alpha', 'research', observations)
        self.assertEqual(summary(self.root, 'research')['families']['Google']['rejected'], 1)
        result_path = self.root / 'runs/tasks' / observations[0]['job_id'] / 'result.json'
        result = json.loads(result_path.read_text())
        write_json(result_path, dict(result, response='Changed review evidence'))
        self.assertEqual(summary(self.root, 'research')['families']['Google']['rejected'], 0)

    def test_distinguishes_verified_primary_from_auxiliary_usage_and_ambiguous_metering(self):
        run, observations = self.closed_run('a', 'alpha', ['accepted'])
        result_path = self.root / 'runs/tasks' / observations[0]['job_id'] / 'result.json'
        task = json.loads(result_path.read_text())
        model = task['model']
        usage = {model: {}, 'gemini-3.8-flash-high': {}}
        self.assertEqual(observation_for_task(dict(task, modelUsage=usage), run, 'alpha'), observations[0])
        self.assertIsNone(observation_for_task(dict(task, model=None, modelUsage=usage,
            model_evidence={'status': 'metered', 'metered_models': list(usage)}), run, 'alpha'))
        self.assertEqual(observation_for_task(dict(task, model=None, modelUsage={model: {}},
            model_evidence={'status': 'metered', 'metered_models': [model]}), run, 'alpha'), observations[0])
        self.assertIsNone(observation_for_task(
            dict(task, model=None, model_evidence={'status': 'configured_only'}), run, 'alpha'))
        self.assertIsNone(observation_for_task(dict(task, review_status='pending'), run, 'alpha'))


if __name__ == '__main__':
    unittest.main()
