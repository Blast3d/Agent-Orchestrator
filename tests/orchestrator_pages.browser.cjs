// Run through python tests/orchestrator_pages_fixture.py with Playwright installed.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const {origin,readiness}=JSON.parse(fs.readFileSync(0,'utf8'));
assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
const now=new Date().toISOString(),id='workspace-audio-startup-20261211-1162',job_id='c'.repeat(32);
const selected={id,title:'Audio startup review',group:'current',owner:'astra',lead_label:'ASTRA',session:'fixture',
  memory_projects:['openwhispr'],generation:2,run_status:'active',checkpoint_at:now,lead_activity:{at:now},
  checkpoint:{objective:'Verify startup behavior with delayed microphones.',next_steps:['Review the captured input state.'],completed:['Reproduced a delayed device.']},
  provider:{name:'Codex',status:'running',checked_at:now,interaction:{kind:'codex_conversation',label:'Open in Codex',available:true}},
  activity:{checked_at:now,tasks:[
    {job_id,provider:'claude',status:'awaiting_review',started_at:now,updated_at:now},
    {job_id:'6'.repeat(32),provider:'gemini',status:'running',started_at:now,updated_at:now,progress:{state:'thinking'}},
    {job_id:'5'.repeat(32),provider:'grok',status:'accepted',started_at:now,updated_at:now}
  ]}};
const operator={project_id:'openwhispr',voice:{requests:[],attachments:[]},
  coverage:{family_count:2,families:['Codex','Grok'],minimum_families:4,minimum_met:false},
  checklist:{items:[{title:'Check startup behavior',state:'working',evidence:[]}]},
  tasks:[{job_id,status:'awaiting_review',title:'Check microphone availability',answer_preview:'Review the selected microphone.',invocations:[]}]};
const other={...selected,id:'other-task',title:'Another saved run',memory_projects:['demo']};
const metrics={contestant_count:3,helper_count:1,calls:4,wall_seconds:42,input_tokens:8543,output_tokens:1736,cached_input_tokens:700};
const experiment={id:'baseline',label:'Local recall',status:'complete',experiment_id:'startup',run_id:id,
  metrics,memory:{mode:'local',ids:['demo']},usage:{totals:metrics,by_provider:[{provider:'Codex',...metrics}],by_worker:[]},
  roster:[{name:'Researcher',provider:'Codex',worker_id:'a',role:'review',calls:4,helper_count:0}],
  calls:[{id:'check-1',provider:'Codex',status:'complete',elapsed_seconds:42,usage:metrics}]};
const packs=['video','modeling','engineering'].map(id=>({
  id,label:id,description:'Test tools',tools:[
    {kind:'MCP',name:'test-'+id,purpose:'Test only'},
    {kind:'Candidate',name:'optional-'+id,purpose:'Additional choice'}
  ],
  skills:[{id,name:id,description:'Create '+id+'. Not for: unrelated requests.',loadable:true,bytes:100,context_bytes:124,availability:'installed'}]
}));
const api={
  '/api/skills/projects':{projects:['agent-orchestrator','openwhispr']},
  '/api/skills/catalog':{project_id:'openwhispr',manifest_sha256:'a'.repeat(64),packs},
  '/api/skills/plans':{plans:[]},
  '/api/readiness':readiness,'/api/usage-monitor':{enabled:true},'/api/automatic-startup':{enabled:false},
  '/api/lead':{lead:'astra',runner_up:'claude',options:['astra','claude','sol','neon','carbon'].map(id=>({id,model_label:id==='astra'?'GPT-6.3-Astra':'Available'}))},
  '/api/runs':{runs:[selected,other]},'/api/run':selected,'/api/operator':operator,
  '/api/history':{available:true,messages:[{id:'1',role:'assistant',text:'The device was available after a short delay.',timestamp:now}]},
  '/api/experiments':{experiments:[{id:'startup',title:'Startup latency',status:'complete',conditions:[experiment]}]},
  '/api/experiment':experiment, '/api/experiment-output':{content:'Synthetic result'}
};
async function run(){
  const browser=await chromium.launch({channel:'msedge',headless:true,args:['--disable-background-networking','--disable-sync']});
  const errors=[];
  try{
    const page=await browser.newPage({serviceWorkers:'block'});
    page.setDefaultTimeout(4000);
    page.on('pageerror',e=>errors.push(e.message));
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
    let late;
    await page.route('**/*',async route=>{
      const req=route.request(),url=new URL(req.url());
      if(url.origin!==origin||req.method()!=='GET'){errors.push('Unexpected request: '+url.pathname);return route.abort();}
      if(url.searchParams.get('run')===other.id){
        if(url.pathname==='/api/run')return route.fulfill({json:other});
        if(url.pathname==='/api/operator')return route.fulfill({json:{...operator,project_id:'demo',tasks:[]}});
      }
      if(late&&url.pathname==='/api/operator')await late.promise;
      if(url.pathname==='/api/skills/catalog')return route.fulfill({json:{
        ...api[url.pathname],project_id:url.searchParams.get('project_id')
      }});
      if(url.pathname.startsWith('/api/'))return route.fulfill({json:api[url.pathname]||{}});
      return route.continue();
    });
    const pathOut=process.env.ORCH_UI_OUTPUT;
    if(pathOut)fs.mkdirSync(pathOut,{recursive:true});
    const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
    async function shot(name){
      await settle();
      const size=await page.evaluate(()=>({width:innerWidth,scroll:document.documentElement.scrollWidth,
        primary:document.querySelector('#attach,#search,.bots,#cond')?.getBoundingClientRect().top}));
      console.log(name,size);
      assert.equal(size.width,size.scroll,name+' must fit its viewport');
      if(!/^(detail|review)-/.test(name))assert.ok(size.primary<page.viewportSize().height-40,name+' primary control must be visible');
      if(pathOut)await page.screenshot({path:path.join(pathOut,name+'.png'),animations:'disabled'});
    }
    for(const [device,width,height,theme] of [['desktop',1440,930,'light'],['narrow',390,844,'dark'],['contrast',320,760,'light']]){
      await page.emulateMedia({forcedColors:device==='contrast'?'active':'none'});
      await page.setViewportSize({width,height});
      for(const [route,name,ready] of [['/','runs','#run-id'],['/tasks','tasks','#detail-heading'],['/usage','usage','.bot-row'],['/experiments','experiments','#detail h2']]){
        await page.goto(origin+route);
        await page.evaluate(value=>document.documentElement.dataset.workspaceTheme=value,theme);
        await page.locator(ready).first().waitFor();
        if(name==='runs')await page.locator('#operator-content').waitFor();
        await shot(name+'-'+device);
        if(name==='runs'){
          await page.locator('.run-readiness>summary').press('Enter');
          await page.locator('#monitor-toggle').waitFor();
          await page.locator('.run-readiness>summary').press('Enter');
          await page.locator('#run-settings>summary').press('Enter');
          await page.locator('#lead').waitFor();
          assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'run settings overflow');
          await page.locator('#run-settings>summary').press('Enter');
          await page.locator('a[href="#operator-heading"]').click();
          await page.locator('#operator-acceptance>summary').press('Enter');
          await page.locator('#operator-plan>summary').press('Enter');
          await page.locator('#operator-heading').evaluate(n=>n.scrollIntoView({block:'start'}));
          await shot('review-'+device);
          assert.equal(await page.locator('#operator-payload').inputValue(),'');
          await page.locator('#operator-note').fill('First task review note');
          late=Promise.withResolvers();
          const request=page.waitForRequest(req=>req.url().includes('/api/operator?'));
          await page.locator('#operator-reload').click();
          await request;
          await page.locator('#run').selectOption(other.id);
          await page.waitForFunction(()=>document.querySelector('#operator-context').textContent.includes('other-task'));
          await page.locator('#operator-content').waitFor();
          late.resolve();late=null;
          await page.waitForTimeout(80);
          assert.equal(await page.locator('#operator-note').inputValue(),'');
          assert.equal(await page.locator('#operator-task option').count(),0);
          assert.equal(await page.locator('#operator-review').isDisabled(),true);
        }
        if(name==='tasks'){
          assert.ok(await page.locator('#groups').evaluate(el=>el.scrollWidth<=el.clientWidth));
          await page.locator('#search').fill('microphone');
          // 15 titles and 15 additional saved answers mention the microphone.
          assert.equal(await page.locator('.task-card').count(),30);
          await page.locator('#search').clear();
          await page.locator('.task-card').nth(1).click();
          await page.locator('#detail').evaluate(n=>n.scrollIntoView({block:'start'}));
          await shot('detail-'+device);
          await page.goto(origin+'/tasks#task='+'3f'.padStart(32,'0'));
          await page.getByText('Task outside this page').waitFor();
          await page.getByText('Find task across all pages').click();
          await page.locator('#detail-heading').waitFor();
          assert.equal(await page.locator('.task-card[aria-pressed="true"]').getAttribute('data-task-id'),'3f'.padStart(32,'0'));
        }
        if(name==='usage'){
          await page.locator('#only-held').press('Enter');
          assert.equal(await page.locator('.bot-row:visible').count(),1);
          await page.locator('#only-held').press('Enter');
          await page.locator('#usage-auto').uncheck();
          assert.equal(await page.locator('.bot-row:visible').count(),5);
        }
        if(name==='experiments'){
          const response=page.getByRole('button',{name:'response',exact:true});
          await response.press('Enter');
          await page.locator('#out').getByText(/Synthetic result/).waitFor();
          await page.locator('#output-return').press('Enter');
          assert.equal(await response.evaluate(n=>n===document.activeElement),true);
        }
      }
      await page.goto(origin+'/skills?pack=video#project=openwhispr');
      await page.locator('#pack-choices button').first().waitFor();
      assert.equal(await page.locator('#project').inputValue(),'openwhispr');
      assert.equal(await page.locator('#filter').inputValue(),'pack:video');
      // Electron reuses an existing page for a same-path, same-query project switch.
      await page.locator('#task').fill('Project-specific text');
      await page.goto(origin+'/skills?pack=video#project=agent-orchestrator');
      await page.waitForFunction(()=>document.querySelector('#project').value==='agent-orchestrator');
      assert.equal(await page.locator('#task').inputValue(),'');
      assert.equal(await page.locator('#filter').inputValue(),'pack:video');
      assert.equal(new URL(page.url()).search,'?pack=video');
      await page.goto(origin+'/skills?pack=video#project=openwhispr');
      await page.waitForFunction(()=>document.querySelector('#project').value==='openwhispr');
      await page.locator('#pack-choices button').first().waitFor();
      assert.equal(await page.locator('#filter').inputValue(),'pack:video');
      assert.equal(await page.locator('#catalog .skill-cb').count(),1);
      await page.locator('#run').fill('sample-run');
      await page.locator('#run').press('Tab');
      await page.locator('#pack-choices button').first().waitFor();
      assert.equal(await page.locator('#filter').inputValue(),'pack:video');
      assert.equal(new URL(page.url()).hash,'#project=openwhispr&run=sample-run');
      await page.locator('#run').fill('');
      await page.locator('#run').press('Tab');
      await page.locator('#pack-choices button').first().waitFor();
      await page.locator('#task').fill('A local draft');
      for(const [label,pack] of [['3D','modeling'],['Coding','engineering'],['All',''],['Video','video']]){
        const button=page.locator('#pack-choices').getByRole('button',{name:label,exact:true});
        await button.press('Enter');
        assert.equal(await button.getAttribute('aria-pressed'),'true');
        assert.ok(await button.evaluate(n=>n===document.activeElement));
        assert.equal(new URL(page.url()).search,pack?'?pack='+pack:'');
        assert.equal(new URL(page.url()).hash,'#project=openwhispr');
        assert.equal(await page.locator('#catalog .skill-cb').count(),pack?1:3);
        assert.equal(await page.locator('#task').inputValue(),'A local draft');
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'pack filter overflow');
      }
      // On a phone a list of optional services should never bury the guide.
      const catalog=page.locator('#catalog');
      assert.equal(await catalog.locator('.pack > .skills ~ .tool-list').count(),2);
      assert.equal(await catalog.locator('.tool-list[open]').count(),1);
      assert.equal(await catalog.getByText('optional-video · Candidate').isVisible(),false);
      await page.locator('#filter').fill('Optional video');
      assert.equal(await catalog.locator('.skill-cb').count(),1);
      assert.ok(await catalog.getByText('optional-video · Candidate').isVisible());
      assert.equal(await page.locator('#task').inputValue(),'A local draft');
      assert.equal(new URL(page.url()).search,'');
      await page.locator('#filter').fill('unrelated requests');
      assert.equal(await page.locator('#catalog .skill-cb').count(),0);
      assert.equal(new URL(page.url()).search,'');
      await page.locator('#filter').fill('test-modeling');
      assert.equal(await page.locator('#catalog .skill-cb').count(),1);
      await page.goto(origin+'/system-map');
      await page.locator('#search').fill('Relay');
      await page.locator('#search').press('Enter');
      assert.equal(await page.locator('#detail-title').innerText(),'Relay mailbox');
      assert.equal(await page.locator('#journeys button').count(),6);
      const away=page.locator('[data-journey-id="away"]');
      await away.press('Enter');
      const activeNodes=page.locator(width>760?'#nodes .node-main':'#list-view .list-node');
      assert.equal(await activeNodes.count(),8);
      await activeNodes.nth(1).press('Enter');
      assert.equal(await page.locator('#detail-title').innerText(),'Private Discord voice call');
      assert.equal(await away.getAttribute('aria-pressed'),'true');
      assert.equal(await activeNodes.count(),8);
      await page.locator('#search').fill('Relay');
      await page.locator('#search').press('Enter');
      assert.equal(await away.getAttribute('aria-pressed'),'false');
      assert.equal(await page.locator('#detail-title').innerText(),'Relay mailbox');
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'system map overflow');
    }
    assert.deepEqual(errors,[]);
    console.log('Passed desktop, phone and high-contrast keyboard checks with no page errors, external requests or writes.');
  }finally{await browser.close();}
}
run().catch(error=>{console.error(error);process.exitCode=1;});
