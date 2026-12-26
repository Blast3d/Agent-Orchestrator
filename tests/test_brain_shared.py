"""Shared Brain guidance keeps ordinary projects and source reviews isolated."""

import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from brain_links import create_reference
from brain_shared import SHARED_CONTEXT_CHARS, SHARED_PROJECTS, recall_shared
from brain_store import BrainStore


class SharedBrainTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.brain = BrainStore(self.root)

    def propose(self, project_id, **updates):
        return self.brain.propose({
            'project_id': project_id,
            'kind': 'procedure',
            'title': 'Calibrate rendering',
            'content': 'Check the reference render before accepting asset work.',
            'source': {'type': 'user', 'note': 'Source note stays outside the shared packet.'},
            **updates,
        })

    def approve(self, item):
        return self.brain.approve(item['id'], 'Reviewer', 'Reviewed the scoped synthetic guidance.')

    def test_only_direct_shared_items_in_the_callers_user_scope_are_returned(self):
        workflow = self.approve(self.propose('universal-workflows'))
        routing = self.approve(self.propose('universal-routing'))
        private = self.approve(self.propose('another-private-project'))
        own = self.approve(self.propose('ordinary-project'))
        self.approve(self.propose('universal-routing', user_id='another-user'))
        create_reference(
            self.brain,
            project_id='universal-routing',
            target_project_id='another-private-project',
            target_id=private['id'],
            actor='Reviewer',
            note='Limit this referenced memory to its explicit destination project.',
        )
        with patch('brain_links.current_reference', side_effect=AssertionError('Origin scope opened')):
            result = recall_shared(self.brain, 'calibrate rendering', 'ordinary-project')
        self.assertEqual(
            [(row['project_id'], row['id']) for row in result['results']],
            [('universal-workflows', workflow['id']), ('universal-routing', routing['id'])],
        )
        self.assertNotIn(private['id'], result['context'])
        self.assertNotIn(own['id'], result['context'])
        self.assertNotIn('Source note stays', result['context'])
        exact = self.brain.search('calibrate rendering', 'ordinary-project', jev=False)
        self.assertEqual([row['id'] for row in exact['results']], [own['id']])

    def test_pending_superseded_and_expired_guidance_never_enters_context(self):
        shared = 'universal-workflows'
        prior = self.approve(self.propose(shared, title='Calibrate rendering old rule'))
        active = self.approve(self.propose(shared, title='Calibrate rendering new rule'))
        self.brain.supersede(prior['id'], active['id'], 'Reviewer', 'Updated the synthetic rule.')
        self.propose(shared, title='Calibrate rendering pending candidate')
        self.approve(self.propose(
            shared,
            title='Calibrate rendering expired rule',
            valid_from='2020-01-01T00:00:00Z',
            valid_to='2020-02-01T00:00:00Z',
        ))
        result = recall_shared(self.brain, 'calibrate rendering', 'ordinary-project')
        self.assertEqual([row['id'] for row in result['results']], [active['id']])

    def test_reviewed_task_backing_is_revalidated(self):
        job_id = 'a' * 32
        project_id = 'universal-routing'
        source = self.root / 'runs' / 'tasks' / job_id / 'result.json'
        source.parent.mkdir(parents=True)
        canonical = {
            'job_id': job_id,
            'assignment_project_id': project_id,
            'response': 'Verified fixture result.',
            'execution_status': 'succeeded',
            'status': 'accepted',
            'review_status': 'accepted',
            'finalized_at': '2026-12-01T00:00:00Z',
        }
        source.write_text(json.dumps(canonical), encoding='utf-8')
        item = self.approve(self.propose(project_id, source={'type': 'task', 'job_id': job_id}))
        result = recall_shared(self.brain, 'calibrate rendering', 'ordinary-project')
        self.assertEqual([row['id'] for row in result['results']], [item['id']])
        canonical['response'] = 'Source evidence was replaced.'
        source.write_text(json.dumps(canonical), encoding='utf-8')
        self.assertEqual(
            recall_shared(self.brain, 'calibrate rendering', 'ordinary-project'),
            {'results': [], 'context': ''},
        )

    def test_shared_lookups_do_not_recurse_or_request_provider_calls(self):
        self.approve(self.propose('universal-workflows'))
        with (
            patch('brain_semantic.semantic_candidates', side_effect=AssertionError('Unexpected semantic call')),
            patch('brain_jev.maybe_rank', side_effect=AssertionError('Unexpected provider call')),
        ):
            self.assertTrue(recall_shared(self.brain, 'calibrate rendering', 'ordinary-project')['results'])
            self.assertEqual(
                recall_shared(self.brain, 'calibrate rendering', 'universal-routing'),
                {'results': [], 'context': ''},
            )
            self.assertEqual(
                recall_shared(self.brain, 'paragraph kerning', 'ordinary-project'),
                {'results': [], 'context': ''},
            )
            self.assertEqual(self.brain.snapshot('universal-workflows')['traces'], [])

    def test_count_and_serialized_context_respect_the_bounds(self):
        for project_id in SHARED_PROJECTS:
            for number in range(3):
                self.approve(self.propose(
                    project_id,
                    title=f'Calibrate rendering guide {number}',
                    content='Checked reference renders. ' * 95,
                ))
        result = recall_shared(self.brain, 'calibrate rendering', 'ordinary-project')
        self.assertEqual(len(result['results']), 4)
        self.assertLessEqual(len(result['context']), SHARED_CONTEXT_CHARS)
        self.assertEqual([json.loads(line) for line in result['context'].splitlines()[1:]], result['results'])
        self.assertTrue(all(row['truncated'] and row['content'].endswith('\u2026') for row in result['results']))

    def test_unavailable_library_returns_empty_without_a_wider_lookup(self):
        with (
            patch.object(self.brain, '_connection', side_effect=sqlite3.OperationalError('locked')),
            patch.object(self.brain, 'search', side_effect=AssertionError('Unexpected fallback search')),
        ):
            self.assertEqual(
                recall_shared(self.brain, 'calibrate rendering', 'ordinary-project'),
                {'results': [], 'context': ''},
            )


if __name__ == '__main__':
    unittest.main()
