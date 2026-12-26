from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
from brain_candidates import propose


def item(n, title, body='', project='alpha'):
    return dict(id=str(n), project_id=project, kind='procedure', tags=['review'],
                title=title, content=body)


class CandidateTests(unittest.TestCase):
    def test_distinctive_shared_phrase_in_two_projects(self):
        rows=[item(1,'Verify the reviewed skill plan across both apps'),
              item(2,'The voice client can carry an explicit reviewed skill plan', project='beta')]
        self.assertEqual(len(list(propose(rows))),2)

    def test_duplicates_bounds_and_order(self):
        rows=[item(i,'QuartzSynchronizer shard retry policy','Avoid reordering shard probes')
              for i in range(4)]
        links=list(propose(rows,limit=2))
        self.assertEqual(links,list(propose(rows[::-1],limit=2)))
        self.assertEqual(len(links),8)
        for link in links:
            self.assertNotEqual(link['source_id'],link['target_id'])
            self.assertEqual(link['kind'],'duplicate')
            self.assertTrue(0<link['score']<=1)
            self.assertTrue(0<len(link['signals'])<=4)
        self.assertEqual(list(propose(rows,limit=0)),[])

    def test_common_boilerplate_is_not_a_connection(self):
        rows=[item(i,'Accepted review: Task', 'Review evidence: '+'test '*5000) for i in range(10)]
        self.assertEqual(list(propose(rows)),[])

    def test_rare_identifier_in_large_corpus(self):
        rows=[item(i,'Accepted review: task','Memory update') for i in range(300)]
        rows.extend([item(301,'QueueDrainJob timed out on midnight cutover'),
                     item(302,'queue_drain_job midnight cutover fix')])
        self.assertEqual({link['target_id'] for link in propose(rows)},{'301','302'})
