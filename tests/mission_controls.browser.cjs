// Run with node tests/mission_controls.browser.cjs and Playwright installed.
// Render the real viewer template without starting the service or reading any records.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const path = require('node:path');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const html = execFileSync('python', ['-B', '-X', 'utf8', '-c',
  'from coordinator_viewer_page import PAGE; print(PAGE)'],
  {cwd:path.join(__dirname, '..', 'app'), encoding:'utf8', windowsHide:true})
  .replaceAll('__TOKEN__', 'test-token').replaceAll('__NONCE__', 'fixture')
  .replaceAll('__WORKSPACE_LEAD__', 'ASTRA');
const origin = 'http://127.0.0.1:12345';
const headers = {'content-security-policy': "default-src 'none'; script-src 'nonce-fixture'; style-src 'nonce-fixture'; connect-src 'self'; img-src data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"};
const now = new Date().toISOString();
const job_id = 'a'.repeat(32);
const pinned = {
  id:'pinned-run', title:'Pinned run', group:'recent', owner:'astra', session:'demo',
  generation:3, run_status:'active', checkpoint_at:now, memory_projects:['demo'],
  checkpoint:{objective:'Duplicate objective', open_jobs:['Check the draft']},
  provider:{name:'Codex', status:'running', checked_at:now,
    interaction:{kind:'codex_conversation', label:'Open in Codex', available:true}},
  activity:{tasks:[{job_id, provider:'claude', status:'awaiting_review', updated_at:now}]}
};
const latest = {...pinned, id:'latest-run', title:'Newer run', group:'current'};
const runs = [latest, pinned];
const byFamily = value => Object.fromEntries(['OpenAI','Anthropic','xAI','Google'].map(k => [k,value]));
const api = {
  '/api/runs': {runs},
  '/api/operator': {project_id:'demo', voice:{requests:[],attachments:[]},
    coverage:{family_count:1,families:['Codex'],minimum_families:4}, checklist:{items:[]},
    tasks:[{job_id, status:'awaiting_review', title:'Check draft', answer_preview:'Selected answer', invocations:[]}]},
  '/api/history': {available:true,messages:[{id:'1',role:'assistant',text:'Selected conversation',timestamp:now}]},
  '/api/automatic-startup': {enabled:false}, '/api/usage-monitor': {enabled:true},
  '/api/lead': {lead:'astra', runner_up:'claude', options:[]},
  '/api/readiness': {available:true, generated_at:now, bots:[]},
  '/api/cli-updates': {}, '/api/routing/policy': {enabled:false,max_shift:5,profiles:[]},
  '/api/team-mix': {scope:'global', mix:{shares:byFamily(25),tiers:byFamily('best'),tolerance:5,preset:null},
    model_choices:byFamily([{id:'best',name:'Test model',available:true}])}
};

async function test() {
  const browser = await chromium.launch({channel:'msedge', headless:true,
    args:['--disable-background-networking','--disable-sync']});
  try {
    const page = await browser.newPage({serviceWorkers:'block'});
    // A docked native child can report hidden even when its pixels are mirrored.
    await page.addInitScript(() => {
      if (new URL(location.href).searchParams.get('panel') === 'controls') {
        Object.defineProperty(document, 'hidden', {value:true});
      }
    });
    page.setDefaultTimeout(4000);
    const errors = [], scoped = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type()==='error') errors.push(m.text()); });
    let delayRuns;
    await page.route('**/*', async route => {
      const request = route.request(), url = new URL(request.url()), key = url.pathname;
      if (url.origin===origin && request.method()==='GET') {
        if (key==='/') return route.fulfill({body:html, contentType:'text/html; charset=utf-8', headers});
        if (key==='/favicon.ico') return route.fulfill({status:204});
        const run = url.searchParams.get('run');
        if (key==='/api/runs' && delayRuns) await delayRuns.promise;
        if (key==='/api/team-mix' && run) {
          scoped.push([key,run]);
          return route.fulfill({json:{...api[key],scope:'run',run_id:run,history_count:0}});
        }
        if (['/api/run','/api/operator','/api/history'].includes(key)) scoped.push([key,run]);
        if (key==='/api/run') return route.fulfill({json:runs.find(r => r.id===run) || {}});
        if (Object.hasOwn(api,key)) return route.fulfill({json:api[key]});
      }
      errors.push('Unexpected request: ' + request.method() + ' ' + url.href);
      return route.abort();
    });
    const nav = page.getByRole('navigation',{name:'Run controls'});
    const visible = selector => page.locator(selector).waitFor({state:'visible'});
    async function fit(label) {
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth<=innerWidth),
        label + ' must fit at ' + page.viewportSize().width + 'px');
    }
    async function open(name, selector) {
      await nav.getByRole('button',{name,exact:true}).press('Enter');
      await visible(selector);
      await fit(name);
    }
    for (const width of [1080,320]) {
      await page.setViewportSize({width,height:700});
      scoped.length = 0;
      // Force the global settings to arrive before the hidden run picker is populated.
      delayRuns = Promise.withResolvers();
      await page.goto(origin + '/?panel=controls&run=pinned-run&section=review');
      await nav.waitFor();
      await page.waitForFunction(() => !document.querySelector('#mix-editor').disabled);
      delayRuns.resolve();
      delayRuns = null;
      await visible('#operator-content');
      assert.match(await page.locator('#operator-context').innerText(), /pinned-run/);
      await page.locator('#operator-acceptance>summary').press('Enter');
      await visible('#operator-answer');
      await page.locator('#operator-note').fill('Unsubmitted draft');
      await fit('Review');
      await open('Conversation','#attach');
      await page.getByText('Selected conversation',{exact:true}).waitFor();
      assert.ok(await page.locator('#attach').isEnabled());
      const memory = new URL(await page.locator('#controls-memory').getAttribute('href'),origin);
      assert.equal(new URLSearchParams(memory.hash.slice(1)).get('run'),pinned.id);
      for (const duplicate of ['#run','nav.workspace-navigation','#owner','#run-status','#objective'])
        assert.ok(await page.locator(duplicate).isHidden(), duplicate + ' duplicated in focused view');
      await open('Worker details','#workers-title');
      await visible('#open-jobs');
      assert.ok(await page.locator('#objective').isHidden());
      await open('Readiness','#monitor-toggle');
      await open('Settings','#lead');
      await visible('#automatic-toggle');
      await visible('#team-mix');
      assert.ok(await page.locator('#mix-run-scope').isEnabled(),'Selected run must be available after the run loads');
      await page.locator('#mix-run-scope').check();
      await page.locator('#mix-note').getByText(/Showing saved team mix for run pinned-run/).waitFor();
      await open('Review','#operator-note');
      assert.equal(await page.locator('#operator-note').inputValue(),'Unsubmitted draft');
      for (const key of ['/api/run','/api/operator','/api/history','/api/team-mix'])
        assert.ok(scoped.some(([path]) => path===key), key + ' was not loaded');
      assert.ok(scoped.every(([,id]) => id===pinned.id), JSON.stringify(scoped));
    }

    // Remove an already opened run. Its pending review and run-specific settings must retire.
    api['/api/runs'] = {runs:[latest]};
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await visible('#error');
    assert.ok(await page.locator('#operator-content').isHidden());
    assert.ok(await page.locator('#attach').isDisabled());
    await open('Settings','#lead');
    assert.ok(await page.locator('#mix-run-scope').isDisabled());
    assert.ok(await page.locator('#mix-editor').evaluate(el => el.disabled));
    assert.ok(scoped.every(([,id]) => id===pinned.id));

    for (const scope of ['&run=deleted-run','&run=','']) {
      scoped.length = 0;
      await page.goto(origin + '/?panel=controls&section=conversation' + scope, {waitUntil:'networkidle'});
      await nav.waitFor();
      assert.deepEqual(scoped, [], 'Missing run must never auto-select the newest run');
      assert.ok(await page.locator('#attach').isDisabled());
      assert.ok(await page.locator('#operator-content').isHidden());
      await open('Settings','#lead');
      assert.ok(await page.locator('#mix-run-scope').isDisabled());
    }
    await page.goto(origin + '/');
    await visible('#run');
    await visible('nav.workspace-navigation');
    await visible('#operator-content');
    assert.equal(await page.locator('#run').inputValue(),latest.id);
    assert.equal(await nav.count(),0);
    assert.deepEqual(errors,[]);
    console.log('Passed focused controls, pinned and missing runs, draft retention, narrow layout and standalone viewer.');
  } finally {
    await browser.close();
  }
}
test().catch(error => { console.error(error); process.exitCode = 1; });
