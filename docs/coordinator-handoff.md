# Lead orchestrator switch and handoffs

## Choosing the lead

Choose **Viewer → Run settings → Lead for new runs → Save lead switch**.
Existing ownership, Codex defaults and worker tiers persist. Startup records
selection, lead and alternate.

| Lead | Host/model | Owner | Runner-up |
|---|---|---|---|
| ASTRA (default) | Codex `gpt-6.3-astra` | `astra` | Claude |
| Sol | Codex `gpt-6.2-sol` | `sol` | Claude |
| Claude | Claude Code `claude-opus-5-6`, `claude-sonnet-5-6` or `claude-opus-5-5` | `fable` | Last selected Codex or Google lead |
| Neon | Antigravity `gemini-4-neon-xhigh` | `neon` | Claude |
| Carbon | Antigravity `gemini-4-carbon-high` | `carbon` | Claude |

```powershell
python orchestrator.py lead selected        # show the switch
python orchestrator.py lead select astra    # choose GPT-6.3-Astra for new runs
python orchestrator.py lead select claude --model claude-opus-5-6   # choose Claude and its model
python orchestrator.py start --workspace . --name my-run --objective "..." --lead claude   # one-off override
```

ASTRA/Sol share allowance. Match the Codex model manually. ASTRA transfers
pin `--model gpt-6.3-astra`. `config/workers.json` sets
`coordinator_handoff.backup_model`, the Claude lead's model, also used when Claude
is the runner-up. Legacy `fable` means Claude.
Fable launches and resumes remain paused since 2026-09-11.

## Handoff at 5 percent

At **≤5% remaining**, the session watcher can launch the eligible alternate
from the last checkpoint. `start`, `lead checkpoint`, `lead claim` or opening
the recorded Antigravity lead activates it independently of Usage monitor.
After 12 hours without checkpoint or transfer, restart via startup/checkpoint.

- Watcher polls every 5s. Usage refreshes every five minutes, every two
  including alternate at ≤20%. Check `lead status` for errors and attempts.
- Background transfer needs fresh, complete, unexpired source readings.
  Use the lowest before reservations. Display-only resets expire with freshness.
- Advisory mode uses cached receiver readings during refresh. Timeouts alone
  permit admission. Positive ≤20% allows bounded work. Zero, exhausted
  reservations and active rejection cooldowns hold.

## What happens

1. Save objective, progress, decisions, approvals, uncertain jobs, evidence and next steps.
2. Checkpoint validates owner/session/generation and quota before reserving
   the receiver. At ≤5% for both, ownership stays.
3. Record intent before launching Claude or interactive Codex/Antigravity.
   Suspend outgoing authority even if still running.
4. Pause until pinned receiver runs `lead claim` and startup for its
   generation. `lead prompt` recovers commands.
5. Reconcile files, jobs, reviews and reservations under existing authorization.

## Watching the switchover

Claude `--bg` starts invisibly. `lead transfer` opens `claude attach ID` after
submission. Answer permission prompts there. Check `background_id` in `lead status`
or `lead prompt` and receipt `viewer` (`opened`, `unresolved` or `failed:*`).
Viewer failure leaves submission intact. Close or press Ctrl+Z to detach.

```powershell
python orchestrator.py watch                 # newest running Claude coordinator
python orchestrator.py watch --run $runPath  # the session recorded in that run
python orchestrator.py watch --list          # background sessions, no attach
claude logs ID                               # recent output without attaching
```

## The outgoing lead keeps working

Check your actual identity against `coordinator.json`.

```powershell
python orchestrator.py lead role --run RUN --owner astra --session ACTUAL_SESSION
```

Previous leads remain workers across claims. Unknown sessions lack authority.
Verify assigned files, preserve jobs and report via an active channel.
Workers cannot delegate, change checkpoints or integrate shared outputs.

Pause at exhaustion. Recheck role, assignment and admission after reset.
Only claims restore leadership. `previous_lead_stopped` may mean self-yield
while still running (`outgoing_session_stopped: false`).

## Command for the current orchestrator

Verify the returned identity matches your own **before** checkpointing.
`checkpoint-next.json` contains only the complete `checkpoint` object.

```powershell
$orchestratorEntry = Join-Path $env:USERPROFILE 'Documents/Agent-Orchestrator/orchestrator.py'
$runPath = 'C:\path\to\PROJECT\.orchestration\RUN_NAME'
$coordinatorState = python $orchestratorEntry lead status --run $runPath | ConvertFrom-Json
python $orchestratorEntry lead checkpoint --run $runPath --owner $coordinatorState.owner --session $coordinatorState.session --generation $coordinatorState.generation --file (Join-Path $runPath 'checkpoint-next.json')
```

`lead transfer --threshold-pct 0` requires exhaustion. Use `--manual` only
for explicitly requested quota-independent transfers. Stale or unknown
source readings or insufficient receiver allowance hold quota transfers.
Never automatically retry saved intent after timeout or crash. Claim confirms takeover.

Verify readiness before
`lead prepare --run RUN --to TARGET --reason near-zero --owner OWNER --session SESSION --generation N --yield-lead`.
Manual preparation permits the selected target. Automatic launches pin one session.

## Approval for code review

Record and reuse authorization only for this Claude handoff implementation
and test review. Exclude credentials, private transcripts and unrelated files.
The user authorized scoped access and [Auto mode](https://code.claude.com/docs/en/permission-modes)
on 2026-09-11. The manual-only recovery guard remains.

Future Claude launches use `--permission-mode auto` (Manual fallback possible).
Ask/deny rules still apply. Session-only [`permissions.additionalDirectories`](https://code.claude.com/docs/en/permissions)
covers the application, `~/.claude/skills/multi-model-orchestrator` and existing
absolute `source_workspace`/`implementation_workspace` entries in `run.json`.
Update moved paths explicitly. Skip invalid, redundant or covered directories
without widening to parents, home or drive roots. Global settings stay unchanged.

## Persistent user viewer

**Open Orchestrator Viewer.cmd** or `python orchestrator.py viewer --run RUN_NAME`
shows lead, progress, messages and waits without attachment or inference.
Reply and approve in Claude's [selected console](orchestrator-viewer.md).

## Recovery and limits

If ASTRA stops early, in Claude use `/model claude-opus-5-5` then
`/orchestrator-takeover EXACT_RUN_PATH`. Reconcile actual task records before
retrying uncertain jobs. Checkpoints omit unsaved conversation state.

Keep the launch receipt's reservation until verified session end, even after
claim. Use usage-guard `finish` only for that reservation. Session-only
[`worktree.bgIsolation`](https://code.claude.com/docs/en/agent-view)
allows existing dirty checkout access subject to permissions.
CLI help confirmed `--bg`, `--session-id` and model selection.

Simulations cover single launch, claims, holds, recovery, roles, Auto arguments
and directory scope. `brain-audit-eight-20260909T040051Z-a3d6c55f` showed live
claim then a hidden permission prompt. Later viewer checks read that daemon
without takeover.
