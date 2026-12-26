"""Offline adaptive ranking and typed-link checks using isolated temporary SQLite stores."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import brain_cli
import jev_cli
from brain_links import create_reference
from brain_store import BrainStore
from brain_retrieval_metadata import public_retrieval
from memory_usage import contract_fields, recall_plan


class DirectRecallTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.brain = BrainStore(self.root)
        self.config = dict(status='ready', key_present=True, authorized_projects=['alpha'],
                           purposes=['memory_rank'], min_confidence=.8)
        self.offline = dict(status='error', reason='Synthetic response.', answers={}, provider_calls=1)
        config = patch('jev_openrouter.load_config', return_value=self.config)
        config.start()
        self.addCleanup(config.stop)
        provider = patch('jev_openrouter.evaluate', return_value=self.offline)
        self.provider = provider.start()
        self.addCleanup(provider.stop)
        self.seed = self.memory('Orchid buffer refresh', 'Review configs/reload.yml before restarting.')

    def memory(self, title, content='Reviewed synthetic evidence.', **kwargs):
        data = dict(project_id='alpha', kind='fact', title=title, content=content,
                    source={'type': 'user', 'note': 'Synthetic review record.'})
        data.update(kwargs)
        row = self.brain.propose(data)
        return self.brain.approve(row['id'], 'Tester', 'Reviewed this synthetic evidence.')['id']

    def search(self, query='orchid buffer refresh', **kwargs):
        return self.brain.search(query, 'alpha', **kwargs)

    def ids(self, result):
        return [row['id'] for row in result['results']]

    def test_unique_title_body_and_path_keep_order_and_record_zero_calls(self):
        self.memory('Orchid rotation')
        for query in ('Orchid buffer refresh', 'Where is orchid refresh', 'configs/reload.yml'):
            with self.subTest(query=query):
                result = self.search(query)
                self.assertEqual(self.ids(result)[0], self.seed)
                decision = result['retrieval']['jev']
                self.assertEqual(decision['status'], 'skipped')
                self.assertEqual(decision['ordering_policy'], 'local_direct')
                self.assertFalse(decision['fallback'])
                self.assertFalse(decision['applied'])
                self.assertEqual(public_retrieval(result['retrieval'])['jev']['provider_calls'], 0)
                with self.brain._connection() as con:
                    raw = con.execute('SELECT detail FROM retrieval_traces WHERE trace_id=?',
                                      (result['trace_id'],)).fetchone()[0]
                self.assertEqual(json.loads(raw)['jev'], decision)
        self.provider.assert_not_called()

    def test_forced_authorized_ranking_and_shape_and_disabled_scope(self):
        for options in ({'jev': True}, {'jev_shape': 'choice'}, {'strategy': 'graph'}):
            self.provider.reset_mock()
            self.search(**options)
            self.provider.assert_called_once()
        self.provider.reset_mock()
        self.assertNotIn('jev', self.search(jev=False)['retrieval'])
        self.config['authorized_projects'] = ['beta']
        for options in ({}, {'jev': True}):
            self.assertNotIn('jev', self.search(**options)['retrieval'])
        self.provider.assert_not_called()
        with self.assertRaises(ValueError):
            self.search(jev='false')

    def test_broad_weak_relationship_duplicate_and_incomplete_hits_keep_ranking(self):
        for query, options in [('orchid', {}), ('orchid zebra', {}), ('why orchid buffer refresh', {}),
                               ('orchid buffer refresh', {'max_chars': 256})]:
            self.provider.reset_mock()
            self.search(query, **options)
            self.provider.assert_called_once()
        self.memory('Duplicate evidence', 'Another orchid buffer refresh reference.')
        self.brain.relate(self.seed, self.memory('Auxiliary evidence'), 'supports', 'Tester')
        self.provider.reset_mock()
        result = self.search(limit=1)
        self.provider.assert_called_once()
        self.assertEqual(result['retrieval']['graph_added'], 0)
        self.assertEqual(self.search()['retrieval']['graph_added'], 0)

    def test_reviewed_contradiction_is_not_treated_as_clear(self):
        peer = self.memory('Unresolved issue')
        self.brain.relate(self.seed, peer, 'contradicts', 'Tester')
        result = self.search()
        self.provider.assert_called_once()
        self.assertEqual(result['retrieval']['contradiction_count'], 1)
        self.assertIn('Reviewed contradiction', result['context'])
        self.assertNotIn(peer, self.ids(result))

    def test_implicit_graph_is_typed_bounded_and_does_not_follow_second_hop(self):
        first, second = self.memory('Drain ledger'), self.memory('Retain ledger')
        generic, distant = self.memory('General notes'), self.memory('Archive schedule')
        self.brain.relate(self.seed, first, 'depends_on', 'Tester')
        self.brain.relate(second, self.seed, 'supports', 'Tester')
        self.brain.relate(self.seed, generic, 'related_to', 'Tester')
        self.brain.relate(first, distant, 'solves', 'Tester')
        result = self.search()
        self.assertEqual(self.ids(result)[0], self.seed)
        self.assertEqual(set(self.ids(result)[1:]), {first, second})
        self.assertEqual(result['retrieval']['graph_hops'], 1)
        self.assertEqual(result['retrieval']['graph_added'], 2)
        self.assertEqual(result['retrieval']['route'], 'graph')
        self.provider.assert_not_called()
        third = self.memory('Metadata checks')
        self.brain.relate(self.seed, third, 'solves', 'Tester')
        self.assertEqual(self.search()['retrieval']['graph_added'], 2)
        self.assertEqual(self.search(limit=2)['retrieval']['graph_added'], 1)
        for options in ({'hops': 0}, {'strategy': 'keyword'}, {'limit': 1}):
            self.assertEqual(self.ids(self.search(jev=False, **options)), [self.seed])
        self.assertIn(generic, self.ids(self.search(strategy='graph', jev=False)))
        self.assertIn(distant, self.ids(self.search(hops=2, jev=False)))

    def test_unavailable_or_out_of_scope_edges_cannot_enter_context(self):
        stale, moved, other = [self.memory(name) for name in ('Expired', 'Moved', 'Another user')]
        self.brain.relate(self.seed, stale, 'supports', 'Tester',
                          valid_from='2001-01-01T00:00:00Z', valid_to='2002-01-01T00:00:00Z')
        for peer in (moved, other):
            self.brain.relate(self.seed, peer, 'depends_on', 'Tester')
        with self.brain._connection() as con:
            con.execute("UPDATE memories SET project_id='beta' WHERE id=?", (moved,))
            con.execute("UPDATE memories SET user_id='other' WHERE id=?", (other,))
            con.commit()
        result = self.search(jev=False)
        self.assertEqual(self.ids(result), [self.seed])
        self.assertEqual(result['retrieval']['route'], 'keyword')
        self.assertEqual(result['retrieval']['graph_hops'], 0)
        self.assertEqual(result['results'][0]['related_ids'], [])

    def test_reviewed_reference_revalidates_origin_task(self):
        job = 'a' * 32
        path = self.root / 'runs/tasks' / job / 'result.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(job_id=job, assignment_project_id='origin',
            execution_status='succeeded', status='accepted', review_status='accepted',
            finalized_at='2026-09-01T00:00:00Z', response='Checked ledger.')))
        original = self.memory('Ledger proof', 'Origin evidence.', project_id='origin',
                               source={'type': 'task', 'job_id': job})
        linked = create_reference(self.brain, project_id='alpha', target_project_id='origin',
            target_id=original, actor='Tester', note='Reviewed and approved destination reuse.',
            memory_id=self.seed, relation='supports')['reference']['id']
        self.assertEqual(self.ids(self.search(jev=False)), [self.seed, linked])
        path.write_text('{}')
        result = self.search(jev=False)
        self.assertEqual(self.ids(result), [self.seed])
        self.assertNotIn('Origin evidence.', result['context'])

    def test_forced_ranking_revalidates_specific_edges_after_provider_work(self):
        peer = self.memory('Ledger proof')
        self.brain.relate(self.seed, peer, 'supports', 'Tester')
        self.brain.relate(self.seed, peer, 'related_to', 'Tester')

        def change_link(*args, **kwargs):
            with self.brain._connection() as con:
                con.execute("DELETE FROM relations WHERE relation='supports'")
                con.commit()
            return self.offline

        self.provider.side_effect = change_link
        result = self.search(jev=True)
        self.provider.assert_called_once()
        self.assertEqual(self.ids(result), [self.seed])
        self.assertEqual(result['results'][0]['related_ids'], [])
        self.assertNotIn(peer, result['context'])

    def test_cli_modes_and_explicit_comparison_contract(self):
        for cli, cmd, extra, count in ((brain_cli, 'search', [], 0), (brain_cli, 'search', ['--jev'], 1),
                (brain_cli, 'search', ['--no-jev'], 0), (jev_cli, 'recall', [], 1),
                (jev_cli, 'packet', ['--recipient', 'Reviewer'], 1)):
            self.provider.reset_mock()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['--root', str(self.root), cmd, 'Orchid buffer refresh',
                                           '--project', 'alpha', *extra]), 0)
            self.assertEqual(self.provider.call_count, count)
        args = argparse.Namespace(project='alpha', task='Orchid buffer refresh')
        original = contract_fields(recall_plan(args))
        args.memory_jev = True
        self.assertEqual(contract_fields(recall_plan(args)), dict(original, memory_jev=True))
        args.no_memory = True
        with self.assertRaises(ValueError):
            recall_plan(args)


if __name__ == '__main__':
    unittest.main()
