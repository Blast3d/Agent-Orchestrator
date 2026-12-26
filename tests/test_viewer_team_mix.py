"""Viewer team-mix API and slider script: real local server, temporary root, no models."""
from http.client import HTTPConnection
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import team_mix
from coordinator_viewer import ViewerServer, ViewerStore
from coordinator_viewer_page import PAGE
from task_store import write_json

VECTORS = Path(__file__).with_name('team_mix_vectors.json')
RUN_ID = 'mix-run-20261107T000000Z-00000000'


class TeamMixApiTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        root_patch = patch.object(team_mix, 'ROOT', self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.run = self.root / '.orchestration' / RUN_ID
        self.run.mkdir(parents=True)
        write_json(self.run / 'coordinator.json', {'owner': 'fable', 'session': RUN_ID, 'generation': 1})
        write_json(self.run / 'run.json', {'run_id': RUN_ID, 'status': 'in_progress'})
        team_mix.init_run_mix(self.run, team_mix.default_mix())
        store = ViewerStore(self.root, home=self.root, async_listing=False, collector=lambda: [])
        self.server = ViewerServer(self.root, store=store)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, path, payload=None):
        headers = {'X-Viewer-Token': self.server.viewer_token}
        body = None
        if payload is not None:
            headers.update({'Origin': self.server.origin, 'Content-Type': 'application/json'})
            body = json.dumps(payload).encode('utf-8')
        connection = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            connection.request('POST' if payload is not None else 'GET', path, body=body, headers=headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read().decode('utf-8'))
        finally:
            connection.close()

    @unittest.skipUnless(shutil.which('node'), 'Node is needed to check viewer JavaScript')
    def test_delivered_viewer_script_with_team_mix_parses(self):
        connection = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            connection.request('GET', '/')
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            page = response.read().decode('utf-8')
        finally:
            connection.close()
        scripts = re.findall(r'<script[^>]*>(.*?)</script>', page, re.S)
        script, = [script for script in scripts if 'function mixSelect(' in script]
        result = subprocess.run([shutil.which('node'), '--check', '-'], input=script,
                                encoding='utf-8', capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_reads_the_default_and_a_run(self):
        status, value = self.request('/api/team-mix')
        self.assertEqual(status, 200)
        self.assertEqual((value['scope'], value['mix']['preset']), ('global', 'balanced'))
        self.assertEqual(set(value['tier_models']), set(team_mix.FAMILIES))
        status, value = self.request('/api/team-mix?run=' + RUN_ID)
        self.assertEqual(status, 200)
        self.assertEqual((value['scope'], value['run_id'], value['lead_family']), ('run', RUN_ID, 'Anthropic'))
        self.assertEqual(value['history_count'], 1)

    def test_routing_preview_is_local_and_preserves_the_selected_mix(self):
        status, policy = self.request('/api/routing/policy')
        self.assertEqual(status, 200, policy)
        self.assertTrue(policy['enabled'])
        status, preview = self.request('/api/routing/preview', {
            'objective': 'Debug a multi-file regression', 'run': RUN_ID,
        })
        self.assertEqual(status, 200, preview)
        self.assertEqual(preview['profile'], 'coding')
        self.assertEqual(preview['baseline_shares'], team_mix.PRESETS['balanced'])
        self.assertEqual(team_mix.read_run_mix(self.run)['current']['shares'], team_mix.PRESETS['balanced'])
        self.assertFalse((self.run / 'routing-decision.json').exists())
        status, policy = self.request('/api/routing/policy', {'enabled': False, 'max_shift': 3})
        self.assertEqual((status, policy['enabled'], policy['max_shift']), (200, False, 3))
        status, preview = self.request('/api/routing/preview', {'objective': 'Debug code'})
        self.assertEqual((status, preview['shares']), (200, preview['baseline_shares']))
        status, _ = self.request('/api/routing/preview', {'objective': 'Debug code', 'run': '../escape'})
        self.assertGreaterEqual(status, 400)

    def test_model_picker_round_trips_and_rejects_unsupported_pairs(self):
        from model_tiers import resolve_request
        from worker_models import CODEX_MODELS
        with patch('model_tiers.visible_codex', return_value=CODEX_MODELS):
            _, state = self.request('/api/team-mix')
            choices = state['model_choices']
            self.assertEqual(set(choices), set(team_mix.FAMILIES))
            codex = {item['id']: item for item in choices['OpenAI'] if item['available']}
            self.assertEqual(codex['best']['model'], 'gpt-6.3-astra')
            self.assertIn('gpt-6_3-astra-persistent', codex)
            self.assertNotIn('gpt-6-luna-ultra', codex)
            self.assertNotIn('fable', json.dumps(choices['Anthropic']))
            body = {'scope': 'run', 'run': RUN_ID, 'tiers': state['mix']['tiers']}
            body['tiers'].update(OpenAI='gpt-6_3-astra-medium', Anthropic='claude-opus-5-5-max',
                                 xAI='grok-4_6-medium')
            status, reply = self.request('/api/team-mix', body)
            self.assertEqual(status, 200, reply)
            self.assertEqual(self.request('/api/team-mix?run=' + RUN_ID)[1]['mix']['tiers'], body['tiers'])
            self.assertEqual(team_mix.read_global()['tiers']['OpenAI'], 'best')
            for worker, model, effort in [('codex', 'gpt-6.3-astra', 'medium'),
                                          ('claude', 'claude-opus-5-5', 'max'),
                                          ('grok', 'grok-4.6', 'medium')]:
                result = resolve_request(worker, run_dir=self.run, size='small')
                self.assertEqual((result['model'], result['effort'], result['source']), (model, effort, 'run'))
            for invalid in ('gpt-6-luna-ultra', 'gpt-6_2-astra-persistent', 'grok-4_6-medium', 'bogus'):
                body['tiers']['OpenAI'] = invalid
                self.assertEqual(self.request('/api/team-mix', body)[0], 400)
            self.assertEqual(len(team_mix.read_run_mix(self.run)['history']), 2)
        with patch('model_tiers.visible_codex', return_value={}):
            self.assertFalse(resolve_request('codex', run_dir=self.run)['verified'])
            self.assertEqual(team_mix.read_run_mix(self.run)['current']['tiers']['OpenAI'], 'gpt-6_3-astra-medium')

    def test_saves_the_default_for_new_runs(self):
        shares = {'OpenAI': 30, 'Anthropic': 40, 'xAI': 20, 'Google': 10}
        status, value = self.request('/api/team-mix', {'scope': 'global', 'shares': shares, 'preset': None,
                                                       'tolerance': 15,
                                                       'tiers': dict.fromkeys(team_mix.FAMILIES, 'economy')})
        self.assertEqual(status, 200, value)
        saved = team_mix.read_global()
        self.assertEqual((saved['shares'], saved['preset'], saved['tolerance'], saved['source']),
                         (shares, None, 15, 'viewer'))
        self.assertEqual(saved['tiers']['Anthropic'], 'economy')
        self.assertEqual(team_mix.read_run_mix(self.run)['current']['shares'], team_mix.PRESETS['balanced'])

    def test_retunes_one_run_and_logs_history(self):
        status, value = self.request('/api/team-mix', {'scope': 'run', 'run': RUN_ID, 'preset': 'code',
                                                       'shares': team_mix.PRESETS['code']})
        self.assertEqual(status, 200, value)
        self.assertEqual((value['mix']['preset'], value['history_count']), ('code', 2))
        state = team_mix.read_run_mix(self.run)
        self.assertEqual([row['source'] for row in state['history']], ['startup', 'viewer'])
        self.assertFalse(team_mix.global_path().exists())

    def test_rejects_malformed_changes_without_writing(self):
        for body in ({'scope': 'global', 'surprise': 1},
                     {'scope': 'run'},
                     {'scope': 'global', 'run': RUN_ID},
                     {'scope': 'global', 'shares': {'OpenAI': 100}},
                     {'scope': 'global', 'shares': {'OpenAI': 40, 'Anthropic': 40, 'xAI': 15, 'Google': 15}},
                     {'scope': 'global', 'tolerance': True},
                     {'scope': 'global', 'tiers': dict.fromkeys(team_mix.FAMILIES, 'cheapest')},
                     {'scope': 'run', 'run': '../escape'},
                     ['not', 'an', 'object']):
            with self.subTest(body=body):
                status, value = self.request('/api/team-mix', body)
                self.assertGreaterEqual(status, 400)
                self.assertIn('error', value)
        self.assertFalse(team_mix.global_path().exists())
        self.assertEqual(len(team_mix.read_run_mix(self.run)['history']), 1)

    def test_completed_runs_refuse_retunes(self):
        write_json(self.run / 'run.json', {'run_id': RUN_ID, 'status': 'completed'})
        status, value = self.request('/api/team-mix', {'scope': 'run', 'run': RUN_ID, 'preset': 'visual'})
        self.assertGreaterEqual(status, 400)
        self.assertIn('Completed runs', value['error'])


@unittest.skipUnless(shutil.which('node'), 'Node is needed for the slider script')
class TeamMixScriptTests(unittest.TestCase):
    def test_page_rebalance_matches_the_python_contract(self):
        start = PAGE.index('function teamMixRebalance')
        source = PAGE[PAGE.rindex('const MIX_FAMILIES', 0, start):PAGE.index('function mixEditable', start)]
        script = source + r'''
const vectors = JSON.parse(require('fs').readFileSync(process.argv[process.argv.length - 1], 'utf8'));
for (const v of vectors) {
  const got = JSON.stringify(teamMixRebalance(v.shares, v.family, v.value));
  if (got !== JSON.stringify(v.expected)) { console.error('mismatch', JSON.stringify(v), got); process.exitCode = 1; }
}
'''
        result = subprocess.run([shutil.which('node'), '-', str(VECTORS)], input=script, text=True,
                                encoding='utf-8', capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        for vector in json.loads(VECTORS.read_text(encoding='utf-8')):
            self.assertEqual(team_mix.rebalance(vector['shares'], vector['family'], vector['value']),
                             vector['expected'])


if __name__ == '__main__':
    unittest.main()
