"""End-to-end evidence review against real scoped SQLite stores, without provider I/O."""
from pathlib import Path
import json
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
from brain_store import BrainStore
import brain_suggestions as links
from brain_discovery import due, sweep


class Suggestions(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.store = BrainStore(home.name)
        self.project = 'openwhispr'
        self.peer = 'agent-orchestrator'
        self.a = self.note('Check QuartzSynchronizer shard retry policy')
        self.b = self.note('QuartzSynchronizer shard retry policy fix')
        config = dict(status='ready',key_present=True,authorized_projects=[self.project],
                      purposes=['relations'],min_confidence=.8)
        self.enterContext(patch('jev_openrouter.load_config',return_value=config))
        self.enterContext(patch('jev_openrouter._post',side_effect=AssertionError('Unexpected call')))

    def note(self, title, project=None, user='local'):
        value = self.store.propose(dict(project_id=project or self.project,user_id=user,
            kind='procedure', title=title, content=title+' on grid reconnect.',
            source={'type':'user','note':'Synthetic fixture proof.'}))
        return self.store.approve(value['id'],'Test','Verified synthetic fixture.')

    def get(self):
        return links.suggestions(self.store,self.project)

    def first(self):
        links.scan(self.store,self.project)
        return self.get()['items'][0]

    def apply(self, item, **kw):
        return links.review(self.store,self.project,item['id'],accept=True,relation='supports',
            note='Both cover the same QuartzSynchronizer shard retry policy.',**kw)

    @staticmethod
    def provider(root,project,workflow,state,questions,**kw):
        return dict(status='ok',provider_calls=1,cost_usd=.00003,answers={
            key:dict(type='choice',choice='supports' if 'supports' in q['criteria'] else 'related_to',confidence=.95) for key,q in questions.items()})

    def test_scan_is_local_scoped_and_idempotent(self):
        self.note('QuartzSynchronizer shard retry policy secret',user='other')
        self.note('QuartzSynchronizer shard retry policy cross',self.peer)
        self.assertEqual(self.get()['items'],[])
        item=self.first()
        self.assertEqual(self.get()['scanned'],2)
        self.assertEqual(self.get()['pending'],1)
        self.assertEqual(self.store.graph(self.project)['relations'],[])
        self.assertEqual(links.scan(self.store,self.project)['added'],0)
        links.review(self.store,self.project,item['id'],accept=False)
        self.assertEqual(links.scan(self.store,self.project)['added'],0)
        self.assertFalse(self.get()['items'])

    def test_screen_then_direction_preserves_threshold_and_needs_review(self):
        item=self.first()
        with patch('jev_openrouter.evaluate',side_effect=self.provider) as p:
            screen=links.judge(self.store,self.project)
            self.assertEqual(screen['results'],{'screened':1})
            self.assertEqual(set(p.call_args.args[3]['allowed_relations']),{'related_to'})
            ranked=links.suggestions(self.store,self.project,category='jev')
            self.assertEqual(ranked['items'][0]['relation'],'related_to')
            detailed=links.judge(self.store,self.project,item['id'])
            self.assertEqual(detailed['results'],{'suggested':1})
            self.assertIn('depends_on',p.call_args.args[3]['allowed_relations'])
        self.assertEqual(self.store.graph(self.project)['relations'],[])

    def test_answer_is_advisory_and_manual_review_persists(self):
        item=self.first()
        with patch('jev_openrouter.evaluate',side_effect=self.provider) as p:
            result=links.judge(self.store,self.project,item['id'])
            self.assertEqual(result['results'],{'suggested':1})
            self.assertEqual(result['provider_calls'],1)
            self.assertEqual(links.judge(self.store,self.project)['checked'],0)
            p.assert_called_once()
        self.assertEqual(self.get()['items'][0]['relation'],'supports')
        self.assertEqual(len(self.store.graph(self.project)['relations']),0)
        self.apply(item)
        self.assertIn('QuartzSynchronizer',self.store.get(self.a['id'])['relations'][0]['evidence_note'])
        self.assertFalse(self.get()['items'])
        with self.assertRaises(ValueError):
            self.apply(item)
        self.store.forget(self.b['id'],'tester','Remove synthetic fixture.')
        with self.store._connection() as con:
            for table in ('brain_suggestions','brain_link_reviews'):
                self.assertEqual(con.execute('SELECT count(*) FROM '+table).fetchone()[0],0)

    def test_wrong_project_stale_and_forged_requests(self):
        item=self.first()
        with self.assertRaises(ValueError):
            links.review(self.store,self.peer,item['id'],accept=False)
        with self.assertRaises(ValueError):
            links.act(self.store,self.project,dict(action='accept',id=item['id'],target_id='other'))
        with self.store._write() as con:
            con.execute('UPDATE memories SET review_note=? WHERE id=?',('Revised evidence',self.a['id']))
        with self.assertRaises(ValueError):
            self.apply(item)
        self.assertFalse(self.get()['items'])

    def test_reverse_direction_is_explicit_and_local(self):
        item=self.first()
        with self.assertRaises(ValueError):
            self.apply(item, reverse='yes')
        self.apply(item,reverse=True)
        edge=self.store.graph(self.project)['relations'][0]
        self.assertEqual((edge['source_id'],edge['target_id']),(item['target_id'],item['source_id']))

    def test_cross_project_is_local_explicit_and_forget_safe(self):
        original=self.note('QuartzSynchronizer shard retry policy peer',self.peer)
        links.configure(self.store,self.project,True)
        self.first()
        self.assertFalse(any(i['cross_project'] for i in self.get()['items']))
        links.configure(self.store,self.peer,True)
        self.first()
        item=next(i for i in self.get()['items'] if i['cross_project'])
        with patch('jev_openrouter.evaluate') as p:
            with self.assertRaises(ValueError):
                links.judge(self.store,self.project,item['id'])
            p.assert_not_called()
        with self.assertRaises(ValueError):
            self.apply(item)
        with self.assertRaises(ValueError):
            self.apply(item,reuse=True,reverse=True)
        self.apply(item,reuse=True)
        self.assertEqual(len(self.store.graph(self.project)['relations']),1)
        reference=next(n for n in self.store.graph(self.project)['nodes'] if 'reference' in n)
        self.assertEqual(reference['reference']['memory_id'],original['id'])
        self.store.forget(original['id'],'Tester','Remove synthetic original.')
        self.assertFalse(self.store.graph(self.project)['relations'])
        self.assertFalse(any(i['cross_project'] for i in self.get()['items']))

    def test_background_sweep_discovers_new_saves_and_disables(self):
        self.assertEqual(due(self.store),[])
        links.configure(self.store,self.project,True)
        with patch('jev_openrouter.evaluate',side_effect=self.provider) as p:
            sweep(self.store.root,threading.Event())
            self.assertEqual(self.get()['scanned'],2)
            self.assertEqual(due(self.store),[])
            self.note('QuartzSynchronizer shard retry policy revision')
            self.assertEqual(due(self.store),[self.project])
            sweep(self.store.root,threading.Event())
            self.assertEqual(self.get()['scanned'],3)
            self.assertEqual(p.call_count,2)
            links.configure(self.store,self.project,False)
            self.note('QuartzSynchronizer shard retry policy change')
            self.assertEqual(due(self.store),[])

    def test_filter_before_pagination_and_reject_unknown_values(self):
        self.note('QuartzSynchronizer shard retry policy peer',self.peer)
        for name in (self.project,self.peer):
            links.configure(self.store,name,True)
        self.first()
        page = links.suggestions(self.store,self.project,category='cross',limit=1)
        self.assertGreater(page['total'],page['pending'])
        self.assertGreater(page['pending'],0)
        self.assertTrue(page['items'][0]['cross_project'])
        for args in ({'category':[]},{'category':'anything'},{'page':0},{'limit':0}):
            with self.assertRaises(ValueError):
                links.suggestions(self.store,self.project,**args)

    def test_forgetting_mid_judgment_drops_result(self):
        self.first()
        def removed(*args,**kw):
            self.store.forget(self.a['id'],'Tester','Remove this synthetic source while judging.')
            return self.provider(*args,**kw)
        with patch('jev_openrouter.evaluate',side_effect=removed):
            self.assertEqual(links.judge(self.store,self.project)['checked'],0)
        self.assertFalse(self.get()['items'])

    def test_interrupted_claim_releases_without_replaying_request(self):
        links.configure(self.store,self.project,True)
        self.first()
        with self.store._write() as con:
            con.execute("UPDATE brain_suggestions SET jev_status='checking',checked_at='2000-01-01'")
        self.assertEqual(due(self.store),[self.project])
        with patch('jev_openrouter.evaluate') as p:
            sweep(self.store.root,threading.Event())
            p.assert_not_called()
        self.assertEqual(self.get()['items'][0]['jev_status'],'interrupted')

    def test_none_and_uncertain_choices_do_not_add_edges(self):
        item=self.first()
        for choice,confidence,expected in [('none',.98,'none'),('supports',.6,'low_confidence')]:
            def decide(*args,**kw):
                result=self.provider(*args,**kw)
                for answer in result['answers'].values():
                    answer.update(choice=choice,confidence=confidence)
                return result
            with patch('jev_openrouter.evaluate',side_effect=decide):
                links.judge(self.store,self.project,item['id'])
            self.assertEqual(self.get()['items'][0]['jev_status'],expected)
        self.assertEqual(self.store.graph(self.project)['relations'],[])


if __name__=='__main__':
    unittest.main()
