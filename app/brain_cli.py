"""Local Brain commands for the selected lead and the human operator."""
import argparse
import json
from pathlib import Path
import sys

from paths import ROOT
from brain_store import BrainStore
from storage_budget import StorageLimitError
from jev_profiles import PROFILES

DELEGATED={'suggestions':('brain_suggestions','Discover, judge and review evidence-backed memory relationships'),
           'eval':('brain_eval','Hand-labelled recall test: extract cases, then A/B retrieval settings'),
           'curator':('brain_curator','Read-only report of contradictions, duplicates and stale memories'),
           'inbox':('brain_session_inbox','Review native agent sessions captured as memory candidates')}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT)
    sub=parser.add_subparsers(dest='command',required=True)
    for name in ('init','status'): sub.add_parser(name)
    propose=sub.add_parser('propose');propose.add_argument('--file',type=Path,required=True)
    listing=sub.add_parser('list');listing.add_argument('--project');listing.add_argument('--user',default='local');listing.add_argument('--status');listing.add_argument('--limit',type=int,default=100)
    get=sub.add_parser('get');get.add_argument('memory_id')
    approve=sub.add_parser('approve');approve.add_argument('memory_id');approve.add_argument('--reviewer',required=True);approve.add_argument('--note',required=True)
    forget=sub.add_parser('forget');forget.add_argument('memory_id');forget.add_argument('--actor',required=True);forget.add_argument('--reason',required=True)
    replace=sub.add_parser('supersede');replace.add_argument('old_id');replace.add_argument('new_id');replace.add_argument('--actor',required=True);replace.add_argument('--reason',required=True)
    link=sub.add_parser('relate');link.add_argument('source_id');link.add_argument('target_id');link.add_argument('--relation',required=True);link.add_argument('--actor',required=True)
    search=sub.add_parser('search');search.add_argument('query');search.add_argument('--project',required=True);search.add_argument('--user',default='local');search.add_argument('--limit',type=int);search.add_argument('--max-chars',type=int);search.add_argument('--hops',type=int);search.add_argument('--context-only',action='store_true')
    search.add_argument('--depth',choices=['compact','balanced','deep'],default='compact')
    search.add_argument('--strategy',choices=['auto','keyword','graph','semantic'],default='auto')
    ranking=search.add_mutually_exclusive_group()
    ranking.add_argument('--no-jev',dest='jev',action='store_false',default=None,help='Skip Jev ranking even when enabled')
    ranking.add_argument('--jev',action='store_true',default=None,help='Request configured paid Jev ranking even for a direct match')
    search.add_argument('--profile',choices=PROFILES,default='general')
    search.add_argument('--jev-shape',choices=['rubric','choice'],help='Jev question format for this search; defaults to the configured one')
    for command in ('semantic-status','semantic-index'):
        semantic=sub.add_parser(command);semantic.add_argument('--project',required=True)
        if command=='semantic-index':semantic.add_argument('--limit',type=int,default=100)
    capture=sub.add_parser('capture');capture.add_argument('--run',required=True,help='Application run ID or absolute workspace run directory');capture.add_argument('--file',type=Path,required=True)
    capture.add_argument('--owner',required=True);capture.add_argument('--session',required=True);capture.add_argument('--generation',type=int,required=True)
    capture.add_argument('--reviewer',required=True);capture.add_argument('--note',required=True)
    retire=sub.add_parser('retire-capture',help='Retire a provably unwritten invalid import after a verified replacement')
    retire.add_argument('job_id');retire.add_argument('--run',required=True);retire.add_argument('--replacement-job',required=True)
    retire.add_argument('--source-sha256',required=True);retire.add_argument('--owner',required=True);retire.add_argument('--session',required=True)
    retire.add_argument('--generation',type=int,required=True);retire.add_argument('--reviewer',required=True);retire.add_argument('--note',required=True)
    usage=sub.add_parser('use');usage.add_argument('job_id')
    feedback=sub.add_parser('feedback');feedback.add_argument('job_id');feedback.add_argument('--rating',choices=['helped','neutral','harmful'],required=True)
    feedback.add_argument('--reviewer',required=True);feedback.add_argument('--note',required=True)
    for name in ('export','vault','changes'):
        p=sub.add_parser(name);p.add_argument('--project',required=True);p.add_argument('--user',default='local')
        if name=='changes':p.add_argument('--after',type=int,default=0)
    dashboard=sub.add_parser('dashboard');dashboard.add_argument('--port',type=int,default=0);dashboard.add_argument('--open',action='store_true')
    # These modules own their argument parsing, so they are routed before argparse
    # (a subparser remainder cannot capture leading options). Listed here for --help.
    for name,(_,description) in DELEGATED.items():
        sub.add_parser(name,help=description,add_help=False)
    tokens=list(sys.argv[1:] if argv is None else argv)
    root,index=ROOT,0
    if tokens[:1]==['--root'] and len(tokens)>1:root,index=Path(tokens[1]),2
    elif tokens and tokens[0].startswith('--root='):root,index=Path(tokens[0].split('=',1)[1]),1
    if len(tokens)>index and tokens[index] in DELEGATED:
        from importlib import import_module
        return import_module(DELEGATED[tokens[index]][0]).main(['--root',str(root)]+tokens[index+1:])
    args=parser.parse_args(argv)
    try:
        if args.command=='dashboard':
            from coordinator_viewer import main as dashboard_main
            return dashboard_main(['--root',str(args.root),'--port',str(args.port)]+(['--open-memory'] if args.open else []))
        brain=BrainStore(args.root) if args.command not in ('capture','retire-capture') else None
        if args.command in ('init','status'):result=brain.status()
        elif args.command=='propose':
            if args.file.stat().st_size>16384:raise ValueError('Candidate file exceeds 16 KiB')
            result=brain.propose(json.loads(args.file.read_text(encoding='utf-8-sig')))
        elif args.command=='list':result=brain.list_memories(args.project,args.user,args.status,args.limit)
        elif args.command=='get':result=brain.get(args.memory_id)
        elif args.command=='capture':
            from memory_bundle import capture_run, read_json, resolve_capture_run
            run=resolve_capture_run(args.root,args.run)
            result=capture_run(args.root,run,read_json(args.file.absolute(),run),owner=args.owner,
                               session=args.session,generation=args.generation,reviewer=args.reviewer,note=args.note)
        elif args.command=='retire-capture':
            from capture_retirement import retire_capture
            result=retire_capture(args.root,args.run,args.job_id,replacement_job=args.replacement_job,
                source_sha256=args.source_sha256,owner=args.owner,session=args.session,generation=args.generation,
                reviewer=args.reviewer,note=args.note)
        elif args.command in ('use','feedback'):
            from task_store import TaskStore
            from memory_usage import summary, record_feedback
            from memory_bundle import read_json
            tasks=TaskStore(args.root/'runs/tasks')
            result=(record_feedback(tasks,args.job_id,args.rating,args.reviewer,args.note) if args.command=='feedback' else
                    summary(read_json(tasks.directory(args.job_id)/'result.json',args.root.resolve(),8*1024**2)))
        elif args.command=='approve':result=brain.approve(args.memory_id,args.reviewer,args.note)
        elif args.command=='forget':result=brain.forget(args.memory_id,args.actor,args.reason)
        elif args.command=='supersede':result=brain.supersede(args.old_id,args.new_id,args.actor,args.reason)
        elif args.command=='relate':result=brain.relate(args.source_id,args.target_id,args.relation,args.actor)
        elif args.command=='search':
            result=brain.search(args.query,args.project,args.user,args.limit,args.max_chars,args.hops,strategy=args.strategy,profile=args.profile,depth=args.depth,jev=args.jev,jev_shape=args.jev_shape)
            if args.context_only:
                print(result['context']);return 0
        elif args.command in ('semantic-status','semantic-index'):
            from brain_semantic import config_status, index_memories
            result=config_status(brain,args.project) if args.command=='semantic-status' else index_memories(brain,args.project,limit=args.limit)
        elif args.command=='export':result=brain.export(args.project,args.user)
        elif args.command=='vault':result=brain.vault(args.project,args.user)
        elif args.command=='changes':result=brain.changes(args.project,args.user,args.after)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,StorageLimitError) as exc:
        print(json.dumps({'status':'held' if isinstance(exc,StorageLimitError) else 'error','error':str(exc) if isinstance(exc,(ValueError,StorageLimitError)) else type(exc).__name__}));return 2


if __name__=='__main__':
    raise SystemExit(main())
