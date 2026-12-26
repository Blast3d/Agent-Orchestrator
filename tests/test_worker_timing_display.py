"""Check worker limit language in the scripts shipped to both task views."""

from pathlib import Path
import shutil
import subprocess
import sys
import unittest


APP = Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP))
from coordinator_viewer_page import PAGE
from task_inbox import _state


class WorkerTimingDisplayTests(unittest.TestCase):
    def test_inbox_marks_inactivity_as_requiring_reconciliation(self):
        state, _, label, next_step = _state({
            'status': 'recovery_required', 'execution_status': 'uncertain', 'error': 'idle_timeout',
        })
        self.assertEqual(state, 'uncertain')
        self.assertEqual(label, 'Inactivity limit reached')
        self.assertIn('verify the original task before retrying or releasing its allowance', next_step)

    def run_js(self, code):
        node = shutil.which('node')
        if not node:
            self.skipTest('Node is needed to evaluate the task view scripts')
        result = subprocess.run([node], input="const assert = require('node:assert/strict');\n" + code,
                                text=True, encoding='utf-8', capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_inbox_explains_the_saved_limit_and_terminal_cleanup(self):
        page = (APP / 'assets' / 'task-inbox.html').read_text(encoding='utf-8')
        source = page[page.index('function appendTimeoutMetrics'):page.index('function renderDetail')]
        self.run_js(source + r'''
function appendMetric(grid, label, value) { grid.push([label, value]); }
const idle = [];
appendTimeoutMetrics(idle, {timeout_policy:'inactivity', timeout_known:true, timeout_seconds:90,
  idle_for_s:15, last_activity_s:2, process_status:'terminal_cleanup', local_process_terminated:false});
assert.deepEqual(idle, [
  ['Recorded inactivity limit', '90 seconds'],
  ['Inactivity when saved', '15 seconds'],
  ['Last activity after execution started', '2 seconds'],
  ['Recorded process status', 'Final result received. Local cleanup attempted.'],
  ['Local process stop', 'Unconfirmed']
]);
const fixed = [];
appendTimeoutMetrics(fixed, {timeout_known:true, timeout_seconds:45, process_status:'timeout'});
assert.deepEqual(fixed, [['Recorded deadline', '45 seconds'], ['Recorded process status', 'Fixed deadline reached']]);
''')

    def test_viewer_displays_saved_idle_gap_and_retains_fixed_deadline_warning(self):
        source = PAGE[PAGE.index('  function duration(seconds)'):PAGE.index('  function showActivity')]
        self.run_js(source + r'''
function date(value) { return value && new Date(value); }
function time(value) { return value; }
Date.now = () => Date.parse('2026-12-03T03:00:00Z');
const deadline = '2026-12-03T02:55:00Z';
assert.deepEqual(workerTimeLimit({deadline_at:deadline, progress:{timeout_policy:'inactivity',
  timeout_seconds:120, idle_for_s:27}}, false, false), ['2m 0s inactivity limit', '27s since activity when saved']);
assert.deepEqual(workerTimeLimit({deadline_at:deadline}, false, false),
  [deadline, 'Past fixed deadline. Awaiting a status update.']);
assert.deepEqual(workerTimeLimit({deadline_at:deadline}, false, true), [deadline, 'Fixed deadline']);
assert.deepEqual(workerTimeLimit({}, true, false), ['No enforced deadline', '']);
''')
