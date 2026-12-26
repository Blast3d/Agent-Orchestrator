"""Synthetic checks; never contact an actual model or read user chat history."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event, Thread
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import vscode_bots
import vscode_worker
import dispatch_worker as dispatcher
from task_store import TaskStore


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'endpoint.json'
        self.data = {'version': 1, 'port': 12345, 'token': 'a' * 64,
            'instance': '11111111-1111-1111-1111-111111111111'}
        self.path.write_text(json.dumps(self.data), encoding='utf-8')

    def test_endpoint_rejects_malformed_address_and_tokens(self):
        for key, value in [('port', True), ('port', 70000), ('token', 'bad'), ('instance', '../wrong')]:
            self.path.write_text(json.dumps(dict(self.data, **{key: value})))
            with self.assertRaises(ValueError): vscode_bots.endpoint(self.path)

    def test_discovery_returns_no_token_and_ignores_stale_receipts(self):
        payload = {'service': 'vscode-orchestrator-bots', 'version': 1, 'enabled': True,
            'model': {'id': 'model-test', 'vendor': 'copilot'}, 'busy': False}
        with patch.object(vscode_bots, 'request', return_value=io.BytesIO(json.dumps(payload).encode())):
            selected = vscode_bots.select_bridge(self.root)
        self.assertNotIn('token', selected)
        self.assertEqual(selected['model']['id'], 'model-test')
        self.assertNotIn('timeout_policy', selected)
        with patch.object(vscode_bots, 'request', side_effect=OSError):
            self.assertEqual(vscode_bots.discover(self.root), [])

    def test_inactivity_capability_requires_an_explicit_supported_advertisement(self):
        payload = {'service': 'vscode-orchestrator-bots', 'version': 1, 'enabled': True,
            'model': {'id': 'model-test', 'vendor': 'copilot'}, 'busy': False}
        for policy, expected in (('inactivity', 'inactivity'), ('unknown', None), (None, None)):
            with self.subTest(policy=policy), patch.object(vscode_bots, 'request',
                    return_value=io.BytesIO(json.dumps(dict(payload, timeout_policy=policy)).encode())):
                self.assertEqual(vscode_bots.select_bridge(self.root).get('timeout_policy'), expected)

    def test_ambiguous_windows_and_busy_worker_are_not_chosen_arbitrarily(self):
        for rows in [[{'enabled': True, 'busy': False}] * 2, [{'enabled': True, 'busy': True}], []]:
            with patch.object(vscode_bots, 'discover', return_value=rows):
                with self.assertRaises(ValueError): vscode_bots.select_bridge()

    def test_redirects_are_never_followed(self):
        with self.assertRaises(ValueError):
            vscode_bots.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://example.com')

    def test_status_reports_antigravity_vscode_and_mcp_readiness_offline(self):
        home = self.root / 'home'
        (home / '.vscode/extensions/google.google-antigravity-1.13.0-win32-x64').mkdir(parents=True)
        mcp = home / '.gemini/config/mcp_config.json'
        mcp.parent.mkdir(parents=True)
        mcp.write_text(json.dumps({'mcpServers': {
            'openwhispr-orchestrator': {'command': 'python', 'disabled': False},
            'brain': {'command': 'python', 'disabled': False},
        }}), encoding='utf-8')
        import antigravity_boundary
        with patch.object(vscode_bots, 'discover', return_value=[]), \
                patch.object(antigravity_boundary, 'boundary_error', return_value=None):
            result = vscode_bots.status(self.root, home=home)
        self.assertFalse(result['live_model_request_performed'])
        ag = next(row for row in result['integrations'] if row['id'] == 'antigravity')
        self.assertEqual(ag['readiness'], 'ready')
        self.assertTrue(ag['extension_installed'])
        self.assertEqual(ag['extension_versions'], ['1.13.0-win32-x64'])
        self.assertEqual(ag['mcp_servers'], {'openwhispr-orchestrator': True, 'brain': True})
        self.assertTrue(ag['boundary_ok'])
        with patch.object(vscode_bots, 'discover', return_value=[]), \
                patch.object(antigravity_boundary, 'boundary_error', return_value='drift'):
            drift = next(row for row in vscode_bots.status(self.root, home=home)['integrations'] if row['id'] == 'antigravity')
        self.assertEqual(drift['readiness'], 'boundary verification needed')
        self.assertFalse(drift['boundary_ok'])


class WorkerTests(unittest.TestCase):
    def test_wrapper_sends_the_optional_policy_and_forwards_stream_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'endpoint.json'
            args = ['worker', '--endpoint', str(path), '--model-id', 'model-test',
                    '--timeout-seconds', '30', '--output-format', 'stream-json']
            stream = b'{"type":"result","is_error":false,"result":"synthetic"}\n'
            for option in ([], ['--idle-timeout']):
                with self.subTest(option=option):
                    output = io.BytesIO()
                    with patch.object(vscode_worker, 'ENDPOINTS', Path(directory)), \
                            patch.object(sys, 'argv', args + option), \
                            patch.object(sys, 'stdin', Mock(buffer=io.BytesIO(b'synthetic brief'))), \
                            patch.object(sys, 'stdout', Mock(buffer=output)), \
                            patch.object(vscode_worker, 'endpoint', return_value={'synthetic': True}), \
                            patch.object(vscode_worker, 'request', return_value=io.BytesIO(stream)) as request:
                        code = vscode_worker.main()
                    task = {'prompt': 'synthetic brief', 'model': 'model-test', 'timeout_seconds': 30}
                    if option:
                        task['timeout_policy'] = 'inactivity'
                    request.assert_called_once_with({'synthetic': True}, '/task', task, timeout=35)
                    self.assertEqual(code, 0)
                    self.assertEqual(output.getvalue(), stream)

    def test_loopback_wrapper_forwards_a_chunk_while_the_response_is_still_open(self):
        initial = b'{"type":"stream_event","event":{"delta":{"text":"partial"}}}\n'
        terminal = b'{"type":"result","is_error":false,"result":"partial answer"}\n'
        first_chunk_forwarded = Event()
        observed = []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                self.send_response(200)
                self.send_header('Transfer-Encoding', 'chunked')
                self.end_headers()
                self.write_chunk(initial)
                observed.append((body['timeout_policy'], first_chunk_forwarded.wait(3)))
                self.write_chunk(terminal)
                self.wfile.write(b'0\r\n\r\n')
                self.wfile.flush()

            def write_chunk(self, data):
                self.wfile.write(f'{len(data):x}\r\n'.encode() + data + b'\r\n')
                self.wfile.flush()

            def log_message(self, *args):
                pass

        with tempfile.TemporaryDirectory() as directory, HTTPServer(('127.0.0.1', 0), Handler) as server:
            server.timeout = 4
            thread = Thread(target=server.handle_request, daemon=True)
            thread.start()
            path = Path(directory) / 'endpoint.json'
            path.write_text(json.dumps({'version': 1, 'port': server.server_port, 'token': 'a' * 64,
                'instance': '11111111-1111-1111-1111-111111111111'}), encoding='utf-8')
            args = ['worker', '--endpoint', str(path), '--model-id', 'model-test',
                    '--timeout-seconds', '10', '--output-format', 'stream-json', '--idle-timeout']
            output = io.BytesIO()

            def forward(data):
                output.write(data)
                if output.getvalue().startswith(initial):
                    first_chunk_forwarded.set()

            with patch.object(vscode_worker, 'ENDPOINTS', Path(directory)), \
                    patch.object(sys, 'argv', args), \
                    patch.object(sys, 'stdin', Mock(buffer=io.BytesIO(b'synthetic brief'))), \
                    patch.object(sys, 'stdout', Mock(buffer=Mock(write=forward))):
                code = vscode_worker.main()
            thread.join(timeout=4)
        self.assertEqual((code, observed), (0, [('inactivity', True)]))
        self.assertEqual(output.getvalue(), initial + terminal)


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.prompt = self.root / 'brief.txt'; self.prompt.write_text(
            '# Goal\nValidate task dispatch.\n# Inputs\nSynthetic text.\n# Output\nA short answer.\n# Checks\nReturn supplied text only.\n')
        self.args = argparse.Namespace(worker='vscode-copilot', prompt_file=self.prompt,
            output=self.root / 'answer.json', task='Synthetic test', size='tiny', require_brief_check=True)
        self.guard = Mock(); self.guard.policy = {'quota_admission_mode': 'advisory'}
        self.guard.check.return_value = {'allowed': True, 'reservation_id': 'test'}
        self.store = TaskStore(self.root / 'tasks')
        self.completed = subprocess.CompletedProcess([], 0, json.dumps({'result': 'Reviewed separately',
            'model': 'copilot-model-test', 'usage': None}), '')
        self.completed.progress = {'terminal_received': True}
        self.invoke = Mock(return_value=self.completed)
        self.bridge = {'endpoint': str(self.root / 'endpoint.json'), 'model': {'id': 'copilot-model-test'}}
        for item in (patch.object(dispatcher, 'ensure_directories'),
                     patch.object(vscode_bots, 'select_bridge', return_value=self.bridge),
                     patch.object(dispatcher, 'invoke_cloud', self.invoke)):
            item.start(); self.addCleanup(item.stop)

    def run_task(self):
        return dispatcher.dispatch(self.args, guard_factory=lambda: self.guard,
            store=self.store, workspaces=self.root / 'workspaces')

    def test_task_uses_existing_guard_deadline_and_review_state(self):
        result = self.run_task()
        self.assertEqual(result['status'], 'awaiting_review')
        self.assertEqual(result['requested_model'], 'copilot-model-test')
        self.assertEqual(self.invoke.call_args.kwargs['timeout_seconds'], 120)
        self.assertIn('--output-format', self.invoke.call_args.args[0])
        self.assertEqual(result['usage'], None)
        self.guard.finish.assert_called_once()
        self.guard.request_refresh.assert_not_called()
        self.guard.refresh.assert_not_called()

    def test_disconnected_stream_retains_reservation(self):
        self.completed.returncode = 1
        self.completed.progress = {'terminal_received': False}
        result = self.run_task()
        self.assertEqual(result['execution_status'], 'uncertain')
        self.assertEqual(result['reservation_state'], 'held_for_reconciliation')
        self.guard.finish.assert_not_called()

    def test_missing_bridge_is_held_before_quota_or_inference(self):
        with patch.object(vscode_bots, 'select_bridge', side_effect=ValueError('Enable VS Code Bots.')):
            result = self.run_task()
        self.assertEqual(result['status'], 'held')
        self.invoke.assert_not_called()
        self.guard.check.assert_not_called()

    def test_bridge_preflight_happens_before_any_memory_lookup(self):
        from brain_store import BrainStore
        self.args.project = 'synthetic'
        self.args.assignment_id = 'missing-bridge'
        with patch.object(vscode_bots, 'select_bridge', side_effect=ValueError('Enable VS Code Bots.')), \
                patch.object(BrainStore, 'search', side_effect=AssertionError('No lookup before readiness')):
            result = self.run_task()
        self.assertEqual(result['status'], 'held')
        self.guard.check.assert_not_called()
        self.invoke.assert_not_called()

    def test_quota_hold_prevents_a_model_request(self):
        self.guard.check.return_value = {'allowed': False}
        self.assertEqual(self.run_task()['status'], 'held')
        self.invoke.assert_not_called()


if __name__ == '__main__':
    unittest.main()
