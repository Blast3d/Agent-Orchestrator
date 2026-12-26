// Offline integration using the real dashboard JS and styles with intercepted HTTP fixtures.
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const path = require('node:path');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const repo = path.resolve(__dirname, '..');
const pageTemplate = spawnSync('python', ['-c', String.raw`
import sys
sys.path.insert(0, 'app')
sys.stdout.reconfigure(encoding='utf-8')
import brain_dashboard as dashboard
page = dashboard.PAGE
for key in ('RETRIEVAL_SCRIPT', 'PERFORMANCE_SCRIPT', 'GRAPH_SCRIPT', 'GRAPH_PANEL_SCRIPT'):
    page = page.replace('__'+key+'__', getattr(dashboard,key))
print(page.replace('__NONCE__','fixture').replace('__TOKEN__','offline').replace('__WORKSPACE_LEAD__','Local test'))
`], {cwd:repo, encoding:'utf8'});
if(pageTemplate.status)throw Error(pageTemplate.stderr);
const example = {id:'first',source_id:'c',source_title:'Microphone discovery on startup',
  source_excerpt:'Wait for the selected microphone to be present before beginning capture.',
  target_id:'a',target_project_id:'agent-orchestrator',target_title:'Retry while the audio input is unavailable',
  target_excerpt:'Retry briefly when a USB device connects during launch.',
  score:.75,signals:['Shared microphone terms','Same project'],kind:'candidate',relation:'related_to',
  cross_project:false,jev_status:'local',confidence:null};
const foreign = {...example,id:'second',target_project_id:'openwhispr',cross_project:true,target_id:'other',
  target_title:'Device warmup <img src=x onerror=alert(1)>',signals:['Shared USB device terms']};
const stale = {...example,id:'third',kind:'stale',target_title:'',target_id:null,target_excerpt:'',signals:['Old configuration']};
const posts = [], errors = [];
let items = [example,foreign,stale], enabled=false, accepted=false, reversed=false, hold, waiting;
function graph(project) {
  const nodes=[
    {id:'a',kind:'fact',title:'Device detection'},
    {id:'b',kind:'procedure',title:'Input selection'},
    {id:'c',kind:'fact',title:'Microphone discovery'},
    {id:'d',kind:'episode',title:'USB audio setup',reference:{project_id:'openwhispr',memory_id:'usb'}},
    {id:'improper',kind:'fact',status:'pending',title:'Pending record'}
  ];
  const relations=[{source_id:'a',target_id:'b'},{source_id:'b',target_id:'d'},{source_id:'c',target_id:'missing'}];
  if(accepted) {
    nodes.push({id:'approved',kind:'fact',title:'Device warmup',reference:{project_id:'openwhispr',memory_id:'other'}});
    relations.push({source_id:'c',target_id:'approved'});
  }
  if(reversed)relations.push({source_id:'a',target_id:'c',relation:'depends_on'});
  return {project_id:project,nodes,relations,total_nodes:nodes.length-1};
}
async function main() {
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1340,height:1080},colorScheme:'light'});
    page.setDefaultTimeout(5000);
    page.on('pageerror',e=>errors.push(e.message));
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
    await page.route('**/*', async route=>{
      const req=route.request(),url=new URL(req.url());
      assert.equal(url.origin,'http://brain.test');
      if(url.pathname==='/memory')return route.fulfill({contentType:'text/html',body:pageTemplate.stdout,
        headers:{'Content-Security-Policy':"default-src 'none'; script-src 'nonce-fixture'; style-src 'nonce-fixture'; connect-src 'self'; img-src data:"}});
      const post=req.method()==='POST'?req.postDataJSON():null;
      const project=post?.project_id||url.searchParams.get('project_id');
      if(post)posts.push(post);
      let json={};
      switch(url.pathname) {
        case '/workspace-navigation.js':return route.fulfill({contentType:'application/javascript',body:''});
        case '/api/status':json={projects:['agent-orchestrator','openwhispr']};break;
        case '/api/snapshot':json={memories:[],relations:[],traces:[]};break;
        case '/api/memories':json=[];break;
        case '/api/usage':json={tasks:[]};break;
        case '/api/changes':json={head:0,changes:[]};break;
        case '/api/graph':json=graph(project);break;
        case '/api/suggestions':{
          assert.equal(req.headers()['x-brain-token'],'offline');
          if(post)assert.equal(url.search,'');
          else assert.notEqual(url.searchParams.get('filter'),'all');
          if(post?.action==='enable')enabled=true;
          if(post?.action==='disable')enabled=false;
          if(post?.action==='judge')items[0]={...example,jev_status:'suggested',confidence:.91,relation:'supports'};
          if(post?.action==='accept'&&post.reuse)accepted=true;
          if(post?.action==='accept'&&post.reverse)reversed=true;
          if(post?.action==='accept'||post?.action==='dismiss')items=items.filter(item=>item.id!==post.id);
          const queue=project==='agent-orchestrator'?items.filter(item=>enabled||!item.cross_project):[];
          const filter=post?.filter||url.searchParams.get('filter')||'all';
          const active=queue.filter(item=>({
            all:true, cross:item.cross_project, duplicates:item.kind==='duplicate', conflicts:item.kind==='conflict',
            stale:item.kind==='stale', jev:item.jev_status==='suggested'
          })[filter]);
          const page=Math.max(1,Math.min(Number(post?.page||url.searchParams.get('page')),Math.ceil(active.length/30)));
          json={project_id:project,enabled,scanned:4,isolated:1,filter,total:queue.length,
            pending:active.length,page,items:active.slice((page-1)*30,page*30)};
          if(hold&&project==='agent-orchestrator'){waiting=true;await hold.promise;}
          break;
        }
      }
      return route.fulfill({json}).catch(()=>{});
    });
    const click=label=>page.getByRole('button',{name:label,exact:true}).click();
    async function filter(name) {
      await page.getByLabel('Filter suggestions').selectOption(name);
      await page.waitForFunction(value=>document.querySelector('[aria-label="Filter suggestions"]').value===value,name);
    }
    const drawn=async (n,e)=>page.locator('[data-graph-node-count="'+n+'"][data-graph-edge-count="'+e+'"] canvas[data-drawn-node-count="'+n+'"]').waitFor();
    const shot=async name=>{
      if(process.env.GRAPH_TEST_OUTPUT)await page.locator('[data-brain-graph-panel]').screenshot({
        path:path.join(process.env.GRAPH_TEST_OUTPUT,name+'.png'),animations:'disabled'});
    };
    await page.goto('http://brain.test/memory#project=agent-orchestrator');
    await drawn(4,2);
    await page.locator('[data-view="graph"]').click();
    await page.getByText('2 suggested connections').waitFor();
    await click('Isolated');await drawn(1,0);
    assert.equal(await page.locator('canvas').getAttribute('data-selected-memory-id'),'c');
    await click('Linked');await drawn(3,2);
    await click('Cross-project');await drawn(2,1);
    await click('Group by project');
    await page.locator('[data-graph-groups="2"][data-graph-cross-count="1"] canvas').waitFor();
    await page.locator('[data-graph-orientation="landscape"]').waitFor();
    const accents=await page.locator('.brain-map-key i:not(.cross-sample)').evaluateAll(nodes=>nodes.map(n=>getComputedStyle(n).backgroundColor));
    assert.equal(new Set(accents).size,2);
    await shot('cross');
    await click('3D view');await page.locator('canvas[data-graph-mode="3d"]').waitFor();
    await click('3D view');await click('All');await drawn(4,2);
    await click('Review suggestions');
    assert.equal(posts.length,0);
    await page.getByText(/paid JEV calls.+both Agent Orchestrator and OpenWhispr/).waitFor();
    await click('Scan locally');
    await click('Enable background scans');
    await page.getByText('3 suggested connections').waitFor();
    await click('Disable background scans');
    await page.getByText('2 suggested connections').waitFor();
    await click('Enable background scans');
    await click('Ask JEV (paid)');
    await page.getByText('JEV suggested a relationship · 91% confidence').waitFor();
    assert.equal(await page.getByLabel('Suggested relationship',{exact:true}).inputValue(),'supports');
    assert.deepEqual(posts.map(p=>p.action),['scan','enable','disable','enable','judge']);
    await drawn(4,2);
    await shot('review');
    await filter('jev');
    assert.equal(await page.locator('.link-choice').count(),1);
    await filter('cross');
    await page.getByText('1 of 3 suggestions').waitFor();
    assert.equal(await page.locator('.link-review img').count(),0);
    assert.equal(await page.getByText('Ask JEV (paid)').count(),0);
    assert.equal(await page.getByLabel('Reverse direction').count(),0);
    await click('Reuse and connect');
    assert.equal(posts.length,5);
    assert.match(await page.locator('.link-detail [role=alert]').textContent(),/20–500/);
    const note='This explains why the microphone is missing during startup.';
    await page.locator('.link-note').fill(note);
    await click('Reuse and connect');
    assert.equal(posts.length,5);
    assert.match(await page.locator('.link-detail [role=alert]').textContent(),/Confirm reuse/);
    await page.setViewportSize({width:390,height:860});
    await page.locator('[data-graph-orientation="portrait"]').waitFor();
    await page.evaluate(()=>document.documentElement.dataset.workspaceTheme='dark');
    const mapFilters=page.locator('.map-filter-toggle');
    assert.equal(await mapFilters.getAttribute('aria-expanded'),'false');
    assert.equal(await page.locator('.brain-map-tools').isVisible(),false);
    await mapFilters.click();
    assert.equal(await page.locator('.brain-map-tools').isVisible(),true);
    await mapFilters.press('Enter');
    assert.equal(await mapFilters.getAttribute('aria-expanded'),'false');
    await page.locator('.link-check input').check();
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    assert.equal(await page.locator('.link-review').evaluate(node=>node.scrollWidth<=node.clientWidth),true);
    await shot('mobile');
    await click('Reuse and connect');
    await drawn(5,3);
    assert.deepEqual(posts.at(-1),{project_id:'agent-orchestrator',page:1,filter:'cross',action:'accept',id:'second',relation:'related_to',note,reuse:true});
    await page.getByText(/No matches for this filter/).waitFor();
    await filter('stale');
    await page.locator('.link-choice').last().click();
    assert.deepEqual(await page.locator('.link-detail button').allTextContents(),['Dismiss']);
    await click('Dismiss');await drawn(5,3);
    assert.equal(posts.at(-1).id,'third');
    assert.equal(posts.at(-1).filter,'stale');
    await filter('all');
    await page.getByLabel('Suggested relationship',{exact:true}).selectOption('depends_on');
    await page.getByLabel('Reverse direction').check();
    assert.equal(await page.locator('.link-proof h3').first().textContent(),example.target_title);
    assert.equal(await page.locator('.link-direction').textContent(),example.target_title+' → depends on → '+example.source_title);
    await page.locator('.link-note').fill(note);
    await click('Approve connection');
    await drawn(5,4);
    assert.deepEqual(posts.at(-1),{project_id:'agent-orchestrator',action:'accept',page:1,filter:'all',id:'first',note,relation:'depends_on',reverse:true});
    items=Array.from({length:32},(_,index)=>({...foreign,id:'candidate-'+index,source_title:'Memory '+index}));
    await click('Refresh list');
    await page.getByText('32 suggested connections').waitFor();
    assert.equal(await page.locator('.link-choice').count(),30);
    await page.locator('.link-note').fill(note);
    await page.locator('.link-check input').check();
    await click('Next');
    await page.locator('.link-proof h3').first().getByText('Memory 30').waitFor();
    assert.equal(await page.locator('.link-note').inputValue(),'');
    assert.equal(await page.locator('.link-check input').isChecked(),false);
    assert.equal(await page.getByRole('button',{name:'Next',exact:true}).isDisabled(),true);
    await click('Dismiss');
    await page.getByText('31 suggested connections').waitFor();
    assert.deepEqual(posts.at(-1),{project_id:'agent-orchestrator',action:'dismiss',page:2,filter:'all',id:'candidate-30'});
    await page.getByLabel('Suggestion page').selectOption('1');
    await page.locator('.link-proof h3').first().getByText('Memory 0').waitFor();
    assert.equal(await page.locator('.link-note').inputValue(),note);
    assert.equal(await page.locator('.link-check input').isChecked(),false);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    items=Array.from({length:100},(_,index)=>({...example,id:'local-'+index,kind:index===0?'conflict':index===1?'duplicate':'candidate'}))
      .concat(items.slice(0,5));
    await click('Refresh list');
    await page.getByText('105 suggested connections').waitFor();
    await click('Next');
    await page.waitForFunction(()=>document.querySelector('[aria-label="Suggestion page"]').value==='2');
    await filter('duplicates');
    await page.getByText('1 of 105 suggestions').waitFor();
    assert.equal(await page.locator('.link-kind').textContent(),'Possible duplicate');
    await filter('conflicts');
    assert.equal(await page.locator('.link-kind').textContent(),'Possible conflict');
    await filter('cross');
    await page.getByText('5 of 105 suggestions').waitFor();
    assert.equal(await page.locator('.link-choice').count(),5);
    assert.equal(await page.locator('.link-check input').isChecked(),false);
    assert.equal(await page.getByLabel('Suggestion page').count(),0);
    hold=Promise.withResolvers();
    await click('Refresh list');
    for(let i=0;i<50&&!waiting;i++)await page.waitForTimeout(10);
    assert.ok(waiting);
    await page.locator('#project').selectOption('openwhispr');
    await page.locator('.link-review:not([aria-busy])').waitFor();
    hold.resolve();await page.waitForTimeout(50);
    assert.equal(await page.locator('.link-choice').count(),0);
    assert.deepEqual(errors,[]);
    console.log('Passed: filters, project groups, approved references, 3D, local scan, paid action, explicit approval, mobile/dark, stale dismissal, reversed direction, queue pagination, all six queue filters and project switch.');
  } finally { await browser.close(); }
}
main().catch(error=>{console.error(error,errors);process.exitCode=1;});
