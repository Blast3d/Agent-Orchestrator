"""Temporary ViewerServer with synthetic records. No provider, profile or run access."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import shutil
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from coordinator_viewer import ViewerServer
from task_panel import render
from usage_report import readiness


def main():
    now = datetime.now(timezone.utc).isoformat()
    workers = []
    for worker, free in [('codex', 72), ('claude', 41), ('gemini', 0), ('grok', 64), ('local-chat', None)]:
        windows = [] if free is None else [dict(id='weekly', available_pct=free, remaining_pct=free,
            observed_at=now, reserved_pct=0, source='Synthetic report')]
        workers.append(dict(worker=worker, allowed=free != 0, status='local' if free is None else 'ok',
            reasons=['allowance is exhausted'] if free == 0 else [], windows=windows, reading_status='fresh'))
    usage = dict(updated_at=now, workers=workers, active_reservations=0,
                 worker_start_threshold_pct=20, admission_mode='advisory')
    tasks = []
    groups = [('ready', 'Ready to check'), ('working', 'Working'), ('held', 'Needs attention'), ('accepted', 'Finished')]
    titles = ['Check microphone availability on launch', 'Review local memory links',
              'Verify task evidence before acceptance', 'Measure processing time by provider']
    with TemporaryDirectory(prefix='orch-ui-') as home:
        root = Path(home)
        assets = root / 'app' / 'assets'
        assets.mkdir(parents=True)
        for name in ('system-map-data.json', 'system-map-template.html'):
            shutil.copy2(ROOT / 'app' / 'assets' / name, assets / name)
        for i in range(64):
            state, group = groups[i % 4]
            title = titles[i % 4]
            task = dict(id=f'{i:032x}', title=title, group=group, label=group, state=state,
                        worker=workers[i % 4]['worker'], created_at=now, updated_at=now,
                        next_step=('Check back for a saved result.' if state=='working' else
                                   'Read the saved answer and compare it with the acceptance criteria.'),
                        answer='The microphone is ready when the selected input appears in the device list.'
                               if state in ('ready', 'accepted') else '',
                        progress=dict(size='small', present=False), notices=[])
            tasks.append(task)
            folder = root / 'runs' / 'tasks' / task['id']
            folder.mkdir(parents=True)
            (folder / 'record.json').write_text(json.dumps(dict(task=title, worker=task['worker'], status=state)))
        with (patch('task_inbox.collect', return_value=dict(tasks=tasks, generated_at=now, warnings=0)),
              patch('usage_guard.Guard') as guard, patch('task_panel.render', side_effect=lambda:render(root,root/'runs/tasks')),
              ViewerServer(root,store=object(),voice_path=root/'unused.sqlite') as server):
            guard.return_value.status.return_value = usage
            thread = Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                config = dict(origin=server.origin, readiness=dict(readiness(usage),available=True))
                subprocess.run(['node',str(ROOT/'tests/orchestrator_pages.browser.cjs')],input=json.dumps(config),
                               text=True,cwd=ROOT,check=True,timeout=90)
            finally:
                server.shutdown()
                thread.join(3)


if __name__ == '__main__':
    main()
