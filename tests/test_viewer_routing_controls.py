"""Exercise the Viewer routing controls with bounded fake API responses."""

from pathlib import Path
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from coordinator_viewer_page import PAGE


@unittest.skipUnless(shutil.which('node'), 'Node is needed for browser control regressions')
class RoutingControlsTests(unittest.TestCase):
    def run_js(self, scenario):
        setup = r'''
const assert = require('node:assert/strict');
const MIX_FAMILIES = ['OpenAI', 'Anthropic', 'xAI', 'Google'];
const nodes = new Map();
function element() {
  return {
    value: '', checked: false, disabled: false, hidden: true, textContent: '',
    children: [], listeners: {}, classList: {toggle() {}},
    setAttribute(name, value) { this[name] = value; },
    append(...items) { this.children.push(...items); },
    replaceChildren(...items) { this.children = items; },
    get childElementCount() { return this.children.length; },
    addEventListener(name, callback) { this.listeners[name] = callback; }
  };
}
function $(id) { if (!nodes.has(id)) nodes.set(id, element()); return nodes.get(id); }
const radios = [element(), element()];
const document = {createElement: element, querySelectorAll: () => radios};
let mixScope = 'global';
function mixTarget() {
  const run = mixScope === 'run' ? $('run').value : null;
  return {run, key: JSON.stringify([mixScope, run])};
}
const submissions = [];
function event() { return {preventDefault() { submissions.push('prevented'); }}; }
const profiles = [{id: 'coding', label: 'Coding'}];
const policy = {enabled: false, max_shift: 6, profiles};
const proposal = {
  profile: 'coding', label: 'Coding', tier: 'balanced', reason: 'Reviewed coding evidence',
  shares: {OpenAI: 30, Anthropic: 31, xAI: 19, Google: 20},
  baseline_shares: {OpenAI: 25, Anthropic: 25, xAI: 25, Google: 25},
  tiers: {OpenAI: 'balanced', Anthropic: 'economy', xAI: 'balanced', Google: 'balanced'},
  worker: 'codex', model: 'gpt-example', effort: 'medium',
  observations: {min_runs: 3, families: {OpenAI: {accepted: 2, rejected: 1, runs: 2}}},
  evidence: [
    {title: 'Terminal-Bench', url: 'https://www.tbench.ai/', finding: 'Measured in a terminal harness.', applicable: false},
    {title: 'Invalid scheme', url: 'javascript:alert(1)'}
  ]
};
let api = async () => policy;
'''
        start = PAGE.index('  // Routing uses the same authenticated viewer')
        end = PAGE.index('  void loadTeamMix();', start)
        script = setup + PAGE[start:end] + '\n(async () => {\n' + scenario + '\n})().catch(e => { console.error(e); process.exitCode = 1; });'
        result = subprocess.run([shutil.which('node')], input=script, text=True,
                                encoding='utf-8', capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_policy_save_has_no_objective_or_run_fields(self):
        self.run_js(r'''
const requests = [];
api = async (path, body) => {
  requests.push({path, body});
  return body ? {...policy, ...body} : policy;
};
await fetchRoutingPolicy();
assert.equal($('routing-policy-save').disabled, true);
assert.equal($('routing-max-shift-value').textContent, '6 pts');
assert.equal($('routing-profile').children[1].textContent, 'Coding');
mixScope = 'run'; $('run').value = 'selected-run';
$('routing-objective').value = 'A private draft objective';
$('routing-enabled').checked = true;
$('routing-enabled').listeners.change();
assert.equal($('routing-policy-save').disabled, false);
$('routing-policy-form').listeners.submit(event());
await new Promise(resolve => setImmediate(resolve));
assert.deepEqual(requests, [
  {path:'/api/routing/policy', body:undefined},
  {path:'/api/routing/policy', body:{enabled:true, max_shift:6}}
]);
assert.deepEqual(submissions, ['prevented']);
assert.equal($('routing-policy-save').disabled, true);
''')

    def test_preview_renders_valid_evidence_and_never_saves_team_mix(self):
        self.run_js(r'''
const requests = [];
api = async (path, body) => { requests.push({path, body}); return proposal; };
invalidateRoutingPreview();
assert.equal($('routing-preview').disabled, true);
$('routing-objective').value = 'Compare two implementation approaches';
$('routing-objective').listeners.input();
assert.equal($('routing-preview').disabled, false);
await $('routing-preview-form').listeners.submit(event());
assert.deepEqual(requests, [
  {path:'/api/routing/preview', body:{objective:'Compare two implementation approaches'}}
]);
assert.equal($('routing-result').hidden, false);
assert.equal($('routing-result-title').textContent, 'Coding · balanced tier');
assert.match($('routing-result-model').textContent, /gpt-example/);
assert.deepEqual($('routing-share-rows').children[0].children.map(x => x.textContent), ['OpenAI', '25%', '30%']);
assert.equal($('routing-source-links').children.length, 1);
assert.equal($('routing-source-links').children[0].children[0].href, 'https://www.tbench.ai/');
assert.match($('routing-source-links').children[0].children[1].textContent, /Reference only/);
assert.match($('routing-share-rows').children[0].children[0].children[0].textContent, /2 accepted, 1 rejected across 2 runs/);
assert.equal($('routing-share-rows').children[1].children[2].children[0].textContent, 'economy tier');
assert.match($('routing-observations').textContent, /3 verified runs per model/);
assert.deepEqual(submissions, ['prevented']);
''')

    def test_stale_preview_cannot_render_under_another_run(self):
        self.run_js(r'''
const requests = [];
let finishPrevious;
api = (path, body) => {
  requests.push({path, body});
  return body.run === 'run-a'
    ? new Promise(resolve => { finishPrevious = resolve; })
    : Promise.resolve({...proposal, reason:'Explanation for run-b'});
};
mixScope = 'run';
$('routing-objective').value = 'Fix cross-file rendering';
$('routing-profile').value = 'coding';
$('run').value = 'run-a';
const pending = $('routing-preview-form').listeners.submit(event());
await $('routing-preview-form').listeners.submit(event());
assert.equal(requests.length, 1);
$('run').value = 'run-b';
$('run').listeners.change();
await $('routing-preview-form').listeners.submit(event());
finishPrevious(proposal); await pending;
assert.deepEqual(requests.map(request => request.body), [
  {objective:'Fix cross-file rendering', profile:'coding', run:'run-a'},
  {objective:'Fix cross-file rendering', profile:'coding', run:'run-b'}
]);
assert.match($('routing-preview-scope').textContent, /run-b/);
assert.equal($('routing-result-reason').textContent, 'Explanation for run-b');
assert.equal($('routing-preview').disabled, false);
''')


if __name__ == '__main__':
    unittest.main()
