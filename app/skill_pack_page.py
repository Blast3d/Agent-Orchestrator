"""Skill pack selector page for the local Brain dashboard.

Exports PAGE as raw HTML. The lead decorates it with the workspace navigation
and the server fills in the script nonce and the page token placeholders.
"""

__all__ = ["PAGE"]

PAGE = r"""<!doctype html>
<html lang='en'>
<head>
<meta charset='utf-8'>
<meta name='viewport' content='width=device-width, initial-scale=1'>
<meta name="brain-token" content="__TOKEN__">
<title>Skill packs</title>
<style nonce="__NONCE__">
:root{--sp-bg:var(--ws-bg,#f6f7f9);--sp-panel:var(--ws-surface,#ffffff);--sp-text:var(--ws-text,#1b1f24);--sp-muted:var(--ws-muted,#5b6470);--sp-line:var(--ws-line,#d9dee5);--sp-accent:var(--ws-accent,#1b6b5d);--sp-accent-text:var(--ws-accent-ink,#ffffff);--sp-soft:var(--ws-accent-soft,#dcefe8);--sp-ok:var(--ws-good,#23694a);--sp-warn:var(--ws-warn,#80520f);--sp-err:var(--ws-bad,#a0372d);--sp-code:var(--ws-surface-2,#f1f0e9)}
*{box-sizing:border-box}
body{margin:0;background:var(--sp-bg);color:var(--sp-text);font:14px/1.5 system-ui,-apple-system,'Segoe UI',sans-serif}
[hidden]{display:none!important}
.sp{max-width:1220px;margin:auto;padding:clamp(12px,2.5vw,30px);padding-top:8px;overflow-wrap:anywhere}
.sp h1{font-size:clamp(22px,2.4vw,28px);letter-spacing:-.025em;line-height:1.25;margin:0 0 4px}
.sp h2{font-size:17px;letter-spacing:-.01em;margin:0 0 10px}
.sp h3{font-size:14px;margin:0 0 6px}
.sp p{margin:0 0 8px}
.sp a{color:var(--sp-accent)}
.top{margin:0 0 18px}
.top p{color:var(--sp-muted);margin:0}
.note{font-size:12px;color:var(--sp-muted)}
.mono{font-family:ui-monospace,Consolas,monospace;overflow-wrap:anywhere}
.panel{background:var(--sp-panel);border:1px solid var(--sp-line);border-radius:10px;padding:14px;min-width:0}
.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;align-items:end}
.field{display:flex;flex-direction:column;gap:4px;min-width:0}
.field>span,.lbl{display:block;font-size:12px;color:var(--sp-muted);font-weight:600}
.lbl{margin:8px 0 4px}
.sp input[type=text],.sp select,.sp textarea{width:100%;font:inherit;color:inherit;background:var(--sp-bg);border:1px solid var(--sp-line);border-radius:7px;padding:8px 10px;min-height:39px}
.sp :is(input,textarea)::placeholder{color:var(--sp-muted)}
.sp button{min-height:39px}
.sp .selected-list{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 10px}
.sp .selected-list:empty{display:none}
.sp .selected-list button{min-height:32px;border-radius:16px;padding:4px 10px;font-size:13px;color:var(--sp-accent);background:var(--sp-soft);overflow-wrap:anywhere}
.sp .selected-list button:hover{border-color:var(--sp-accent)}
.sp select{padding-right:25px;text-overflow:ellipsis}
.sp textarea{resize:vertical;min-height:64px}
.sp textarea.ctx{min-height:260px;font-family:ui-monospace,Consolas,monospace;font-size:12px;background:var(--sp-code)}
.sp button{font:inherit;border:1px solid var(--sp-line);background:var(--sp-panel);color:inherit;border-radius:6px;padding:7px 12px;cursor:pointer}
.sp button.primary{background:var(--sp-accent);border-color:var(--sp-accent);color:var(--sp-accent-text);font-weight:600}
.sp button:disabled,.sp select:disabled,.sp input:disabled{opacity:.55;cursor:not-allowed}
.sp :focus-visible{outline:2px solid var(--sp-accent);outline-offset:2px}
.row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}
.status{margin:8px 0;padding:7px 10px;border-radius:6px;border:1px solid var(--sp-line);background:var(--sp-soft);overflow-wrap:anywhere}
.status.ok{border-color:var(--sp-ok);color:var(--sp-ok)}
.status.warn{border-color:var(--sp-warn);color:var(--sp-warn)}
.status.error{border-color:var(--sp-err);color:var(--sp-err)}
.stages{list-style:none;margin:14px 0;padding:0;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px}
.stages li{border-top:3px solid var(--sp-line);padding:6px 4px;display:flex;flex-direction:column;min-width:0}
.stages li[aria-current=step]{border-color:var(--sp-accent)}
.st-k{font-size:13px;font-weight:650}
.st-v{font-size:12px;color:var(--sp-muted)}
.layout{display:grid;gap:16px;align-items:start;grid-template-columns:minmax(0,1fr) minmax(0,1fr);grid-template-rows:auto auto auto auto 1fr;grid-template-areas:'task catalog' 'review catalog' 'run catalog' 'outcome catalog' '. catalog'}
#p-task{grid-area:task}
#p-catalog{grid-area:catalog;position:sticky;top:10px}
#p-review{grid-area:review}
#p-run{grid-area:run}
#p-outcome{grid-area:outcome}
.catalog-list{max-height:clamp(220px,100vh - 286px,720px);overflow:auto;margin-top:12px;scrollbar-gutter:stable}
.pack{border-top:1px solid var(--sp-line);padding:10px 4px}
.pack>summary{padding:3px 0;list-style-position:inside}
.pack[open]>summary{margin-bottom:6px;color:var(--sp-accent)}
.pack .count{float:right}
.skill:has(input:checked){background:var(--sp-soft)}
.skill input{accent-color:var(--sp-accent);flex:none;width:16px;height:16px}
.skill+.skill{margin-top:4px}
.sp summary{cursor:pointer}
.sp :is(summary,button:enabled):hover{color:var(--sp-accent);background:var(--sp-soft)}
.sp :is(input,textarea,button,select){max-width:100%;min-width:0}
.sp .primary:enabled:hover{background:var(--sp-accent);color:var(--sp-accent-text);filter:brightness(1.1)}
#selected-summary{margin:10px 0 4px;font-weight:600;color:var(--sp-accent)}
#review-hint{margin-top:6px}
#preview-box{margin-top:8px}
#preview-text{max-height:38vh}
.sp .fields{grid-template-columns:repeat(auto-fit,minmax(min(175px,100%),1fr))}
.sp .scope{display:grid;grid-template-columns:1fr 1fr 1.4fr auto;gap:12px;align-items:end}
.sp .panel{padding:clamp(12px,1.6vw,20px);border-radius:14px}
.sp .status{background:var(--sp-code)}
.sp .status.error{background:var(--ws-bad-bg,var(--sp-code))}
.sp .status.warn{background:var(--ws-warn-bg,var(--sp-code))}
.sp .status.ok{background:var(--ws-good-bg,var(--sp-code))}
.sp .panel>:last-child{margin-bottom:0}
@media(max-width:840px){
.layout{grid-template-columns:minmax(0,1fr);grid-template-rows:none;grid-template-areas:'task' 'catalog' 'review' 'run' 'outcome'}
#p-catalog{position:static}.catalog-list{max-height:50vh}
.sp .scope{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media(max-width:600px){
.stages li:not([aria-current]){display:none}.stages{grid-template-columns:1fr}
.stages li{flex-direction:row;gap:8px;align-items:baseline}
.sp .scope{grid-template-columns:minmax(0,1fr)}
.sp .row>button{flex:1 1 100%}
.sp .panel dl{grid-template-columns:minmax(0,1fr);row-gap:4px}
.sp .panel dd{margin-bottom:6px}
}
.pack.rec,.skill.rec{border-color:var(--sp-accent);background:var(--sp-soft)}
.pack summary{cursor:pointer;font-weight:600}
.count{color:var(--sp-muted);font-weight:400;font-size:12px;margin-left:8px}
.badge{display:inline-block;margin-left:8px;padding:1px 7px;border-radius:999px;background:var(--sp-accent);color:var(--sp-accent-text);font-size:11px;font-weight:600}
.tag{display:inline-block;margin-left:8px;padding:1px 7px;border-radius:999px;border:1px solid var(--sp-line);color:var(--sp-muted);font-size:11px}
.skills{list-style:none;margin:6px 0;padding:0}
.skill{border:1px solid transparent;border-radius:6px;padding:4px 6px}
.skill label{display:flex;gap:8px;align-items:flex-start;cursor:pointer}
.skill-body{min-width:0;overflow-wrap:anywhere}
.skill-name{font-weight:600}
.skill-id,.skill-desc{display:block;color:var(--sp-muted);font-size:12px}
.skill-id{font-family:ui-monospace,Consolas,monospace}
.rec-box{margin-top:10px;padding:10px;border:1px solid var(--sp-accent);border-radius:8px;background:var(--sp-soft)}
.sub{margin-top:12px;padding-top:12px;border-top:1px solid var(--sp-line)}
.sp dl{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:2px 12px;margin:0 0 8px}
.sp dt{color:var(--sp-muted)}
.sp dd{margin:0;overflow-wrap:anywhere}
.sp pre{margin:6px 0;padding:10px;background:var(--sp-code);border:1px solid var(--sp-line);border-radius:6px;font-family:ui-monospace,Consolas,monospace;font-size:12px;white-space:pre-wrap;overflow-wrap:anywhere;max-height:420px;overflow:auto}

.sp{font-size:15px}
.sp .scope{gap:10px}
.sp .note,.sp .skill-desc,.sp .field>span,.sp .lbl,.st-v{font-size:13px}
.sp .panel>h2{font-size:18px;line-height:1.3;letter-spacing:-.015em;margin-bottom:10px}
.sp .stages{background:var(--sp-panel);border:1px solid var(--sp-line);border-radius:12px;padding:6px;gap:4px}
.sp .stages li{padding:7px 10px;border:0;border-radius:7px}
.sp .stages li[aria-current=step]{color:var(--sp-accent);background:var(--sp-soft)}
.sp .stages .st-k{font-weight:650}
.sp .stages li[aria-current=step] .st-v{color:inherit}
.sp #catalog-meta{font-size:13px;color:var(--sp-muted)}
.sp .pack>summary{padding:6px 2px}
.sp .pack{padding:6px 4px}
.sp .skill{padding:9px;border-radius:8px}
.sp .skill-desc{margin-top:4px}
.sp .skill:has(input:checked){border-color:var(--sp-accent)}
.sp #p-catalog .progress{width:100%;height:6px;display:block;border:0;background:var(--sp-line);border-radius:4px;overflow:hidden;accent-color:var(--sp-accent)}
.sp .progress::-webkit-progress-bar{background:var(--sp-line)}
.sp .progress::-webkit-progress-value{background:var(--sp-accent)}
.sp .progress.over::-webkit-progress-value{background:var(--sp-err)}
.sp #next-step{color:var(--sp-muted);margin:-4px 0 14px;font-size:14px}
.sp #p-review:has(#preview-btn:enabled){border-color:var(--sp-accent)}
@media(max-width:600px){
 .sp .scope{grid-template-columns:1fr 1fr;gap:8px}
 .sp .scope label[for=plans]{grid-column:1/2}
 .sp .top{margin-bottom:10px}.sp .top p{font-size:14px}
 .sp #review-hint,.sp #next-step{font-size:13px}
 .sp .stages{margin:10px 0}
 .sp #task{height:82px}
 .sp select{padding-right:4px;font-size:14px}
 .sp .scope label[for=plans]{grid-column:auto}
 .sp .scope{grid-template-columns:minmax(0,1.3fr) minmax(0,1fr)}
 .sp #refresh{justify-self:stretch}
 .sp .layout{gap:12px}
}
#pack-choices {margin:6px 0;gap:6px;flex-wrap:wrap}
#pack-choices button {padding:4px 12px;min-height:30px}
#pack-choices [aria-pressed=true] {background:var(--sp-accent);color:var(--sp-accent-text)}
.tool-list {margin:8px 0;padding:8px 12px;border-left:3px solid var(--sp-accent);overflow-wrap:anywhere}
.tool-list summary {cursor:pointer;font-weight:600}
.tool-list strong {color:inherit}
</style>
</head>
<body>
__WORKSPACE_NAV__
<div class='sp'>
<header class='top'>
<h1>Skill packs</h1>
<p>Build a task-specific set of instructions. Review the exact text before sharing it.</p>
</header>
<main>
<section class='panel' aria-label='Plan settings'>
<div class='scope'>
<label class='field' for='project'><span>Project</span><select id='project'></select></label>
<label class='field' for='run'><span>Run ID (optional)</span>
<input type='text' id='run' maxlength='200' autocomplete='off' spellcheck='false' placeholder='Exact run ID'></label>
<label class='field' for='plans'><span>Saved plans</span>
<select id='plans'><option value=''>No saved plans</option></select></label>
<button type='button' id='refresh'>Refresh</button>
</div>
<p id='scope-status' class='status' role='status' aria-live='polite' hidden></p>
<p id='plans-status' class='status' role='status' aria-live='polite' hidden></p>
</section>
<ol class='stages' aria-label='Plan progress'>
<li><span class='st-k'>1. Task</span><span class='st-v' id='st-rec'></span></li>
<li><span class='st-k'>2. Review</span><span class='st-v' id='st-review'></span></li>
<li><span class='st-k'>3. Worker</span><span class='st-v' id='st-exec'></span></li>
<li><span class='st-k'>4. Answer</span><span class='st-v' id='st-accept'></span></li>
<li><span class='st-k'>5. Feedback</span><span class='st-v' id='st-use'></span></li>
</ol>
<p id='next-step' role='status'></p>
<div class='layout'>
<section class='panel' id='p-task' aria-labelledby='h-task'>
<h2 id='h-task'>Describe the task</h2>
<textarea id='task' maxlength='4000' rows='4' aria-labelledby='h-task' aria-describedby='task-count task-help' placeholder='What should the worker do?'></textarea>
<p class='note'><span id='task-count'>0 / 4000</span> &middot; <span id='task-help'>Editing starts a new draft.</span></p>
<div class='row'>
<button type='button' class='primary' id='manual'>Start manual plan</button>
<button type='button' id='ask-jev'>Ask JEV for a suggestion</button>
</div>
<p class='note'>Manual selection is local. JEV can make up to two billed calls to suggest a pack and a skill. You choose what to include.</p>
<p id='task-status' class='status' role='status' aria-live='polite' hidden></p>
<div id='rec' class='rec-box' tabindex='-1' hidden></div>
</section>
<section class='panel' id='p-catalog' aria-labelledby='h-catalog'>
<h2 id='h-catalog'>Choose skills</h2>
<p class='note' id='catalog-help'>Choose up to 3 skills and 24 KiB including headings. Dormant entries load on demand.</p>
<label class='lbl' for='filter'>Search the catalog</label>
<div class='row' id='pack-choices' role='group' aria-label='Quick filters'></div>
<input type='text' id='filter' maxlength='80' autocomplete='off' placeholder='Filter by skill, pack or tool'>
<progress id='context-usage' class='progress' max='24576' value='0' aria-label='Instruction size'></progress>
<p id='selected-summary' class='note' role='status' aria-live='polite'></p>
<div id='selected-list' class='selected-list' role='group' aria-label='Remove selected skills'></div>
<p id='catalog-meta' class='note'></p>
<p id='catalog-status' class='status' role='status' aria-live='polite' hidden></p>
<div id='catalog' class='catalog-list' role='group' aria-labelledby='h-catalog' aria-describedby='catalog-help'></div>
</section>
<section class='panel' id='p-review' aria-labelledby='h-review'>
<h2 id='h-review'>Review instructions</h2>
<p id='review-hint' class='note'></p>
<button type='button' id='preview-btn'>Preview selection</button>
<div id='preview-box' hidden>
<h3 id='preview-meta'></h3>
<pre id='preview-text' aria-labelledby='preview-meta' tabindex='0'></pre>
</div>
<label class='lbl' for='reviewer'>Reviewer name</label>
<input type='text' id='reviewer' maxlength='100' autocomplete='name'>
<form id='review-form' novalidate>
<label class='lbl' for='review-note'>Why do these instructions fit? (4 words and at least 20 characters)</label>
<textarea id='review-note' minlength='20' maxlength='1000' rows='2' aria-describedby='review-hint'></textarea>
<div class='row'><button type='submit' class='primary' id='review-btn'>Review and load</button></div>
</form>
<p id='review-status' class='status' role='status' aria-live='polite' hidden></p>
<div id='context-box' class='sub' tabindex='-1' hidden>
<h3>Reviewed instructions</h3>
<dl id='review-facts'></dl>
<div class='row'><button type='button' id='copy-btn'>Copy loaded context</button><button type='button' id='copy-voice'>Copy OpenWhispr request</button></div>
<div id='voice-box'>
<label class='lbl' for='voice-request'>Exact request for the OpenWhispr Orchestrator target</label>
<textarea id='voice-request' rows='3' readonly></textarea>
<p class='note'>With the voice gateway running and Orchestrator selected in OpenWhispr, open Use a reviewed skill plan above the workspace. Paste the request there. Choose one delivery route to avoid duplicate work.</p>
</div>
<p id='copy-status' class='status' role='status' aria-live='polite' hidden></p>
<details id='context-details'>
<summary>View full instructions and fingerprint</summary>
<p id='context-meta' class='note mono'></p>
<label class='lbl' for='context-text'>Loaded skill context</label>
<textarea id='context-text' class='ctx' rows='14' readonly></textarea>
</details>
</div>
</section>
<section class='panel' id='p-run' aria-labelledby='h-run' hidden>
<h2 id='h-run'>Send to a worker</h2>
<form id='exec-form' novalidate>
<div class='fields'>
<label class='field' for='worker'><span>Worker</span>
<select id='worker' aria-describedby='worker-help'>
<option value='claude'>Claude</option><option value='grok'>Grok</option><option value='codex'>Codex</option>
</select></label>
<button type='submit' class='primary' id='exec-btn'>Send once</button>
</div>
<p id='worker-help' class='note'>This starts a separate supplied-text run. The worker receives the task and instructions, including local paths, without tools. Project recall may incur JEV charges.</p>
<p id='exec-hint' class='note'></p>
</form>
<p id='run-status' class='status' role='status' aria-live='polite' hidden></p>
<div id='exec-box' class='sub' hidden>
<h3>Execution details</h3>
<dl id='exec-facts'></dl>
<p id='exec-note' class='note'></p>
<div id='answer-box' hidden><h3>Saved worker answer</h3><pre id='answer' tabindex='0'></pre></div>
</div>
</section>
<section class='panel' id='p-outcome' aria-labelledby='h-outcome'>
<h2 id='h-outcome'>Answer and feedback</h2>
<p id='outcome-empty' class='note'>Available after a requested execution has finished and its answer is saved.</p>
<form id='accept-form' novalidate hidden>
<h3>Accept the saved answer</h3>
<p class='note'>Acceptance is your explicit decision about the saved worker answer shown in step 3. Brain then records compact accepted evidence.</p>
<p id='accept-state' class='note'></p>
<label class='lbl' for='accept-note'>Acceptance note (4 words and at least 20 characters)</label>
<textarea id='accept-note' maxlength='1000' rows='2'></textarea>
<div class='row'><button type='submit' class='primary' id='accept-btn'>Accept saved answer</button></div>
<p id='accept-status' class='status' role='status' aria-live='polite' hidden></p>
</form>
<form id='feedback-form' class='sub' novalidate hidden>
<h3>Usefulness of the loaded skills</h3>
<p class='note'>Usefulness is a reviewer judgment. It is recorded separately from the fact that context was supplied, and it is not a measured effect.</p>
<dl id='use-facts'></dl>
<p id='use-note' class='note'></p>
<div class='fields'>
<label class='field' for='rating'><span>Reviewer rating</span>
<select id='rating'>
<option value=''>Choose a rating</option>
<option value='helped'>helped</option>
<option value='neutral'>neutral</option>
<option value='harmful'>harmful</option>
</select></label>
</div>
<label class='lbl' for='feedback-note'>Usefulness note (4 words and at least 20 characters)</label>
<textarea id='feedback-note' maxlength='1000' rows='2'></textarea>
<div class='row'><button type='submit' class='primary' id='feedback-btn'>Record usefulness judgment</button></div>
<p id='feedback-status' class='status' role='status' aria-live='polite' hidden></p>
</form>
</section>
</div>
</main>
</div>
<script nonce="__NONCE__">
(function () {
'use strict';
var PROJECTS = ['agent-orchestrator', 'openwhispr', 'civil3d'];
var PROJECT_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,159}$/;
var WORKERS = ['claude', 'grok', 'codex'];
var RATINGS = ['helped', 'neutral', 'harmful'];
var MAX_SKILLS = 3;
var TASK_MAX = 4000;
var POLL_MS = 2000;
var RUN_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$/;
var PLAN_MESSAGES = ['plans-status', 'task-status', 'review-status', 'copy-status', 'run-status', 'accept-status', 'feedback-status'];
var REVIEWER_MSG = 'Enter a reviewer name (up to 100 characters) in Review instructions.';
var tokenMeta = document.getElementsByName('brain-token')[0];
var token = tokenMeta ? tokenMeta.getAttribute('content') || '' : '';
var state = {project: PROJECTS[0], run: '', catalog: null, index: Object.create(null), skillCount: 0, plans: [], plan: null, selected: [], use: null, useKey: '', useNote: '', busy: '', filter: ''};
var catalogSeq = 0, plansSeq = 0, scopeSeq = 0, planSeq = 0, pollTimer = null, leaving = false;
var catalogKey = null, recKey = null, plansKey = null, lastContext = null, lastAnswer = null;
var sendLock = Object.create(null), feedbackLock = Object.create(null);

function $(id) { return document.getElementById(id); }
function str(v) { return typeof v === 'string' ? v : (v === null || v === undefined ? '' : String(v)); }
function fmt(v) {
  if (v === null || v === undefined) return '';
  if (typeof v === 'string') return v;
  try { return JSON.stringify(v).slice(0, 2000); } catch (e) { return String(v); }
}
function el(tag, cls, text) {
  var n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}
function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
function addRow(dl, k, v) {
  dl.appendChild(el('dt', '', k));
  dl.appendChild(el('dd', '', v === '' || v === null || v === undefined ? '-' : v));
}
function setStatus(id, text, kind) {
  var n = $(id);
  n.textContent = text || '';
  n.className = 'status' + (kind ? ' ' + kind : '');
  n.hidden = !text;
}
function clearPlanMessages() { PLAN_MESSAGES.forEach(function (id) { setStatus(id, '', ''); }); }
function errText(err) {
  var m = err && err.message ? str(err.message) : str(err);
  if (err && (err.status === 401 || err.status === 403)) m += ' (reload this page to get a fresh token)';
  m = m.slice(0, 500);
  if (m && '.!?'.indexOf(m.charAt(m.length - 1)) < 0) m += '.';
  return m;
}
function definite(err) { return !!err && err.status >= 400 && err.status < 500; }
function reveal(id) {
  var n = $(id);
  if (n.hidden) return;
  try { n.focus({preventScroll: true}); } catch (e) {}
  if (n.scrollIntoView) n.scrollIntoView({block: 'nearest'});
}
function fence() {
  var s = scopeSeq, p = planSeq;
  return function () { return !leaving && s === scopeSeq && p === planSeq; };
}

function api(method, path, params, body) {
  var url = path;
  if (params) url += '?' + new URLSearchParams(params).toString();
  var opts = {method: method, credentials: 'same-origin', cache: 'no-store', headers: {'X-Brain-Token': token, 'Accept': 'application/json'}};
  if (body) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  var controller = new AbortController();
  opts.signal = controller.signal;
  var timeout = setTimeout(function () { controller.abort(); }, 70000);
  return fetch(url, opts).then(function (res) {
    return res.text().then(function (text) {
      var data = null;
      if (text) { try { data = JSON.parse(text); } catch (e) { data = null; } }
      if (!res.ok) {
        var msg = data && typeof data === 'object' ? (data.error || data.message || data.detail) : '';
        var err = new Error(typeof msg === 'string' && msg ? msg : 'Request failed (HTTP ' + res.status + ')');
        err.status = res.status;
        throw err;
      }
      if (!data || typeof data !== 'object') throw new Error('Unexpected response from the server');
      return data;
    });
  }).finally(function () { clearTimeout(timeout); });
}

function scopeHash() {
  var p = new URLSearchParams();
  p.set('project', state.project);
  if (state.run) p.set('run', state.run);
  return '#' + p.toString();
}
function ensureProjectOption(project) {
  if (!PROJECT_RE.test(project)) return;
  if (PROJECTS.indexOf(project) < 0) PROJECTS.push(project);
  var sel = $('project');
  if (!sel) return;
  for (var i = 0; i < sel.options.length; i += 1) {
    if (sel.options[i].value === project) return;
  }
  var o = el('option', '', project);
  o.value = project;
  sel.appendChild(o);
}
function loadProjects() {
  api('GET', '/api/skills/projects').then(function (status) {
    var list = status && Array.isArray(status.projects) ? status.projects : [];
    if (!list.length) throw new Error('No skill projects are configured');
    clear($('project'));
    PROJECTS = [];
    list.forEach(function (name) {
      if (typeof name === 'string' && PROJECT_RE.test(name)) ensureProjectOption(name);
    });
    if (PROJECTS.indexOf(state.project) < 0) {
      var unsupported = el('option', '', state.project + ' (unavailable)');
      unsupported.value = state.project;
      unsupported.disabled = true;
      $('project').appendChild(unsupported);
    }
    $('project').value = state.project;
  }).catch(function (err) { setStatus('scope-status', errText(err), 'error'); });
}
function readHash() {
  var p = new URLSearchParams(window.location.hash.replace('#', ''));
  var project = p.get('project') || '';
  var run = p.get('run') || '';
  if (PROJECT_RE.test(project)) ensureProjectOption(project);
  return {project: PROJECT_RE.test(project) ? project : PROJECTS[0], run: RUN_RE.test(run) ? run : ''};
}
function readShortcut() {
  var pack = new URLSearchParams(window.location.search).get('pack');
  return ['video', 'modeling', 'engineering'].includes(pack) ? pack : '';
}
function syncPackLocation() {
  // Only these three filters have a stable deep link. Keep free-form searches local.
  var match = /^pack:(video|modeling|engineering)$/.exec(state.filter);
  var search = match ? '?pack=' + match[1] : '';
  var h = scopeHash();
  if (window.location.search !== search || window.location.hash !== h) {
    try { window.history.replaceState(null, '', window.location.pathname + search + h); } catch (e) {}
  }
}
function syncLinks() {
  if (window.WorkspaceNavigation) window.WorkspaceNavigation.refresh({project: state.project, run: state.run});
  syncPackLocation();
}

function validPlan(p) {
  return !!p && typeof p.id === 'string' && !!p.id && (p.project_id === undefined || p.project_id === null || p.project_id === state.project);
}
function isReviewed(plan) { return !!plan && (plan.status === 'reviewed' || !!plan.review); }
function isActive(plan) {
  var e = plan && plan.execution;
  return !!e && (e.status === 'starting' || e.status === 'running');
}
function pick(plan, name) {
  var e = plan && plan.execution;
  if (e && e[name] !== undefined && e[name] !== null) return e[name];
  return plan ? plan[name] : undefined;
}
function isAccepted() {
  var plan = state.plan;
  if (!plan || !plan.execution) return false;
  if (state.use) return true;
  return str(pick(plan, 'review_status')) === 'accepted';
}
function currentFeedback() {
  return (state.use && state.use.feedback) || (state.plan && state.plan.feedback) || null;
}
function catalogLocked() { return isReviewed(state.plan) || !!state.busy; }
function skillName(id) {
  id = str(id);
  var s = state.index[id];
  return s && s.name ? str(s.name) : id;
}
function packLabel(id) {
  var packs = state.catalog && Array.isArray(state.catalog.packs) ? state.catalog.packs : [];
  for (var i = 0; i < packs.length; i += 1) {
    if (packs[i] && str(packs[i].id) === id) return str(packs[i].label) || id;
  }
  return id;
}
function indexCatalog(cat) {
  state.index = Object.create(null);
  state.skillCount = 0;
  var packs = cat && Array.isArray(cat.packs) ? cat.packs : [];
  packs.forEach(function (pack) {
    var skills = pack && Array.isArray(pack.skills) ? pack.skills : [];
    skills.forEach(function (skill) {
      if (skill && typeof skill.id === 'string' && skill.id) {
        state.index[skill.id] = skill;
        state.skillCount += 1;
      }
    });
  });
}
function invalidatePreview() {
  state.preview = null;
  $('preview-text').textContent = '';
  $('preview-box').hidden = true;
  $('review-note').value = '';
}
function resetPlan() {
  invalidatePreview();
  $('accept-note').value = '';
  $('feedback-note').value = '';
  $('rating').value = '';
  state.plan = null;
  state.selected = [];
  state.use = null;
  state.useKey = '';
  state.useNote = '';
}
function updateCount() { $('task-count').textContent = $('task').value.length + ' / ' + TASK_MAX; }
function setBusy(name) { state.busy = name; render(); }

function stopPoll() {
  if (pollTimer !== null) { clearTimeout(pollTimer); pollTimer = null; }
}
function schedulePoll() {
  stopPoll();
  if (leaving || !isActive(state.plan)) return;
  var ok = fence(), id = state.plan.id;
  pollTimer = setTimeout(function () {
    pollTimer = null;
    if (!ok()) return;
    api('GET', '/api/skills/plan', {project_id: state.project, plan_id: id}).then(function (plan) {
      if (!ok()) return;
      if (!validPlan(plan) || plan.id !== id) throw new Error('Unexpected plan in the poll response');
      setStatus('run-status', '', '');
      adoptPlan(plan, false);
      if (!isActive(plan)) loadPlans();
    }).catch(function (err) {
      if (!ok()) return;
      setStatus('run-status', 'Could not read the saved plan: ' + errText(err) + ' Still checking saved state; the execution is not re-sent.', 'warn');
      schedulePoll();
    });
  }, POLL_MS);
}

function adoptPlan(plan, resetSelection) {
  state.plan = plan;
  if (plan.review) invalidatePreview();
  if (plan.review && Array.isArray(plan.review.skill_ids)) state.selected = plan.review.skill_ids.map(str).slice(0, MAX_SKILLS);
  else if (resetSelection) state.selected = [];
  render();
  maybeLoadUse();
  schedulePoll();
}

function loadCatalog() {
  var s = scopeSeq, request = ++catalogSeq;
  setStatus('catalog-status', 'Loading the local catalog...', '');
  api('GET', '/api/skills/catalog', {project_id: state.project}).then(function (data) {
    if (s !== scopeSeq || request !== catalogSeq || leaving) return;
    if (data.project_id !== state.project) throw new Error('Unexpected project in catalog');
    if (state.catalog && data.manifest_sha256 !== state.catalog.manifest_sha256) invalidatePreview();
    state.catalog = data;
    indexCatalog(data);
    if (!catalogLocked()) state.selected = state.selected.filter(function (id) { return !!state.index[id]; });
    var warnings = Array.isArray(data.warnings) ? data.warnings.map(fmt) : [];
    setStatus('catalog-status', warnings.length ? 'Catalog warnings: ' + warnings.join('; ') : '', warnings.length ? 'warn' : '');
    render();
  }).catch(function (err) {
    if (s !== scopeSeq || request !== catalogSeq || leaving) return;
    state.catalog = null;
    indexCatalog(null);
    setStatus('catalog-status', 'The catalog could not be loaded: ' + errText(err), 'error');
    render();
  });
}
function loadPlans() {
  var s = scopeSeq, request = ++plansSeq;
  api('GET', '/api/skills/plans', {project_id: state.project}).then(function (data) {
    if (s !== scopeSeq || request !== plansSeq || leaving) return;
    state.plans = Array.isArray(data.plans) ? data.plans : [];
    renderPlans();
  }).catch(function (err) {
    if (s !== scopeSeq || request !== plansSeq || leaving) return;
    setStatus('scope-status', 'Saved plans could not be listed: ' + errText(err), 'error');
  });
}
function refreshPlan(id, ok) {
  api('GET', '/api/skills/plan', {project_id: state.project, plan_id: id}).then(function (plan) {
    if (!ok()) return;
    if (!validPlan(plan) || plan.id !== id) throw new Error('Unexpected plan response');
    adoptPlan(plan, false);
  }).catch(function (err) {
    if (!ok()) return;
    schedulePoll();
    setStatus('plans-status', 'Could not reload the saved plan: ' + errText(err), 'error');
  });
}
function openPlan(id) {
  planSeq += 1;
  stopPoll();
  resetPlan();
  clearPlanMessages();
  render();
  $('task').value = '';
  updateCount();
  if (!id) return;
  var ok = fence();
  setStatus('plans-status', 'Opening the saved plan (no provider call)...', '');
  api('GET', '/api/skills/plan', {project_id: state.project, plan_id: id}).then(function (plan) {
    if (!ok()) return;
    if (!validPlan(plan) || plan.id !== id) throw new Error('Unexpected plan response');
    setStatus('plans-status', '', '');
    $('run').value = state.run = str(plan.run_id);
    syncLinks();
    $('task').value = str(plan.task);
    updateCount();
    adoptPlan(plan, true);
  }).catch(function (err) {
    if (!ok()) return;
    setStatus('plans-status', 'Could not open the saved plan: ' + errText(err), 'error');
    render();
  });
}
function maybeLoadUse() {
  var plan = state.plan, e = plan && plan.execution;
  if (!e || e.status !== 'finished' || !e.job_id || str(pick(plan, 'review_status')) !== 'accepted') return;
  var job = str(e.job_id);
  var key = plan.id + '|' + job + '|' + str(pick(plan, 'review_status')) + '|' + (plan.feedback ? '1' : '0');
  if (key === state.useKey) return;
  state.useKey = key;
  var ok = fence();
  api('GET', '/api/skills/use', {project_id: state.project, job_id: job}).then(function (use) {
    if (!ok()) return;
    if (str(use.job_id) !== job) throw new Error('Unexpected job in the response');
    state.use = use;
    state.useNote = '';
    render();
  }).catch(function (err) {
    if (!ok()) return;
    state.use = null;
    state.useNote = 'Not eligible for a usefulness judgment yet (only an accepted, finalized task is eligible): ' + errText(err);
    render();
  });
}

function applyScope(project, run, pack) {
  scopeSeq += 1;
  planSeq += 1;
  stopPoll();
  var projectChanged = project !== state.project;
  state.project = project;
  state.run = run;
  state.catalog = null;
  indexCatalog(null);
  state.plans = [];
  resetPlan();
  ensureProjectOption(project);
  $('project').value = project;
  if (projectChanged) $('task').value = '';
  updateCount();
  $('filter').value = state.filter = pack ? 'pack:' + pack : '';
  $('run').value = run;
  syncLinks();
  clearPlanMessages();
  setStatus('scope-status', '', '');
  setStatus('catalog-status', '', '');
  render();
  loadCatalog();
  loadPlans();
}
function refresh() {
  if (state.busy) return;
  setStatus('scope-status', '', '');
  planSeq += 1;
  stopPoll();
  state.useKey = '';
  loadCatalog();
  loadPlans();
  if (state.plan) refreshPlan(state.plan.id, fence());
}

function recommend(useJev) {
  if (state.busy) return;
  var task = $('task').value.trim();
  if (!task) { setStatus('task-status', 'Enter a task first.', 'error'); $('task').focus(); return; }
  if (task.length > TASK_MAX) { setStatus('task-status', 'The task is limited to ' + TASK_MAX + ' characters.', 'error'); return; }
  planSeq += 1;
  stopPoll();
  var keep = isReviewed(state.plan) ? [] : state.selected.slice();
  resetPlan();
  state.selected = keep;
  clearPlanMessages();
  var ok = fence(), s = scopeSeq;
  var body = {project_id: state.project, task: task, jev: !!useJev};
  if (state.run) body.run_id = state.run;
  $('task').value = task;
  updateCount();
  setBusy(useJev ? 'recommend' : 'manual');
  setStatus('task-status', useJev ? 'Asking JEV (up to two billed calls)...' : 'Creating a manual plan (no provider call)...', '');
  api('POST', '/api/skills/recommend', null, body).then(function (plan) {
    if (!ok()) { if (s === scopeSeq && !leaving) loadPlans(); return; }
    if (!validPlan(plan)) throw new Error('Unexpected plan response');
    setStatus('task-status', useJev ? '' : 'Manual plan saved. Choose skills, then preview the instructions.', 'ok');
    adoptPlan(plan, false);
    loadPlans();
    reveal('rec');
  }).catch(function (err) {
    if (!ok()) return;
    setStatus('task-status', (useJev ? 'The JEV recommendation did not complete: ' : 'The manual plan was not created: ') + errText(err) + (useJev ? ' The request is not retried. The local catalog still works: use Start manual plan (no provider call) and choose skills yourself.' : ''), 'error');
    if (useJev) loadPlans();
  }).then(function () { setBusy(''); });
}

function stalePlan() {
  return !!state.plan && (!state.catalog || state.plan.manifest_sha256 !== state.catalog.manifest_sha256);
}
function validNote(note) {
  return note.length >= 20 && note.length <= 1000 && note.split(/\s+/).length >= 4;
}
function preview() {
  if (state.busy || !state.plan || stalePlan() || isReviewed(state.plan) || !state.selected.length) return;
  var ok = fence(), ids = state.selected.slice(), digest = state.catalog.manifest_sha256;
  var body = {project_id: state.project, plan_id: state.plan.id, skill_ids: ids, expected_manifest_sha256: digest};
  setBusy('preview');
  setStatus('review-status', 'Loading instructions locally...', '');
  api('POST', '/api/skills/preview', null, body).then(function (ctx) {
    if (!ok()) return;
    if (stalePlan() || ctx.manifest_sha256 !== digest || !ctx.text || !ctx.sha256 ||
        !Array.isArray(ctx.skills) || JSON.stringify(ctx.skills.map(function (s) { return s.id; })) !== JSON.stringify(ids)) {
      throw new Error('The selection changed. Refresh and preview again');
    }
    state.preview = ctx;
    $('preview-meta').textContent = 'Selected instructions · ' + (ctx.bytes / 1024).toFixed(1) + ' of 24 KiB';
    $('preview-text').textContent = ctx.text;
    $('preview-text').scrollTop = 0;
    $('preview-box').hidden = false;
    setStatus('review-status', '', '');
    reveal('preview-text');
  }).catch(function (err) {
    if (!ok()) return;
    invalidatePreview();
    setStatus('review-status', errText(err), 'error');
  }).finally(function () { setBusy(''); });
}

function review() {
  if (state.busy) return;
  var plan = state.plan, cat = state.catalog;
  var reviewer = $('reviewer').value.trim(), note = $('review-note').value.trim();
  var unknown = state.selected.filter(function (id) { return !state.index[id]; });
  var problem = '';
  if (!plan) problem = 'Create or open a plan first.';
  else if (isReviewed(plan)) problem = 'This plan is already reviewed.';
  else if (stalePlan() || !state.preview) problem = 'Preview the current selection first.';
  else if (!state.selected.length || state.selected.length > MAX_SKILLS) problem = 'Select one to three skills in the catalog.';
  else if (unknown.length) problem = 'A selected skill is not in the current catalog: ' + unknown.join(', ') + '.';
  else if (!reviewer || reviewer.length > 100) problem = REVIEWER_MSG;
  else if (!validNote(note)) problem = 'Describe the fit in 4 or more words and 20 to 1000 characters.';
  if (problem) { setStatus('review-status', problem, 'error'); return; }
  var ok = fence(), id = plan.id;
  var body = {project_id: state.project, plan_id: id, skill_ids: state.selected.slice(), expected_manifest_sha256: str(cat.manifest_sha256), expected_context_sha256: state.preview.sha256, reviewer: reviewer, note: note};
  setBusy('review');
  setStatus('review-status', 'Loading the selected skill text for this task...', '');
  api('POST', '/api/skills/review', null, body).then(function (p) {
    if (!ok()) return;
    if (!validPlan(p) || p.id !== id) throw new Error('Unexpected plan response');
    setStatus('review-status', 'Reviewed. The context is loaded for this task only; nothing has been executed.', 'ok');
    adoptPlan(p, false);
    loadPlans();
    reveal('context-box');
  }).catch(function (err) {
    if (!ok()) return;
    setStatus('review-status', 'The review was not confirmed: ' + errText(err) + ' Reloading the saved plan.', 'error');
    refreshPlan(id, ok);
  }).then(function () { setBusy(''); });
}

function copyContext() {
  var text = state.plan && state.plan.context ? str(state.plan.context.text) : '';
  if (stalePlan()) return;
  if (!text) { setStatus('copy-status', 'There is no loaded context to copy.', 'error'); return; }
  var done = function () { setStatus('copy-status', 'Copied to the clipboard.', 'ok'); };
  var fallback = function (err) {
    try {
      var ta = $('context-text');
      $('context-details').open = true;
      ta.focus();
      ta.select();
      if (document.execCommand('copy')) { done(); return; }
    } catch (e) {}
    setStatus('copy-status', 'Copy failed' + (err ? ': ' + errText(err) : '.') + ' The full text is open below; select and copy it manually.', 'error');
  };
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, fallback);
    else fallback(null);
  } catch (e) { fallback(e); }
}

function execute() {
  if (state.busy) return;
  var plan = state.plan, worker = $('worker').value;
  var problem = '';
  if (!plan || !isReviewed(plan) || !plan.context) problem = 'Review and load context for this plan first.';
  else if (stalePlan()) problem = 'The catalog changed. Start a new plan.';
  else if (plan.execution) problem = 'An execution was already requested for this plan (' + str(plan.execution.status) + '). It is not re-sent; start a new plan to run again.';
  else if (sendLock[plan.id]) problem = 'An earlier request for this plan had an uncertain outcome. It is not re-sent.';
  else if (WORKERS.indexOf(worker) < 0) problem = 'Choose a worker.';
  if (problem) { setStatus('run-status', problem, 'error'); return; }
  var ok = fence(), id = plan.id;
  setBusy('execute');
  setStatus('run-status', 'Requesting execution by ' + worker + ' (sent once)...', '');
  api('POST', '/api/skills/execute', null, {project_id: state.project, plan_id: id, worker: worker, expected_context_sha256: plan.context.sha256}).then(function (p) {
    if (!ok()) return;
    if (!validPlan(p) || p.id !== id) throw new Error('Unexpected plan response');
    setStatus('run-status', 'Execution recorded for ' + str(p.execution && p.execution.worker) + '.', 'ok');
    adoptPlan(p, false);
    loadPlans();
  }).catch(function (err) {
    if (!definite(err)) sendLock[id] = true;
    if (!ok()) return;
    setStatus('run-status', definite(err) ? 'The execution request was rejected: ' + errText(err) : 'The execution request did not return cleanly: ' + errText(err) + ' It may or may not have started, so it is not re-sent. Reloading the saved plan to show its recorded state.', 'error');
    refreshPlan(id, ok);
  }).then(function () { setBusy(''); });
}

function accept() {
  if (state.busy) return;
  var plan = state.plan, e = plan && plan.execution;
  var reviewer = $('reviewer').value.trim(), note = $('accept-note').value.trim();
  var problem = '';
  if (!e || e.status !== 'finished') problem = 'Only a finished execution with a saved answer can be accepted.';
  else if (isAccepted()) problem = 'This answer is already accepted.';
  else if (!reviewer || reviewer.length > 100) problem = REVIEWER_MSG;
  else if (!validNote(note)) problem = 'Explain your decision in 4 or more words and 20 to 1000 characters.';
  if (problem) { setStatus('accept-status', problem, 'error'); return; }
  var ok = fence(), id = plan.id;
  setBusy('accept');
  setStatus('accept-status', 'Recording acceptance...', '');
  api('POST', '/api/skills/accept', null, {project_id: state.project, plan_id: id, reviewer: reviewer, note: note}).then(function (p) {
    if (!ok()) return;
    if (!validPlan(p) || p.id !== id) throw new Error('Unexpected plan response');
    setStatus('accept-status', 'Accepted. Memory outcome: ' + (fmt(pick(p, 'memory_outcome')) || 'not reported') + '.', 'ok');
    state.useKey = '';
    adoptPlan(p, false);
    loadPlans();
  }).catch(function (err) {
    if (!ok()) return;
    setStatus('accept-status', 'Acceptance was not confirmed: ' + errText(err) + ' Reloading the saved plan.', 'error');
    refreshPlan(id, ok);
  }).then(function () { setBusy(''); });
}

function feedback() {
  if (state.busy) return;
  var use = state.use, plan = state.plan, rating = $('rating').value;
  var reviewer = $('reviewer').value.trim(), note = $('feedback-note').value.trim();
  var problem = '';
  if (!use || !plan) problem = 'Only an accepted, finalized task is eligible for a usefulness judgment.';
  else if (currentFeedback() || feedbackLock[str(use.job_id)]) problem = 'A usefulness judgment was already sent for this job.';
  else if (RATINGS.indexOf(rating) < 0) problem = 'Choose a rating.';
  else if (!reviewer || reviewer.length > 100) problem = REVIEWER_MSG;
  else if (!validNote(note)) problem = 'Describe the effect in 4 or more words and 20 to 1000 characters.';
  if (problem) { setStatus('feedback-status', problem, 'error'); return; }
  var ok = fence(), job = str(use.job_id), id = plan.id;
  var body = {project_id: state.project, job_id: job, rating: rating, reviewer: reviewer, note: note, expected_source_sha256: str(use.source_sha256), expected_context_sha256: str(use.context_sha256)};
  setBusy('feedback');
  setStatus('feedback-status', 'Recording the reviewer judgment...', '');
  api('POST', '/api/skills/feedback', null, body).then(function (res) {
    feedbackLock[job] = true;
    if (!ok()) return;
    setStatus('feedback-status', 'Reviewer judgment recorded: ' + (str(res.rating) || rating) + '. Status: ' + (str(res.status) || 'not reported') + '. Memory outcome: ' + (fmt(res.memory_outcome) || 'not reported') + '.', 'ok');
    state.useKey = '';
    maybeLoadUse();
    refreshPlan(id, ok);
    loadPlans();
  }).catch(function (err) {
    if (!definite(err)) feedbackLock[job] = true;
    if (!ok()) return;
    setStatus('feedback-status', 'The usefulness judgment was not confirmed: ' + errText(err) + (definite(err) ? '' : ' It is not re-sent from this page.'), 'error');
  }).then(function () { setBusy(''); });
}

function planLabel(p) {
  var task = str(p.task);
  return str(p.id).slice(0, 8) + ' · ' + str(p.status) + (p.execution ? ' / ' + str(p.execution.status) : '') + ' - ' + (task.length > 70 ? task.slice(0, 70) + '...' : task);
}
function renderPlans() {
  var sel = $('plans'), cur = state.plan ? state.plan.id : '';
  var plans = state.plans.filter(function (p) { return !!p && typeof p.id === 'string' && !!p.id; });
  var key = cur + '|' + plans.map(function (p) { return p.id + ':' + planLabel(p); }).join('|');
  if (key === plansKey) return;
  plansKey = key;
  clear(sel);
  var first = el('option', '', plans.length ? 'Open a saved plan (' + plans.length + ')' : 'No saved plans');
  first.value = '';
  sel.appendChild(first);
  plans.forEach(function (p) {
    var o = el('option', '', planLabel(p));
    o.title = str(p.task);
    o.value = p.id;
    sel.appendChild(o);
  });
  sel.value = cur;
  if (sel.value !== cur) sel.value = '';
}

function renderStages() {
  var plan = state.plan, e = plan && plan.execution, rec = plan && plan.recommendation, fb = currentFeedback();
  var step = !plan ? 0 : !isReviewed(plan) ? 1 : !e || e.status !== 'finished' ? 2 : !isAccepted() ? 3 : 4;
  document.querySelectorAll('.stages li').forEach(function (node, i) {
    if (i === step) node.setAttribute('aria-current', 'step');
    else node.removeAttribute('aria-current');
  });
  $('next-step').textContent = !plan ? 'Describe the task to start a plan, or open a saved plan.' :
    !isReviewed(plan) ? (state.preview ? 'Check the instruction preview before approving it.' : 'Choose up to three skills, then preview the instructions.') :
    !e ? 'Your instructions are ready to copy or send to a worker.' :
    e.status !== 'finished' ? 'Check the worker status before requesting another answer.' :
    !isAccepted() ? 'Read the answer and its evidence before accepting it.' :
    fb ? 'Your feedback is recorded.' : 'Rate whether the selected skills helped this answer.';
  var hasRec = !!rec && (!!rec.skill_id || !!rec.pack_id);
  $('st-rec').textContent = !plan ? 'New draft' : hasRec ? 'advice: ' + (str(rec.status) || 'received') : (rec && rec.status === 'manual' ? 'Manual plan' : 'No suggestion');
  $('st-review').textContent = !plan ? 'Choose skills' : isReviewed(plan) ? 'context loaded' + (plan.review && plan.review.reviewer ? ' by ' + str(plan.review.reviewer) : '') : state.preview ? 'Preview ready' : 'Awaiting review';
  $('st-exec').textContent = !plan ? 'Choose a model' : !e ? 'not requested' : str(e.status) || 'unknown';
  $('st-accept').textContent = !e ? 'Review output' : isAccepted() ? 'accepted' : e.status === 'finished' ? 'awaiting explicit acceptance' : 'not eligible';
  $('st-use').textContent = !e ? 'Rate usefulness' : fb ? 'reviewer rated: ' + (typeof fb === 'object' && fb.rating ? str(fb.rating) : 'recorded') : 'no reviewer rating';
}

function renderRecommendation() {
  var box = $('rec'), plan = state.plan;
  var key = plan ? [plan.id, str(plan.status), fmt(plan.recommendation), state.catalog ? str(state.catalog.manifest_sha256) : '', Array.isArray(plan.decisions) ? plan.decisions.length : 0].join('|') : '';
  if (key === recKey) return;
  recKey = key;
  clear(box);
  box.hidden = !plan || !plan.recommendation || plan.recommendation.status === 'manual';
  if (box.hidden) return;
  var rec = plan.recommendation;
  var recSkill = rec ? str(rec.skill_id) : '', recPack = rec ? str(rec.pack_id) : '';
  box.appendChild(el('h3', '', 'Recommendation (advice only)'));
  if (!recSkill && !recPack) {
    box.appendChild(el('p', '', 'This plan has no recommendation' + (rec && rec.status ? ' (status: ' + str(rec.status) + ')' : '') + '. Choose skills from the local catalog yourself.'));
  } else {
    var dl = el('dl');
    addRow(dl, 'Status', str(rec.status));
    addRow(dl, 'Pack', recPack ? packLabel(recPack) + ' (' + recPack + ')' : '');
    addRow(dl, 'Skill', recSkill ? skillName(recSkill) + ' (' + recSkill + ')' : '');
    box.appendChild(dl);
    if (recSkill && state.index[recSkill]) {
      var btn = el('button', '', 'Select recommended skill');
      btn.type = 'button';
      btn.id = 'rec-select';
      btn.value = recSkill;
      btn.addEventListener('click', function () {
        if (catalogLocked() || state.selected.indexOf(recSkill) >= 0 || state.selected.length >= MAX_SKILLS) return;
        state.selected.push(recSkill);
        selectionChanged();
      });
      box.appendChild(btn);
    } else if (recSkill && !state.catalog) {
      box.appendChild(el('p', 'note', 'Loading the catalog before checking the recommended skill.'));
    } else if (recSkill) {
      box.appendChild(el('p', '', 'The recommended skill is not in the current catalog. Choose from the catalog yourself.'));
    }
    box.appendChild(el('p', 'note', 'If the status shows JEV was unavailable or unsure, ignore the advice and choose from the catalog.'));
  }
  box.appendChild(el('p', 'note mono', 'Plan ' + plan.id + ' - status ' + (str(plan.status) || 'unknown')));
  box.appendChild(el('p', 'note', 'A recommendation loads nothing and runs nothing. The lead review in step 2 decides what is loaded.'));
  if (Array.isArray(plan.decisions) && plan.decisions.length) {
    var det = el('details');
    det.appendChild(el('summary', '', 'Decision receipts (' + plan.decisions.length + ')'));
    var pre = el('pre');
    var text = '';
    try { text = JSON.stringify(plan.decisions, null, 2); } catch (e) { text = String(plan.decisions); }
    pre.textContent = text;
    det.appendChild(pre);
    box.appendChild(det);
  }
}

function matchesTool(tool) {
  var term = state.filter.replace(/[ ._-]/g, '');
  return !!term && str(tool.name).toLowerCase().replace(/[ ._-]/g, '').indexOf(term) >= 0;
}
function renderTools(parent, pack) {
  if (!Array.isArray(pack.tools)) return;
  var searching = !!state.filter && !state.filter.startsWith('pack:') && pack.tools.some(matchesTool);
  [false, true].forEach(function (optional) {
    var group = pack.tools.filter(function (tool) { return (tool.kind === 'Candidate') === optional; });
    if (!group.length) return;
    var tools = el('details', 'tool-list');
    tools.open = searching ? group.some(matchesTool) : !optional && !!state.filter;
    var label = optional ? 'Optional connectors and workflows' : 'Tools for the lead';
    tools.appendChild(el('summary', '', label + ' (' + group.length + ')'));
    tools.appendChild(el('p', 'note', optional
      ? 'Options to consider. This list installs nothing and grants no access.'
      : 'Check availability in your editor. A text-only worker cannot use these tools.'));
    group.forEach(function (tool) {
      var item = el('p', 'note');
      item.appendChild(el('strong', '', tool.name + ' · ' + tool.kind));
      item.appendChild(el('span', '', ' — ' + tool.purpose));
      tools.appendChild(item);
    });
    parent.appendChild(tools);
  });
}
function matchesFilter(pack, skill) {
  if (!state.filter) return true;
  if (state.filter.startsWith('pack:')) return state.filter === 'pack:' + str(pack.id).toLowerCase();
  var hay = [skill.id, skill.name, str(skill.description).split(/not for:/i)[0], pack.label, pack.id].map(str).join(' ').toLowerCase();
  return hay.indexOf(state.filter) >= 0 || (pack.tools || []).some(matchesTool);
}
function skillRow(skill, recSkill) {
  var id = str(skill.id);
  var li = el('li', 'skill');
  var label = el('label');
  var cb = document.createElement('input');
  cb.type = 'checkbox';
  cb.className = 'skill-cb';
  cb.value = id;
  label.appendChild(cb);
  var body = el('span', 'skill-body');
  body.appendChild(el('span', 'skill-name', str(skill.name) || id));
  if (recSkill && id === recSkill) {
    li.className = 'skill rec';
    body.appendChild(el('span', 'badge', 'Recommended'));
  }
  if (skill.availability !== undefined && skill.availability !== null && skill.availability !== '') body.appendChild(el('span', 'tag', fmt(skill.availability)));
  if (skill.name !== id) body.appendChild(el('span', 'skill-id', id));
  body.appendChild(el('span', 'tag', skill.loadable === false ? 'Over 24 KiB · native only' : (skill.context_bytes / 1024).toFixed(1) + ' KiB'));
  if (skill.description) body.appendChild(el('span', 'skill-desc', str(skill.description)));
  label.appendChild(body);
  li.appendChild(label);
  return li;
}
function selectionSize() {
  var cat = state.catalog;
  if (!cat || !state.selected.length) return 0;
  return state.selected.reduce(function (size, id) {
    return state.index[id] ? size + state.index[id].context_bytes - cat.context_preamble_bytes : size;
  }, cat.context_preamble_bytes);
}
function syncSelection() {
  var full = state.selected.length >= MAX_SKILLS, locked = catalogLocked();
  var boxes = $('catalog').getElementsByTagName('input');
  for (var i = 0; i < boxes.length; i += 1) {
    var on = state.selected.indexOf(boxes[i].value) >= 0;
    boxes[i].checked = on;
    boxes[i].disabled = locked || (!on && (full || state.index[boxes[i].value].loadable === false));
  }
  var names = state.selected.map(skillName);
  var bytes = selectionSize();
  var budget = bytes ? ' · ' + (bytes / 1024).toFixed(1) + ' of 24 KiB' : '';
  var reviewed = isReviewed(state.plan);
  var over = state.catalog && bytes > state.catalog.context_limit_bytes;
  var meter=$('context-usage');
  meter.max=(state.catalog && state.catalog.context_limit_bytes) || 24576;
  meter.value=bytes||0;
  meter.hidden=!state.selected.length;
  meter.className='progress'+(over?' over':'');
  meter.title=bytes+' of '+meter.max+' bytes';
  $('selected-summary').textContent = state.selected.length + ' of ' + MAX_SKILLS + ' selected' + budget +
    (reviewed ? ' · Locked by review · ' + names.join(', ') : over ? ' · Remove a skill to fit the limit' : full ? ' · Limit reached' : '');
  var list = $('selected-list');
  clear(list);
  if (!reviewed) state.selected.forEach(function (id) {
    var name = skillName(id), button = el('button', '', name + '  ×');
    button.type = 'button';
    button.disabled = locked;
    button.setAttribute('aria-label', 'Remove ' + name);
    button.addEventListener('click', function () {
      if (catalogLocked()) return;
      var at = state.selected.indexOf(id);
      if (at < 0) return;
      state.selected.splice(at, 1);
      selectionChanged();
      (list.children[at] || list.lastElementChild || $('filter')).focus();
    });
    list.appendChild(button);
  });
}
function renderCatalog() {
  var box = $('catalog'), cat = state.catalog, plan = state.plan;
  var rec = plan && plan.recommendation ? plan.recommendation : null;
  var recSkill = rec ? str(rec.skill_id) : '', recPack = rec ? str(rec.pack_id) : '';
  var key = [cat ? 'c' + str(cat.manifest_sha256) : '-', plan ? plan.id : '-', recSkill, recPack, state.filter].join('|');
  if (key !== catalogKey) {
    catalogKey = key;
    clear(box);
    clear($('pack-choices'));
    if (!cat) {
      box.appendChild(el('p', 'note', 'No catalog is loaded.'));
    } else {
      var packs = Array.isArray(cat.packs) ? cat.packs : [];
      var shortcuts = $('pack-choices');
      [['video', 'Video'], ['modeling', '3D'], ['engineering', 'Coding'], ['', 'All']].forEach(function (pair) {
        if (pair[0] && !packs.some(function (pack) { return pack.id === pair[0]; })) return;
        var button = el('button', '', pair[1]);
        button.type = 'button';
        button.setAttribute('aria-pressed', String(state.filter === (pair[0] ? 'pack:' + pair[0] : '')));
        button.addEventListener('click', function () {
          $('filter').value = state.filter = pair[0] ? 'pack:' + pair[0] : '';
          syncPackLocation();
          renderCatalog();
          var active = $('pack-choices').querySelector('[aria-pressed="true"]');
          if (active) active.focus({preventScroll: true});
        });
        shortcuts.appendChild(button);
      });
      var shown = 0;
      packs.forEach(function (pack) {
        if (!pack || typeof pack !== 'object') return;
        var skills = (Array.isArray(pack.skills) ? pack.skills : []).filter(function (s) { return !!s && typeof s.id === 'string' && !!s.id; });
        var matches = skills.filter(function (s) { return matchesFilter(pack, s); });
        if (state.filter && !matches.length) return;
        shown += 1;
        var isRecPack = !!recPack && str(pack.id) === recPack;
        var hasSelected = skills.some(function (s) { return state.selected.indexOf(s.id) >= 0; });
        var d = el('details', isRecPack ? 'pack rec' : 'pack');
        d.open = !!state.filter || isRecPack || hasSelected || packs.length === 1;
        var sum = el('summary');
        sum.appendChild(el('span', '', str(pack.label) || str(pack.id)));
        sum.appendChild(el('span', 'count', matches.length + (state.filter ? ' of ' + skills.length : '') + (skills.length === 1 ? ' skill' : ' skills')));
        if (isRecPack) sum.appendChild(el('span', 'badge', 'Recommended pack'));
        d.appendChild(sum);
        if (pack.description) d.appendChild(el('p', 'note', str(pack.description)));
        var list = el('ul', 'skills');
        matches.forEach(function (skill) { list.appendChild(skillRow(skill, recSkill)); });
        d.appendChild(list);
        renderTools(d, pack);
        box.appendChild(d);
      });
      if (!shown) box.appendChild(el('p', 'note', state.filter ? 'No skills match the filter.' : 'The catalog has no packs.'));
    }
  }
  $('catalog-meta').title = cat ? 'Manifest ' + str(cat.manifest_sha256) : '';
  $('catalog-meta').textContent = cat ? (Array.isArray(cat.packs) ? cat.packs.length : 0) + ' packs, ' + state.skillCount + ' skills' : '';
  syncSelection();
}

function renderContext() {
  var plan = state.plan, ctx = plan && plan.context;
  $('context-box').hidden = !ctx;
  var text = ctx ? str(ctx.text) : '';
  $('voice-box').hidden = $('copy-voice').hidden = state.project !== 'openwhispr';
  $('copy-btn').disabled = $('copy-voice').disabled = !ctx || stalePlan();
  $('voice-request').value = ctx && !stalePlan() && state.project === 'openwhispr' ? 'use skill plan ' + plan.id + ': ' + plan.task : '';
  if (text !== lastContext) {
    lastContext = text;
    $('context-text').value = text;
  }
  var dl = $('review-facts');
  clear(dl);
  if (!ctx) { $('context-meta').textContent = ''; return; }
  var rv = plan.review || {};
  addRow(dl, 'Reviewer', str(rv.reviewer));
  addRow(dl, 'Review note', str(rv.note));
  addRow(dl, 'Loaded skills', (Array.isArray(rv.skill_ids) ? rv.skill_ids : []).map(skillName).join(', '));
  $('context-meta').textContent = 'Context SHA-256 ' + (str(ctx.sha256) || 'unknown') + ' - ' + text.length + ' characters';
}

function renderRun() {
  var plan = state.plan, e = plan && plan.execution;
  $('exec-box').hidden = !e;
  var dl = $('exec-facts');
  clear(dl);
  var answer = '';
  if (e) {
    addRow(dl, 'Execution status', (str(e.status) || 'unknown') + (isActive(plan) ? ' (checking the saved plan every 2 seconds)' : ''));
    addRow(dl, 'Worker', str(e.worker));
    addRow(dl, 'Job', str(e.job_id));
    if (e.closeout) addRow(dl, 'Run closeout', str(e.closeout.status));
    addRow(dl, 'Run', str(e.run_id));
    if (e.error) addRow(dl, 'Error', fmt(e.error));
    addRow(dl, 'Review status', fmt(pick(plan, 'review_status')));
    addRow(dl, 'Memory outcome', fmt(pick(plan, 'memory_outcome')));
    var note = '';
    if (e.status === 'uncertain') note = 'The outcome of this execution is uncertain. It is not retried from this page.';
    else if (e.status === 'failed') note = 'The execution failed. It is not re-sent from this page; start a new plan to run again.';
    else if (e.status === 'finished') note = isAccepted() ? 'The worker answer below was accepted.' : 'The worker answer is saved but not accepted. Read it, then accept it explicitly in step 4.';
    else if (isActive(plan)) note = 'The request was sent once. This page only reads the saved plan while it runs.';
    $('exec-note').textContent = note;
    if (typeof e.response === 'string') answer = e.response;
    else if (e.response !== null && e.response !== undefined) { try { answer = JSON.stringify(e.response, null, 2); } catch (err) { answer = String(e.response); } }
  }
  $('answer-box').hidden = !answer;
  if (answer !== lastAnswer) {
    lastAnswer = answer;
    $('answer').textContent = answer;
  }
}

function renderOutcome() {
  var plan = state.plan, e = plan && plan.execution, fin = !!e && e.status === 'finished';
  $('p-outcome').hidden = !fin;
  $('outcome-empty').hidden = fin;
  $('accept-form').hidden = !fin;
  $('feedback-form').hidden = !fin || !isAccepted();
  var dl = $('use-facts');
  clear(dl);
  if (!fin) return;
  $('accept-state').textContent = isAccepted() ? 'This answer is accepted.' : 'Not accepted yet. Read the saved answer in step 3 before accepting.';
  var use = state.use, fb = currentFeedback();
  if (use) {
    addRow(dl, 'Job', str(use.job_id));
    addRow(dl, 'Source SHA-256', str(use.source_sha256));
    addRow(dl, 'Supplied context SHA-256', str(use.context_sha256));
    addRow(dl, 'Recorded judgment', fb ? fmt(fb) : 'none');
  }
  $('use-note').textContent = use ? (fb ? 'A usefulness judgment is already recorded for this job.' : 'Accepted and finalized: eligible for one reviewer judgment.') : (state.useNote || 'Only an accepted, finalized task is eligible.');
}

function renderActions() {
  var busy = !!state.busy, plan = state.plan, e = plan && plan.execution, cat = state.catalog;
  var reviewed = isReviewed(plan), full = state.selected.length >= MAX_SKILLS;
  var stale = stalePlan();
  $('ask-jev').disabled = $('manual').disabled = busy || !cat || !$('task').value.trim();
  $('refresh').disabled = busy;
  $('preview-btn').hidden = reviewed || !!state.preview;
  var oversized = cat && selectionSize() > cat.context_limit_bytes;
  $('preview-btn').disabled = busy || !plan || !cat || stale || oversized || !state.selected.length;
  $('review-btn').disabled = busy || !state.preview || stale;
  $('review-form').hidden = reviewed || !state.preview;
  $('reviewer').hidden = $('reviewer').labels[0].hidden = !reviewed && !state.preview;
  $('p-run').hidden = !reviewed;
  var hint = '';
  if (!plan) hint = 'Start a plan or open a saved one above.';
  else if (!cat) hint = 'Waiting for the local catalog.';
  else if (stale) hint = 'The catalog changed. Start a new plan to review the current instructions.';
  else if (oversized) hint = 'Remove a skill above to bring the selection within 24 KiB.';
  else if (reviewed) hint = 'Selection locked. Start a new plan to change it.';
  else if (!state.selected.length) hint = 'Select one to three skills in the catalog.';
  else hint = state.selected.map(skillName).join(' · ');
  $('review-hint').textContent = hint;
  var canRun = !!plan && !stale && reviewed && !!plan.context && !e && !sendLock[plan.id];
  $('exec-btn').disabled = busy || !canRun;
  $('worker').disabled = busy || !canRun;
  var execHint = '';
  if (!plan || !reviewed || !plan.context) execHint = 'Review and load context in step 2 before requesting an execution.';
  else if (e) execHint = 'An execution was already requested for this plan. It is not re-sent.';
  else if (sendLock[plan.id]) execHint = 'An earlier request for this plan had an uncertain outcome. It is not re-sent.';
  $('exec-hint').textContent = execHint;
  var fin = !!e && e.status === 'finished';
  $('accept-btn').disabled = busy || !fin || isAccepted();
  var use = state.use;
  $('feedback-btn').disabled = busy || !fin || !use || !!currentFeedback() || !!feedbackLock[str(use && use.job_id)];
  var rs = $('rec-select');
  if (rs) rs.disabled = busy || stale || catalogLocked() || !state.index[rs.value] || state.index[rs.value].loadable === false || full || state.selected.indexOf(rs.value) >= 0;
}

function render() {
  renderPlans();
  renderStages();
  renderRecommendation();
  renderCatalog();
  renderContext();
  renderRun();
  renderOutcome();
  renderActions();
}

$('project').addEventListener('change', function () {
  var p = $('project').value;
  if (PROJECTS.indexOf(p) < 0) { $('project').value = state.project; return; }
  if (p !== state.project) applyScope(p, '');
});
$('run').addEventListener('change', function () {
  var r = $('run').value.trim();
  if (r && !RUN_RE.test(r)) {
    $('run').value = state.run;
    setStatus('scope-status', 'Start with a letter or digit. Use letters, digits, dots, underscores or hyphens (up to 200 characters).', 'error');
    return;
  }
  if (r !== state.run) applyScope(state.project, r, readShortcut());
  else $('run').value = r;
});
$('plans').addEventListener('change', function () { openPlan($('plans').value); });
$('refresh').addEventListener('click', refresh);
$('task').addEventListener('input', function () {
  updateCount();
  planSeq += 1;
  stopPoll();
  var had = !!state.plan;
  if (had) resetPlan();
  clearPlanMessages();
  if (had) setStatus('task-status', 'The task changed, so the previous recommendation and plan were cleared from view. The saved plan stays under Saved plans.', '');
  render();
});
$('ask-jev').addEventListener('click', function () { recommend(true); });
$('manual').addEventListener('click', function () { recommend(false); });
$('filter').addEventListener('input', function () {
  state.filter = $('filter').value.trim().toLowerCase();
  syncPackLocation();
  renderCatalog();
});
function selectionChanged() {
  invalidatePreview();
  setStatus('review-status', '', '');
  renderStages();
  syncSelection();
  renderActions();
}
$('catalog').addEventListener('change', function (ev) {
  var t = ev.target;
  if (!t || t.className !== 'skill-cb') return;
  if (!catalogLocked()) {
    var at = state.selected.indexOf(t.value);
    if (t.checked) {
      if (at < 0 && state.selected.length < MAX_SKILLS) state.selected.push(t.value);
    } else if (at >= 0) {
      state.selected.splice(at, 1);
    }
    selectionChanged();
  } else syncSelection();
});
$('preview-btn').addEventListener('click', preview);
$('review-form').addEventListener('submit', function (ev) { ev.preventDefault(); review(); });
$('copy-btn').addEventListener('click', copyContext);
$('copy-voice').addEventListener('click', function () {
  var text = $('voice-request').value;
  if (!text) return;
  Promise.resolve().then(function () { return navigator.clipboard.writeText(text); }).then(function () { setStatus('copy-status', 'OpenWhispr request copied.', 'ok'); })
    .catch(function () { $('voice-request').focus(); $('voice-request').select(); setStatus('copy-status', 'Select and copy the prepared request below.', 'warn'); });
});
$('exec-form').addEventListener('submit', function (ev) { ev.preventDefault(); execute(); });
$('accept-form').addEventListener('submit', function (ev) { ev.preventDefault(); accept(); });
$('feedback-form').addEventListener('submit', function (ev) { ev.preventDefault(); feedback(); });
window.addEventListener('hashchange', function () {
  var h = readHash();
  if (h.project !== state.project || h.run !== state.run) applyScope(h.project, h.run, readShortcut());
  else syncLinks();
});
window.addEventListener('pagehide', function () { leaving = true; stopPoll(); });
window.addEventListener('pageshow', function (ev) {
  if (ev.persisted) { leaving = false; schedulePoll(); }
});

var initial = readHash();
updateCount();
applyScope(initial.project, initial.run, readShortcut());
loadProjects();
if (!token) setStatus('scope-status', 'The page token is missing. Reload this page from the dashboard.', 'error');
}());
</script>
</body>
</html>
"""
