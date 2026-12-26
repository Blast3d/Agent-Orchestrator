"""Local retrieval regression set. Positive and negative cases share vocabulary."""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'app'))
from brain_candidates import propose
from brain_suggestions import _evidence, _possible_conflict


class LinkCases(unittest.TestCase):
    def test_positive_pairs_rank_ahead_of_topic_decoys(self):
        cases = json.loads((HERE/'fixtures/brain_link_cases.json').read_bytes())
        records = []
        for i,case in enumerate(cases):
            for role in ('anchor','positive','decoy'):
                other = case['cross'] and role!='anchor'
                records.append(dict(case[role],id=f'{i}-{role}',project_id='B' if other else 'A',
                                    kind='procedure',tags=['review']))
        links = list(propose(records))
        for i,case in enumerate(cases):
            with self.subTest(case=case['anchor']['title']):
                matches=[p['target_id'] for p in links if p['source_id']==f'{i}-anchor']
                self.assertEqual(matches[:1],[f'{i}-positive'])
                self.assertNotIn(f'{i}-decoy', matches)
                if case['relation']=='contradicts':
                    self.assertTrue(_possible_conflict(*[' '.join(case[key].values())
                                                      for key in ('anchor','positive')]))

    def test_ignore_review_footers(self):
        self.assertEqual(_evidence('Task: shared\nReview evidence: unique\nCompact review evidence; repeated\n'
                                   'Performance timing duration usage (cost)'), 'unique\n')
        self.assertEqual(_evidence('Dated implementation snapshot for this run. Payroll.'
                                   'Lead accepted final scoped evidence; common template'), 'Payroll.')
        self.assertFalse(_possible_conflict('It never polls a service', 'Service deployed.'))
