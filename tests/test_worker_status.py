"""Replay heartbeat, review, and picker edge cases using only temporary files."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import mission_snapshot as mission
from task_activity import snapshot as activity
from task_inbox import get_task_detail
from task_progress_view import stale_execution
from viewer_runs import ViewerRuns


def save(path, **values):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(values), encoding='utf-8')


class WorkerStatus(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / 'Documents/Agent-Orchestrator'
        self.now = datetime.now(timezone.utc)
        self.start = self.ago(5400)
        self.job = 'a' * 32
        self.row = dict(job_id=self.job, worker='gemini', status='running', execution_status='running',
                        run_id='local', started_at=self.start, created_at=self.start, timeout_seconds=540)
        self.local = self.make_run(self.root, 'local', 'astra', 5)

    def ago(self, seconds):
        return (self.now - timedelta(seconds=seconds)).isoformat()

    def make_run(self, root, name, owner, age):
        run = root / '.orchestration' / name
        save(run / 'run.json', run_id=name, created_utc=self.ago(age), project_id=name, status='planning')
        save(run / 'coordinator.json', run_id=name, status='active', workspace=str(root),
             owner=owner, checkpoint_at=self.ago(age), checkpoint={})
        save(run / 'startup-context.json', run_id=name, run=str(run), status='prepared')
        return run

    def test_quiet_worker_heartbeat_is_independent_of_answer_and_wall_age(self):
        detail = dict(present=True, process_status='running', saved_at=self.ago(60),
                      event_count=2, idle_for_s=5310, answer_chars=0, elapsed_s=5340)
        self.assertIsNone(stale_execution(self.row, detail, self.now))
        detail.update(saved_at=self.ago(61), elapsed_s=5339)
        self.assertEqual(stale_execution(self.row, detail, self.now)[0], 5339)
        later = self.now + timedelta(days=1)
        self.assertEqual(stale_execution(self.row, detail, later)[0], 5339)
        terminal = dict(detail, terminal_received=True)
        self.assertIn('not saved', stale_execution(self.row, terminal, later)[1])
        self.assertIsNone(stale_execution(self.row, dict(detail, saved_at=self.ago(-3)), self.now))
        detail.update(saved_at=self.ago(2))
        self.assertIsNone(stale_execution(self.row, detail, self.now))
        for stamp in [None, 'invalid', self.ago(-500), self.ago(5600)]:
            detail.update(saved_at=stamp)
            self.assertIsNone(stale_execution(self.row, detail, self.now)[0])
            self.assertIsNone(stale_execution(dict(self.row, started_at=self.ago(40)), detail, self.now))
        self.assertIsNone(stale_execution(dict(self.row, status='accepted'), detail, self.now))

    def test_interrupted_worker_is_stale_across_views_without_state_changes(self):
        task = self.root / 'runs/tasks' / self.job
        workspaces = self.root / 'runtime/workspaces'
        for name in ['record.json', 'result.json']:
            save(task / name, **self.row)
        progress = workspaces / 'tasks' / self.job / 'execution-progress.json'
        save(progress, state='starting', event_count=2, process_status='running', elapsed_s=91)
        stamp = self.now.timestamp() - 5309
        os.utime(progress, (stamp, stamp))
        before = (task / 'result.json').read_bytes()
        task_row = mission.snapshot(self.root, home=self.home)['tasks'][0]
        self.assertEqual((task_row['status'], task_row['elapsed']), ('stale', 91))
        viewed = activity(self.root, 'local', home=self.home)['tasks'][0]
        self.assertEqual((viewed['status'], viewed['elapsed_seconds']), ('stale', 91))
        inbox = get_task_detail(task.parent, workspaces, self.job)
        self.assertEqual((inbox['state'], inbox['group']), ('stale', 'Needs attention'))
        self.assertEqual((task / 'result.json').read_bytes(), before)
        self.assertAlmostEqual(progress.stat().st_mtime, stamp, places=5)
        os.utime(progress, None)
        self.assertEqual(mission.snapshot(self.root, home=self.home)['tasks'][0]['status'], 'working')

    def test_rejections_timeouts_holds_and_execution_errors_are_distinct(self):
        cases = [
            ('rejected', dict(status='rejected', execution_status='succeeded', review_status='rejected')),
            ('blocked', dict(status='rejected', execution_status='held', started_at=None)),
            ('blocked', dict(status='recovery_required', execution_status='uncertain')),
            ('timeout', dict(status='recovery_required', execution_status='uncertain', error='idle_timeout')),
            ('failed', dict(status='failed', execution_status='failed')),
            ('review', dict(status='awaiting_review', execution_status='succeeded', review_status='pending')),
        ]
        for wanted, data in cases:
            row = dict(self.row, finalized_at=self.ago(1), **data)
            row['review'] = {'note': 'PRIVATE'}
            display = mission._task(row, {}, self.root, self.now.isoformat())
            self.assertEqual(display['status'], wanted)
            self.assertEqual(mission._history(row)['status'], wanted)
            self.assertNotIn('PRIVATE', str(display))
            if wanted == 'timeout':
                self.assertIn('9 min', display['progress'])

    def test_registered_selected_lead_and_explicit_older_run_keep_their_real_owners(self):
        viewer = ViewerRuns(self.root, self.home)
        other = self.make_run(self.home / 'Documents/Other project', 'music', 'fable', 80)
        self.make_run(other.parent.parent, 'unregistered', 'fable', 1)
        save(self.root / 'config/workers.json', coordinator_handoff={'lead': 'claude'})
        self.assertEqual(mission.snapshot(self.root, home=self.home)['run']['lead'], 'ASTRA')
        self.assertTrue(viewer.register(other))
        self.assertEqual(viewer.resolve('music'), other)
        snapshot = mission.snapshot(self.root, home=self.home)
        self.assertEqual((snapshot['run']['id'], snapshot['run']['lead']), ('music', 'Claude'))
        self.assertEqual(len(snapshot['runs']), 2)
        self.assertEqual(mission.snapshot(self.root, home=self.home, run='local')['run']['lead'], 'ASTRA')
        with self.assertRaises(ValueError):
            viewer.resolve('unregistered')
        save(other / 'run.json', run_id='music', created_utc=self.ago(80), status='completed')
        self.assertEqual(mission.snapshot(self.root, home=self.home)['run']['id'], 'local')
        save(other / 'coordinator.json', run_id='music', workspace='wrong')
        with self.assertRaises(ValueError):
            viewer.resolve('music')

    def test_untrusted_location_is_never_followed(self):
        viewer = ViewerRuns(self.root, self.home)
        outside = self.make_run(self.home / 'other', 'other', 'fable', 2)
        self.assertFalse(viewer.register(outside))
        save(self.root / 'runtime/mission-runs/other.json', workspace='../other', run_id='other',
             created=self.ago(2))
        self.assertFalse(list(viewer.registered()))
        with self.assertRaises(ValueError):
            viewer.resolve('other')

    def test_archived_planning_metadata_cannot_hide_a_recent_completion(self):
        old = self.make_run(self.home / 'openwhispr', 'forgotten', 'fable', 8000)
        save(self.root / 'config/workers.json', coordinator_handoff={'lead': 'claude'})
        save(self.local / 'run.json', run_id='local', status='completed', completed_utc=self.ago(1))
        self.assertEqual(mission.snapshot(self.root, home=self.home)['run']['id'], 'local')
        self.assertEqual(mission.snapshot(self.root, home=self.home, run=old.name)['run']['lead'], 'Claude')
