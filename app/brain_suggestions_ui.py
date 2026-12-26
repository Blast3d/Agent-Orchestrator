"""Local review of proposed relationships, kept separate from the approved graph."""

STYLE = r'''
[data-brain-graph-panel] {container-type:inline-size;overflow-wrap:anywhere}
[data-brain-graph-panel] .panel-head {flex-wrap:wrap}
.brain-map-tools,.brain-map-key,.link-row,.link-actions,.link-review-head {display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.brain-map-tools,.brain-map-key {font-size:12px}
.brain-map-tools select,.link-review select {width:auto;max-width:100%;padding:6px 9px}
.brain-map-tools button,.link-review button {font-size:13px;padding:7px 11px}
.brain-map-tools button[aria-pressed=true],.link-choice[aria-current=true] {color:var(--mint);background:var(--ws-nav-current);border-color:var(--mint)}
.brain-map-tools .map-mode {display:inline-flex;gap:6px;align-items:center;border-radius:20px}
.brain-map-tools .map-mode span {font-variant-numeric:tabular-nums;font-size:11px}
.brain-map-tools .map-limits {margin-left:auto}
.brain-map-key {gap:6px 15px;color:var(--muted)}
.brain-map-key span {display:inline-flex;align-items:center;gap:6px;min-width:0}
.brain-map-key i {width:10px;height:10px;border-radius:50%;flex:none}
.brain-map-key .cross-sample {width:22px;height:0;border-radius:0;border-top:2px dashed var(--ws-violet)}
.link-review {font-size:13px;border-bottom:1px solid var(--line);padding:16px 22px;background:var(--ws-surface-2)}
.link-review-head {justify-content:space-between;gap:10px}
.link-review-head strong {font-size:14px;display:block}
.link-review small,.link-review p,.link-review .link-label {color:var(--muted);margin:0;line-height:1.5}
.link-review small,.link-review .link-label {font-size:12px}
.link-review .link-label {font-weight:600}
.link-review .link-note {min-height:65px;padding:8px 10px;background:var(--panel);margin-top:4px}
.link-review .link-check {display:flex;gap:8px;align-items:flex-start;cursor:pointer}
.link-review .link-check input {width:16px;height:16px;margin:2px 0 0;flex:none;accent-color:var(--mint)}
.link-review [role=status]:not(:empty) {margin-top:8px;color:var(--mint)}
.link-review [role=status].problem {color:var(--red)}
.link-detail [role=alert] {color:var(--red)}
.link-detail [role=alert]:empty {display:none}
.link-review .link-row {margin:12px 0;gap:10px}
.link-review .link-row p {flex:1 1 230px}
.link-browser {display:grid;grid-template-columns:minmax(190px,27%) minmax(0,1fr);gap:14px}
.link-choices {display:flex;flex-direction:column;gap:6px;max-height:450px;overflow:auto;min-width:0;padding:5px}
.link-choice {display:grid;gap:3px;justify-items:start;background:var(--panel);text-align:left;width:100%;flex:none}
.link-pagination {display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px}
.link-pagination small {margin-right:auto}
.link-pagination label {display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.link-choice strong {display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.link-choice small {font-variant-numeric:tabular-nums}
.link-detail {min-width:0;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px;display:grid;align-content:start;gap:12px}
.link-proof {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,205px),1fr));gap:12px}
.link-proof article {min-width:0;padding-left:12px;border-left:3px solid var(--mint)}
.link-proof article+article {border-left-color:var(--ws-violet)}
.link-proof h3 {font-size:14px;line-height:1.4;margin:3px 0}
.link-proof p {white-space:pre-wrap;max-height:12em;overflow:auto}
.link-detail .link-direction {color:var(--text);border-radius:7px;background:var(--ws-surface-2);padding:8px 10px}
.link-review .link-metric {font-size:12px;padding:4px 9px;border-radius:7px;background:var(--ws-chip);font-variant-numeric:tabular-nums}
.link-review .link-alert {color:var(--ws-warn);font-weight:600}
.link-review .link-kind {color:var(--mint);font-weight:600}
.link-review .link-choice:hover {border-color:var(--mint)}
@container (max-width:700px) {
  .link-review {padding:14px}
  .link-browser {grid-template-columns:minmax(0,1fr)}
  .link-choices {max-height:150px}
  .link-detail {padding:12px}
  .brain-map-tools .map-limits {margin-left:0}
}

/* Separate pending proposals from the map's approved evidence. */
[data-brain-graph-panel] .link-review{background:var(--ws-surface-2);padding:12px 18px}
[data-brain-graph-panel] .link-review-head strong{font-weight:640;font-size:15px}
.link-review-head .review-open{background:var(--ws-accent);border-color:var(--ws-accent);color:var(--ws-accent-ink);font-weight:600}
.link-review .link-fast{font-variant-numeric:tabular-nums;color:var(--ws-accent);font-weight:600;background:var(--ws-surface)}
.link-review .link-fast[aria-pressed=true]{box-shadow:inset 0 0 0 1px var(--ws-accent)}
.link-review .link-pagination{padding:8px 0;flex-wrap:wrap}
.link-review .link-row p{font-size:13px;max-width:70ch;color:var(--ws-muted)}
.link-review .link-proof article{padding:6px 12px;background:var(--ws-surface-2);border-radius:0 8px 8px 0}
.link-detail .link-proof p{font-size:14px;color:var(--ws-text);line-height:1.5}
.link-review .link-choice{padding:11px;gap:5px}
.link-review .link-choice strong,.link-review .link-proof h3{font-size:14px;line-height:1.35}
.link-review .link-choices{max-height:min(64vh,580px);scrollbar-gutter:stable}
.link-review .link-review-head button{min-height:36px}
.link-review .link-review-head .link-actions{flex-wrap:wrap}
.brain-map-tools{row-gap:10px}
.brain-map-tools .map-mode{border-radius:8px}
.brain-map-tools .map-mode span{font-size:12px;opacity:.85}
.brain-map-key{gap:5px 13px}
.brain-map-pane{padding-top:12px}
.brain-canvas-toolbar input{font-size:14px}
[data-brain-graph-panel] .brain-canvas-toolbar button{min-height:34px}
.brain-canvas-toolbar [aria-label="Zoom in"],.brain-canvas-toolbar [aria-label="Zoom out"]{font-weight:700!important;min-width:35px}
.brain-canvas-search{min-width:0}
[data-brain-graph-panel] .map-filter-toggle{display:none}
.brain-canvas-search>label{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
.brain-canvas-search input{font-size:14px!important}
.brain-canvas-help{font-size:13px;color:var(--ws-muted)}
.brain-canvas-help summary{cursor:pointer;font-weight:600}
[data-map-preview] .brain-map-tools,[data-map-preview] .brain-canvas-toolbar,[data-map-preview] .brain-canvas-help,[data-map-preview] .brain-canvas-search{display:none!important}
[data-map-preview] .brain-map-pane{padding:10px 16px}
[data-map-preview] canvas{height:clamp(240px,35vh,345px)!important}
[data-map-preview] .graph-caption{padding-top:6px}
@container (min-width:740px){
 [data-brain-graph-panel]:not([data-map-preview]) [data-graph-node-count]{display:grid!important;grid-template-columns:minmax(185px,1fr) auto;align-items:center}
 [data-graph-node-count]>*{grid-column:1/-1}
 [data-graph-node-count]>.brain-canvas-toolbar{grid-column:2;grid-row:1}
 [data-graph-node-count]>.brain-canvas-search{grid-column:1;grid-row:1}
 [data-graph-node-count]:has(.brain-canvas-search input:not(:placeholder-shown))>.brain-canvas-search{grid-column:1/-1;grid-row:2}
 [data-graph-node-count]:has(.brain-canvas-search input:not(:placeholder-shown))>.brain-canvas-toolbar{grid-column:1/-1}
}
@container (max-width:700px){
 [data-brain-graph-panel] .map-filter-toggle{display:flex;align-items:center;justify-content:space-between;
   margin:12px 12px 0;width:calc(100% - 24px);text-align:left;white-space:normal;background:var(--ws-surface-2)}
 .map-filter-toggle::after{content:"+";font-size:16px}
 .map-filter-toggle[aria-expanded=true]::after{content:"−"}
 .map-filter-toggle[aria-expanded=false]+.brain-map-tools{display:none}
 .link-review .link-choices{max-height:147px}
 .link-review .link-proof p{max-height:8em}
 .link-review .link-review-head{gap:8px}
 .link-review .link-actions{gap:6px}
 [data-brain-graph-panel] .link-review{padding:12px}
 .link-review .link-review-head button{padding:6px 9px}
 .link-review .link-review-head .link-actions:has(.review-open[aria-expanded=true]){width:100%}
 .link-review-head .link-actions:has(.review-open[aria-expanded=false]) button:not(.review-open){display:none}
 .brain-map-tools .map-mode{flex:1 1 auto;justify-content:center}
 .brain-map-tools{gap:6px}
 .brain-map-tools .map-limits{margin:0;flex:1;display:flex;align-items:center;gap:6px}
 .brain-map-key{font-size:12px}
 .brain-map-pane canvas{height:clamp(280px,45vh,440px)!important}
 .brain-canvas-toolbar>button{flex:1 0 auto}
}
'''

SCRIPT = r'''
function createLinkReview(project, onAccepted, onApprovalBusy) {
  const section = el('section','link-review');
  section.setAttribute('aria-label','Connection suggestions');
  const header = el('div','link-review-head');
  const summary = el('div'), title = el('strong','','Connection suggestions'), counts = el('small','','Checking the review queue…');
  const controls = el('div','link-actions');
  const expand = button('Review suggestions', () => toggle(!body.hidden));
  expand.setAttribute('aria-expanded','false');
  const refresh = button('Refresh list', () => request());
  const body = el('div'), status = el('p');
  body.id = 'brain-link-review';
  expand.setAttribute('aria-controls',body.id);
  body.hidden = true;
  status.setAttribute('role','status');
  summary.append(title,counts);
  expand.classList.add('review-open');
  const priority = button('',()=>{toggle(false);request(undefined,1,'jev');},'link-fast');
  const foreign = button('',()=>{toggle(false);request(undefined,1,'cross');},'link-fast');
  priority.hidden=foreign.hidden=true;
  controls.append(priority,foreign,refresh,expand);
  header.append(summary,controls);
  section.append(header,status,body);
  let snapshot, selectedId, busy=false, disposed=false;
  const pageSize=30, drafts=new Map();
  const kinds = {candidate:'Suggested link',duplicate:'Possible duplicate',conflict:'Possible conflict',stale:'Check freshness'};
  const relations = {related_to:'Related to',supports:'Supports',depends_on:'Depends on',solves:'Solves',contradicts:'Contradicts'};
  const filters = {all:'All',cross:'Cross-project',duplicates:'Possible duplicates',conflicts:'Possible conflicts',
    stale:'Check freshness',jev:'JEV suggested'};
  const current = () => !disposed && section.isConnected && state.project===project;
  function message(text, problem=false) {
    status.textContent=text;
    status.classList.toggle('problem',problem);
  }
  function toggle(hide) {
    body.hidden=hide;
    expand.setAttribute('aria-expanded',String(!hide));
    expand.textContent=hide?'Review suggestions':'Close review';
    if(hide){priority.setAttribute('aria-pressed','false');foreign.setAttribute('aria-pressed','false');}
    if(!hide && !snapshot && !busy)request();
  }
  function percent(value) {
    return Number.isFinite(value)?Math.round(value*100)+'%':'unrated';
  }
  function render() {
    const items=snapshot.items.slice(0,pageSize);
    const pending=Number(snapshot.pending), page=snapshot.page||1;
    // Rechecking expired evidence can empty the last page after the server sliced it.
    const pages=Math.max(page,Math.ceil(pending/pageSize));
    const filter=snapshot.filter||'all',total=Number(snapshot.total??pending);
    title.textContent=total.toLocaleString()+' suggested '+(total===1?'connection':'connections');
    counts.textContent=(snapshot.scanned_at||snapshot.scanned?'Last scan · '+Number(snapshot.scanned).toLocaleString()+
      ' scanned · '+Number(snapshot.isolated).toLocaleString()+' isolated':'No scans yet')+' · Background '+(snapshot.enabled?'on':'off');
    for(const [action,n,label,id] of [[priority,snapshot.prioritized,'JEV picks','jev'],[foreign,snapshot.foreign,'Cross-project','cross']]){
      action.hidden=!n;
      action.textContent=Number(n||0).toLocaleString()+' '+label;
      action.setAttribute('aria-pressed',String(!body.hidden&&filter===id));
    }
    counts.title=snapshot.scanned_at?new Date(snapshot.scanned_at).toLocaleString():'';
    body.replaceChildren();
    const tools=el('div','link-row');
    const toggleScan=button(snapshot.enabled?'Disable background scans':'Enable background scans',()=>
      request({action:snapshot.enabled?'disable':'enable'}));
    const scopeHint=project==='agent-orchestrator'||project==='openwhispr'
      ? ' Cross-project comparisons stay local and require scans in both Agent Orchestrator and OpenWhispr.':'';
    tools.append(el('p','','Background scans can make paid JEV calls to review pairs from this project.'+
      scopeHint+' You decide which links to keep.'),toggleScan,button('Scan locally',()=>request({action:'scan'})));
    body.append(tools);
    if(snapshot.last_error)body.append(el('p','link-alert','Last scan issue · '+snapshot.last_error));
    const pager=el('div','link-pagination'), filterBy=el('select');
    const filterLabel=el('label','','Show');
    filterBy.setAttribute('aria-label','Filter suggestions');
    for(const [id,name] of Object.entries(filters))filterBy.append(new Option(name,id,false,id===filter));
    filterBy.onchange=()=>{
      const next=filterBy.value;
      filterBy.value=filter;
      request(undefined,1,next);
    };
    filterLabel.append(filterBy);
    pager.append(filterLabel,el('small','',pending.toLocaleString()+' of '+total.toLocaleString()+
      (total===1?' suggestion':' suggestions')));
    if(pages>1) {
      const select=el('select');
      select.setAttribute('aria-label','Suggestion page');
      for(let i=1;i<=pages;i++)select.append(new Option('Page '+i+' of '+pages,i,false,i===page));
      select.onchange=()=>{const next=Number(select.value);select.value=String(page);request(undefined,next);};
      const prev=button('Previous',()=>request(undefined,page-1));
      const next=button('Next',()=>request(undefined,page+1));
      prev.disabled=page===1;next.disabled=page===pages;
      pager.append(prev,select,next);
    }
    body.append(pager);
    if(!items.length) {
      body.append(el('p','',pending?'No current suggestions on this page. Scan locally to refresh the queue.':
        filter!=='all'?'No matches for this filter. Choose All to see the full queue.':
        'No suggestions to review. Scan locally to check for new connections.'));
      return;
    }
    const browser=el('div','link-browser'), list=el('div','link-choices'), detail=el('div','link-detail');
    list.setAttribute('role','group');list.setAttribute('aria-label','Pending suggestions');
    browser.append(list,detail);
    body.append(browser);
    const selected=items.find(item=>item.id===selectedId)||items[0];
    const choices=[];
    function choose(item){
      selectedId=item.id;
      choices.forEach((choice,i)=>choice.setAttribute('aria-current',String(items[i]===item)));
      detail.replaceChildren();
      const stale=item.kind==='stale', foreign=item.cross_project===true||Boolean(item.target_project_id&&item.target_project_id!==project);
      const metrics=el('div','link-actions');
      metrics.append(el('span','link-kind',kinds[item.kind]||'Suggested link'));
      if(!stale)metrics.append(el('span','link-metric','Local match '+percent(item.score)));
      if(foreign)metrics.append(el('span','link-metric','Cross-project · local only'));
      else if(!stale)metrics.append(el('span','link-metric','JEV '+({local:'not requested',none:'found no link',screened:'found a connection',suggested:'suggested a relationship'}[item.jev_status]||
        String(item.jev_status||'not requested').replaceAll('_',' '))+
        (Number.isFinite(item.confidence)?' · '+percent(item.confidence)+' confidence':'')));
      detail.append(metrics);
      const evidence=el('div','link-proof');
      function excerpt(role,scope,name,text) {
        const article=el('article');
        article.append(el('span','link-label',role+' · '+scope),el('h3','',name||'Untitled memory'),el('p','',text||'No excerpt available.'));
        return article;
      }
      const source=excerpt(stale?'Memory':'From',project,item.source_title,item.source_excerpt);
      const target=stale?null:excerpt('To',item.target_project_id||project,item.target_title,item.target_excerpt);
      if(stale)evidence.append(source);
      detail.append(evidence);
      if(item.signals?.length)detail.append(el('p','',item.signals.join(' · ')));
      if(stale||item.kind==='duplicate'||item.kind==='conflict')detail.append(el('p','link-alert',
        stale?'Check the original record in the library. Dismissing this reminder leaves the memory unchanged.':
        'Review the evidence carefully. Linking preserves both records.'));
      const actions=el('div','link-actions');
      const dismiss=button('Dismiss',()=>request({action:'dismiss',id:item.id}));
      if(!stale){
        const relation=el('select');
        relation.setAttribute('aria-label','Suggested relationship');
        Object.entries(relations).forEach(([value,name])=>{const option=el('option','',name);option.value=value;relation.append(option);});
        const draft=drafts.get(item.id);
        relation.value=draft?.relation||(Object.hasOwn(relations,item.relation)?item.relation:'related_to');
        const chooseRelation=el('div','link-actions');
        const relationLabel=el('label','link-actions','Relationship');
        relationLabel.append(relation);chooseRelation.append(relationLabel);
        const reverse=el('input');reverse.type='checkbox';
        if(!foreign) {
          reverse.checked=Boolean(draft?.reverse);
          const toggle=el('label','link-check');
          toggle.append(reverse,document.createTextNode('Reverse direction'));
          chooseRelation.append(toggle);
        }
        const direction=el('p','link-direction');
        direction.setAttribute('aria-live','polite');
        function showDirection() {
          const [from,to]=reverse.checked?[target,source]:[source,target];
          from.firstChild.textContent='From · '+project;
          to.firstChild.textContent='To · '+(item.target_project_id||project);
          evidence.replaceChildren(from,to);
          direction.replaceChildren(
            document.createTextNode(from.querySelector('h3').textContent),
            el('strong','',' → '+relations[relation.value].toLowerCase()+' → '),
            document.createTextNode(to.querySelector('h3').textContent));
        }
        showDirection();
        detail.append(chooseRelation,direction);
        const noteLabel=el('label','','Why does this link apply?');
        const note=el('textarea','link-note');
        const validation=el('p');
        validation.setAttribute('role','alert');
        validation.id='suggestion-validation';
        note.setAttribute('aria-describedby',validation.id);
        note.maxLength=500;note.minLength=20;
        note.placeholder='Explain the evidence in 20–500 characters';
        note.value=draft?.note||'';
        function edit() {
          validation.textContent='';
          message('');
          drafts.set(item.id,{note:note.value,relation:relation.value,reverse:reverse.checked});
        }
        note.oninput=edit;
        relation.onchange=reverse.onchange=()=>{edit();showDirection();};
        noteLabel.append(note);detail.append(noteLabel);
        const consent=el('input');consent.type='checkbox';
        if(foreign) {
          consent.setAttribute('aria-describedby',validation.id);
          consent.onchange=()=>{validation.textContent='';message('');};
          const reuse=el('label','link-check');
          reuse.append(consent,el('span','','Reuse this evidence from '+item.target_project_id+' in '+project+
            '. This allows recall and configured providers in this project to use the reviewed reference.'));
          detail.append(reuse);
        }
        detail.append(validation);
        const accept=button(foreign?'Reuse and connect':'Approve connection',()=>{
          const reason=note.value.trim();
          const length=Array.from(reason).length;
          if(length<20||length>500){validation.textContent='Explain this connection in 20–500 characters.';note.focus();return;}
          if(foreign&&!consent.checked){validation.textContent='Confirm reuse across projects before connecting.';consent.focus();return;}
          const approval=foreign?{reuse:true}:reverse.checked?{reverse:true}:{};
          request({action:'accept',id:item.id,relation:relation.value,note:reason,...approval});
        },'primary');
        actions.append(accept);
        if(!foreign&&item.jev_status!=='checking')actions.append(button('Ask JEV (paid)',()=>request({action:'judge',id:item.id})));
      }
      actions.append(dismiss);detail.append(actions);
    }
    for(const item of items){
      const choice=button('',()=>{message('');choose(item);choice.scrollIntoView({block:'nearest'});},'link-choice');
      choice.append(el('small','',kinds[item.kind]||'Suggested link'),el('strong','',item.source_title||item.source_id));
      if(item.kind!=='stale')choice.append(el('small','','→ '+(item.target_title||item.target_id)));
      choices.push(choice);list.append(choice);
    }
    choose(selected);
    if(selected!==items[0])list.scrollTop=choices[items.indexOf(selected)].offsetTop-choices[0].offsetTop;
  }
  async function request(change, page=snapshot?.page||1, filter=snapshot?.filter||'all') {
    if(!current()||busy)return;
    busy=true;
    section.setAttribute('aria-busy','true');
    const focused=document.activeElement?.getAttribute('aria-label');
    const controls=Array.from(section.querySelectorAll(':enabled'));
    controls.forEach(control=>control.disabled=true);
    const action=change?.action;
    if(action==='accept')onApprovalBusy(true);
    message(action==='judge'?'Requesting JEV advice…':action==='scan'?'Scanning locally…':change?'Saving…':'');
    try {
      const query=projectQuery()+'&page='+page+(filter==='all'?'':'&filter='+encodeURIComponent(filter));
      const payload=change?{project_id:project,page,filter,...change}:undefined;
      const reply=await api('/api/suggestions'+(change?'':query),payload,action==='judge'?70000:15000);
      if(!current())return;
      if(reply?.project_id!==project||!Array.isArray(reply.items)||(reply.filter||'all')!==filter)
        throw Error('Suggestions did not match the active project and filter.');
      if(action==='accept'||action==='dismiss')drafts.delete(change.id);
      snapshot=reply;render();
      if(focused==='Filter suggestions'||focused==='Suggestion page')
        section.querySelector('[aria-label="'+focused+'"]')?.focus({preventScroll:true});
      message(reply.message||(action==='accept'?'Connection approved.':action==='dismiss'?'Suggestion dismissed.':''));
      if(action==='accept')onAccepted();
    } catch(error) {
      if(!current())return;
      if(!snapshot)counts.textContent='Suggestions unavailable';
      const advice=action==='judge'?' A paid call may still finish. Refresh the list before requesting another review.':
        change?' Refresh the list to check the result before retrying.':'';
      message(error.message+advice,true);
    } finally {
      if(action==='accept')onApprovalBusy(false);
      busy=false;
      controls.forEach(control=>control.disabled=false);
      section.removeAttribute('aria-busy');
    }
  }
  queueMicrotask(()=>{if(state.projectInitialized&&current())request();});
  return {element:section, refresh:()=>request(), destroy:()=>{disposed=true;drafts.clear();}};
}
'''
