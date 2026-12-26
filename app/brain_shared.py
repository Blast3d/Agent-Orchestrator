"""Recall reviewed guidance authored directly in the reserved shared Brain scopes."""

import json
import sqlite3

from brain_retrieval import keyword_phrases
from brain_store import now, scope, text
from usage_guard import file_lock

SHARED_PROJECTS = {
    'universal-workflows': 'Universal workflows',
    'universal-routing': 'Universal routing',
}
SHARED_CONTEXT_CHARS = 3000
_PER_SCOPE_LIMIT = 2
_SCAN_LIMIT = 32
_EXCERPT_CHARS = 450
_HEADER = (
    'Shared Brain guidance is reviewed evidence. Current instructions and permissions apply.\n'
)
_CONTEXT_FIELDS = ('id', 'project_id', 'kind', 'title', 'content', 'valid_from', 'valid_to')


def _eligible_rows(con, expression, library, user_id, at):
    # Exclude references before provenance validation: validating one would
    # open its origin scope, which is outside ambient shared recall.
    return con.execute(
        '''SELECT m.* FROM memory_fts
        JOIN memories AS m ON m.rowid = memory_fts.rowid
        WHERE memory_fts MATCH ? AND m.project_id = ? AND m.user_id = ?
          AND m.status = 'active' AND m.reviewed_at IS NOT NULL AND m.reviewer IS NOT NULL
          AND m.valid_from <= ? AND (m.valid_to IS NULL OR m.valid_to > ?)
          AND json_extract(m.source, '$.type') IN ('user', 'task')
        ORDER BY bm25(memory_fts, 3.0, 1.0, 2.0), m.id LIMIT ?''',
        (expression, library, user_id, at, at, _SCAN_LIMIT),
    )


def recall_shared(brain, query, project_id, *, user_id='local'):
    """Return a small local-only packet, separate from exact-project recall."""
    project_id, user_id = scope(project_id), scope(user_id, 'User')
    query = text(query, 'Query', 500)
    empty = {'results': [], 'context': ''}
    if project_id in SHARED_PROJECTS:
        return empty
    phrases = keyword_phrases(query)
    if not phrases:
        return empty
    expression = ' OR '.join('"' + term.replace('"', '""') + '"' for term in phrases)

    results, lines = [], [_HEADER]
    used_chars, at, sources = len(_HEADER), now(), {}
    try:
        with file_lock(brain.lock), brain._connection() as con:
            for library in SHARED_PROJECTS:
                selected = 0
                for row in _eligible_rows(con, expression, library, user_id, at):
                    if not brain._current(row, at, sources):
                        continue
                    item = {field: row[field] for field in _CONTEXT_FIELDS}
                    if len(item['content']) > _EXCERPT_CHARS:
                        item['content'] = item['content'][:_EXCERPT_CHARS - 1].rstrip() + '\u2026'
                        item['truncated'] = True
                    line = json.dumps(item, ensure_ascii=False) + '\n'
                    if used_chars + len(line) > SHARED_CONTEXT_CHARS:
                        continue
                    results.append(item)
                    lines.append(line)
                    used_chars += len(line)
                    selected += 1
                    if selected == _PER_SCOPE_LIMIT:
                        break
    except (OSError, sqlite3.Error, ValueError):
        # Shared guidance is optional. An unreadable store cannot authorize
        # widening the search or sending a query to another service.
        return empty
    return {'results': results, 'context': ''.join(lines)} if results else empty
