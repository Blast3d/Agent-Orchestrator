"""One entry point for the local model orchestrator."""
import json
from pathlib import Path
import runpy
import sys
import webbrowser

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'app'))

def main():
    actions = {'status': ('usage_guard.py', 'status'), 'refresh': ('usage_guard.py', 'refresh'),
               'start': ('orchestration_lifecycle.py', 'start'), 'closeout': ('orchestration_lifecycle.py', 'closeout'),
               'automatic': ('automatic_startup.py', None),
               'antigravity': ('antigravity_lead.py', None),
               'helpers': ('helper_team.py', None),
               'run': ('dispatch_worker.py', None), 'review': ('dispatch_worker.py', 'review'),
               'monitor': ('start_usage_monitor.py', None), 'stop-monitor': ('start_usage_monitor.py', '--stop'),
               'local': ('manage_local.py', None), 'inventory': ('inventory_agents.py', None),
               'contributions': ('contribution_cli.py', None), 'visuals': ('project_visuals.py', None),
               'inbox': ('task_inbox.py', None), 'brief-check': ('brief_check.py', None),
               'summary': ('task_summary_repair.py', None), 'lead': ('coordinator_handoff.py', None),
               'brain': ('brain_cli.py', None), 'jev': ('jev_cli.py', None), 'watch': ('watch_coordinator.py', None),
               'skills': ('skill_cli.py', None),
               'team': ('team_planner.py', None), 'balance': ('team_balance.py', None),
               'mix': ('team_mix.py', None), 'tiers': ('model_tiers.py', None),
               'routing': ('adaptive_routing.py', None),
               'updates': ('cli_updates.py', None),
               'remember': ('automatic_memory.py', None),
               'vscode-bots': ('vscode_bots.py', None),
               'viewer': ('start_coordinator_viewer.py', None), 'map': ('system_map.py', None),
               'voice': ('voice_gateway.py', None), 'relay': ('relay_bridge.py', None),
               'notifications': ('completion_notifications.py', None),
               'worktree': ('worktree_cli.py', None)}
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print('Agent Orchestrator: choose Claude, ASTRA, Sol, Gemini Neon or Gemini Carbon with lead select. Use antigravity for Google leads and helpers for large-job teams.\n'
              'Commands: automatic, start, closeout, brain, jev, skills, lead, viewer, voice, relay, notifications, watch, team, balance, mix, tiers, updates, remember, map, doctor, status, refresh, dashboard, inbox, summary, visuals, brief-check, run, review, worktree, contributions, tasks, monitor, stop-monitor, local, inventory, vscode-bots\n'
              'Examples:\n  python orchestrator.py doctor\n  python orchestrator.py refresh --provider claude\n'
              '  python orchestrator.py balance --run RUN_DIR\n'
              '  python orchestrator.py mix show [--run RUN_DIR]   |   mix set --family claude --value 40   |   mix set --preset code\n'
              '  python orchestrator.py tiers --json\n'
              '  python orchestrator.py routing preview --objective "Debug a multi-file regression"\n'
              '  python orchestrator.py updates status   |   updates verify antigravity\n'
              '  python orchestrator.py run auto --run RUN_DIR --prompt-file brief.txt --output answer.json --task review\n'
              '  python orchestrator.py run claude --prompt-file brief.txt --output answer.json --task review --size small\n'
              '  python orchestrator.py run codex --prompt-file brief.txt --output answer.json --task review --codex-model sol\n'
              '  python orchestrator.py review JOB_ID --decision accepted --reviewer Codex --note "Verified against source and tests."')
        return 0
    action = sys.argv[1]
    if action == 'doctor':
        from doctor import diagnose
        report = diagnose()
        print(json.dumps(report, indent=2))
        return 0 if report['ok'] else 1
    if action == 'tasks':
        from paths import TASKS
        records = []
        for path in sorted(TASKS.glob('*/record.json')):
            try:
                job = json.loads(path.read_text(encoding='utf-8'))
                records.append({key: job.get(key) for key in ('job_id', 'task', 'worker', 'status', 'execution_status', 'review_status', 'created_at')})
            except (ValueError, OSError):
                records.append({'job_id': path.parent.name, 'status': 'unreadable'})
        print(json.dumps({'tasks': records}, indent=2))
        return 0
    if action == 'dashboard':
        from usage_guard import Guard
        guard = Guard()
        guard.dashboard()
        webbrowser.open((guard.root / 'usage-dashboard.html').as_uri())
        return 0
    if action not in actions:
        raise ValueError('Unknown action; use --help')
    script, subcommand = actions[action]
    sys.argv = [str(ROOT / 'app' / script)] + ([subcommand] if subcommand else []) + sys.argv[2:]
    runpy.run_path(sys.argv[0], run_name='__main__')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
