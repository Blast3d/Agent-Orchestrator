# Orchestrator viewer

In OpenWhispr on Windows, select a **Mission Control** run and open
**Run controls**. Conversation, Review, Worker details, Readiness and Settings
reuse viewer forms with that run pinned. Older Workspace links open here too.

Mission Control shows the lead recorded for the displayed run. Auto favors
the selected lead among active runs updated within the last hour. Pin an
older run to see its original coordinator. Changing **Lead for new runs**
leaves existing ownership intact.

**Stale** means progress updates stopped. The displayed duration freezes
at the last reliable observation. Check the original task before retrying.
**Timed out** means the watchdog expired. **Rejected** records a review
decision after the worker returned an answer.

Alternatively use **Open Orchestrator Viewer.cmd** or `python orchestrator.py viewer`.
The browser reuses one local service per workspace without attaching or resuming.
Enabled Brain scans may send eligible pairs to paid JEV. See
[connection review](brain.md#find-and-review-connections).

**Automatic orchestration** defaults Off and persists across restarts.
`python orchestrator.py automatic status|on|off` controls substantial automatic work.
Routine questions, Git and small tasks stay with the agent unless requested.
Manual starts, existing runs and background usage checks remain independent.

Navigation includes **Orchestrator**, **Tasks**, **Memory**, **Usage** and
**More** (Contributions, Experiments, System map, Skill packs, Jev, Team mix).
In narrow windows open the page name. Escape closes menus.
Choose **Lead for new runs** separately from **Team mix** worker tiers.
Scoped pages preserve project and run. Switching projects clears unrelated runs.

**Bot readiness** explains holds, next actions and saved reading age without
triggering checks. Run groups are **Current**, **Recent**, **Experiments** and
**Archived**. Unfinished runs show **Idle since** after 24 hours without a
checkpoint. **Lead last active** uses latest checkpoint or saved conversation.
**Status checked** dates the provider query.

## Experiment runs

Choose **Experiments**, then an execution to inspect tokens by provider/worker,
requested and reported models, contestants, helpers, timing, memory receipts,
prompts, answers and checks. Viewing invokes no model.

Each new condition/repetition has its own child run, workspace and Brain scope.
Executions run sequentially. Normal and edge checks share usage.
Solo means one OpenAI contestant without helpers, regardless of call count.
Coordinating ASTRA and fixture authors are outside scored usage.
See [isolated experiments](../benchmarks/ISOLATED_EXPERIMENTS.md) before real calls.

Earlier combined pilots remain read-only with original scopes, unclassified
checks and original grades alongside corrections. Corrections cannot undo
feedback timing. New totals include failed/uncertain calls. Unknowns and
partial subtotals stay visible. Setup usage is excluded and unmeasured.
Quota, estimates and tokens cannot establish charges.

## Recorded work

Visible runs and experiments refresh every five seconds. Pinned runs follow
lead changes while preserving drafts, selections and dialogs. Use **Retry now**
on connection errors. Automatic retries continue. Claude status, memory writes
and service discovery run separately. A completed run can retain open sessions.
Checkpoints record progress only.

**Worker activity** shows collection, reservation, execution, saving,
reconciliation, measured timings, retries, deadlines and review receipts.
Explicit run bindings override legacy job, run-named project or output-path
matches. Sharing a Brain project alone never qualifies.
Completed jobs collapse. **Local memory saves** lists import receipts separately
from provider/Jev activity. Import time measures capture only.

Native timings require verified local Codex parent/child metadata.
Spans include pauses. Coordinator records determine completion.
Missing links have explanations. Native agents lack dispatcher deadlines.
Parent IDs survive handoffs for timing without binding history. Older runs
may use verified original-parent bindings.

## Conversation and interaction

Read exact-session messages with **Load older messages** and **Jump to latest**.
Closing the browser leaves sessions running.

For Claude Opus 5.5, **Connect to lead → Open Claude console** runs
`claude attach` and may displace another console. Reply and handle prompts
there. The viewer flags known waits without approving actions or credits.
Unavailable, ended, unlisted or conflicting sessions disable attachment with
a reason. Mapped history remains accessible. Never substitute another session.
For direct attachment use `python orchestrator.py watch --run RUN_PATH`.

[Lead choices](coordinator-handoff.md) include Claude, ASTRA, Sol, Neon
and Carbon. Bind ASTRA or Sol history to an existing transcript explicitly.

```powershell
python orchestrator.py viewer --run RUN_NAME --bind-codex-session EXACT_CONVERSATION_UUID
python orchestrator.py viewer --run RUN_NAME
```

Changing lead identity invalidates local binding. **Open Codex conversation**
rechecks identity then opens the exact supported VS Code extension link.
Reply and approve inside Codex. Unsupported sources/installations or missing
bindings disable the control. No message is sent.

For another project append `--root C:\path\to\PROJECT --run RUN_NAME`.
Runs must reside under its `.orchestration`. Bookmark the URL or rerun after
port changes.

## Run review and acceptance

**Refresh saved evidence** reloads this panel. Conversation refreshes preserve drafts.

- **Family coverage preview** checks accepted task models and credited
  allocations. Native lead credit requires reviewed exact-run capture.
  Closeout independently verifies receipts, sources and audits.
- **Recovery evidence** lists PID, local stop, progress and reservation.
  Verify remote termination separately. This panel cannot release or retry.
- **Ranked acceptance checklist** — Order outcomes, mark pending, working
  or verified, then **Save checklist**. Verification needs hashed evidence
  inside the run, e.g. `review/test-report.json`. Missing or changed evidence
  reads pending. Checklist edits leave coordinator, memory and credit unchanged.
- **Accept task with curated knowledge** — Check **Saved task answer** against
  brief and evidence. Beyond 12,000 characters use scoped Tasks. Supply reviewer,
  substantive explanation and candidate JSON or [Brain bundle](brain.md)
  with unique `memories` keys and optional relations.

```json
{"kind":"fact","title":"Reviewed finding","content":"The specific verified knowledge to retain."}
```

Invalid fields prevent acceptance. Reload changed answers. Inspect memory receipts
separately after acceptance. This form invokes no model.

**Dispatch invocation receipts** document actual reuse, original job/time and
invocation time without inference. Canonical timing stands.
**Attach existing voice request** links an exact ID from up to 100 recent
project rows. Only metadata persists. No transcripts, sends or replay.
**Tasks** scopes search/comparison to run and project. **Show all tasks**
opens global history.

### Local API

`GET /api/operator?run=RUN_ID` reads evidence. Authenticated same-origin writes
need current `run_id`, `owner`, `session` and integer `generation`. Stale tabs
fail. Inspect saved evidence after timeouts.

| Endpoint | Additional fields and limits |
|---|---|
| `POST /api/checklist` | Ordered `{id,title,state,evidence}`, 100 unique IDs (60 characters), 160-character titles, twelve run-relative files per item (2 MiB each), 64 KiB saved total |
| `POST /api/task-review` | `job_id`, displayed `source_sha256`, `reviewer`, `note`, `curated_payload` |
| `POST /api/voice-attach` | `project_id` and existing journal `request_id` |

## Storage and privacy

`127.0.0.1` uses per-instance tokens and origin checks. History reads existing
provider transcripts locally, retaining only runtime metadata and optional Codex
binding. Provider retention governs availability. Each page reads up to 512 KiB
plus identity checks and returns up to 40 messages. Paging advances past flagged
malformed/oversized records. Text renders literally. Images show placeholders.
Tool data, private reasoning and binary attachments stay out.

## Validation

Run `python tests/operator_viewer_fixture.py` for a disposable browser URL with
synthetic tasks, voice metadata and `review/browser-proof.txt`. See
`tests/test_run_operations.py` for HTTP/storage checks. Fixtures establish
neither live participation nor audible output.

On 2026-09-09, `Code.exe` rejected GUI arguments inherited with
`ELECTRON_RUN_AS_NODE=1`. Clear it for the child, detect early failures and
verify actual URI delivery in extension logs (`review/live-codex-interaction.json`).
Synthetic checks cover session identity, paging, Unicode, junctions, access,
safe rendering, mobile layout and explicit attachment. Historical live Claude
and ASTRA reads avoided takeover. See per-run `review/validation.md`.

## Manual usage monitor

Toggle **Bot readiness → Background usage checks** without selecting a run.
Opening only reads status. **Stopping** waits for active checks. Stale PIDs
do not indicate activity. Switch off after coding. Closing the viewer leaves
monitoring enabled until sign-out.
