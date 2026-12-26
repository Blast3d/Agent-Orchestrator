from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))


class LoadedTagFilterTests(unittest.TestCase):
    def test_tag_all_any_status_and_empty_selection(self):
        from brain_feature_ui import SCRIPT
        scenario = r'''
const assert=require('node:assert/strict');
const rows=[{id:'a',status:'active',tags:['Road','Survey']},{id:'b',status:'active',tags:['road']},{id:'c',status:'pending',tags:['Survey']}];
const ids=(status,tags,mode)=>filterLoadedLibrary(rows,status,tags,mode).map(row=>row.id);
assert.deepEqual(ids('active',['road','survey'],'all'),['a']);
assert.deepEqual(ids('active',['road','survey'],'any'),['a','b']);
assert.deepEqual(ids('pending',['survey'],'all'),['c']);
assert.deepEqual(ids('all',[],'all'),['a','b','c']);
assert.deepEqual(ids('active',['missing'],'any'),[]);
'''
        result = subprocess.run(['node', '-e', SCRIPT+'\n'+scenario], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


class MemorySearchTests(unittest.TestCase):
    def test_search_settings_and_late_results_are_scoped(self):
        from brain_dashboard import PAGE
        search = PAGE[PAGE.index('function searchForm(){'):PAGE.index('function searchPanel(){')]
        scenario = r'''
const assert = require('node:assert/strict');
const state = {project:'alpha',query:'',snapshot:{traces:[]},jevRanking:false};
let renders=0, release;
const requests=[], SEARCH_TIMEOUT_MS=70000;
function api(path, body) {
  requests.push({path,body});
  return new Promise(resolve=>{release=resolve;});
}
function el(tag,cls,textContent) {
  return {tag, cls, textContent, isConnected:true, children:[], attrs:{}, handlers:{},
    append(...nodes){this.children.push(...nodes);},
    addEventListener(name,fn){this.handlers[name]=fn;},
    setAttribute(name,value){this.attrs[name]=value;},
    removeAttribute(name){delete this.attrs[name];}};
}
function button(title,click,cls){return {...el('button',cls,title),click};}
const document={createTextNode:text=>({text})}, $=()=>({focus(){}});
function render(){renders++;}
function notice(text){assert.equal(text,'');}
const event={preventDefault(){}};
(async()=>{
  const form=searchForm(), [box,toggle,submit,options]=form.children;
  assert.equal(options.hidden,true);
  toggle.click();
  assert.equal(toggle.attrs['aria-expanded'],'true');
  const [method,depth,jev]=options.children.map(label=>label.children[0]);
  assert.equal(jev.checked,false);
  method.value='keyword';method.handlers.change();
  depth.value='compact';depth.handlers.change();
  box.children[0].value='  startup  ';
  const first=form.handlers.submit(event);
  const duplicate=form.handlers.submit(event);
  assert.equal(submit.disabled,true);
  assert.deepEqual(requests,[{path:'/api/search',body:{
    query:'startup',project_id:'alpha',strategy:'keyword',depth:'compact',jev:false}}]);
  await duplicate;
  state.project='beta';
  release({trace_id:'alpha-only',results:[{id:'old'}]});await first;
  assert.equal(renders,0);assert.equal(state.searchResults,undefined);
  assert.deepEqual(state.snapshot.traces,[]);
  assert.equal(submit.disabled,false);
  const next=searchForm();
  next.children[0].children[0].value='startup';
  const fresh=next.handlers.submit(event);
  release({trace_id:'current',results:[{id:'beta-only'}]});await fresh;
  assert.equal(renders,1);
  assert.deepEqual(state.snapshot.traces[0].memory_ids,['beta-only']);
  const obsolete=next.handlers.submit(event);
  next.isConnected=false;
  release({trace_id:'detached',results:[]});await obsolete;
  assert.equal(renders,1);assert.equal(state.searchResults.trace_id,'current');
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
        result = subprocess.run(['node'], input=search+'\n'+scenario, encoding='utf-8',
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__': unittest.main()
