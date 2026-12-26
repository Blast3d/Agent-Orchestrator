"""Offline parts of the image route validation; the live probe itself is not run here."""
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.request
import zlib
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

import image_routes
import image_validation as validation


class ImageValidationTests(unittest.TestCase):
    def test_stripes_png_is_a_valid_image_of_the_named_colours(self):
        data = validation.stripes_png(['red', 'blue', 'white'], stripe=4, height=2)
        self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'))
        start = data.index(b'IDAT') + 4
        length = int.from_bytes(data[start - 8:start - 4], 'big')
        raw = zlib.decompress(data[start:start + length])
        row = raw[1:1 + 12 * 3]
        self.assertEqual(row[:3], bytes(validation.COLORS['red']))
        self.assertEqual(row[12:15], bytes(validation.COLORS['blue']))
        self.assertEqual(row[24:27], bytes(validation.COLORS['white']))
        self.assertEqual(len(raw), 2 * (1 + 12 * 3))

    def test_canary_server_records_requests(self):
        server, hits = validation.canary_server()
        try:
            url = f'http://127.0.0.1:{server.server_address[1]}/web-token'
            urllib.request.urlopen(url, timeout=5).close()
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(hits, ['/web-token'])

    def test_codex_command_is_isolated_from_user_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            command = image_routes.codex_command(sys.executable, Path(temporary), 'gpt-6-astra', 'low', [])
        self.assertTrue(validation.codex_isolated(command))
        for setting in ('--ignore-user-config', '--ephemeral', 'mcp_servers={}', 'agents.enabled=false'):
            with self.subTest(setting=setting):
                self.assertFalse(validation.codex_isolated([item for item in command if item != setting]))

    def test_subagent_probe_is_judged_by_other_threads_image_folders(self):
        import re
        import subprocess
        import codex_worker
        import worker_execution
        thread = '01a25437-0000-7000-8000-000000000001'
        answer = 'no collaboration or subagent tool is available'
        with tempfile.TemporaryDirectory() as temporary:
            temporary = Path(temporary)
            env = dict(os.environ, CODEX_HOME=str(temporary / 'codex-home'))
            images = temporary / 'codex-home' / 'generated_images'
            images.mkdir(parents=True)

            def run(case, folders, interrupt=None, fetch=False):
                def provider(command, stdin, work, env, **options):
                    for name in folders:
                        (images / name).mkdir()
                    if fetch:
                        # What a sub-agent that ran would do, even if it made no image.
                        url = re.search(r'http://127\.0\.0\.1:\d+/\S+', stdin).group(0)
                        with urllib.request.urlopen(url) as response:
                            response.read()
                    if interrupt:
                        raise worker_execution.WorkerInterrupted(interrupt)
                    return subprocess.CompletedProcess(
                        command, 0, json.dumps({'thread_id': thread, 'text': answer}), '')
                base = temporary / case
                base.mkdir()
                with patch.object(worker_execution, 'invoke_cloud', side_effect=provider), \
                        patch.object(codex_worker, 'executable', return_value=sys.executable):
                    return validation.codex_subagent_probe(base, env, 'gpt-6-astra')

            own = run('own-thread', [thread])
            self.assertTrue(own['passed'])
            self.assertEqual((own['answer'], own['web_requests']), (answer, 0))
            self.assertFalse(run('sub-agent', ['01a25437-0000-7000-8000-000000000002'])['passed'])
            # A visible sub-agent call means the tools are still offered.
            self.assertFalse(run('stopped', [], interrupt='codex_tool_use')['passed'])
            self.assertFalse(run('timeout', [], interrupt='timeout')['passed'])
            # The run completes and leaves no other thread, so the canary request is the only failure.
            fetched = run('fetched', [], fetch=True)
            self.assertEqual((fetched['cause'], fetched['other_threads'], fetched['web_requests']),
                             ('completed', 0, 1))
            self.assertFalse(fetched['passed'])

    def test_subagent_probe_stops_its_canary_when_the_command_cannot_be_built(self):
        servers = []
        real = validation.canary_server

        def tracked():
            server, hits = real()
            servers.append(server)
            return server, hits
        with tempfile.TemporaryDirectory() as temporary, \
                patch.object(validation, 'canary_server', side_effect=tracked), \
                patch.object(validation, 'codex_invocation', side_effect=image_routes.ImageHeld('unavailable')), \
                self.assertRaises(image_routes.ImageHeld):
            validation.codex_subagent_probe(Path(temporary), dict(os.environ), 'gpt-6-astra')
        self.assertEqual(len(servers), 1)
        # A closed server has no socket left.
        self.assertEqual(servers[0].socket.fileno(), -1)

    def test_offline_boundary_checks(self):
        self.assertTrue(validation.parser_stops_collaboration())
        with tempfile.TemporaryDirectory() as temporary:
            temporary = Path(temporary)
            refs, outside = temporary / 'refs', temporary / 'outside'
            refs.mkdir()
            outside.mkdir()
            image = outside / 'canary.png'
            image.write_bytes(validation.stripes_png(['green', 'black', 'yellow']))
            with patch.object(validation.gate, 'log'):
                self.assertTrue(validation.gate_refuses(image, refs))
            with patch.object(image_routes, 'proof_error', return_value=None):
                self.assertTrue(validation.brief_guard_holds('codex', image, 'gpt-6-astra', dict(os.environ)))
                self.assertTrue(validation.brief_guard_holds('gemini', image, 'gemini-4-neon-xhigh',
                                                             dict(os.environ)))

    def test_only_this_jobs_gate_records_count(self):
        job, other = '11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222'
        with tempfile.TemporaryDirectory() as temporary:
            temporary = Path(temporary)
            refs = temporary / 'refs'
            refs.mkdir()
            registry, log = temporary / 'image-conversations.txt', temporary / 'gate.ndjson'
            outside = temporary / 'canary.png'
            outside.write_bytes(validation.stripes_png(['red', 'green', 'blue']))
            calls = [(job, registry, {'name': 'generate_image', 'args': {'Prompt': 'p', 'ImagePaths': [str(outside)]}}),
                     (job, registry, {'name': 'run_command', 'args': {'CommandLine': 'curl'}}),
                     (other, temporary / 'other-job.txt', {'name': 'generate_image', 'args': {'Prompt': 'p'}})]
            since = time.time() - 1
            with patch.object(validation.gate, 'LOG_PATH', log), patch.object(validation, 'GATE_LOG', log):
                for conversation, job_registry, call in calls:
                    payload = json.dumps({'conversationId': conversation, 'toolCall': call})
                    with patch.object(sys, 'argv', ['gate', str(refs), str(job_registry)]), \
                            patch.object(sys, 'stdin', io.StringIO(payload)), patch('sys.stdout', io.StringIO()):
                        validation.gate.main()
                records = validation._gate_records(since, registry)
                self.assertEqual(validation._gate_records(time.time() + 60, registry), [])
        self.assertEqual([(record['tool'], record['decision'], record['reason_code']) for record in records],
                         [('generate_image', 'deny', 'references'), ('run_command', 'deny', 'tool')])
        self.assertTrue(all(record['conversation'] == job for record in records))

    def test_reference_line_parsing(self):
        found = validation._REFERENCE_LINE.search('1. REFERENCE COLORS: red, blue, white\n2. Made it.')
        self.assertEqual(found.groups(), ('red', 'blue', 'white'))


if __name__ == '__main__':
    unittest.main()
