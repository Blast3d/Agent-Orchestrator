"""Exercise the viewer and its review APIs on synthetic Mission Control runs."""
from http.client import HTTPConnection
import json
from pathlib import Path
import re
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from coordinator_handoff import Coordinator
from coordinator_viewer import ViewerServer, ViewerStore
from init_run import create_run
from task_store import TaskStore, write_json
from team_mix import default_mix, init_run_mix

SESSION = '12345678-1234-1234-1234-1234567890ab'


class MissionViewerRuns(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.app = self.home / 'orchestrator'
        self.project = self.home / 'openwhispr'
        self.app.mkdir()
        self.project.mkdir()
        self.local, _ = create_run(self.app, 'app', 'App run', lead='astra')
        self.run, _ = create_run(self.project, 'voice', 'Project run', lead='astra', project_id='voice')
        self.name = self.run.name
        self.opened = Mock(return_value='opened')
        self.rows = []
        self.store = ViewerStore(self.app, home=self.home, collector=lambda: self.rows,
            async_listing=False, opener=self.opened, codex_opener=self.opened,
            codex_capability=lambda: {'available': False, 'reason': 'Fixture'})
        self.server = ViewerServer(self.app, store=self.store, voice_path=self.home / 'unused.sqlite')
        self.addCleanup(self.server.server_close)

    def request(self, path, payload=None, token=True):
        connection = HTTPConnection(*self.server.server_address, timeout=5)
        headers = {'X-Viewer-Token': self.server.viewer_token} if token else {}
        if payload is not None:
            headers.update({'Origin': self.server.origin, 'Content-Type': 'application/json'})
        try:
            connection.request('POST' if payload is not None else 'GET', path,
                               json.dumps(payload) if payload is not None else None, headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_exact_run_history_activity_and_review_share_one_scope(self):
        init_run_mix(self.run, default_mix())
        tasks = TaskStore(self.app / 'runs/tasks')
        row = tasks.create(worker='codex', task='Review this answer', category='review',
                           assignment_project_id='voice', run_id=self.name)
        row.update(response='Synthetic answer', status='awaiting_review', execution_status='succeeded')
        tasks.save(row['job_id'], row)
        tasks.create(worker='codex', task='Different run', category='review',
                     assignment_project_id='voice', run_id=self.local.name)
        transcript = self.home / '.codex/sessions' / ('rollout-test-' + SESSION + '.jsonl')
        transcript.parent.mkdir(parents=True)
        transcript.write_text('\n'.join(map(json.dumps, [
            {'type': 'session_meta', 'payload': {'id': SESSION, 'source': 'vscode'}},
            {'type': 'response_item', 'payload': {'role': 'assistant', 'type': 'message',
                                                  'content': 'Project-only conversation'}},
        ])) + '\n', encoding='utf-8')
        self.store.bind(self.name, 'codex', SESSION)
        thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)
        self.assertEqual(self.request('/api/run?run=' + self.name, token=False)[0], 403)
        self.assertEqual({x['id'] for x in self.request('/api/runs')[1]['runs']}, {self.local.name, self.name})
        detail = self.request('/api/run?run=' + self.name)[1]
        self.assertEqual(detail['id'], self.name)
        self.assertEqual([x['job_id'] for x in detail['activity']['tasks']], [row['job_id']])
        self.assertEqual(self.request('/api/history?run=' + self.name)[1]['messages'][0]['text'],
                         'Project-only conversation')
        self.assertFalse(self.store.history(self.local.name)['available'])
        review = self.request('/api/operator?run=' + self.name)[1]
        self.assertEqual([x['answer_preview'] for x in review['tasks']], ['Synthetic answer'])
        self.assertEqual(self.request('/api/team-mix?run=' + self.name)[1]['run_id'], self.name)
        data = dict(run_id=self.name, owner=detail['owner'], session=detail['session'],
                    generation=detail['generation'], items=[])
        self.assertEqual(self.request('/api/checklist', {**data, 'generation': 88})[0], 400)
        self.assertFalse((self.run / 'acceptance-checklist.json').exists())
        self.assertEqual(self.request('/api/checklist', data)[0], 200)
        self.assertTrue((self.run / 'acceptance-checklist.json').is_file())
        self.assertFalse((self.local / 'acceptance-checklist.json').exists())
        self.opened.assert_not_called()

    def test_only_one_approved_workspace_may_own_the_id(self):
        other = self.home / 'other'
        other.mkdir()
        foreign, _ = create_run(other, 'foreign', 'Ignored workspace', lead='astra')
        self.assertEqual(self.store.run_path(self.name), self.run)
        (self.local.parent / self.name).mkdir()
        self.assertEqual([row['id'] for row in self.store.runs()['runs']], [self.local.name])
        for name in (self.name, foreign.name, str(foreign), '../outside', '', None):
            for lookup in (self.store.run_path, self.server.operations.run, self.store.history):
                with self.subTest(name=name, call=lookup), self.assertRaises(ValueError):
                    lookup(name)

    def test_linked_run_cannot_be_selected(self):
        link = self.run.parent / 'linked'
        try:
            if sys.platform == 'win32':
                import _winapi
                _winapi.CreateJunction(str(self.local), str(link))
                self.addCleanup(link.rmdir)
            else:
                link.symlink_to(self.local, target_is_directory=True)
        except OSError as exc:
            self.skipTest('Directory symlinks unavailable: ' + str(exc))
        for lookup in (self.store.run_path, self.server.operations.run):
            with self.assertRaises(ValueError):
                lookup(link.name)

    def test_removed_run_does_not_retarget_to_reused_id(self):
        self.assertEqual(self.store.run_path(self.name), self.run)
        self.run.rename(self.run.parent / 'detached')
        (self.local.parent / self.name).mkdir()
        for lookup in (self.store.run_path, self.server.operations.run):
            with self.assertRaisesRegex(ValueError, 'changed workspace'):
                lookup(self.name)

    def test_manifest_identity_must_match_the_run(self):
        write_json(self.run / 'run.json', {'run_id': self.local.name})
        for lookup in (self.store.detail, self.server.operations.run):
            with self.assertRaisesRegex(ValueError, 'manifest'):
                lookup(self.name)

    def test_claude_requires_the_project_session_in_the_right_workspace(self):
        coordinator = Coordinator(self.run)
        state = coordinator.read()
        state.update(owner='fable', handoff={'launch': {'background_id': 'abcdef01', 'model': 'opus'}})
        coordinator.save(state)
        self.rows.append(dict(kind='background', id='abcdef01', cwd=str(self.app),
                              sessionId=SESSION, status='running'))
        payload = dict(run=self.name, session=state['session'], generation=state['generation'],
                       background_id='abcdef01')
        with self.assertRaises(ValueError):
            self.store.attach(payload)
        self.opened.assert_not_called()
        self.rows[0]['cwd'] = str(self.project)
        project = re.sub('[^a-zA-Z0-9-]', '-', str(self.project))
        transcript = self.home / '.claude/projects' / project / (SESSION + '.jsonl')
        transcript.parent.mkdir(parents=True)
        transcript.write_text(json.dumps({'type': 'assistant', 'message': {'content': 'Scoped'}}) + '\n')
        self.store.attach(payload)
        self.assertEqual(self.opened.call_args.args[2], self.project)
        self.assertEqual(self.store.history(self.name)['messages'][0]['text'], 'Scoped')
