"""Wake on workspace feed changes. No startup task, third-party scheduler or new credentials."""
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
import sqlite3
from threading import Event, Thread
import time

from brain_store import BrainStore, now
from brain_suggestions import _cursor, _installed, _scopes, scan, judge
from usage_guard import file_lock


def due(store):
    """Use durable feed cursors, including saves made while the viewer was closed."""
    with file_lock(store.lock), store._connection() as con:
        if not _installed(con):
            return []
        today = now()[:10]
        retry_before = (datetime.now(timezone.utc)-timedelta(minutes=10)).isoformat()
        hourly = (datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()
        result = []
        for r in con.execute('SELECT * FROM brain_scans WHERE enabled=1'):
            project = r['project']
            if ((r['scanned_at'] or '')[:10] != today or
                    _cursor(con, _scopes(con,project)) != r['cursor'] or
                    con.execute('''SELECT 1 FROM brain_suggestions WHERE project=? AND status='pending'
                        AND ((jev_status='checking' AND checked_at<?) OR
                             (other=project AND b IS NOT NULL AND jev_status='local' AND ?<?))
                        LIMIT 1''',(project,retry_before,r['scanned_at'],hourly)).fetchone()):
                result.append(project)
        return result


def sweep(root, stop):
    if stop.is_set() or not (root/'runtime/brain/memory.sqlite').is_file():
        return
    reader = BrainStore(root, read_only=True)
    for project in due(reader):
        if stop.is_set():
            return
        store = BrainStore(root)
        try:
            # Recover an interrupted claim for manual review only. Do not silently
            # repeat a network call whose delivery is unknown.
            with store._write() as con:
                cutoff = (datetime.now(timezone.utc)-timedelta(minutes=10)).isoformat()
                con.execute("""UPDATE brain_suggestions SET jev_status='interrupted'
                    WHERE project=? AND jev_status='checking' AND checked_at<?""", (project,cutoff))
            scan(store,project)
            if not stop.is_set():
                judge(store,project,background=True)
        except (ValueError,OSError,RuntimeError,sqlite3.Error) as exc:
            # Store only an error category. Leave the cursor eligible for retry.
            with store._write() as con:
                con.execute('UPDATE brain_scans SET last_error=?,cursor=NULL WHERE project=?',
                            (type(exc).__name__,project))


class Discovery:
    def __init__(self,root):
        self.root = Path(root)
        self.next_check = time.monotonic()+5
        self.stopped = Event()
        self.thread = None

    def tick(self):
        if self.stopped.is_set() or time.monotonic()<self.next_check:
            return
        self.next_check = time.monotonic()+60
        if self.thread is None or not self.thread.is_alive():
            self.thread = Thread(target=self._run, name='brain-discovery',daemon=True)
            self.thread.start()

    def _run(self):
        try:
            sweep(self.root,self.stopped)
        except Exception as exc:
            logging.getLogger(__name__).warning('Discovery delayed (%s)',type(exc).__name__)

    def stop(self):
        self.stopped.set()
        if self.thread is not None:
            self.thread.join(timeout=2)
