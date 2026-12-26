"""Real temporary SQLite recalls, canonical task fixtures and loopback API checks."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import brain_usefulness as use
from brain_links import create_reference
from brain_store import BrainStore, now
from brain_usefulness_ui import SCRIPT
from brain_dashboard import PAGE, make_server
from coordinator_viewer import ViewerServer
import test_brain_dashboard as dashboard


class UsefulnessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.brain = BrainStore(self.root)
        guard = patch('jev_openrouter._post', side_effect=AssertionError('No provider calls'))
        guard.start()
        self.addCleanup(guard.stop)
        self.first = self.memory('Recovery guide')
        self.hit = self.search()
        self.trace = self.hit['trace_id']

    def memory(self, title, **fields):
        payload = dict(project_id='alpha', kind='fact', title=title,
                       content='Recovery checks for '+title, source={'type':'user', 'note':'Local test evidence'})
        payload.update(fields)
        row = self.brain.propose(payload)
        return self.brain.approve(row['id'], 'Tester', 'Verified the synthetic source and contents.')['id']

    def search(self, project='alpha', user='local'):
        return self.brain.search('recovery', project, user_id=user, strategy='keyword', jev=False)

    def rate(self, **changes):
        fields = dict(project_id='alpha', trace_id=self.trace, memory_id=self.first,
                      outcome='helped', note='Private note on an observed outcome.')
        fields.update(changes)
        return use.record(self.brain, **fields)

    def test_edits_keep_one_review_and_require_current_evidence(self):
        self.assertIsNone(use.summary(self.brain, 'alpha')['estimated_minutes'])
        initial = use.choices(self.brain, 'alpha', self.trace)['items'][0]
        saved = self.rate(expected_revision=initial['revision'], outcome='saved_time', minutes=7)
        self.assertTrue(saved['write_status']['committed'])
        self.assertEqual(use.summary(self.brain, 'alpha')['estimated_minutes'], 7)
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.rate(expected_revision=initial['revision'])
        self.rate(expected_revision=saved['revision'], outcome='prevented_mistake')
        data = use.summary(BrainStore(self.root, read_only=True), 'alpha')
        self.assertEqual((data['reviewed'],data['recall_reviews'],data['counts']['prevented_mistake']), (1,1,1))
        self.assertEqual((data['retained_recalls'], data['returned_items']), (1,1))
        self.assertIsNone(data['estimated_minutes'])
        self.assertNotIn('Private note', json.dumps(data))

    def test_only_actual_results_from_this_project_and_user(self):
        other = self.memory('Another recovery note')
        self.memory('Other project recovery', project_id='beta')
        self.memory('Other user recovery', user_id='other')
        for change in ({'memory_id':other}, {'trace_id':'x'}, {'project_id':'beta'},
                       {'trace_id':self.search('beta')['trace_id']},
                       {'trace_id':self.search(user='other')['trace_id']}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.rate(**change)
        self.rate()
        self.assertEqual(use.summary(self.brain, 'beta')['reviewed'], 0)
        self.assertEqual(use.summary(self.brain, 'alpha')['retained_recalls'], 1)
        with self.assertRaises(ValueError):
            use.choices(self.brain, 'beta', self.trace)

    def test_rejects_invalid_or_ambiguous_estimates_and_notes(self):
        for change in ({'minutes':1}, {'note':' '}, {'note':'x'*301}, {'note':'abc\x01'},
                       {'outcome':'unknown'}, *({'outcome':'saved_time','minutes':value}
                       for value in (None, True, 1.5, 0, 1441, '9'))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.rate(**change)
        self.assertEqual(use.summary(self.brain, 'alpha')['reviewed'], 0)

    def test_superseded_memory_is_excluded_from_counts_and_notes(self):
        self.rate()
        self.brain.supersede(self.first, self.memory('New procedure'), 'Tester', 'Replaced the old procedure.')
        self.assertEqual(use.choices(self.brain, 'alpha', self.trace)['items'], [])
        with self.assertRaises(ValueError):
            self.rate()
        totals = use.summary(self.brain, 'alpha')
        self.assertEqual((totals['reviewed'], totals['excluded']), (0, 1))

    def test_forget_removes_reviews_including_approved_destination_copies(self):
        self.rate()
        linked = create_reference(self.brain, project_id='beta', target_project_id='alpha',
            target_id=self.first, actor='Tester', note='Verified permission to reuse this single fact.')
        self.rate(project_id='beta', trace_id=self.search('beta')['trace_id'],
                  memory_id=linked['reference']['id'])
        self.brain.forget(self.first, 'Tester', 'Remove the original and derived evidence.')
        with self.brain._connection() as con:
            self.assertEqual(con.execute('SELECT count(*) FROM recall_usefulness').fetchone()[0], 0)
        self.assertNotIn(b'Private note', self.brain.db.read_bytes())
        with self.assertRaises(ValueError):
            self.rate()

    def test_trace_pruning_and_bounded_sample_never_suggest_complete_coverage(self):
        self.brain.limits['max_traces']=2
        self.rate()
        self.rate(trace_id=self.search()['trace_id'],outcome='harmed')
        self.rate(trace_id=self.search()['trace_id'],outcome='irrelevant')
        self.assertEqual(use.summary(self.brain, 'alpha')['reviewed'], 2)
        with patch.object(use, 'SAMPLE', 1):
            result = use.summary(self.brain, 'alpha')
        self.assertTrue(result['truncated'])
        self.assertEqual(result['reviewed'], 1)
        with self.assertRaises(ValueError):
            self.rate()

    def task(self, hit):
        # Only the first item survived fitting the worker transport.
        job_id = 'c'*32
        path = self.root/'runs/tasks'/job_id/'result.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        header, first, *_ = hit['context'].split('\n')
        content = header+'\n'+first+'\n'
        context = dict(project_id='alpha',user_id='local',ids=[hit['results'][0]['id']],
                       trace_id=hit['trace_id'], execution_requested=True, context=content,
                       sha256=hashlib.sha256(content.encode()).hexdigest())
        result = dict(job_id=job_id, assignment_project_id='alpha', response='Observed answer',
                      execution_status='succeeded', status='accepted', review_status='accepted',
                      review={'reviewer':'Tester', 'note':'Checked the answer against the current evidence.'},
                      finalized_at=now(), memory_context=context)
        path.write_text(json.dumps(result),encoding='utf-8')
        return path, result

    def test_task_verifies_delivered_subset_and_changed_answer(self):
        self.memory('Second recovery')
        hit = self.search()
        path, result = self.task(hit)
        first, omitted = [item['id'] for item in hit['results']]
        args = dict(trace_id=hit['trace_id'],job_id=result['job_id'])
        choices = use.choices(self.brain, 'alpha', **args)
        self.assertEqual([item['memory_id'] for item in choices['items']], [first])
        with self.assertRaises(ValueError):
            self.rate(memory_id=omitted, **args)
        self.rate(memory_id=first, **args)
        self.assertEqual(use.summary(self.brain, 'alpha')['task_reviews'], 1)
        result['response'] = 'Edited after the review'
        path.write_text(json.dumps(result),encoding='utf-8')
        self.assertEqual(use.summary(self.brain, 'alpha')['excluded'], 1)
        self.assertEqual(use.choices(self.brain, 'alpha', **args)['items'], [])
        with self.assertRaises(ValueError):
            self.rate(memory_id=first, **args)

    def test_rejects_unverified_task_or_context_even_with_matching_trace_id(self):
        path, result = self.task(self.hit)
        for change in ({'status':'held'}, {'assignment_project_id':'beta'},
                       {'memory_context':dict(result['memory_context'],execution_requested=False)},
                       {'memory_context':dict(result['memory_context'],sha256='a'*64)},
                       {'memory_context':dict(result['memory_context'],user_id='other')},
                       {'memory_context':dict(result['memory_context'],trace_id='a'*32)},
                       {'memory_context':dict(result['memory_context'],context='Missing',
                                              sha256=hashlib.sha256(b'Missing').hexdigest())}):
            path.write_text(json.dumps(dict(result,**change)),encoding='utf-8')
            with self.subTest(fields=list(change)), self.assertRaises(ValueError):
                self.rate(job_id=result['job_id'])

    def test_source_task_change_blocks_reviews_and_removes_aggregated_help(self):
        path, result = self.task(self.hit)
        item = self.memory('Task recovery',source={'type':'task','job_id':result['job_id']})
        trace = self.search()['trace_id']
        self.rate(memory_id=item,trace_id=trace)
        path.unlink()
        with self.assertRaises(ValueError):
            self.rate(memory_id=item,trace_id=trace)
        self.assertEqual(use.summary(self.brain,'alpha')['reviewed'],0)

    def test_gated_loopback_search_and_review(self):
        self.exercise_loopback(make_server(self.root))

    def test_shared_viewer_exposes_search_and_review(self):
        self.exercise_loopback(ViewerServer(self.root))

    def exercise_loopback(self, server):
        self.server=server
        self.thread=Thread(target=self.server.serve_forever,kwargs={'poll_interval':.02},daemon=True)
        self.thread.start()
        self.addCleanup(dashboard.DashboardTests.stop,self)
        request=lambda *args,**kwargs:dashboard.DashboardTests.request(self,*args,**kwargs)
        base='/api/usefulness'
        status,_,search=request('POST','/api/search',data={'project_id':'alpha','query':'recovery',
                                                       'strategy':'keyword','jev':False})
        self.assertEqual(status,200,search)
        path=base+'?project_id=alpha&trace_id='+search['trace_id']
        self.assertEqual(request(path=path,authorized=False)[0],403)
        self.assertEqual(request(path=path+'&project_id=beta')[0],400)
        status,_,options=request(path=path)
        self.assertEqual(status,200,options)
        body=dict(project_id='alpha',trace_id=search['trace_id'],memory_id=self.first,
                  expected_revision=options['items'][0]['revision'],outcome='saved_time',
                  minutes=12,note='Saved a second lookup.')
        self.assertEqual(request('POST',base,data=body,origin=False)[0],403)
        self.assertEqual(request('POST',base,data=dict(body,user_id='other'))[0],400)
        self.assertEqual(request('POST',base,data=dict(body,raw_query='x'))[0],400)
        self.assertEqual(request('POST',base,data=body)[0],200)
        self.assertEqual(request('POST',base,data=body)[0],400)
        self.assertEqual(request(path=base+'?project_id=alpha')[2]['estimated_minutes'],12)

    @unittest.skipUnless(shutil.which('node'),'Node is required to exercise the review controls.')
    def test_dashboard_form_saves_a_selected_result_and_revises_without_stale_minutes(self):
        self.assertIn('recallReviewPanel(state.searchResults)', PAGE)
        self.assertIn('recallReviewPanel(evidence.memory,evidence)', PAGE)
        self.assertIn(SCRIPT,PAGE)
        exercise = r"""
const assert = require('assert/strict');
const state={project:'alpha'}, date=String, document={querySelectorAll:()=>[]};
function el(tag,className,textContent){
  return {tag,className,textContent,dataset:{},isConnected:true,children:[],handlers:{},
    setAttribute(){}, addEventListener(name,fn){this.handlers[name]=fn;},
    append(...kids){for(const kid of kids){
      this.children.push(kid);kid.parentElement=this;
      if(tag==='select'&&this.children.length===1)this.value=kid.value;
    }},
    replaceChildren(...kids){this.children=[];this.append(...kids);}
  };
}
const items=[{memory_id:'first',title:'First result',revision:'one'},
             {memory_id:'second',title:'<second result>',revision:'two'}];
const writes=[];
async function api(path,body){
  if(!body){assert.match(path,/trace_id=trace/);return {items};}
  writes.push(body);
  return {review:{...body,reviewed_at:'now'},revision:'updated'};
}
(async()=>{
  const panel=recallReviewPanel({trace_id:'trace',results:[{id:'first'},{id:'second'}]});
  panel.open=true;await panel.handlers.toggle();
  const form=panel.children[1].children.find(child=>child.tag==='form');
  const [memory,outcome,minutes,note]=form.children[0].children.map(field=>field.children[0]);
  memory.value='second';memory.handlers.change();
  assert.equal(minutes.required,false);
  outcome.value='saved_time';outcome.handlers.change();
  assert.equal(minutes.required,true);
  minutes.value='8';note.value='It saved a second lookup.';
  const submit=()=>form.handlers.submit({preventDefault(){}});
  await submit();
  assert.deepEqual(writes[0],{project_id:'alpha',trace_id:'trace',job_id:null,memory_id:'second',
     expected_revision:'two',minutes:8,outcome:'saved_time',note:note.value});
  outcome.value='helped';outcome.handlers.change();
  assert.equal(minutes.disabled,true);
  await submit();
  assert.equal(writes[1].expected_revision,'updated');
  assert.equal(writes[1].minutes,null);
  state.project='beta';await submit();assert.equal(writes.length,2);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        result=subprocess.run(['node'],input=SCRIPT+exercise,encoding='utf-8',capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)


if __name__=='__main__':
    unittest.main()
