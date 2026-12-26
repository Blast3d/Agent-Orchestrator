"""Viewer forms backed by exact-run local review and planning APIs."""

HTML = r'''
<section class="panel session run-operations" aria-labelledby="operator-heading">
 <div class="operator-head">
   <div><h2 id="operator-heading" tabindex="-1">Run review and acceptance</h2>
   <p class="muted smalltext" id="operator-context">Select a run to load its saved evidence.</p></div>
   <button id="operator-reload" type="button" class="small" disabled>Refresh saved evidence</button>
 </div>
 <p id="operator-status" role="status" aria-live="polite" tabindex="-1"></p>
 <div id="operator-content" hidden>
  <p id="operator-coverage"></p><ul id="operator-coverage-notices"></ul>
  <details id="operator-acceptance">
   <summary>Review a task <span class="badge" id="operator-remaining"></span></summary>
   <p id="operator-empty" class="muted">No tasks await acceptance in this run.</p>
   <div id="operator-form">
    <label class="label" for="operator-task">Task awaiting review</label><select id="operator-task"></select>
    <details open><summary>Saved task answer</summary><pre id="operator-answer" tabindex="0"></pre><p id="operator-answer-notice" class="muted smalltext"></p></details>
    <label class="label" for="operator-reviewer">Reviewer</label><input id="operator-reviewer" maxlength="100">
    <label class="label" for="operator-note">Evidence checked and review explanation</label><textarea id="operator-note" rows="3" maxlength="1000"></textarea>
    <label class="label" for="operator-payload">Curated memory JSON</label>
    <p id="operator-hint" class="muted smalltext">Include kind, title and content for one fact or procedure. For a bundle, use memories with unique keys and optional supported relations. Approval saves this knowledge to Brain.</p>
    <textarea id="operator-payload" rows="5" spellcheck="false" aria-describedby="operator-hint"></textarea>
    <button id="operator-review" type="button" class="primary" disabled>Accept and capture curated knowledge</button>
   </div>
  </details>
  <details id="operator-plan">
   <summary>Ranked acceptance checklist <span id="operator-plan-count" class="badge"></span></summary>
   <p class="muted smalltext">Move outcomes to set priority. Verification requires an existing file in this run. Saving the checklist does not close the run or grant provider credit.</p>
   <ol id="operator-checklist"></ol><div class="row"><button id="operator-add" type="button" class="small">Add outcome</button>
   <button id="operator-save" type="button" class="primary">Save checklist</button></div>
  </details>
  <details id="operator-diagnostics">
   <summary>Recovery evidence and dispatch receipts <span id="operator-issues" class="badge"></span></summary>
   <h3>Recovery evidence</h3><div id="operator-recovery"></div>
   <h3>Dispatch invocation receipts</h3><div id="operator-reuse"></div>
  </details>
  <details>
   <summary>Attach existing voice request</summary><p id="operator-voice-scope" class="muted smalltext"></p>
   <label class="label" for="operator-voice">Recent voice requests</label>
   <select id="operator-voice"></select><button id="operator-voice-attach" type="button" class="small" disabled>Attach request metadata to this run</button>
   <ul id="operator-voice-attached" aria-label="Attached voice requests"></ul>
  </details>
 </div>
</section>
'''

STYLE = r'''
.run-operations input,.run-operations textarea{font:inherit;background:var(--inset);color:var(--text);border:1px solid var(--line);border-radius:9px;padding:10px;max-width:100%}
.operator-head{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap}
.run-operations{margin-top:18px!important;overflow-wrap:anywhere}
.run-operations details{font-size:14px;color:var(--text);margin-top:12px;padding-top:0}
.run-operations summary{font-weight:650;padding:12px 0 4px}.run-operations summary .badge{margin-left:6px}
.run-operations #operator-status{color:var(--accent);margin-top:8px;font-size:14px}
.run-operations #operator-status.problem{color:var(--ws-bad)}
.run-operations #operator-coverage{margin-top:12px;background:var(--inset);padding:10px 14px;border-radius:8px;font-size:14px}
.run-operations #operator-form>input,.run-operations textarea,.run-operations #operator-form>select,.run-operations #operator-voice{display:block;width:min(100%,850px);margin:6px 0 12px}
.run-operations #operator-payload{font-family:ui-monospace,monospace;font-size:13px}
.run-operations details p{margin-top:6px}.run-operations button{white-space:normal}
.run-operations input:focus-visible,.run-operations textarea:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
.run-operations h3{margin-top:24px;margin-bottom:8px}.run-operations .label{margin-top:12px}
.run-operations pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:320px;overflow:auto;background:var(--inset);padding:12px;border-radius:9px}
#operator-checklist{padding-left:22px}
#operator-checklist li{margin:12px 0}
#operator-checklist li>div{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr) auto auto;gap:8px}
#operator-checklist input,#operator-checklist select{min-width:0;width:100%}
@media(max-width:900px){#operator-checklist li>div{grid-template-columns:repeat(2,minmax(0,1fr))}#operator-checklist input,#operator-checklist select{grid-column:1/-1}}
'''

JS = r'''
  let operatorKey = '', operatorData = null, checklistDraft = [], operatorEpoch=0;
  const operatorNode = (tag, text) => { const n=document.createElement(tag); if(text!==undefined)n.textContent=text;return n; };
  const operatorTuple = () => ({run_id:detail.id,owner:detail.owner,session:detail.session,generation:detail.generation});
  function operatorMessage(message,problem=false){
    $('operator-status').textContent=message;
    $('operator-status').classList.toggle('problem',problem);
  }
  function clearReview(){
    $('operator-note').value='';$('operator-payload').value='';
  }
  function resetOperations(){
    ++operatorEpoch;
    operatorKey='';operatorData=null;checklistDraft=[];
    $('operator-content').hidden=true;
    $('operator-context').textContent='Select a run to load its saved evidence.';
    $('operator-reload').disabled=true;$('review-total').textContent='';
    $('operator-reviewer').value='';clearReview();operatorMessage('');
    $('operator-content').querySelectorAll(':scope > details').forEach(panel=>panel.open=false);
  }
  function showOperations(data){
    const key=JSON.stringify([data.id,data.owner,data.session,data.generation]);
    if(key===operatorKey)return;
    resetOperations();operatorKey=key;
    $('operator-context').textContent=data.id+' · Generation '+data.generation;
    loadOperations();
  }
  async function loadOperations(){
    if(!detail)return;const key=++operatorEpoch;operatorMessage('Loading current saved evidence…');
    $('operator-reload').disabled=true;$('operator-content').inert=true;
    try{
      const value=await api('/api/operator?run='+encodeURIComponent(detail.id));if(key!==operatorEpoch)return;
      const previousTask=$('operator-task').value;
      operatorData=value;checklistDraft=value.checklist.items.map(row=>({...row,evidence:[...row.evidence]}));renderChecklist();
      const c=value.coverage;
      $('operator-coverage').textContent='Coverage preview · '+c.family_count+(c.family_count===1?' family':' families')+' verified'+
        (c.families.length?' ('+c.families.join(', ')+')':'')+'. Minimum of '+c.minimum_families+
        (c.minimum_met?' met.':' still pending.')+' Closeout checks still apply.';
      $('operator-coverage-notices').replaceChildren(...[...(c.warnings||[]),...(c.notices||[]).map(n=>n.job_id+': '+n.reason)].map(n=>operatorNode('li',n)));
      const recovery=value.tasks.filter(t=>t.recovery);$('operator-recovery').replaceChildren(...(recovery.length?recovery.map(t=>{const box=operatorNode('div');box.append(operatorNode('p',t.title+' · '+t.job_id+' · saved PID '+(t.recovery.process_pid??'unknown')+' · provider execution unknown · reservation '+t.recovery.reservation_state));const list=operatorNode('ol');t.recovery.checks.forEach(check=>list.append(operatorNode('li',check)));box.append(list,operatorNode('p',t.recovery.note),operatorNode('pre',JSON.stringify({process_status:t.recovery.process_status,local_process_terminated:t.recovery.local_process_terminated,saved_progress:t.recovery.saved_progress,termination:t.recovery.termination},null,2)));return box;}):[operatorNode('p','No uncertain task is recorded in this run.')]));
      const reused=value.tasks.flatMap(t=>t.invocations.filter(i=>i.reused).map(i=>({t,i})));$('operator-reuse').replaceChildren(...(reused.length?reused.map(({t,i})=>operatorNode('p','Reused assignment '+(i.assignment_id||'')+' · original job '+t.job_id+' · original task created '+i.original_created_at+' · invocation '+i.requested_at+' · no new inference')):[operatorNode('p','No reused assignments recorded for this run.')]));
      $('operator-task').replaceChildren(...value.tasks.filter(t=>t.status==='awaiting_review').map(t=>{const n=operatorNode('option',t.title+' · '+t.job_id);n.value=t.job_id;return n;}));
      if([...$('operator-task').options].some(option=>option.value===previousTask))$('operator-task').value=previousTask;
      else clearReview();
      showOperatorAnswer();
      const count=$('operator-task').options.length;
      $('operator-review').disabled=!count;
      $('operator-empty').hidden=Boolean(count);$('operator-form').hidden=!count;
      $('operator-remaining').textContent=count+' awaiting review';$('review-total').textContent=count?'('+count+')':'';
      $('operator-issues').textContent=recovery.length+' uncertain';
      $('operator-issues').classList.toggle('waiting',Boolean(recovery.length));
      $('operator-voice-scope').textContent='Project '+value.project_id+' · up to '+(value.voice.bounded||100)+' recent request metadata rows; no transcript bodies are copied.';
      $('operator-voice').replaceChildren(...value.voice.requests.map(r=>{const n=operatorNode('option',r.request_id+' · '+r.status+' · '+r.created_at);n.value=r.request_id;return n;}));
      $('operator-voice-attach').disabled=!value.voice.requests.length;
      renderVoiceAttachments(value.voice.attachments);
      $('operator-content').hidden=false;
      operatorMessage('');
    }catch(error){
      if(key===operatorEpoch)operatorMessage(error.message,true);
    }finally{
      if(key===operatorEpoch){$('operator-reload').disabled=false;$('operator-content').inert=false;}
    }
  }
  function showOperatorAnswer(){
    const task=operatorData?.tasks.find(t=>t.job_id===$('operator-task').value);
    $('operator-answer').textContent=task?.answer_preview||'No task answer is selected.';
    $('operator-answer-notice').textContent=task?.answer_truncated?'Preview limited to 12,000 characters. Read the full answer in this run’s Task Inbox before reviewing.':'';
  }
  function renderVoiceAttachments(requests){
    $('operator-voice-attached').replaceChildren(...(requests||[]).map(r=>operatorNode('li','Attached '+r.request_id+' · '+r.status+' · '+r.created_at)));
  }
  function renderChecklist(){
    $('operator-plan-count').textContent=checklistDraft.length+(checklistDraft.length===1?' outcome':' outcomes');
    $('operator-checklist').replaceChildren(...checklistDraft.map((item,index)=>{
      const li=operatorNode('li'),title=operatorNode('input');title.value=item.title;title.maxLength=160;title.setAttribute('aria-label','Outcome title');title.addEventListener('input',()=>item.title=title.value);
      const state=operatorNode('select');['pending','working','verified'].forEach(s=>{const n=operatorNode('option',s);n.value=s;state.append(n);});state.value=item.state;state.setAttribute('aria-label','Outcome state');state.addEventListener('change',()=>item.state=state.value);
      const evidence=operatorNode('input');evidence.value=item.evidence.join(', ');evidence.placeholder='review/test-report.json';evidence.setAttribute('aria-label','Evidence paths separated by commas');evidence.addEventListener('input',()=>item.evidence=evidence.value.split(',').map(s=>s.trim()).filter(Boolean));
      const up=operatorNode('button','Move up');up.type='button';up.disabled=index===0;up.addEventListener('click',()=>{[checklistDraft[index-1],checklistDraft[index]]=[item,checklistDraft[index-1]];renderChecklist();});
      const down=operatorNode('button','Move down');down.type='button';down.disabled=index===checklistDraft.length-1;down.addEventListener('click',()=>{[checklistDraft[index+1],checklistDraft[index]]=[item,checklistDraft[index+1]];renderChecklist();});
      const row=operatorNode('div');row.append(title,state,evidence,up,down);li.append(row);
      if(item.evidence_notice)li.append(operatorNode('p',item.evidence_notice));return li;
    }));
  }
  $('operator-add').addEventListener('click',()=>{
    checklistDraft.push({id:'outcome-'+crypto.randomUUID().replaceAll('-',''),title:'New outcome',state:'pending',evidence:[]});
    renderChecklist();
    const title=$('operator-checklist').lastChild.querySelector('input');
    title.focus();title.select();
  });
  $('operator-reload').addEventListener('click',loadOperations);
  $('operator-task').addEventListener('change',()=>{clearReview();showOperatorAnswer();});
  async function saveOperation(action) {
    if(!detail||!operatorData||$('operator-content').inert)return;
    const key=operatorEpoch;
    $('operator-content').inert=true;$('operator-reload').disabled=true;
    try{
      const done=await action(operatorTuple());
      if(key===operatorEpoch)done();
    }catch(error){
      if(key===operatorEpoch)operatorMessage(error.message,true);
    }finally{
      if(key===operatorEpoch){
        $('operator-content').inert=false;$('operator-reload').disabled=false;
        $('operator-status').focus();
      }
    }
  }
  $('operator-save').addEventListener('click',()=>saveOperation(async scope=>{
    const items=checklistDraft.map(({id,title,state,evidence})=>({id,title,state,evidence}));
    const result=await api('/api/checklist',{...scope,items});
    return ()=>operatorMessage('Checklist saved. '+result.items.length+' outcomes.');
  }));
  $('operator-review').addEventListener('click',()=>saveOperation(async scope=>{
    const task=operatorData.tasks.find(t=>t.job_id===$('operator-task').value);
    if(!task)throw Error('Select a task awaiting review.');
    let payload;
    try{payload=JSON.parse($('operator-payload').value);}
    catch{throw Error('Enter valid JSON for the knowledge you reviewed.');}
    const result=await api('/api/task-review',{...scope,job_id:task.job_id,source_sha256:task.source_sha256,
      reviewer:$('operator-reviewer').value,note:$('operator-note').value,curated_payload:payload});
    return ()=>{
      $('operator-review').disabled=true;
      operatorMessage('Review: '+result.status+'. Memory capture: '+(result.memory_outcome?.status||'unknown')+'. Refresh saved evidence before another review.');
    };
  }));
  $('operator-voice-attach').addEventListener('click',()=>saveOperation(async scope=>{
    const result=await api('/api/voice-attach',{...scope,project_id:operatorData.project_id,request_id:$('operator-voice').value});
    return ()=>{renderVoiceAttachments(result.requests);operatorMessage('Attached request metadata. '+result.requests.length+' total attachments.');};
  }));
  $('operator-payload').placeholder=JSON.stringify({kind:'fact',title:'Reviewed finding',content:'Enter the specific verified knowledge to retain.'},null,2);
'''
