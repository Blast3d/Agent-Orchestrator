"""Local judgments about returned memories, separate from whole-answer feedback."""
import json
import re

from brain_links import memory_proof
from brain_recall_budget import MAX_RESULTS
from brain_store import digest, file_lock, now, scope, text
from memory_usage import review_evidence


OUTCOMES = ('helped', 'prevented_mistake', 'saved_time', 'irrelevant', 'harmed')
SAMPLE = 50
_ID = re.compile(r'[a-f0-9]{32}')
# One judgment per returned item, including when a review is revised. Both
# retention and Forget delete the trace, taking its notes and estimates with it.
_TABLE = '''CREATE TABLE IF NOT EXISTS recall_usefulness (
    trace_id TEXT NOT NULL REFERENCES traces(id) ON DELETE CASCADE,
    memory_id TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    job_id TEXT, binding TEXT NOT NULL, outcome TEXT NOT NULL, note TEXT NOT NULL,
    minutes INTEGER, reviewed_at TEXT NOT NULL, PRIMARY KEY(trace_id,memory_id))'''


def _exists(con):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='recall_usefulness'").fetchone()


def _identifier(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError('Choose a valid recall, memory or task identifier.')
    return value


def _trace(con, project, trace_id):
    row = con.execute("SELECT * FROM traces WHERE id=? AND project_id=? AND user_id='local'",
                      (_identifier(trace_id), project)).fetchone()
    if not row or len(row['memory_ids']) > MAX_RESULTS * 40:
        raise ValueError('Recall unavailable in this project. Search again to review the current evidence.')
    ids = json.loads(row['memory_ids'])
    if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_RESULTS
            or len({_identifier(value) for value in ids}) != len(ids)):
        raise ValueError('This recall has no verifiable results.')
    return row, ids


def _delivery(store, trace, ids, job_id):
    """Worker transport can omit hits. Check the actual requested input, not just the search."""
    if job_id is None:
        return ids, None, None
    evidence = review_evidence(store.root, trace['project_id'], _identifier(job_id))
    memory = evidence['memory']
    delivered = memory['memory_ids']
    if (memory['trace_id'] != trace['id'] or memory['stage'] != 'execution_requested'
            or delivered != [item for item in ids if item in delivered]
            or evidence['saved_context_truncated'] or evidence['accepted_answer_truncated']):
        raise ValueError('A complete accepted task and its matching recall are required.')
    # The canonical delivery format is one JSON memory per line, after a header.
    parts = [json.loads(line) for line in evidence['saved_context'].split('\n') if line.startswith('{')]
    if [item.get('id') for item in parts if isinstance(item, dict)] != delivered or len(parts) != len(delivered):
        raise ValueError('The saved task input does not match its memory list.')
    binding = (evidence['source_sha256'], evidence['context_binding_sha256'])
    return delivered, binding, dict(zip(delivered, parts))


def _item(store, con, trace, memory_id, delivery, sources):
    ids, task_proof, parts = delivery
    if _identifier(memory_id) not in ids:
        raise ValueError('Choose a memory supplied in this recall.')
    row = store._row(con, memory_id)
    if (row['project_id'] != trace['project_id'] or row['user_id'] != 'local'
            or not row['reviewed_at'] or not row['reviewer'] or row['reviewed_at'] > trace['created_at']
            or not store._current(row, now(), sources)):
        raise ValueError('The memory or its source is no longer current.')
    if parts is not None:
        part = parts[memory_id]
        supplied = part.get('content')
        if (part.get('project_id') != trace['project_id'] or part.get('title') != row['title']
                or part.get('source') != json.loads(row['source']) or not isinstance(supplied, str)
                or not supplied.strip() or (supplied != row['content'] and not (
                    len(supplied) > 1 and supplied.endswith('…') and row['content'].startswith(supplied[:-1])))):
            raise ValueError('The supplied memory differs from its reviewed source.')
    binding = digest([trace['id'], trace['created_at'], trace['query_hash'], trace['memory_ids'],
                      memory_proof(row), task_proof])
    return row['title'], binding


def _previous(con, trace_id, memory_id, binding):
    row = con.execute('SELECT * FROM recall_usefulness WHERE trace_id=? AND memory_id=?',
                      (trace_id, memory_id)).fetchone() if _exists(con) else None
    if row and row['binding'] != binding:
        raise ValueError('This review belongs to different evidence. Open the original task or run a new search.')
    review = {key: row[key] for key in ('outcome', 'note', 'minutes', 'reviewed_at')} if row else None
    return review, digest([binding, review])


def choices(store, project_id, trace_id, *, job_id=None):
    """Only return notes for a current item in the exact project, user and receipt."""
    project = scope(project_id)
    with file_lock(store.lock), store._connection() as con:
        trace, ids = _trace(con, project, trace_id)
        delivery = _delivery(store, trace, ids, job_id)
        items, sources = [], {}
        for memory_id in delivery[0]:
            try:
                title, binding = _item(store, con, trace, memory_id, delivery, sources)
                review, revision = _previous(con, trace_id, memory_id, binding)
            except ValueError:
                continue
            items.append({'memory_id': memory_id, 'title': title, 'review': review, 'revision': revision})
        return {'project_id': project, 'trace_id': trace_id, 'job_id': job_id, 'items': items,
                'task_binding': delivery[1], 'supplied': len(delivery[0]), 'excluded': len(delivery[0])-len(items)}


def _validate(outcome, note, minutes):
    if outcome not in OUTCOMES:
        raise ValueError('Choose a usefulness outcome.')
    if outcome == 'saved_time':
        if type(minutes) is not int or not 1 <= minutes <= 1440:
            raise ValueError('Estimate the time saved in whole minutes from 1 to 1440.')
    elif minutes is not None:
        raise ValueError('Only a saved-time review accepts estimated minutes.')
    return text(note, 'Review note', 300, 3)


def record(store, project_id, trace_id, memory_id, *, outcome, note, minutes=None,
           job_id=None, expected_revision=None):
    project = scope(project_id)
    note = _validate(outcome, note, minutes)
    with store._write() as con:
        trace, ids = _trace(con, project, trace_id)
        delivery = _delivery(store, trace, ids, job_id)
        _, binding = _item(store, con, trace, memory_id, delivery, {})
        _, revision = _previous(con, trace_id, memory_id, binding)
        if expected_revision is not None and expected_revision != revision:
            raise ValueError('This review changed. Reopen the recall before saving.')
        con.execute(_TABLE)
        reviewed_at = now()
        con.execute('''INSERT INTO recall_usefulness VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(trace_id,memory_id) DO UPDATE SET outcome=excluded.outcome,
            note=excluded.note, minutes=excluded.minutes, reviewed_at=excluded.reviewed_at''',
            (trace_id, memory_id, job_id, binding, outcome, note, minutes, reviewed_at))
        review = dict(outcome=outcome, note=note, minutes=minutes, reviewed_at=reviewed_at)
        return {'project_id': project, 'trace_id': trace_id, 'memory_id': memory_id, 'job_id': job_id,
                'review': review, 'revision': digest([binding, review]), 'write_status': store._write_state}


def summary(store, project_id):
    """Bound source checks and keep missing or stale feedback out of outcome counts."""
    project = scope(project_id)
    counts = dict.fromkeys(OUTCOMES, 0)
    minutes = tasks = 0
    sources, deliveries = {}, {}
    with file_lock(store.lock), store._connection() as con:
        # Count result appearances separately from worker deliveries or judgments.
        recalls, returned = con.execute('''SELECT count(*),coalesce(sum(json_array_length(memory_ids)),0)
            FROM traces WHERE project_id=? AND user_id='local' ''', (project,)).fetchone()
        rows = con.execute('''SELECT r.* FROM recall_usefulness r JOIN traces t ON t.id=r.trace_id
            WHERE t.project_id=? AND t.user_id='local'
            ORDER BY r.reviewed_at DESC,r.trace_id,r.memory_id LIMIT ?''',
            (project, SAMPLE+1)).fetchall() if _exists(con) else []
        for row in rows[:SAMPLE]:
            try:
                _validate(row['outcome'], row['note'], row['minutes'])
                trace, ids = _trace(con, project, row['trace_id'])
                key = (trace['id'], row['job_id'])
                if key not in deliveries:
                    deliveries[key] = _delivery(store, trace, ids, row['job_id'])
                _, binding = _item(store, con, trace, row['memory_id'], deliveries[key], sources)
                if binding != row['binding']:
                    continue
            except (TypeError, ValueError, OSError, KeyError, RecursionError):
                continue
            counts[row['outcome']] += 1
            tasks += int(row['job_id'] is not None)
            minutes += row['minutes'] or 0
    reviewed = sum(counts.values())
    return {'project_id': project, 'retained_recalls': recalls, 'returned_items': returned,
            'reviewed': reviewed, 'counts': counts, 'task_reviews': tasks,
            'recall_reviews': reviewed-tasks, 'estimated_minutes': minutes or None,
            'excluded': min(len(rows), SAMPLE)-reviewed, 'limit': SAMPLE, 'truncated': len(rows)>SAMPLE,
            'basis': 'Local judgments on retained recalls. Provider reading and causal impact are unknown.'}
