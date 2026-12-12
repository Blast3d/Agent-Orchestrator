"""Home uses only saved records. No provider or running OpenWhispr session is required."""
import json
import io
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from brain_store import BrainStore
from brain_usefulness import record as rate
from contribution_tasks import task_ledger
import mission_snapshot as mission
from team_mix import default_mix, init_run_mix

STAMP = '2026-01-01T09:00:00+00:00'
JOB = 'a' * 32
SESSION = '00000000-0000-0000-0000-000000000001'


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


class MissionSnapshot(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.root = self.home / 'Documents/Agent-Orchestrator'
        self.voice = self.home / 'gateway'
        self.run = self.make_run(self.home / 'openwhispr', 'editor-current', 'openwhispr')

    def make_run(self, workspace, name, project, status='planning', checkpoint=STAMP):
        run = workspace / '.orchestration' / name
        save(run / 'run.json', dict(run_id=name, project_id=project, objective='Test project',
             status=status, tasks=[], native_parent_session_id=SESSION))
        save(run / 'coordinator.json', dict(run_id=name, checkpoint_at=checkpoint, session=name,
             status='active', owner='astra', checkpoint=dict(completed=['first'], next_steps=['second'])))
        return run

    def task(self, identifier=JOB, **extra):
        row = dict(job_id=identifier, run_id=self.run.name, task='Résumé review', worker='claude',
                   modelUsage={'example-1': {'costUSD': 0.025}}, category='coding', status='accepted',
                   execution_status='succeeded', review_status='accepted', assignment_project_id='openwhispr',
                   started_at=STAMP, ended_at='2026-01-01T09:00:11+00:00', created_at=STAMP, finalized_at=STAMP,
                   response='Map the shoreline')
        row.update(extra)
        folder = self.root / 'runs/tasks' / identifier
        save(folder / 'record.json', {k: v for k, v in row.items() if k != 'response'})
        save(folder / 'result.json', row)
        return row

    def read(self, **kwargs):
        return mission.snapshot(self.root, home=self.home, voice_home=self.voice, **kwargs)

    def test_exact_selection_and_no_fallback_on_invalid_ids(self):
        other = self.make_run(self.root, 'other-run', 'agent-orchestrator', 'completed',
                              '2026-12-01T00:00:00+00:00')
        self.task()
        self.task('b'*32, run_id=other.name, assignment_project_id='agent-orchestrator')
        result = self.read()
        self.assertEqual(result['run']['id'], self.run.name)
        self.assertEqual(result['run']['next'], ['second'])
        self.assertEqual(result['run']['lead'], 'ASTRA')
        self.assertEqual(len(result['runs']), 2)
        self.assertEqual([r['id'] for r in result['tasks']], [JOB])
        self.assertEqual([r['id'] for r in self.read(run=other.name)['tasks']], ['b'*32])
        self.assertEqual(self.read(run='')['run']['id'], self.run.name)
        for value in ('../editor-current', str(self.run), 'missing', 'editor-current/..'):
            invalid = self.read(run=value)
            self.assertNotIn('run', invalid)
            self.assertEqual(invalid['tasks'], [])
            self.assertTrue(invalid['warnings'])

    def test_collision_does_not_choose_a_workspace_for_the_user(self):
        self.make_run(self.root, self.run.name, 'agent-orchestrator')
        self.assertEqual(self.read()['runs'], [])

    def test_mismatched_canonical_and_malformed_indexes_do_not_leak(self):
        self.task()
        folder = self.root / 'runs/tasks'
        save(folder / JOB / 'result.json', {'job_id': JOB, 'run_id': 'other-run', 'response': 'private'})
        save(folder / ('b'*32) / 'record.json', {'task': 'x'*65536})
        save(folder / ('c'*32) / 'record.json', [])
        self.task('d'*32, imported_completed_artifact=True, task='local memory capture')
        result = self.read(search='private')
        self.assertEqual(result['tasks'], [])
        self.assertEqual(result['results'], [])
        self.assertEqual(result['history'], [])

    def test_history_validates_project_and_result_instead_of_trusting_the_index(self):
        first = self.task(run_id='older')
        folder = self.root / 'runs/tasks'
        save(folder / JOB / 'result.json', dict(first, assignment_project_id='other'))
        self.task('b'*32, run_id='other')
        (folder / ('b'*32) / 'result.json').unlink()
        self.task('c'*32, run_id='prior', review_status='rejected')
        result = self.read()
        self.assertEqual([row['id'] for row in result['history']], ['c'*32])
        self.assertIsNone(result['history'][0]['accepted'])

    def test_live_index_reports_waiting_work_without_claiming_a_result(self):
        self.task(status='running', started_at=None, finalized_at=None, execution_status='running')
        (self.root / 'runs/tasks' / JOB / 'result.json').unlink()
        result = self.read(search='shoreline')
        self.assertEqual(result['tasks'][0]['status'], 'working')
        self.assertIsNone(result['tasks'][0]['elapsed'])
        self.assertFalse(result['results'])
        self.assertFalse(result['history'])

    def test_search_history_dependencies_and_timing(self):
        self.task(revision_of=None, memory_lookup_requested=False)
        self.task('b'*32, revision_of=JOB, status='awaiting_review', review_status='pending',
                  memory_context={'ids': ['c'*32], 'execution_requested': True})
        self.task('c'*32, revision_of='missing', task='Older', run_id='old')
        result = self.read(search='RÉSUMÉ')
        self.assertEqual(len(result['results']), 2)
        self.assertEqual(self.read(search='shoreline')['results'][0]['kind'], 'Task')
        tasks = {row['id']: row for row in result['tasks']}
        self.assertEqual(tasks['b'*32]['dependencies'], [JOB])
        self.assertEqual(tasks['b'*32]['status'], 'review')
        self.assertEqual(tasks[JOB]['elapsed'], 11)
        self.assertEqual(tasks[JOB]['model'], 'example-1')
        self.assertEqual(tasks[JOB]['status'], 'done')
        history = {item['id']: item for item in result['history']}
        self.assertEqual(history[JOB]['cost'], 0.025)
        self.assertEqual(history['b'*32]['recall'], 1)
        self.assertEqual(history[JOB]['recall'], 0)
        self.assertIsNone(history['c'*32]['recall'])
        self.assertTrue(history[JOB]['accepted'])
        self.assertIsNone(history['b'*32]['accepted'])
        self.assertEqual(history['b'*32]['revisions'], 1)
        self.assertIsNone(history['c'*32]['revisions'])
        self.assertIsNone(history[JOB]['corrections'])

    def test_explicit_binding_only_visible_messages_no_provider_access(self):
        base = self.home / '.codex/sessions'
        base.mkdir(parents=True)
        lines = [{'type': 'session_meta', 'payload': {'id': SESSION}}]
        for channel in ('analysis', 'final'):
            lines.append({'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant',
                          'channel': channel, 'content': 'shoreline ' + channel}})
        (base / f'rollout-{SESSION}.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in lines),
                                                     encoding='utf-8')
        binding = dict(provider='codex', owner='astra', session_id=SESSION, session='other')
        with patch('subprocess.run', side_effect=AssertionError('No live listing')):
            self.assertFalse(self.read(search='shoreline')['results'])
            save(self.run / 'viewer-session.json', binding)
            self.assertFalse(self.read(search='shoreline')['results'])
            save(self.run / 'viewer-session.json', dict(binding, session=self.run.name))
            self.assertEqual(self.read(search='shoreline')['results'],
                             [dict(kind='Conversation', title='Assistant', text='shoreline final')])

    def test_mapped_claude_conversation_is_offline(self):
        import re
        state = json.loads((self.run / 'coordinator.json').read_text())
        save(self.run / 'coordinator.json', dict(state, owner='fable', handoff={'launch': {
            'background_id': 'abc01234', 'model': 'claude-opus-5-5'}}))
        workspace = self.run.parent.parent
        save(self.home / '.claude/jobs/abc01234/state.json', dict(cwd=str(workspace), sessionId=SESSION))
        project = re.sub(r'[^a-zA-Z0-9-]', '-', str(workspace))
        filename = self.home / '.claude/projects' / project / (SESSION+'.jsonl')
        filename.parent.mkdir(parents=True)
        filename.write_text(json.dumps(dict(type='user', message=dict(content='cedar')))+'\n', encoding='utf-8')
        with patch('subprocess.run', side_effect=AssertionError('No CLI')):
            self.assertEqual(self.read(search='cedar')['results'][0]['kind'], 'Conversation')
            save(self.home / '.claude/jobs/abc01234/state.json', dict(cwd=str(self.root), sessionId=SESSION))
            self.assertFalse(self.read(search='cedar')['results'])

    def test_weighted_only_verified_accepted_ledger(self):
        init_run_mix(self.run, default_mix())
        row = self.task(modelUsage={'claude-opus-5-5': {}})
        ledger = task_ledger(row)
        ledger['scope_id'] = self.run.name
        item = ledger['work_items'][0]
        item.update(id=JOB, weight=12, allocations=[dict(agent_id='worker:claude', percent=100)])
        ledger['work_items'].append(dict(item, status='pending', weight=100))
        save(self.run / 'contributions-ledger.json', ledger)
        mix = self.read()['mix']
        self.assertEqual(mix['targets']['Anthropic'], 25)
        self.assertEqual(mix['weights']['Anthropic'], 12)
        self.assertEqual(sum(mix['weights'].values()), 12)
        self.task(status='awaiting_review', review_status='pending', modelUsage={'claude-opus-5-5': {}})
        pending = self.read()['mix']
        self.assertEqual(sum(pending['weights'].values()), 0)
        self.assertEqual(pending['unverified'], 12)

    def test_usage_skips_admission_gates_and_expired_windows(self):
        window = dict(remaining_pct=75, observed_at=STAMP, available_pct=67)
        save(self.root / 'runtime/usage-status.json', {'workers': [
            dict(worker='codex', windows=[dict(window, id='codex-provider-block')]),
            dict(worker='claude', windows=[dict(window, id='weekly'), dict(window, id='daily',
                 remaining_pct=3, available_pct=0, reset_passed=True)])]})
        usage = {row['name']: row for row in self.read()['usage']}
        self.assertIsNone(usage['OpenAI']['remaining'])
        self.assertEqual(usage['Anthropic']['remaining'], 75)
        self.assertIsNone(usage['Google']['remaining'])

    def test_counts_project_questions_only(self):
        self.assertIsNone(self.read()['questions'])
        self.voice.mkdir()
        db = sqlite3.connect(self.voice / 'voice-jobs.sqlite')
        db.execute('CREATE TABLE requests (project_id TEXT, status TEXT)')
        db.executemany('INSERT INTO requests VALUES (?,?)', [
            ('openwhispr','question'), ('openwhispr','answered'), ('other','question')])
        db.commit()
        db.close()
        self.assertEqual(self.read()['questions'], 1)

    def test_brain_is_approved_local_validated_and_read_only(self):
        store = BrainStore(self.root)
        def note(title, project='openwhispr', approve=True, user='local'):
            entry = store.propose(dict(project_id=project, user_id=user, kind='fact', title=title,
                content='The source is src/view.tsx', source=dict(type='user', note='Fixture')))
            if approve:
                store.approve(entry['id'], 'Tester', 'Verified against the test fixture.')
            return entry['id']
        first = note('Cedar')
        second = note('Pines')
        note('Hidden', approve=False)
        note('Different project', project='other')
        note('Different user', user='other')
        invalid = note('Wrong source')
        store.relate(first, second, 'supports', 'Tester')
        trace = store.search('Cedar', 'openwhispr', strategy='keyword', jev=False)
        rate(store, 'openwhispr', trace['trace_id'], first, outcome='helped',
             note='This identified the right code file.')
        with store._write() as db:
            db.execute('UPDATE memories SET source_hash=? WHERE id=?', ('x', invalid))
        code = self.home / 'openwhispr/src/view.tsx'
        code.parent.mkdir()
        code.write_text('export default 0', encoding='utf-8')
        stamp = time.time()+600
        os.utime(code, (stamp, stamp))
        before = store.db.read_bytes()
        with patch.object(BrainStore, '_write', side_effect=AssertionError('No Brain writes')), \
                patch.object(BrainStore, 'search', side_effect=AssertionError('No recall trace or inference')):
            result = self.read(search='cedar')
        self.assertEqual(store.db.read_bytes(), before)
        self.assertEqual(result['brain'], {'total': 2, 'helped': 1})
        memories = {row['id']: row for row in result['memories']}
        self.assertEqual(set(memories), {first, second})
        self.assertTrue(memories[first]['sourceChanged'])
        self.assertIn('src/view.tsx', memories[first]['sourceReason'])
        self.assertEqual(memories[first]['related'], [second])
        self.assertEqual(len(result['results']), 1)
        self.assertEqual(result['results'][0]['title'], 'Cedar')
        self.assertTrue(any('failed source checks' in warning for warning in result['warnings']))

    def test_missing_storage_is_not_created(self):
        result = self.read()
        self.assertFalse(self.root.exists())
        self.assertFalse(self.voice.exists())
        self.assertIsNone(result['brain']['total'])
        self.assertEqual(result['mix']['weights'], {})

    def test_patterns_are_opt_in_source_validated_and_private(self):
        store = BrainStore(self.root)
        def note(project, title, text, approve=True):
            entry = store.propose(dict(project_id=project, kind='procedure', title=title,
                content=text, source=dict(type='user', note='fixture')))
            if approve:
                store.approve(entry['id'], 'Tester', 'Validated using synthetic cases.')
            return entry['id']
        note('openwhispr', 'Reopen audio pipe', 'On stdin error, restart the speech bridge once.')
        note('openwhispr', 'Lost speaker', 'A stale response made the track go silent.')
        note('agent-orchestrator', 'Private review', 'On stdin error, verify pending child status. Secret sample.')
        note('agent-orchestrator', 'Pending note', 'Discard a stale response from the poll.', False)
        note('outside', 'Secret note', 'Ignore a stale response while switching tasks.')
        stale = note('agent-orchestrator', 'Broken reference', 'The latest stale response lost an update.')
        with store._write() as db:
            db.execute('UPDATE memories SET source_hash=? WHERE id=?', ('changed', stale))
        before = store.db.read_bytes()
        with patch('mission_memory.reviewed', wraps=__import__('mission_memory').reviewed) as load:
            self.assertEqual(self.read()['patterns'], [])
            self.assertEqual(load.call_count, 1)
            self.assertEqual(load.call_args.args[2], 'openwhispr')
        with patch.object(BrainStore, '_write', side_effect=AssertionError('No memory writes')), \
                patch.object(BrainStore, 'search', side_effect=AssertionError('No ranked search')):
            result = self.read(patterns=True)
        self.assertEqual(before, store.db.read_bytes())
        self.assertEqual(len(result['patterns']), 1)
        hit = result['patterns'][0]
        self.assertEqual(hit['count'], 2)
        self.assertEqual(hit['topic'], 'stdin error')
        self.assertEqual(hit['examples'], ['Reopen audio pipe'])
        self.assertEqual(hit['projects'], ['openwhispr', 'agent-orchestrator'])
        for text in ('Broken reference', 'Private review', 'Pending note', 'Secret'):
            self.assertNotIn(text, json.dumps(result))
        other = self.make_run(self.root, 'other', 'agent-orchestrator')
        reverse = self.read(run=other.name, patterns=True)
        self.assertEqual(reverse['patterns'][0]['examples'], ['Private review'])
        self.assertNotIn('Reopen audio pipe', json.dumps(reverse))
        unrelated = self.make_run(self.root, 'unrelated', 'outside')
        with patch('mission_memory.reviewed', wraps=__import__('mission_memory').reviewed) as load:
            self.assertEqual(self.read(run=unrelated.name, patterns=True)['patterns'], [])
            self.assertEqual(load.call_count, 1)

    def test_repeat_detector_ignores_clones_boilerplate_and_reference_rows(self):
        first = dict(id='1', project='openwhispr', title='Audio', kind='procedure', source='user',
                     content='During a stale response, clear the previous audio buffer.')
        second = dict(first, id='2', project='agent-orchestrator', title='Worker')
        self.assertFalse(mission._patterns('openwhispr', [first, second]))
        second.update(content='Dismiss a stale response before collecting new updates.', source='memory_reference')
        self.assertFalse(mission._patterns('openwhispr', [first, second]))
        first.update(source=JOB)
        second.update(source=JOB)
        self.assertFalse(mission._patterns('openwhispr', [first, second]))
        first.update(source='user', content='Focused regression tests failed in audio.')
        second.update(source='user', content='Regression tests failed on the console.')
        self.assertFalse(mission._patterns('openwhispr', [first, second]))
        first.update(content='Audio meter.\nPerformance timing duration usage\nStale response tracking')
        second.update(content='Provider poll.\nPerformance timing duration usage\nStale response counting')
        self.assertFalse(mission._patterns('openwhispr', [first, second]))

    def test_cli_query_requires_explicit_boolean_opt_in(self):
        def call(request):
            with patch.object(sys, 'argv', ['mission_snapshot.py', '--stdin']), \
                    patch.object(sys, 'stdin', io.TextIOWrapper(io.BytesIO(json.dumps(request).encode()))), \
                    patch.object(sys, 'stdout', io.StringIO()), patch.object(sys, 'stderr', io.StringIO()), \
                    patch.object(mission, 'snapshot', return_value={}) as handler:
                mission.main()
                return handler.call_args.kwargs
        self.assertEqual(call({'run':'', 'patterns':True}), {'run':'', 'patterns':True, 'search':''})
        self.assertFalse(call({})['patterns'])
        for untrusted in ('true', 1, ['openwhispr'], {}):
            with self.assertRaises(SystemExit):
                call({'patterns': untrusted})


if __name__ == '__main__':
    unittest.main()
