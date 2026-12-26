"""Per-result review controls. Load only when opened, without another search."""

STYLE = r"""
.recall-review {container-type:inline-size;min-width:0;padding:14px 18px;margin:12px 0;
  border:1px solid var(--line);border-radius:12px;background:var(--ws-surface-2);font-size:13px}
.recall-review summary {cursor:pointer;font-weight:650;font-size:14px}
.recall-review p,.recall-review small {line-height:1.5;overflow-wrap:anywhere;margin:7px 0}
.recall-review .field {min-width:0;font-weight:600;font-size:13px}
.recall-review .form-grid {gap:12px;margin-top:14px}
.recall-review :is(select,input,textarea) {min-width:0;background:var(--ws-surface);font-size:14px;font-weight:400}
.recall-review textarea {min-height:70px}
.recall-review .form-actions {display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin-top:12px}
.recall-review .form-actions button {font-size:13px}
.recall-review .form-actions p {font-size:13px;color:var(--ws-good)}
.recall-review .form-actions .inline-error {color:var(--ws-bad)}
.recall-review .recall-review {background:none;border:none;border-top:1px solid var(--line);border-radius:0;
  margin:14px 0 0;padding:12px 0 0}
.recall-tallies {display:grid;gap:10px 16px;grid-template-columns:repeat(5,1fr);font-size:12px;
  background:var(--ws-surface);border-radius:8px;padding:12px 14px;margin:12px 0;color:var(--muted)}
.recall-tallies strong {display:block;line-height:1.25;font-size:21px;color:var(--text);font-variant-numeric:tabular-nums}
.recall-review .recall-estimate {font-size:14px;font-weight:600;color:var(--mint)}
@container (max-width:635px) {
  .recall-review .form-grid {grid-template-columns:minmax(0,1fr)}
  .recall-tallies {grid-template-columns:minmax(0,1fr);gap:6px}
  .recall-tallies span {display:flex;justify-content:space-between;align-items:center;font-size:13px}
  .recall-tallies strong {order:1;font-size:15px}
}
"""

SCRIPT = r"""
const recallOutcomes = [
  ['helped','Helped'],['prevented_mistake','Prevented a mistake'],
  ['saved_time','Saved time'],['irrelevant','Irrelevant'],['harmed','Harmed the result']
];
function recallTotalsPanel(){
  const project=state.project, panel=el('details','recall-review'), totals=el('div');
  panel.append(el('summary','','Usefulness across this project'),totals);
  let tick=0;
  async function update(){
    const seq=++tick;
    if(!panel.open||project!==state.project)return;
    totals.textContent='Checking retained reviews…';
    try{
      const data=await api('/api/usefulness?'+new URLSearchParams({project_id:project}));
      if(seq!==tick||project!==state.project||!panel.isConnected)return;
      const counts=el('div','recall-tallies');
      for(const [key,label] of recallOutcomes){
        const value=el('span');
        value.append(el('strong','',data.counts[key]),document.createTextNode(label));
        counts.append(value);
      }
      totals.replaceChildren(el('p','muted',data.retained_recalls+' retained recalls · '+
        data.returned_items+' results returned, including repeats'),
        el('p','',data.reviewed+' current reviews · '+data.recall_reviews+
          ' from recall results · '+data.task_reviews+' from accepted tasks'),counts,
        el('p','recall-estimate',data.estimated_minutes==null?'No saved-time estimates yet.':
          data.estimated_minutes+' minutes saved, estimated by reviewers.'),
        el('small','muted',(data.truncated?'Last '+data.limit+' reviews only. ':'')+
          (data.excluded?data.excluded+' reviews excluded because the evidence changed or could not be checked. ':'')+
          'Each memory counts once per retained recall. These judgments do not measure provider reading or prove causation.'));
    }catch(error){if(seq===tick)totals.textContent=error.message;}
  }
  panel.addEventListener('toggle',update);
  panel.dataset.recallTotals='true';
  panel.addEventListener('recall-saved',update);
  return panel;
}

function recallReviewPanel(found,task=null){
  const project=state.project, trace=found.trace_id, job=task?.job_id||null;
  const panel=el('details','recall-review'), body=el('div');
  if(!trace||(!task&&!found.results?.length))return el('div');
  panel.append(el('summary','',task?'Review individual memories supplied to this task':'Did these search results help?'),body);
  let loading=false, ready=false;
  panel.addEventListener('toggle',async()=>{
    if(!panel.open||ready||loading||project!==state.project)return;
    loading=true;
    body.textContent='Checking memory sources…';
    try{
      const query=new URLSearchParams({project_id:project,trace_id:trace});
      if(job)query.set('job_id',job);
      const data=await api('/api/usefulness?'+query);
      if(!panel.isConnected||project!==state.project)return;
      if(job&&(data.task_binding?.[0]!==task.source_sha256||data.task_binding?.[1]!==task.context_binding_sha256))
        throw Error('The task evidence changed. Reopen the task before reviewing it.');
      const displayed=job?found.memory_ids:found.results.map(row=>row.id);
      const items=data.items.filter(item=>displayed.includes(item.memory_id));
      body.replaceChildren(el('p','muted',job?
        'Compare the saved request with the accepted answer below. Provider reading is unknown.':
        'Rate one memory from this search. A search result does not establish worker use.'));
      if(data.excluded)body.append(el('p','muted',data.excluded+' items unavailable for review in this recall.'));
      if(items.length)body.append(recallReviewForm(project,trace,job,items));
      else body.append(el('p','','No current memories to review.'));
      body.append(recallTotalsPanel());
      ready=true;
    }catch(error){body.textContent=error.message;}
    finally{loading=false;}
  });
  return panel;
}

function recallReviewForm(project,trace,job,items){
  const form=el('form'),grid=el('div','form-grid'),message=el('p','muted');
  message.setAttribute('role','status');
  function field(name,tag,full=false){
    const label=el('label','field'+(full?' full':''),name), input=el(tag);
    input.setAttribute('aria-label',name);input.required=true;
    label.append(input);grid.append(label);return input;
  }
  function option(select,value,label){
    const node=el('option','',label);node.value=value;select.append(node);
  }
  const memory=field('Memory','select',true),outcome=field('Outcome','select');
  items.forEach((item,index)=>option(memory,item.memory_id,(index+1)+'. '+item.title));
  option(outcome,'','Choose an outcome');
  for(const [key,label] of recallOutcomes)option(outcome,key,label);
  const minutes=field('Estimated minutes saved','input');
  minutes.type='number';minutes.min='1';minutes.max='1440';minutes.step='1';
  const note=field('What difference did it make?','textarea',true);
  note.minLength=3;note.maxLength=300;note.rows=2;
  const save=el('button','primary','Save memory review'),actions=el('div','form-actions');
  save.type='submit';actions.append(message,save);
  form.append(grid,actions);
  const selected=()=>items.find(item=>item.memory_id===memory.value);
  function showMinutes(){
    const visible=outcome.value==='saved_time';
    minutes.disabled=!visible;minutes.required=visible;
    minutes.parentElement.className=visible?'field':'';
    minutes.parentElement.hidden=!visible;
  }
  function load(){
    const previous=selected()?.review;
    outcome.value=previous?.outcome||'';
    minutes.value=previous?.minutes??'';
    note.value=previous?.note||'';
    save.textContent=previous?'Update memory review':'Save memory review';
    message.className='muted';message.textContent=previous?'Reviewed '+date(previous.reviewed_at):'';
    showMinutes();
  }
  memory.addEventListener('change',load);outcome.addEventListener('change',showMinutes);
  load();
  form.addEventListener('submit',async event=>{
    event.preventDefault();
    if(save.disabled||project!==state.project)return;
    const item=selected();
    save.disabled=memory.disabled=outcome.disabled=minutes.disabled=note.disabled=true;
    message.textContent='Saving…';
    try{
      const result=await api('/api/usefulness',{project_id:project,trace_id:trace,job_id:job,
        memory_id:item.memory_id,outcome:outcome.value,note:note.value,expected_revision:item.revision,
        minutes:outcome.value==='saved_time'?Number(minutes.value):null});
      if(project!==state.project||!form.isConnected)return;
      item.review=result.review;item.revision=result.revision;
      load();
      message.textContent='Review saved for this memory and recall.';
      document.querySelectorAll('[data-recall-totals]').forEach(node=>node.dispatchEvent(new Event('recall-saved')));
    }catch(error){message.className='inline-error';message.textContent=error.message;}
    finally{save.disabled=memory.disabled=outcome.disabled=note.disabled=false;showMinutes();}
  });
  return form;
}
"""
