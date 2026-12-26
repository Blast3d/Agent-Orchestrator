# Agent Orchestrator

Open **Workspace** in OpenWhispr or double-click **Open Orchestrator Viewer.cmd**.
Both use one local service. OpenWhispr expects `%USERPROFILE%\Documents\Agent-Orchestrator`.
For another location, [set `OPENWHISPR_RELAY_ORCHESTRATOR_ROOT`](docs/packaging.md#connect-openwhispr).

## Requirements — start here

Use a writable **Windows x64** folder and a current browser. For the standard
coding workflow, install [VS Code](https://code.visualstudio.com/download)
and the [Codex extension](https://developers.openai.com/codex/ide/), then sign in
with Codex access. The quota reader accepts the bundled executable or a CLI on
`PATH`. Hosted work and quota checks need internet and separate provider accounts.
Saved reports and local memory work offline.

### Optional tools and additional workers

- **Copilot or Usage monitor in VS Code** — Use **Extensions: Install from VSIX**
  for the Agent Orchestrator Bots `.vsix` (0.1.1+ for monitoring). For assignments,
  [enable the bot](docs/vscode-bots.md), select a model and grant model access.
- **Claude Code** — Install via [npm](https://code.claude.com/docs/en/setup#install-with-npm)
  with [Node.js 22+](https://nodejs.org/en/download). The adapter requires
  `%APPDATA%\npm\node_modules\@anthropic-ai\claude-code\bin\claude.exe`.
  JavaScript tests also use Node.
- **Grok Build** — Authenticate the official CLI at `%USERPROFILE%\.grok\bin\grok.exe`.
  CLI updates may require revalidation.
- **Git for Windows** supports cloning and development. See
  [worker controls](#current-worker-controls) for other integrations.

### First run

1. Extract the entire **Windows x64 ZIP** from Releases. Run **Setup.cmd** to
   check bundled Python 3.13.15 and initialize missing settings.
2. Open **Open Orchestrator Viewer.cmd**. Sign in to your chosen providers.
   **Check Setup.cmd** detects tools. Verify login and actual requests separately.
3. See [packaging, upgrades and optional global registration](docs/packaging.md).

For source installs, use [Python 3.13 x64](https://www.python.org/downloads/windows/)
with pip (minimum 3.11, SQLite 3.42+ with FTS5 secure deletion).
Install `pywinpty`, `pyte` and `wcwidth` from [requirements.txt](requirements.txt)
and [build the VSIX](docs/vscode-bots.md#local-maintenance) if needed.

```powershell
python -m pip install --target vendor/quota -r requirements.txt
.\Setup.cmd
& '.\Open Orchestrator Viewer.cmd'
```

## Overview

- **Lead for new runs** selects ASTRA (default), Sol, Claude, Neon or Carbon.
  `python orchestrator.py lead selected` shows the selection and runner-up.
  Existing runs keep ownership. At 5% remaining, a watcher or checkpoint can
  [transfer leadership](docs/coordinator-handoff.md). Claude uses Opus.
  Legacy owner `fable` denotes Claude. Fable remains paused.
- [Viewer](docs/orchestrator-viewer.md) — `python orchestrator.py viewer --run RUN_NAME`
  shows progress and saved messages without taking over a console. Use the
  selected provider's control to interact. Codex history requires an exact binding.
- **Tasks** shows saved answers. Refresh standalone snapshots with
  `python orchestrator.py inbox --open`. Check [uncertain attempts and summary repair](docs/task-progress-and-repair.md)
  before retrying.
- **Memory** or **Open Brain Dashboard.cmd** — [check sources](docs/brain.md),
  [review connections](docs/brain.md#find-and-review-connections), rate recall,
  replace or forget records. See [native access](docs/brain-native-access.md).
  Background scans may use paid JEV.
- **More** includes [Contributions](docs/project-maps.md), Experiments, System map,
  Jev, [Team mix](docs/team-mix.md#where-to-change-it) and [Skill packs](docs/skill-packs.md).
  Manual pack selection is local. JEV suggestions and worker dispatch are separate.
- **Usage** shows allowance. **Open Project.cmd** opens the installation.

## Where everything lives

| Path | Contents |
|---|---|
| `app/`, `config/` | Dispatcher, guards, readers, review, worker and Ollama settings |
| `runtime/` | Quota evidence, `policy.json`, reservations, dashboard and logs |
| `runs/tasks/`, `runs/assignments/`, `runs/handoffs/` | Canonical results and reviews, reuse receipts, frozen plans and briefs |
| `.orchestration/` | Project runs, briefs, snapshots and decisions |
| `docs/`, `tests/`, `archive/` | Guides, checks and historical evidence |
| `skills/multi-model-orchestrator/` | Maintained skill forwarding to `app/` |
| `launchers/`, `vendor/quota/` | Shortcuts and pinned terminal dependencies |

After changing the skill or `config/workers.json`, run `python scripts/install_global.py`
to sync `.codex/skills` and `.codex/model-workers.json`. Check drift with `doctor`.
Keep account data in provider folders. Ollama uses `X:\AI-Models\Ollama` and
`X:\AI-Tools\Ollama`. Old Local-AI-Setup shortcuts redirect here. New starts log
under `runtime/`. OpenWhispr dictation runs separately.

Optional [Jev via OpenRouter](docs/jev-openrouter.md) ranks reviewed memories
for authorized projects. [Jev suggests routes](docs/jev-memory-workflow.md). The lead decides.

## Daily use

**Automatic orchestration** defaults Off across projects and persists.
Use the viewer or `python orchestrator.py automatic on|off` and
`python orchestrator.py automatic status`. Manual requests still work.
Switching Off leaves runs intact. Routine questions, Git operations and small
tasks stay local to the current agent unless explicitly assigned.

`start` loads operating guidance and scoped recall. Workers get a shorter guide.
Each non-lead family needs accepted hosted work. All four families must meet
the recorded [team mix](docs/team-mix.md) for new runs. See
[startup and closeout](docs/startup-and-closeout.md). For optional
[Discord completion calls or Busy messages](docs/completion-notifications.md),
enable OpenWhispr's `project` trigger and pass the lead's full report to
`closeout --final-report final.txt`. Worker completions never call.

```powershell
python orchestrator.py doctor
python orchestrator.py status
python orchestrator.py refresh --provider claude
python orchestrator.py dashboard
python orchestrator.py inbox --open
python orchestrator.py tasks
python orchestrator.py monitor
python orchestrator.py monitor --status
python orchestrator.py stop-monitor
```

For [staffing advice](docs/team-sizing.md), use
`python orchestrator.py team --type audit --independent-workstreams 6 --cap 3`.
`balance --run RUN` shows saved targets. `run auto` favors the eligible
family furthest below target.

Send an authorized UTF-8 brief to one worker. Pick a new output path in an
existing directory for each example.

```powershell
python orchestrator.py run claude --prompt-file brief.txt --output answer.json --task code-review --size small
```

```powershell
python orchestrator.py run codex --prompt-file brief.txt --output answer.json --task review --size small --codex-model sol
```

Codex worker tiers are independent of the lead. Without `--tier` you can set
`--codex-model` explicitly. Set `--codex-effort` per assignment.
The extension's `codex exec` requires ChatGPT plan sign-in and reserves shared
allowance. API keys fail before use. Supplied-text mode runs read-only in
an empty folder with tools, skills, memory, plugins, subagents and web disabled.
Global `~/.codex/AGENTS.md` still loads. Attempted tool use, errors or unknown
events stop the task.

The dispatcher claims output before inference. Check **awaiting_review**
answers against sources and checks. Record only verified findings.

```powershell
python orchestrator.py review JOB_ID --decision accepted --reviewer Codex --note "Verified each finding against source and regression results."
```

`runs/tasks/` holds the authoritative decision. Exported JSON captures execution.
Accepted scoped reviews save a Brain episode locally. Substitute `--remember-file`
for curated knowledge. Unscoped reviews skip capture. Retry failed memory writes
with `python orchestrator.py remember JOB_ID` without repeating review.

Keep one memory project across unique runs. `.orchestration/project.json`
defaults here to `agent-orchestrator`. `init_run.py --project ID` overrides
future scope without migrating old sources.

- [Scoped worker tools](docs/scoped-worker-tools.md) — `--worktree-from REPO`
  gives verified Claude, Grok or Gemini routes disposable file-only worktrees.
  Codex is held. Inspect patches before `python orchestrator.py worktree apply JOB_ID`.
- [Image tasks](docs/image-workers.md) — Verified `run codex` and `run gemini` routes accept
  `--image-task` and up to eight `--image-ref` copies. Only image tools run,
  without recall. Outside paths in briefs are held. Codex can still read images
  it is directed to. Inspect `runs/tasks/JOB_ID/images/`.
- [Contribution audits](docs/contribution-audits.md) estimate accepted shares
  per agent/category. Usage includes rejected drafts. Missing measurements stay unknown.

## Clear briefs and remembered assignments

Supply **Goal**, **Inputs**, **Output**, **Checks** as headings, labels or JSON.
Check sections, placeholders and files offline. Review substance yourself.
`--require-brief-check` holds incomplete briefs before quota use.

```powershell
python orchestrator.py brief-check brief.txt
```

```powershell
python orchestrator.py run claude --prompt-file brief.txt --output answer.json --task review --project my-project --assignment-id review-v1 --require-brief-check
```

Repeating a project/assignment returns the original task and latest review
without inference. A new output receives a copy. Exit codes are 0 for answered,
2 for held or `reuse_state: incomplete`, 1 for failure or uncertainty.
Inspect unfinished attempts first. Changed briefs, workers, independent opinions
and restarts require new IDs. Link revisions with `--revision-of PREVIOUS_JOB_ID`.
Unresolved work stays held.

## Handoffs when allowance runs low

Specify approved alternates in order (repeat `--fallback-worker`, e.g.
`--fallback-worker grok`). Disable defaults with `--no-auto-fallback`. Claude/Codex default to
Grok then Gemini, Grok to Gemini then Codex, Gemini to Grok then Codex.
Only confirmed quota holds or safely exited rate-limit rejections permit automatic
replacement. Keep accepted progress and remaining steps in continuation briefs.

Plans preserve text, order and linked results for reuse. Unkeyed requests get
generated IDs. Repeating an unresolved brief on the same worker holds before
reservation. Reconcile first. No new paid fallback or local models for Orchestrator/Brain. Other local plans permit only tiny/small general chat, formatting,
extraction, summarization or classification.

## Current worker controls

| Worker | Route |
|---|---|
| Claude | Included account, tools disabled, Opus/medium default. Check returned model. |
| [VS Code Copilot](docs/vscode-bots.md) | `python orchestrator.py vscode-bots` checks `vscode-copilot`. Selected model, no tools, allowance and actual tokens unknown. |
| Grok | SuperGrok via Grok Build without tools, web or subagents. Atlas in Windows app needs supervision and manual weekly readings. |
| Local Qwen | Pinned loopback Ollama, small tasks, 4K context, single request |
| [Gemini](docs/antigravity-leads.md) | Verified Antigravity permissions. Best Neon XHigh, Balanced Carbon High, Economy Flash High. |
| NotebookLM | Feature-specific saved/manual allowance |
| Codex | Official reader supports native reservations |

**QUOTA READY** concerns allowance alone. Check authentication, tool scope and answers separately.

## Quota protection and recovery

Advisory mode tolerates missing, stale or timed-out readings. At ≤20% after
reservations prefer an authorized alternate. Positive allowance permits bounded
direct or last-choice work. Fresh zero, exhausted reservations, known zero before
reset and rejection cooldowns hold. After reset, availability is unknown.

Tiny/small/medium/large reserve 1/3/8/15 points. The extra 10% floor belongs
to strict mode (`runtime/policy.json`). Reservations count until window reset or period expiry
(5 hours, day, week, default seven days). Finished estimates become unsettled
when readings go stale. Manual chats can consume allowance too.

**Usage** lists holds first. Check **Technical details** or `runtime/usage-status.json`
for observation time, failures and estimates. Reading age is fresh under ten minutes,
aging until 24 hours, then stale. `status`, dashboard and
`check` queue missing/stale refreshes at most every five minutes per provider.

Toggle **Bot readiness → Background usage checks** or VS Code **Usage monitor**
(**Agent Orchestrator: Usage Monitor On/Off**). Five-minute checks continue
until disabled or sign-out, independent of viewer/editor windows.
**Stopping** waits for active checks. Windows warnings depend on settings.
`python orchestrator.py monitor --unregister-startup` removes old sign-in startup.

Inspect uncertain jobs and provider sessions before retrying or releasing
reservations. Remote work can outlive the terminal. Saved results survive export errors.
Hosted defaults are 2/7.5/15/22.5 minutes by size. Override with
`--timeout-seconds 1200` (30 minutes maximum, new assignment ID). Claude retains
partial progress on interruption. See [Brain audit](docs/brain-audit-2026-09-08.md)
and [Claude recovery](docs/CLAUDE-RECOVERY.md).

## Validation and next work

Run `python -m unittest discover -s tests -p "test_*.py"` locally without
model quota. See [audit](docs/AUDIT.md), [architecture](docs/ARCHITECTURE.md)
and [roadmap](docs/ROADMAP.md). Recheck dated results before relying on them.

`.gitignore` and packaging rules exclude private prompts, results,
local settings and credentials. Check before sharing. Download the separate [private report](https://github.com/Blast3d/agent-project-reports)
and open `index.html` for votes, validation and contribution maps.

## Interactive system map and measured memory

Choose **More → System map**. See the [offline map guide](docs/system-map.md)
and [Brain](docs/brain.md) for scoped recall and usefulness review. No Graphiti needed.
