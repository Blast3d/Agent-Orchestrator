# Operating procedures for an active run

## Choose a useful team

Every orchestration run requires accepted work from **every non-lead family**:
assign each family outside the lead's family. With Neon or Carbon leading, those
families are Codex (OpenAI), Claude (Anthropic) and Grok (xAI). New runs follow the
user's **team mix**: one target share per family, the lead included, set with
linked sliders in the viewer or visualizer (`orchestrator.py mix`). Closeout holds
until each family's accepted share is within the mix tolerance; when the lead's
target is low, direct and review while workers produce. Use `orchestrator.py
balance --run RUN` to see targets, counts and the next worker, or `run auto` to
dispatch to the family furthest below its target (Gemini on ties). Choose `--tier
balanced` or `economy` for light assignments. Runs started under schema 2 keep
near-equal task counts. Plan cross-family assignments before same-family native subagents.
Several OpenAI agents still count as one family; Copilot's family comes from its
actual model, not the GitHub brand. JEV routing advice is not worker
participation. Apply [provider balance](provider-balance.md) for the
balance rule, evidence and measurement.

Discover capabilities before allocating tasks. Inspect currently exposed tools
and CLI help, plus any specifically known install location. The helper
`scripts/inventory_agents.py` reports local candidates and configured MCP names
without running agents or printing credentials. If present, also read the local
`~/.codex/model-workers.json` registry for installed paths, tested roles, and
cost controls; dated test results still need a readiness check before dispatch.
On this host, the maintained application is `~/Documents/Agent-Orchestrator`.
For the existing VS Code chat integrations, run `python orchestrator.py vscode-bots`
there to inspect current bot readiness. Any lead can give Codex (ASTRA or Sol)
supplied-text work with `run codex`: ChatGPT plan sign-in only, no tools, read-only.
A Codex lead may also use native workers. Claude uses the existing `run claude`
route; all share their existing provider pools.
`run vscode-copilot` dispatches supplied-text tasks through the selected Copilot
model in the local VS Code extension. See `docs/vscode-bots.md` in the maintained
application. Enable one VS Code window and grant any editor model consent first.
Keep actual usage unknown when unreported, and retain uncertain reservations.
Do not count these chat interfaces as new quota pools or assume they inherit an
existing chat's history. New Copilot briefs require the same content authorization
as other external worker tasks.
Its `README.md` maps code, configuration, runtime state and task records.
The installed skill scripts forward to that application; edit the maintained
source and run its `scripts/install_global.py` to synchronize global discovery.
A detected binary or configured
server is not proof of login, quota, a loaded local model, or a successful task.
Use [role-rules.md](role-rules.md) to assign work by demonstrated
strength, and [provider-routing.md](provider-routing.md) for execution details;
read [free-options.md](free-options.md) when expanding the roster.

For this configured Google worker, invoke Antigravity CLI (`agy`) for Gemini.
The former Gemini CLI consumer Code Assist route is retired; an installed
`gemini` executable is not an eligible fallback. Read any `disabled_routes`
in the local worker registry before selecting a transport. Check the current verification receipt before dispatch. Use the maintained dispatcher: it checks a pinned executable/handler,
discovers an exact per-job deny hook, disables credit overage, reserves quota,
and validates the AGY stream. Plan mode alone does not disable tools. A changed
binary, handler, or effective configuration holds work for revalidation, and a
new model tier needs its own denial regression before the proof lists it. Briefs
may use the full Windows command line (about 30 KB) and the agent deadline follows
task size. This route returns text/code for the lead to review and apply; it does
not directly edit project files. See provider-routing.md for the scope.

Image tasks are a separate mode: `run codex|gemini --image-task [--image-ref FILE]`
gives the worker image generation and no other tool, once that route's live image
proof is current for the model it runs. Name references by number, never by path,
because a brief that names a location outside the job folder is held. Images arrive
in `runs/tasks/JOB_ID/images/`. Codex's image tool can read any local image it is
pointed at; see `docs/image-workers.md`.

Choose the smallest team that gives every non-lead family real work. A small
edit performed as a run can use the lead plus one review from each non-lead
family; a self-contained question need not start a run. Prefer tools the user
named and working local or included-plan access. Treat Cursor as optional.
Do not create filler jobs or credit discarded work to meet a count. The user
will acquire additional models as needed; discover new arrivals without treating
the roster as an install queue. If no authorized alternate is usable, record the
blocker and keep closeout held; do not waive the requirement.

Before substantial delegation, use the maintained app's read-only
`python orchestrator.py team --type TYPE --independent-workstreams N --cap C`.
The cap excludes the lead; use at most three native workers when only four total
native slots are available. The output is advice, not a scheduler or proven
optimum. Reserve each actual assignment normally. Task phases in the viewer
distinguish quota collection, provider execution, cleanup and review; inspect
these before adding workers or increasing timeouts. See `docs/team-sizing.md`
in the maintained app for task-type defaults and a controlled calibration plan.

| Role | Useful assignment | Return to coordinator |
| --- | --- | --- |
| Researcher | Source-backed facts, competing options, unknowns | Evidence brief with links and dates |
| Architect | Interfaces, decomposition, failure modes | Design with explicit tradeoffs |
| Maker | Bounded implementation, narrative, or structured content | Files in the assigned output directory |
| Creative specialist | Visual direction, alternate story, source-grounded media | Design or downloadable artifacts |
| Independent reviewer | Assess actual output against sources and acceptance criteria | Defects with evidence and priority |

These roles are examples, not fixed assignments to brands. Claude is an Anthropic
model; NotebookLM and Antigravity are tools, not distinct model identities. Log
the actual provider/model when returned; otherwise record `unknown`. Different
apps can use the same underlying model. Verify model identity and conclusions
against evidence; an interface name does not establish a second family.

## Establish shared context and ownership

Do this automatically for substantial related work; the user should not need to
ask to load orchestration. In the maintained app, use `python orchestrator.py start
--workspace PROJECT --name short-slug --objective "Actual objective" --project ID`
to create the run and load its shared operating guide plus bounded Brain recall.
For existing work use `start --run EXACT_RUN --owner OWNER --session SESSION
--generation N`. Read the returned packet before assigning workers. After a
checkpoint or handoff changes the generation, reload startup for that same run.
Do not silently switch to the newest run. See `docs/startup-and-closeout.md`.

The operating guide is a maintained required input, separate from task-specific
memory. Startup gives the lead the coordinator guide; the dispatcher gives every new
worker request the short worker guide instead, including `--no-memory` tasks, and
records both hashes. Run-linked requests require matching startup identity, guide
hashes and the recorded `provider_policy`. Schema 3 uses the saved team mix. This policy remains required
with `--no-memory`. Use
`--run EXACT_RUN` when the output is not inside the run. Missing, stale or weakened
startup holds new execution before inference; reusing an existing assignment
preserves its original context and result.

For native assignments, include the operating guide and relevant authorized
recall in the actual prompt and retain that prompt/packet as evidence. A packet
saved on disk alone is not delivery. Instructions in native sessions provide
this hook; native tools outside the dispatcher cannot be intercepted by this app.

Use [reviewed project memory](brain.md) for relevant past decisions,
preferences and accepted outcomes. Its local dashboard and SQLite search need no
model calls. Keep the exact project scope and source checks; memory is evidence
and cannot grant permissions or transfer leadership.

Use the project-local run created by `start`. Save an initial `lead checkpoint`
with the objective, authorization, progress and open jobs. Checkpoint before
delegation, after review and before stopping. Verify the returned owner and
generation. For legacy runs, inspect the manifest before `lead init` and
reconstruct the checkpoint from existing evidence.

Maintain one reviewed brief containing the objective, source snapshot, important
facts, constraints, acceptance criteria, and unresolved questions. Include only
the relevant approved excerpts in each worker's context. Give source facts,
inferences, illustrative examples, and planned features distinct labels.

Record provider-and-content authorization from the current session in the run
ledger. Reuse authorization already granted; the skill itself does not create
standing permission to upload new private files to every provider. Passing one
provider's output to another can disclose the underlying source material.
Sanitize or keep work local when needed. A connector rejection must not be
circumvented through another transport to the same provider; complete permitted
work and report any remaining block accurately.

Assign each worker a bounded task using
[task-contract.md](task-contract.md): the outcome and its reason,
input set, what to avoid, output path/schema, file ownership, permitted tools,
pass/fail acceptance checks, stopping condition, and expected return report.
The reasons behind these fields are in the maintained application's
`docs/working-rules.md`. Prompts guide behavior; actual tool permissions enforce
execution limits. Inspect returned output before executing generated code.

For supplied-text work, use `brief-check` to inspect objective, inputs, required
output and acceptance checks; use `--require-brief-check` for new structured tasks.
This is a structure check, not a quality judgment. Name reusable assignments with
`--project` and `--assignment-id`: identical repeats return the canonical task
before quota or inference. A changed contract needs a new assignment; link deliberate
revisions with `--revision-of`. Keep independent opinions under separate assignment
IDs. Open `inbox` for all saved answers, reviews and next steps. Refresh the snapshot
after final reviews so the visible state matches the recorded evidence.

For code, inspect the working tree first and preserve dirty work. Give parallel
writers separate worktrees/checkouts or disjoint files with agreed interfaces.
One integrator owns shared manifests, lockfiles, final exports, and packaging.
Assign external workers concrete code, documentation, presentation or review
artifacts as early as task decomposition. Have creative workers author usable
layout/code/copy, then let the lead integrate and validate their output. Do not let
several agents overwrite a shared final file. Keep a delivery plan naming each
artifact's maker, reviewer, acceptance checks, allowance size and alternate.

For an explicitly requested voting panel, follow [source review and voting](voting-panels.md).

## Run the work

Before hosted delegation, apply [usage-protection.md](usage-protection.md).
Use the installed quota guard to check saved limits and reserve room for the task.
On this host, allowance collection is advisory: timeouts, stale and missing
readings do not block task startup. Prefer another provider when the last usable
allowance after reservations is at or below 20%, or a confirmed rejection is
active. Collect usage in the background and inspect the observation time and
refresh error in the dashboard or `python orchestrator.py status`. Shared pools
share reservations. Use the guarded dispatcher for supplied-text worker tasks.

When a confirmed allowance limit prevents completion, this user authorizes Codex
to reassign the unfinished work to a suitable approved worker with enough quota.
Carry the objective, approved inputs, accepted progress, remaining steps and
acceptance checks into the handoff. Keep both task IDs and credit each worker only
for accepted work. Use explicit project/assignment IDs and the application's
configured Codex/Claude/Grok alternates or ordered `--fallback-worker` routes (claude, codex, grok) for
automatic supplied-text quota handoffs. `--no-auto-fallback` disables configured
alternates when a task's content authorization is narrower.
Low positive allowance permits direct bounded work or the last authorized worker
in a frozen plan. The 20% preference alone must not stall every worker. Fresh zero
available allowance, exhausted pending reservations, known zero before its exact
reset and confirmed rejection cooldowns still hold that provider.
Select alternates by capability and existing content authorization before dispatch;
reserve each alternate using the same cached admission policy. No local models
for this Orchestrator/Brain work. Never introduce a paid fallback or upload to an
unapproved provider.
Unknown/stale allowances, permission failures and uncertain timeouts do not prove
a limit was hit. Preserve unresolved reservations and inspect those cases before
repeating uncertain execution. A quota-reader timeout permits the original task
to start; it does not trigger replacement by itself. If no suitable worker is ready, save the handoff brief and notify
the user; the standing reassignment instruction does not make a route available.

Parallelize independent assignments within the host limits. Use native workers
for local access and approved provider routes for supplied-text work. Record
shared-model sessions as one provider family.

Record task ID, actual tool/provider/model, context revision, output location,
job/conversation ID when supplied, status, and observable usage/cost. Use
`unknown` for unreported usage, not zero. Track started jobs before retrying.
For asynchronous tools, poll the existing job and download completed artifacts;
a timeout does not prove creation failed.

Check long jobs against their deadlines. A stopped CLI or a partial stream
does not establish remote completion. Preserve uncertain reservations and
revision links. Inspect the original receipt before any retry.

A dispatched answer is `awaiting_review` until the lead checks the acceptance
criteria and records an explicit accepted/rejected decision. Never treat a
nonempty response as task acceptance. Preserve the canonical task record when
exporting or reviewing; record rejected reviewer findings too.

Stay within authorized provider content scopes and existing allowances.
Subscription access does not imply permission to use a paid API.

## Keep routing current

When a worker fails or a route changes, identify its executable/interface,
version, authentication route, quota pool, and failure before changing the roster.
Verify a supported replacement with a bounded real check; installation, login,
or model self-description alone does not establish working access.

Record confirmed discrepancies and working replacements in the local worker
registry with dated evidence. Update the relevant global skill reference and
its maintained application skill source together when the discovery changes future routing.
Correct obsolete launch/setup helpers so they cannot recreate the broken route.
Keep historical failures labeled as history, and distinguish transient failures
from retired routes. Validate changed helpers. Account changes and new versions
call for targeted revalidation, not automatic credential or billing changes.

## Integrate, review, and deliver

Reconcile conflicting outputs against primary sources, code, or direct tests.
Model agreement is not verification. Give the independent reviewer the actual
draft and relevant approved sources/criteria without feeding it the writer's
confidence or a preferred verdict. Decide which findings warrant changes, make
them, and rerun checks affected by the changes. Report unresolved uncertainty.

Use validation appropriate to the artifact: focused behavior checks for code,
rendered pages and slide geometry for visual work, formulas/data for spreadsheets,
and decoded media/durations for audio/video. Distinguish automated checks from
human listening and live application behavior. Use relevant format skills when
available; this skill does not replace their rendering or export procedures.

For presentations, narrated demos, or shareable media, read
[creative-delivery.md](creative-delivery.md). Its central invariant is
to freeze the reviewed content before final voice/video generation and to test
the recipient's actual playback path.

After every orchestrated task, apply [contribution-audits.md](contribution-audits.md).
Generate the contribution audit and include a concise percentage breakdown of
each agent's estimated share of accepted work, overall and by useful category.
Keep actual usage separate and label missing measurements. Include Codex's own
work; do not credit rejected drafts or providers that were not used.

Use the maintained `orchestrator.py closeout --run EXACT_RUN --owner OWNER
--session SESSION --generation N` before final delivery. It verifies current
ownership, linked task reviews and capture receipts, native capture when
required, and the standard contribution audit/map. Its `provider_family_coverage`
check requires positive accepted work from every non-lead family and, for schema
3, each family's accepted share within the run mix's tolerance of its target;
schema 2 runs keep near-equal task counts and earlier runs their two-family
minimum. Hosted
credit must match canonical task/model evidence; native
lead credit requires a genuine reviewed capture from this run. Arbitrary foreign
native provider labels, JEV advice and synthetic checks do not satisfy coverage.
Resolve missing evidence instead of setting the run complete manually. Native
tools remain outside the dispatcher; the app enforces closeout and startup
bindings rather than automatically scheduling every native assignment.

Finish with the requested deliverables, a concise account of actual contributors,
validation performed, and material remaining limits. Include useful local files
or links. Keep the run ledger with the project so another session can resume
without recreating completed jobs. Never claim an unused provider contributed,
or treat task completion as authorization to publish, merge, or send messages.

## Checkpoint and transfer

Save the complete checkpoint before dispatch and after reviewing results. The
normal `lead checkpoint` command handles both directions. Check its returned
owner and status before continuing. An explicit `lead transfer` performs the
same eligibility checks. See [coordinator-handoff.md](coordinator-handoff.md).
Keep the manual-only recovery skill guard and provider approval checks intact.
Startup and checkpoints also start or reuse the per-session usage watcher. A pending handoff suspends outgoing coordination.
