// Run with node --test tests/brain_graph_layout.cjs. No browser or database needed.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {test} = require('node:test');
const path = require('node:path');
const source = execFileSync('python', ['-c', String.raw`
import sys
sys.path.insert(0, 'app')
from brain_graph_ui import SCRIPT
sys.stdout.reconfigure(encoding='utf-8')
print(SCRIPT)
`], {cwd:path.resolve(__dirname, '..'), encoding:'utf8'});
const {filterConnections, groupProjects, graphProjection, PROJECT_ACCENTS} = Function(source +
  '\nreturn {filterConnections, groupProjects, graphProjection, PROJECT_ACCENTS};')();

test('Only edges with two different loaded endpoints count toward filters', () => {
  const nodes = ['a','b','c','d'].map(id=>({id,project:id==='d'?'beta':'alpha'}));
  const edges = [{a:'a',b:'b'}, {a:'b',b:'d'}, {a:'c',b:'missing'}, {a:'c',b:'c'}];
  const check = (mode,ids,links) => {
    const shown = filterConnections(nodes,edges,mode);
    assert.deepEqual(shown.nodes.map(node=>node.id),ids);
    assert.deepEqual(shown.edges,links);
  };
  check('all',['a','b','c','d'],edges.slice(0,2));
  check('linked',['a','b','d'],edges.slice(0,2));
  check('cross',['b','d'],[edges[1]]);
  check('isolated',['c'],[]);
});

test('Only approved sources and connections enter the map', () => {
  const graph = {
    project_id:'alpha',
    nodes:[{id:'a'}, {id:'b',reference:{project_id:'beta'}}, {id:'c',status:'pending'}],
    relations:[{source_id:'a',target_id:'b',status:'pending'}, {source_id:'a',target_id:'c'}]
  };
  assert.deepEqual(graphProjection(graph,'all').counts, {all:2,linked:0,isolated:2,cross:0});
  graph.relations[0].status='active';
  const shown = graphProjection(graph,'cross');
  assert.equal(shown.relations.length,1);
  assert.equal(shown.nodes[1].project,'beta');
  assert.notEqual(shown.colors.get('alpha'),shown.colors.get('beta'));
});

test('Dominant project stays centered and small imports have disjoint, stable groups', () => {
  const nodes = Array.from({length:1010},(_,i)=>({
    id:'n'+i, project:i<1000?'main':'import-'+(i%4),
    x:i%9===0?-1e8:i%3, y:i%13===0?8e7:i%5
  }));
  const edges = [{a:'n1',b:'n1001'}, {a:'n3',b:'n1007'}];
  const layout = groupProjects(nodes,edges,'main');
  assert.deepEqual(layout,groupProjects([...nodes].reverse(),[...edges].reverse(),'main'));
  const {positions, groups} = layout;
  assert.equal(positions.size,nodes.length);
  assert.equal(groups.length,5);
  assert.equal(new Set(groups.map(group=>group.color)).size,groups.length);
  const main = groups.find(group=>group.project==='main');
  assert.equal(main.count,1000);
  assert.equal(main.x+main.width/2,0);
  assert.equal(main.y+main.height/2,0);
  const seen = new Set();
  for (const {id,project} of nodes) {
    const group = groups.find(g=>g.project===project);
    const {x,y} = positions.get(id);
    assert.ok(Math.abs(x)<10000 && Math.abs(y)<10000);
    assert.ok(x>group.x && y>group.y && x<group.x+group.width && y<group.y+group.height);
    const key = x+','+y;
    assert.ok(!seen.has(key));
    seen.add(key);
  }
  for (const [index,a] of groups.entries()) {
    for (const b of groups.slice(index+1)) {
      assert.ok(a.x+a.width<=b.x || b.x+b.width<=a.x || a.y+a.height<=b.y || b.y+b.height<=a.y);
    }
  }
});

test('Portrait layout stacks the three project clusters and keeps their headers clear', () => {
  const nodes = Array.from({length:17},(_,i)=>({
    id:'n'+i, project:i<11?'openwhispr':i<14?'agent-orchestrator':'studio-audio', x:i*12, y:i%3
  }));
  const links = [{a:'n4',b:'n14'}, {a:'n1',b:'n15'}, {a:'n3',b:'n11'}];
  const {groups,positions} = groupProjects(nodes,links,'openwhispr',undefined,0.5);
  assert.equal(groups[1].project,'studio-audio');
  const [top,middle,bottom] = [...groups].sort((a,b)=>a.y-b.y);
  assert.ok(top.y+top.height < middle.y && middle.y+middle.height < bottom.y);
  assert.equal(middle.project,'openwhispr');
  for (const node of nodes) {
    const box = groups.find(group=>group.project===node.project);
    const point = positions.get(node.id);
    assert.ok(point.y-box.y>=44);
  }
});

test('Project accents remain legible against both light and dark surfaces', () => {
  const luminance = hex => [1,3,5].map(i=>{
    const s = parseInt(hex.slice(i,i+2),16)/255;
    return s<=0.04045?s/12.92:((s+0.055)/1.055)**2.4;
  }).reduce((sum,value,i)=>sum+value*[0.2126,0.7152,0.0722][i],0);
  const contrast = (a,b)=>(Math.max(luminance(a),luminance(b))+0.05)/(Math.min(luminance(a),luminance(b))+0.05);
  for(const color of PROJECT_ACCENTS) {
    assert.match(color,/^#[0-9a-f]{6}$/);
    assert.ok(contrast(color,'#ffffff')>=4.5 && contrast(color,'#0f172a')>=3);
  }
});
