"""Evidence-bound local suggestions. Only an explicit review can write a graph edge."""
import argparse
from collections import Counter
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sqlite3
import sys

import brain_links
from brain_match_text import review_evidence as _evidence
from brain_curator import ENVIRONMENT
from brain_store import BrainStore, RELATIONS, digest, now, scope, text
from usage_guard import file_lock

# Both projects must opt in. Other projects always have isolated local shortlists.
PAIR = frozenset(('agent-orchestrator', 'openwhispr'))
MAX_PENDING = 1500
MAX_ROWS = 30000
MAX_PAGE = 30
CURRENT = """user_id='local' AND status='active' AND valid_from<=? AND
    (valid_to IS NULL OR valid_to>?) AND reviewed_at IS NOT NULL AND reviewer IS NOT NULL"""


def _schema(con):
    # No executescript: schema and queue writes share the existing transaction.
    con.execute("""CREATE TABLE IF NOT EXISTS brain_scans(
        project TEXT PRIMARY KEY, enabled INTEGER DEFAULT 0, scanned INTEGER DEFAULT 0,
        isolated INTEGER DEFAULT 0, cursor TEXT, scanned_at TEXT, last_error TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS brain_suggestions(
        id TEXT PRIMARY KEY, project TEXT NOT NULL, other TEXT NOT NULL,
        a TEXT NOT NULL REFERENCES memories(id), b TEXT REFERENCES memories(id),
        score REAL NOT NULL, signals TEXT NOT NULL, kind TEXT NOT NULL, created TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending', relation TEXT DEFAULT 'related_to',
        jev_status TEXT NOT NULL DEFAULT 'local', confidence REAL, checked_at TEXT)""")
    con.execute("""CREATE INDEX IF NOT EXISTS brain_queue_by_project
                   ON brain_suggestions(project,status,score DESC)""")
    con.execute("""CREATE TABLE IF NOT EXISTS brain_link_reviews(
        edge_id TEXT PRIMARY KEY REFERENCES relations(id) ON DELETE CASCADE,
        note TEXT NOT NULL, reviewed_at TEXT NOT NULL)""")
    # Forget scrubs rather than deletes the original row. Purge even on older clients.
    con.execute("""CREATE TRIGGER IF NOT EXISTS brain_queue_forget
        AFTER UPDATE OF status ON memories WHEN NEW.status IN ('deleted','superseded')
        BEGIN DELETE FROM brain_suggestions WHERE a=NEW.id OR b=NEW.id; END""")


def _installed(con):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='brain_scans'").fetchone()


def _enabled(con, project):
    return bool(_installed(con) and con.execute(
        "SELECT 1 FROM brain_scans WHERE project=? AND enabled=1", (project,)).fetchone())


def _scopes(con, project):
    if project in PAIR and all(_enabled(con, p) for p in PAIR):
        return sorted(PAIR)
    return [project]


def configure(store, project, enabled):
    project = scope(project)
    if type(enabled) is not bool:
        raise ValueError('Select an explicit background preference.')
    with store._write() as con:
        _schema(con)
        con.execute("""INSERT INTO brain_scans(project,enabled) VALUES (?,?)
                    ON CONFLICT(project) DO UPDATE SET enabled=excluded.enabled,cursor=NULL""",
                    (project, int(enabled)))
        if not enabled:
            con.execute("""DELETE FROM brain_suggestions WHERE other<>project AND status='pending'
                AND (project=? OR other=?)""", (project, project))


def _cursor(con, projects):
    return digest([(p, tuple(con.execute("""SELECT last_seq FROM feed_state
        WHERE project_id=? AND user_id='local'""", (p,)).fetchone() or ())) for p in projects])


def _identity(a, b):
    return digest([brain_links.memory_proof(a), brain_links.memory_proof(b) if b else None])


def _links(con, project, at):
    # Resolve reference copies to their origin only for deduplicating suggestions.
    rows = con.execute("""SELECT r.source_id,r.target_id, json_extract(b.source,'$.memory_id')
        FROM relations r JOIN memories a ON a.id=r.source_id JOIN memories b ON b.id=r.target_id
        WHERE a.project_id=? AND a.user_id='local' AND b.project_id=? AND b.user_id='local'
        AND r.relation<>'supersedes' AND r.valid_from<=? AND (r.valid_to IS NULL OR r.valid_to>?)
        AND a.status='active' AND b.status='active' AND a.valid_from<=? AND b.valid_from<=?
        AND (a.valid_to IS NULL OR a.valid_to>?) AND (b.valid_to IS NULL OR b.valid_to>?)""",
        (project, project, at, at, at, at, at, at))
    return {frozenset((u, origin or v)) for u,v,origin in rows}


def _current_rows(store, project):
    at = now()
    with file_lock(store.lock), store._connection() as con:
        projects = _scopes(con, project)
        watermark = _cursor(con, projects)
        edges = _links(con, project, at)
        rows = [row for p in projects for row in con.execute(
            "SELECT * FROM memories WHERE project_id=? AND "+CURRENT+
            " AND json_extract(source,'$.type') IN ('user','task') ORDER BY id", (p, at, at))]
    # Validate task proofs outside the write lock. Snapshot identity is compared
    # again inside the transaction and at every display, decision and review.
    cache = {}
    return ({r['id']:r for r in rows if store._current(r, at, cache)}, edges, watermark)


def _possible_conflict(left, right):
    for positive, negative in (
        ('allow(?:s|ed)?|permitted|supported', 'forbids?|disallowed|unsupported|forbidden|rejects?'),
        ('healthy|online', 'unhealthy|offline|down'),
        ('enabled|on by default', 'disabled|off by default'),
        ('required|mandatory', 'optional|unnecessary'),
    ):
        def polarity(value):
            def has(pattern):
                return bool(re.search(r'\b(?:'+pattern+r')\b', value, re.I))
            return int(has(positive))-int(has(negative))
        if polarity(left)*polarity(right)<0:
            return True
    return False


def _drafts(rows, project, edges):
    from brain_candidates import propose
    records = [dict(id=r['id'], project_id=r['project_id'], kind=r['kind'],
                    title=r['title'], content=_evidence(r['content']), tags=json.loads(r['tags']))
               for r in rows.values()]
    seen = set(edges)
    for pair in sorted(propose(records, limit=4), key=lambda x: -x['score']):
        a, b = rows[pair['source_id']], rows[pair['target_id']]
        if a['project_id']==b['project_id'] and a['id']>b['id']:
            a,b = b,a
        key = frozenset((a['id'], b['id']))
        if a['project_id'] != project or len(key) != 2 or key in seen:
            continue
        seen.add(key)
        kind = pair['kind']
        if _possible_conflict(a['title']+' '+_evidence(a['content']), b['title']+' '+_evidence(b['content'])):
            kind = 'conflict'
        yield a,b,kind,pair['score'],pair['signals']
    cutoff = (datetime.now(timezone.utc)-timedelta(days=30)).isoformat()
    for a in rows.values():
        if (a['project_id']==project and a['created_at']<cutoff and not a['valid_to']
                and ENVIRONMENT.search(a['content'])):
            yield a,None,'stale',.5,['Time-sensitive statement', 'Over 30 days old']


def scan(store, project):
    project = scope(project)
    rows, edges, mark = _current_rows(store, project)
    linked = set().union(*edges)
    local = {i for i,r in rows.items() if r['project_id']==project}
    drafts = list(_drafts(rows, project, edges))
    added = 0
    with store._write() as con:
        _schema(con)
        if mark != _cursor(con, _scopes(con, project)):
            raise ValueError('Memories changed during discovery. Scan again.')
        # New evidence can invalidate an old proposal. Preserve decisions on
        # unchanged records and never re-open a dismissed pair on rescan.
        pending = list(con.execute("SELECT * FROM brain_suggestions WHERE project=? AND status='pending'", (project,)))
        for r in pending:
            a,b = rows.get(r['a']),rows.get(r['b'])
            if (not a or (r['b'] and not b) or _identity(a,b)!=r['id']
                    or frozenset((r['a'],r['b'])) in edges):
                con.execute("DELETE FROM brain_suggestions WHERE id=?", (r['id'],))
        remaining = min(MAX_PENDING - con.execute("""SELECT count(*) FROM brain_suggestions
            WHERE project=? AND status='pending'""", (project,)).fetchone()[0],
            MAX_ROWS - con.execute("SELECT count(*) FROM brain_suggestions").fetchone()[0])
        batch_time = now()
        for a,b,kind,score,signals in drafts:
            if added >= remaining:
                break
            inserted = con.execute("""INSERT OR IGNORE INTO brain_suggestions
                (id,project,other,a,b,kind,score,signals,created) VALUES(?,?,?,?,?,?,?,?,?)""",
                (_identity(a,b),project,b['project_id'] if b else project,a['id'],b['id'] if b else None,
                 kind,score,json.dumps(signals),batch_time))
            if inserted.rowcount:
                added += 1
            else:
                # Refine existing candidates without losing a judgment or
                # silently reopening an accepted or dismissed review.
                con.execute('''UPDATE brain_suggestions SET score=?,signals=?,
                    kind=CASE WHEN relation='contradicts' THEN 'conflict' ELSE ? END
                    WHERE id=? AND status='pending' AND jev_status<>'checking' ''',
                    (score,json.dumps(signals),kind,_identity(a,b)))
        con.execute("""INSERT INTO brain_scans(project,scanned,isolated,cursor,scanned_at)
            VALUES(?,?,?,?,?) ON CONFLICT(project) DO UPDATE SET scanned=excluded.scanned,
            isolated=excluded.isolated,cursor=excluded.cursor,scanned_at=excluded.scanned_at,last_error=NULL""",
            (project,len(local),len(local-linked),mark,now()))
    return dict(project_id=project,scanned=len(local),isolated=len(local-linked),added=added,
                candidates=len(drafts),limited=added>=remaining and len(drafts)>added)


def _verify(store, con, row, project, cache):
    if not row or row['project']!=project or row['status']!='pending':
        raise ValueError('Suggestion is no longer pending in this project.')
    if row['other']!=project and row['other'] not in _scopes(con, project):
        raise ValueError('Both projects must enable discovery before reuse.')
    a = store._row(con,row['a'])
    b = store._row(con,row['b']) if row['b'] else None
    for record,expected in ((a,project),(b,row['other'])):
        if record and (not record['reviewed_at'] or not record['reviewer'] or record['project_id']!=expected or record['user_id']!='local'
                or not store._current(record,now(),cache)):
            raise ValueError('Suggestion evidence is no longer current.')
    if _identity(a,b)!=row['id']:
        raise ValueError('Suggestion evidence has changed.')
    return a,b


def _item(row,a,b):
    return dict(id=row['id'], source_id=a['id'],target_id=b['id'] if b else None,
                target_project_id=row['other'],source_title=a['title'],target_title=b['title'] if b else '',
                source_excerpt=_evidence(a['content'])[:440],target_excerpt=_evidence(b['content'])[:440] if b else '',
                score=row['score'],signals=json.loads(row['signals']),kind=row['kind'],
                relation=row['relation'],cross_project=row['other']!=row['project'],
                jev_status=row['jev_status'],confidence=row['confidence'])


FILTERS = {
    'all': lambda r: True,
    'cross': lambda r: r['other']!=r['project'],
    'duplicates': lambda r: r['kind']=='duplicate',
    'conflicts': lambda r: r['kind']=='conflict',
    'stale': lambda r: r['kind']=='stale',
    'jev': lambda r: r['jev_status'] in ('suggested','screened'),
}


def checked_filter(value):
    if not isinstance(value,str) or value not in FILTERS:
        raise ValueError('Select a valid suggestion filter.')
    return value


def suggestions(store, project, *, limit=MAX_PAGE, page=1, category='all'):
    project = scope(project)
    if type(limit) is not int or not 1<=limit<=MAX_PAGE or type(page) is not int or not 1<=page<=MAX_PENDING:
        raise ValueError('Select a valid suggestion page.')
    result = dict(project_id=project,enabled=False,scanned=0,isolated=0,pending=0,items=[],page=1,
                  filter=checked_filter(category),total=0,prioritized=0,foreign=0)
    with file_lock(store.lock), store._connection() as con:
        if not _installed(con):
            return result
        meta = con.execute("SELECT * FROM brain_scans WHERE project=?", (project,)).fetchone()
        if meta:
            result.update(enabled=bool(meta['enabled']), scanned=meta['scanned'], isolated=meta['isolated'],
                          scanned_at=meta['scanned_at'], last_error=meta['last_error'])
        edges = _links(con,project,now())
        cache = {}
        eligible = []
        for r in con.execute("""SELECT * FROM brain_suggestions WHERE project=? AND status='pending'
            ORDER BY (jev_status IN ('suggested','screened')) DESC, (jev_status='none'), score DESC, id""", (project,)):
            if frozenset((r['a'],r['b'])) in edges:
                continue
            result['total']+=1
            result['prioritized']+=int(FILTERS['jev'](r))
            result['foreign']+=int(FILTERS['cross'](r))
            if FILTERS[category](r):
                eligible.append(r)
        result['pending'] = len(eligible)
        result['page'] = min(page,max(1,(len(eligible)+limit-1)//limit))
        start = (result['page']-1)*limit
        for r in eligible[start:start+limit]:
            try:
                a,b = _verify(store,con,r,project,cache)
            except ValueError:
                result['pending']-=1
                result['total']-=1
                result['prioritized']-=int(FILTERS['jev'](r))
                result['foreign']-=int(FILTERS['cross'](r))
                continue
            result['items'].append(_item(r,a,b))
    return result


def review(store, project, identifier, *, accept, relation=None, note=None, reuse=False, reverse=False,
           actor='Local reviewer', _transaction=None):
    project = scope(project)
    with (store._write() if _transaction is None else nullcontext(_transaction)) as con:
        _schema(con)
        row = con.execute("SELECT * FROM brain_suggestions WHERE id=? AND project=?",
                          (text(identifier,'Suggestion',64,64), project)).fetchone()
        a,b = _verify(store,con,row,project,{})
        if type(accept) is not bool or type(reverse) is not bool or (reverse and row['other']!=project):
            raise ValueError('Only same-project connections can be reversed.')
        if accept:
            if not b or relation not in RELATIONS:
                raise ValueError('Choose two current memories and an approved relationship type.')
            if frozenset((a['id'],b['id'])) in _links(con,project,now()):
                raise ValueError('These memories have already been connected.')
            reason = text(note,'Review note',500,20)
            if row['other']!=project:
                if reuse is not True:
                    raise ValueError('Explicitly approve reuse of this selected memory first.')
                # The approval, reference snapshot, edge and queue state commit together.
                result = brain_links.create_reference(store, project_id=project, target_project_id=row['other'],
                    target_id=b['id'], memory_id=a['id'], relation=relation, actor=actor, note=reason,
                    _transaction=con)
                edge = result['relation']
            else:
                if reverse:
                    a,b = b,a
                edge = store.relate(a['id'], b['id'], relation, actor, _transaction=con)
            con.execute("INSERT INTO brain_link_reviews VALUES(?,?,?)", (edge['id'],reason,now()))
        con.execute("UPDATE brain_suggestions SET status=? WHERE id=?",
                    ('accepted' if accept else 'dismissed', identifier))
    return 'Saved connection.' if accept else 'Dismissed suggestion.'


def _claim(store, project, identifier=None, background=False):
    with store._write() as con:
        _schema(con)
        if background and not _enabled(con,project):
            return []
        where = "AND id=?" if identifier else "AND jev_status='local'"
        params = (project,identifier) if identifier else (project,)
        selected, cache, size, ids = [], {}, 0, set()
        edges = _links(con,project,now())
        rows = con.execute("""SELECT * FROM brain_suggestions WHERE project=? AND other=project
            AND status='pending' AND b IS NOT NULL AND jev_status<>'checking' """+where+"""
            ORDER BY created DESC, score DESC, id""",params)
        for row in rows:
            if frozenset((row['a'],row['b'])) in edges:
                continue
            try:
                a,b = _verify(store,con,row,project,cache)
            except ValueError:
                continue
            # Keep request bodies within the source-bound workflow limits.
            delta = sum(len(r['content'].encode()) + len(r['episode'].encode()) +
                        len(r['title'].encode()) + 600 for r in (a,b) if r['id'] not in ids)
            if selected and (size+delta>10800 or len(ids | {a['id'],b['id']})>10):
                continue
            selected.append(dict(row))
            ids.update((row['a'],row['b']))
            size += delta
            if len(selected)>=6:
                break
        if identifier and not selected:
            raise ValueError('Select an available same-project pair for JEV.')
        con.executemany("""UPDATE brain_suggestions SET jev_status='checking', checked_at=?
            WHERE id=?""", [(now(),r['id']) for r in selected])
        return selected


def _evaluate(store,project,selected, *, screen=False):
    from jev_workflows import run_workflow
    pairs = [[r['a'],r['b']] for r in selected]
    ids = list(dict.fromkeys(i for pair in pairs for i in pair))
    try:
        receipt = run_workflow(store.root,project,'relations',{'memory_ids':ids,'pairs':pairs},
                               screen_relations=screen)
    except ValueError:
        # Only split on local preflight rejection, never retry uncertain inference.
        receipt = dict(status='invalid_input',decision={'provider_calls':0})
    if (len(selected)>1 and receipt.get('status') in ('invalid_input','invalid_request')
            and receipt.get('decision',{}).get('provider_calls')==0):
        middle = len(selected)//2
        return (_evaluate(store,project,selected[:middle],screen=screen)+
                _evaluate(store,project,selected[middle:],screen=screen))
    return [(selected,receipt)]


def judge(store, project, identifier=None, *, background=False):
    project = scope(project)
    selected = _claim(store,project,identifier,background)
    summary = dict(checked=0, provider_calls=0, cost_usd=0, unknown_cost_calls=0, results={})
    if not selected:
        return summary
    results = Counter()
    # The existing connector owns project authorization, secret screening, daily
    # quota, flight slots, request validation, cost reporting and the proof cache.
    screen = identifier is None
    for group,receipt in _evaluate(store,project,selected,screen=screen):
        decision = receipt.get('decision',{})
        calls = decision.get('provider_calls') or 0
        summary['provider_calls']+=calls
        if decision.get('cost_usd') is not None:
            summary['cost_usd']+=decision['cost_usd']
        elif calls:
            summary['unknown_cost_calls']+=calls
        by_pair = {(j['target']['from'],j['target']['to']):j for j in receipt.get('judgments',[])
                   if 'from' in j.get('target',{}) and 'to' in j['target']}
        with store._write() as con:
            for candidate in group:
                row = con.execute("SELECT * FROM brain_suggestions WHERE id=?", (candidate['id'],)).fetchone()
                if not row or row['status']!='pending' or row['jev_status']!='checking':
                    continue
                try:
                    _verify(store,con,row,project,{})
                except ValueError:
                    con.execute("DELETE FROM brain_suggestions WHERE id=?", (row['id'],))
                    continue
                judgment = by_pair.get((row['a'],row['b']),{})
                choice = judgment.get('choice') if judgment.get('status')=='review_required' else None
                status = receipt.get('status','unavailable')
                if choice in RELATIONS and (not screen or choice=='related_to'):
                    status = 'screened' if screen else 'suggested'
                elif choice=='none':
                    status = 'none'
                elif judgment:
                    status = 'low_confidence'
                relation = choice if status=='suggested' else 'related_to'
                kind = 'conflict' if relation=='contradicts' else row['kind']
                con.execute("""UPDATE brain_suggestions SET relation=?,confidence=?,jev_status=?,
                    kind=?,checked_at=? WHERE id=?""",
                    (relation,judgment.get('confidence'),status,kind,now(),row['id']))
                results[status]+=1
                summary['checked']+=1
    summary['results']=dict(results)
    return summary


def act(store, project, data):
    action = data.get('action')
    if set(data)-{'action','project_id','id','relation','note','reuse','reverse'}:
        raise ValueError('Unexpected suggestion fields.')
    if action in ('enable','disable'):
        configure(store,project,action=='enable')
        return 'Background discovery '+('enabled.' if action=='enable' else 'disabled.')
    if action=='scan':
        done = scan(store,project)
        return f"Checked {done['scanned']} original memories. Added {done['added']} suggestions."
    identifier = text(data.get('id'),'Suggestion',64,64)
    if action=='judge':
        receipt = judge(store,project,identifier)
        return 'JEV review: '+', '.join(receipt['results']) if receipt['checked'] else 'Evidence changed.'
    if action in ('accept','dismiss'):
        return review(store,project,identifier,accept=action=='accept',
                      relation=data.get('relation'),note=data.get('note'),reuse=data.get('reuse'),
                      reverse=data.get('reverse',False))
    raise ValueError('Unknown suggestion action.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('action',choices=['list','scan','enable','disable','judge','accept','dismiss','backfill'])
    parser.add_argument('--project',required=True)
    parser.add_argument('--id')
    parser.add_argument('--filter',choices=FILTERS,default='all')
    parser.add_argument('--page',type=int,default=1)
    parser.add_argument('--note')
    parser.add_argument('--relation',choices=RELATIONS)
    parser.add_argument('--reuse',action='store_true')
    parser.add_argument('--reverse',action='store_true')
    parser.add_argument('--batches',type=int,default=0,help='Maximum paid JEV batches during backfill (default local only)')
    args=parser.parse_args(argv)
    if not 1<=args.page<=MAX_PENDING:
        parser.error('Select a valid page.')
    if not 0<=args.batches<=100:
        parser.error('Choose zero to 100 JEV batches.')
    try:
        store = BrainStore(args.root)
        if args.action=='backfill':
            result=scan(store,args.project)
            result['judgments']=[]
            for _ in range(args.batches):
                report=judge(store,args.project)
                result['judgments'].append(report)
                if not report['checked'] or set(report['results']) & {'rate_limited','error','unavailable','saturated'}:
                    break
        else:
            message = None if args.action=='list' else act(store,args.project,{
                'action':args.action,'id':args.id,'relation':args.relation,'note':args.note,'reuse':args.reuse,'reverse':args.reverse})
            result=dict(suggestions(store,args.project,category=args.filter,page=args.page),message=message)
        print(json.dumps(result))
        return 0
    except (ValueError,OSError,sqlite3.Error) as exc:
        print(str(exc),file=sys.stderr)
        return 1
