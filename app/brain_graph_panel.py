"""Scope-bound lifecycle and loading for the large relationship graph."""
from brain_suggestions_ui import SCRIPT as REVIEW_SCRIPT

SCRIPT = REVIEW_SCRIPT + r'''
let graphController = null;
let graphReview = null;
let graphRequest = null;
let graphEpoch = 0;
let graphLimit = 3000;
let graphCache = null;
let graphView3D = false;
try { graphView3D = localStorage.getItem('brain-graph-mode') === '3d'; } catch (_) {}
function disposeGraphView() {
  graphReview?.destroy();
  graphReview = null;
  disposeGraphCanvas();
}
function disposeGraphCanvas() {
  ++graphEpoch;
  if (graphRequest) graphRequest.abort();
  graphRequest = null;
  if (graphController) graphController.destroy();
  graphController = null;
}
function graphPanel() {
  const project=state.project;
  const result = panel('Relationship map','Only approved memories and connections appear on the map.');
  result.node.dataset.brainGraphPanel = 'true';
  if(state.view==='overview')result.node.dataset.mapPreview='true';
  result.node.style.minWidth = '0';
  const legend = el('div','legend');
  const palette={fact:'var(--ws-kind-fact)',preference:'var(--ws-kind-preference)',episode:'var(--ws-kind-episode)',procedure:'var(--ws-kind-procedure)'};
  Object.keys(kinds).forEach(kind=>{const item=el('span','',kind[0].toUpperCase()+kind.slice(1));item.style.color=palette[kind];legend.append(item);});
  if(state.view==='graph'){
    graphReview=createLinkReview(project,()=>{
      graphCache=null;
      state.pending=Math.max(1,state.pending||0);
      renderRefreshButton();
      load(true);
    },busy=>{controls.inert=busy;host.inert=busy;});
    result.node.append(graphReview.element);
  }else if(state.view==='overview')result.header.append(button('Review connections',()=>setView('graph')));
  const controls=el('div','panel-body brain-map-tools');
  controls.style.paddingBottom='0';
  if(state.view==='graph'){
    const filters=button('Map filters',()=>{
      const expanded=filters.getAttribute('aria-expanded')==='true';
      filters.setAttribute('aria-expanded',String(!expanded));
    },'map-filter-toggle');
    filters.setAttribute('aria-expanded','false');
    controls.id='map-filter-options';
    filters.setAttribute('aria-controls',controls.id);
    result.node.append(filters);
  }
  let mode='all', grouped=false;
  const modes=new Map();
  for(const [key,name] of [['all','All'],['isolated','Isolated'],['linked','Linked'],['cross','Cross-project']]){
    const pick=button(name,()=>{if(mode!==key){mode=key;load();}},'map-mode');
    pick.setAttribute('aria-label',name);
    pick.title=(key==='isolated'?'No connections in this map':key==='cross'?'Connections to approved references from other projects':name+' memories');
    const count=el('span');pick.append(count);
    modes.set(key,{pick,count});controls.append(pick);
  }
  const group=button('Group by project',()=>{
    grouped=!grouped;
    if(grouped)saveMode(false);
    load();
  });
  group.title='Group approved references by their original project on the 2D map';
  const label=el('label','map-limits','Show up to ');const choice=el('select');choice.setAttribute('aria-label','Map node limit');
  [3000,5000,10000].forEach(limit=>{const option=el('option','',limit.toLocaleString()+' memories');option.value=String(limit);choice.append(option);});choice.value=String(graphLimit);
  label.append(choice);controls.append(group,label);
  const keyLine=el('div','brain-map-key');
  keyLine.style.flexBasis='100%';
  controls.append(keyLine);
  function refreshCounts(snapshot) {
    for(const [key,{count}] of modes)count.textContent=snapshot.counts[key].toLocaleString();
    const filters=result.node.querySelector('.map-filter-toggle');
    if(filters)filters.textContent='Map filters · '+modes.get(mode).pick.getAttribute('aria-label')+
      ' ('+snapshot.counts[mode].toLocaleString()+')'+(grouped?' · By project':'');
    showKey(snapshot);
  }
  function saveMode(value) {
    graphView3D=value;
    try{localStorage.setItem('brain-graph-mode',value?'3d':'2d');}catch(_){}
  }
  function showKey(snapshot) {
    keyLine.replaceChildren();
    if(grouped){
      for(const [name,count] of snapshot.projects) {
        const item=el('span'),mark=el('i');
        mark.style.background=snapshot.colors.get(name);
        item.append(mark,document.createTextNode(name+' · '+count.toLocaleString()));
        keyLine.append(item);
      }
    }else keyLine.append(legend);
    if(snapshot.counts.cross){
      const sample=el('span'),line=el('i','cross-sample');
      sample.append(line,document.createTextNode('Approved cross-project link'));
      keyLine.append(sample);
    }
  }
  const host=el('div','panel-body brain-map-pane');host.style.minWidth='0';
  const caption=el('div','graph-caption','Loading project relationships…');caption.setAttribute('role','status');
  result.node.append(controls,host,caption);
  async function load(force=false) {
    disposeGraphCanvas();host.replaceChildren();caption.textContent='Loading project relationships…';
    for(const [key,{pick}] of modes)pick.setAttribute('aria-pressed',String(mode===key));
    group.setAttribute('aria-pressed',String(grouped));
    const epoch=graphEpoch;const limit=graphLimit;const key=project+'|'+limit;
    function current(){return epoch===graphEpoch&&project===state.project&&result.node.isConnected;}
    async function graphApi(path,body,signal){
      if(!current())throw new DOMException('The project changed.','AbortError');
      const controller=new AbortController();
      const abort=()=>controller.abort();
      if(signal?.aborted)abort();else signal?.addEventListener('abort',abort,{once:true});
      const timeout=setTimeout(()=>controller.abort(),15000);
      const request={headers:{'X-Brain-Token':token},cache:'no-store',credentials:'same-origin',signal:controller.signal};
      if(body!==undefined){request.method='POST';request.headers['Content-Type']='application/json';request.body=JSON.stringify(body);}
      try{
        const response=await fetch(path,request);const reply=await response.json();
        if(!current())throw new DOMException('The project changed.','AbortError');
        if(!response.ok)throw new Error(reply.error||'The connection could not be saved.');
        return reply;
      }catch(error){
        if(error.name==='AbortError'&&current()&&!signal?.aborted)throw new Error(body===undefined?'Loading took too long. Select the project again to retry.':'The save timed out. Refresh this project before retrying; it may already have saved.');
        throw error;
      }finally{clearTimeout(timeout);signal?.removeEventListener('abort',abort);}
    }
    function connectionSaved(){
      if(!current())return;
      graphCache=null;state.pending=Math.max(1,state.pending||0);renderRefreshButton();
      caption.textContent='Connection saved. Refresh to reload the full project map. Source evidence is rechecked during recall.';
    }
    try {
      let data;
      if (!force && graphCache?.key===key) data=graphCache.data;
      else {
        const request=new AbortController();graphRequest=request;
        const query=new URLSearchParams({project_id:project,limit:String(limit)});
        const response=await fetch('/api/graph?'+query,{headers:{'X-Brain-Token':token},signal:request.signal});
        data=await response.json();if(!response.ok)throw new Error(data.error||'Could not load the relationship map.');
      }
      if(epoch!==graphEpoch||project!==state.project||!result.node.isConnected)return;
      if(data.project_id!==project||!Array.isArray(data.nodes)||!Array.isArray(data.relations))throw new Error('The map response does not match this project.');
      graphCache={key,data};
      const snapshot=graphProjection(data,mode);
      refreshCounts(snapshot);
      graphController=createBrainGraph(snapshot,id=>{if(epoch===graphEpoch&&project===state.project)showDetail(id);},{
        preview:state.view==='overview',mode3D:graphView3D,onModeChange:saveMode,grouped,mode,connectionTargets:snapshot.allNodes,
        onBusy:value=>{
          if(graphReview)graphReview.element.inert=value;
          for(const field of controls.querySelectorAll('button,select'))field.disabled=value;
        },
        onSaved:(source_id,target_id,relation,reference)=>{
          if(!current())return;
          graphReview?.refresh();
          if(mode!=='all'||grouped){load(true);return;}
          if(reference&&!snapshot.allNodes.some(item=>item.id===reference.id))snapshot.allNodes.push(reference);
          snapshot.relations.push({source_id,target_id,relation});
          const updated=graphProjection({...snapshot,nodes:snapshot.allNodes},mode);
          refreshCounts(updated);
        },
        projectId:project,projects:state.status?.projects||[],
        onLoadProjectGraph:async(targetProject,requestOptions)=>{
          const query=new URLSearchParams({project_id:targetProject,limit:String(limit)});
          return graphApi('/api/graph?'+query,undefined,requestOptions.signal);
        },
        onCreateRelation:async(link,requestOptions)=>{
          const result=await graphApi('/api/relate',{project_id:project,memory_id:link.sourceId,target_id:link.targetId,relation:link.relation,actor:link.actor},requestOptions.signal);
          connectionSaved();return result;
        },
        onCreateCrossProjectReference:async(link,requestOptions)=>{
          const result=await graphApi('/api/links',{project_id:project,memory_id:link.sourceId,target_project_id:link.targetProjectId,target_id:link.targetMemoryId,relation:link.relation,actor:link.actor,note:link.note,reuse:true},requestOptions.signal);
          connectionSaved();return result;
        }
      });
      host.replaceChildren(graphController.element);
      const total=data.total_nodes;
      if(state.view==='overview'){
        caption.textContent=snapshot.counts.linked.toLocaleString()+' linked · '+
          snapshot.counts.isolated.toLocaleString()+' isolated · '+snapshot.relations.length.toLocaleString()+
          ' connections'+(data.truncated?' in this preview':'');
        return;
      }
      caption.textContent=snapshot.nodes.length.toLocaleString()+' of '+Number(total).toLocaleString()+
        (Number(total)===1?' memory · ':' memories · ')+snapshot.relations.length.toLocaleString()+(snapshot.relations.length===1?' connection':' connections')+
        (data.truncated?' · Increase the limit to show more memories.':'.')+
        (data.truncated||data.relations_truncated?' Filters count only the loaded map.':'')+
        (data.relations_truncated?' Additional connections are outside the displayed limit.':'')+
        ' Source evidence is rechecked during recall.';
    } catch(error) {
      if(epoch!==graphEpoch||project!==state.project||error.name==='AbortError')return;
      caption.textContent='Map unavailable: '+error.message;
      host.replaceChildren(button('Retry map',()=>load(true)));
    } finally {if(epoch===graphEpoch)graphRequest=null;}
  }
  choice.addEventListener('change',()=>{graphLimit=Number(choice.value);load();});
  // The panel must be attached before measuring the canvas or accepting a reply.
  queueMicrotask(()=>{if(state.projectInitialized&&result.node.isConnected&&project===state.project)load();});
  return result.node;
}
'''
