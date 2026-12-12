"""Small read-only Brain projection. Retrieval, scanning and provider ranking are never invoked."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import json
import re

from brain_store import BrainStore, now, safe_path
import brain_usefulness as usefulness

# A code path in a note is a cue to recheck the note, never a filename to open as text.
# Only accept repository-relative, named source trees and a short, bounded suffix list.
CODE_PATH = re.compile(
    r'(?<![\w:/\\.-])(?:src|app|tools|resources|test|tests|docs|scripts)'
    r'(?:[/\\][a-zA-Z0-9_-]{1,80}){0,10}[/\\][a-zA-Z0-9_.-]{1,100}'
    r'\.(?:tsx?|jsx?|cjs|mjs|py|md|html|css|c|cpp|h|ps1)(?![\w/\\])'
)
CAP = 400
ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError)


def _source_alert(workspace, text, reviewed_at, saved):
    if not workspace:
        return None, ''
    stamp = datetime.fromisoformat(reviewed_at.replace('Z', '+00:00'))
    if stamp.tzinfo is None:
        return None, ''
    found = False
    for match in list(CODE_PATH.finditer(text))[:8]:
        relative = match.group().replace('\\', '/')
        if relative not in saved:
            try:
                saved[relative] = safe_path(workspace, workspace / relative).stat().st_mtime
            except ERRORS:
                saved[relative] = None
        changed = saved[relative]
        if changed is None:
            # Example paths are common. Absence does not prove that a file was removed.
            continue
        found = True
        if changed > stamp.timestamp():
            return True, f'{relative} has a newer file timestamp than this review.'
    if found:
        return False, 'No newer timestamp on the referenced files checked.'
    return None, ''


def _helped(store, connection, project, sources):
    """Count distinct helpful memories with their original evidence binding, never retrieval hits."""
    if not usefulness._exists(connection):
        return 0
    rows = connection.execute(
        """SELECT r.* FROM recall_usefulness r JOIN traces t ON t.id=r.trace_id
           WHERE t.project_id=? AND t.user_id='local'
           ORDER BY r.reviewed_at DESC,r.trace_id,r.memory_id LIMIT ?""", (project, usefulness.SAMPLE))
    helped, deliveries = set(), {}
    for row in rows:
        if row['outcome'] not in ('helped', 'saved_time', 'prevented_mistake'):
            continue
        try:
            usefulness._validate(row['outcome'], row['note'], row['minutes'])
            trace, ids = usefulness._trace(connection, project, row['trace_id'])
            key = (trace['id'], row['job_id'])
            if key not in deliveries:
                deliveries[key] = usefulness._delivery(store, trace, ids, row['job_id'])
            _, binding = usefulness._item(store, connection, trace, row['memory_id'], deliveries[key], sources)
            if binding == row['binding']:
                helped.add(row['memory_id'])
        except ERRORS:
            continue
    return len(helped)


def reviewed(root, home, project, warnings, query=''):
    store = BrainStore(root=root, read_only=True)
    clock = now()
    workspace = {'openwhispr': home / 'openwhispr', 'agent-orchestrator': root}.get(project)
    lookup = query[:240].strip().casefold()
    with store._connection() as db:
        db.execute('PRAGMA busy_timeout=200')
        db.execute('BEGIN')
        rows = db.execute(
            """SELECT * FROM memories WHERE project_id=? AND user_id='local' AND status='active'
               AND reviewed_at IS NOT NULL AND reviewer<>'' AND deleted_at IS NULL
               AND superseded_by IS NULL AND valid_from<=? AND (valid_to IS NULL OR valid_to>?)
               ORDER BY reviewed_at DESC, id LIMIT ?""", (project, clock, clock, CAP+1)).fetchall()
        items, sources, timestamps = {}, {}, {}
        excluded = 0
        for row in rows[:CAP]:
            try:
                if not store._current(row, clock, sources):
                    excluded += 1
                    continue
                source = json.loads(row['source'])
                tags = json.loads(row['tags'])
                content = row['content'].split('Performance timing duration usage (null = unknown;')[0].strip()
                changed, reason = _source_alert(workspace, content, row['reviewed_at'], timestamps)
                # Include the relevant passage even if the hit is beyond the normal excerpt.
                pos = content.casefold().find(lookup) if lookup else -1
                start = max(0, pos - 100)
                items[row['id']] = dict(id=row['id'], title=row['title'][:240], kind=row['kind'],
                    project=project, created=row['created_at'], updated=row['reviewed_at'],
                    content=content[start:start + 1000], tags=[t[:80] for t in tags[:20] if isinstance(t, str)],
                    related=[], source=source.get('job_id') or source['type'],
                    sourceChanged=changed, sourceReason=reason)
            except ERRORS:
                excluded += 1
        if len(rows) > CAP:
            warnings.append('Memory analysis is limited to the latest 400 reviewed notes.')
        if excluded:
            warnings.append(f'{excluded} reviewed memories failed source checks and were excluded.')
        graph = defaultdict(set)
        links = db.execute(
            """SELECT source_id,target_id FROM relations JOIN memories ON memories.id=source_id
               WHERE memories.project_id=? AND memories.user_id='local'
               AND relations.valid_from<=? AND (relations.valid_to IS NULL OR relations.valid_to>?)
               LIMIT 12000""", (project, clock, clock))
        for a, b in links:
            if a in items and b in items and a != b:
                graph[a].add(b)
                graph[b].add(a)
        for key, item in items.items():
            item['related'] = sorted(graph[key])[:64]
        helpful = _helped(store, db, project, sources)
    return dict(total=len(items) if len(rows) <= CAP else None, helped=helpful), list(items.values())
