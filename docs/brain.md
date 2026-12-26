# Orchestrator memory

**Open Brain Dashboard.cmd** starts or reuses local Python without installing
a graph, model or startup task. Check `runtime/jev-config.json` before ranking
or scans. Authorized Jev calls may bill for excerpts sent to OpenRouter.
[Skill packs](skill-packs.md) cover recommendations, delivery and feedback.

## Find and review connections

Select a project in **Memory → Overview**. Search and inspect sources.
**Recall activity** tracks delivery and ratings. In **Relationships** (**Map**
on phones), use **Map filters** for **Isolated**, **Linked**, **Cross-project**
or **Group by project**. Dashed links show approved references.
Open **Review suggestions** separately.

- **Scan locally** compares distinctive terms in current verified originals.
  Background scans check saves every minute, backlog hourly and old matches
  daily, catching up at launch.
- **JEV suggested** includes broad same-project relevance matches. **Ask JEV
  (paid)** requests direction under project permissions, confidence, cache and
  daily limits. Compare both sources, select and explain the relationship.
  **Reverse direction** works within one project. Dismiss weak evidence to
  suppress repeats. Check conflicts, duplicates and dated facts yourself.
  Scans never merge, supersede or delete.
- Enable discovery in **both** OpenWhispr and Agent Orchestrator to compare
  locally. Confirm each cross-project reference separately. Disabling clears
  pending suggestions. Approved references survive until forgotten or invalidated.
  See [reuse and expiry](brain-timing-and-links.md#connect-memories-by-dragging).

```powershell
python orchestrator.py brain suggestions scan --project openwhispr
python orchestrator.py brain suggestions list --project openwhispr --filter cross
python orchestrator.py brain suggestions backfill --project openwhispr --batches 3
python orchestrator.py brain suggestions disable --project openwhispr
```

Backfill stays local unless requesting JEV batches (≤6 pairs, possibly split).

## Measure usefulness

Rate hits against queries or supplied evidence against accepted tasks.
Explain **Helped**, **Prevented a mistake**, **Saved time**,
**Irrelevant** or **Harmed the result**. Minutes are estimates.
**Usefulness across this project** includes up to 50 recent valid ratings.
Track saves, matches, delivery and benefits separately.

## Automatic ranking

Startup, dispatch and `brain search` can skip Jev for clear complete hits
(`ordering_policy=local_direct`, zero calls). Broad queries, competing hits,
contradictions and partial scans still trigger configured checks.

- `python orchestrator.py brain search QUERY --project ID --no-jev --strategy keyword`
  avoids both Jev and embeddings. **Keywords only** alone still permits Jev.
- `brain search --jev` or `--jev-shape choice|rubric` requests ranking even for
  direct hits. `--no-jev` overrides shape.
- `run --memory-jev`, `jev recall`, `jev packet` and **Use Jev ranking** (initially
  unchecked) explicitly request ranking. Project and purpose authorization apply.

SQLite FTS5 indexes reviewed facts, preferences, episodes and procedures.
Search weights titles/tags, checks aliases and enforces project, user, dates
and sources. [Review contradictions](#measuring-and-curating-recall) manually.

## Recalling code identifiers

`USBDeviceReset` outranks “USB device reset” but both match locally.
Ordered phrases can skip semantic fallback. Filenames alone miss extra constraints.

Synthetic identifier top hits rose 0/6 to 6/6. Plain terms stayed 6/6 and
an unrelated identifier still missed. Measure usefulness separately.
See [identifier splitting](https://www.cs.wm.edu/~dposhyvanyk/pubs/ICPC2011-IdentifierSplitting.pdf)
and [LongMemEval](https://arxiv.org/abs/2410.10813).

## Adaptive retrieval

Choose **Retrieval method** or `--strategy auto|keyword|graph|semantic`.

| Method | Behavior |
|---|---|
| Automatic | Keywords first. Explore relationship questions or supporting evidence. Weak hits can use configured embeddings. |
| Keywords only | FTS5, aliases, importance and age |
| Keywords + relationships | Keywords plus one hop, no embeddings |
| Semantic fallback | Keywords plus attempted semantic lookup, no graph |

Override auto/graph depth with `--hops 0|1|2`. Zero disables expansion.
Auto can add two verified same-project/user neighbors one hop from a clear
hit via `solves`, `depends_on` or `supports`. General `related_to` needs a
relationship query or explicit graph lookup.

Configure and index [semantic search](brain-semantic.md) explicitly.
[Jev](jev-openrouter.md) ranks local hits for implementation, review,
research or handoff. [Provider requests](jev-memory-workflow.md) run outside
locks before graph expansion. Recheck links, content and sources before delivery.

| Depth | Worker size | Jev candidates | Memories | Characters |
|---|---|---:|---:|---:|
| Compact | Tiny/small | 16 | 6 | 8,000 |
| Balanced | Medium | 48 | 12 | 16,000 |
| Deep | Large | 100 | 24 | 32,000 |

Set ceilings via **Recall depth**, CLI `--depth` (compact like library calls)
or `--memory-depth compact|balanced|deep` for workers/startup. Startup defaults
balanced and trims to a 64 KiB receipt (`startup_delivery`).

- Search examines up to 1,000 rows and 128 distinct task sources, skipping stale
  hits. Deep recall keeps up to 100 candidates. Check `recall_incomplete`,
  warnings and `context_omitted_ids` for scan or provenance limits.
- Jev can issue eight requests per lookup, three concurrent. Byte limits may
  reduce coverage. Low-confidence or unstarted batches keep local order.
  Dashboard Jev deadline is 40 seconds. If the page times out after 70 seconds,
  wait before retrying. Server work may still finish and count toward usage.
- Empty projects skip recall traces. Populated projects log misses if space allows.
  **How this memory was found** reports route, lexical quality, counts, characters,
  requests and stage timings. Lookup excludes receipt storage. Total includes it.
  Saved timings are approximate. Missing methods, tokens and charges stay unknown.

Run `python benchmarks/brain_retrieval.py --output comparison.json` for isolated
synthetic retrieval checks without providers. See [timing, parallelism and linking](brain-timing-and-links.md).

## Dashboard workflow

Inspect source and history before approving notes in **Pending review**.
**Supersede** outdated facts or **Forget** records. Link nodes via green **+**
or **Connect memory** by keyboard. Choose projects for reviewed references.

- **Show up to** loads 3,000 (default), 5,000 or 10,000 current approved nodes
  and ≤30,000 connections per project/user. Check caption for truncation.
  Titles and kinds load without models or proof checks. Open nodes for bodies.
- **Find a memory in map** searches loaded nodes ten results at a time. Raise
  the limit for older records. Use arrows, click, Enter or **Open memory**.
  Drag nodes to arrange or background to pan. Zoom with wheel, buttons or
  **Fit map**. Hover or zoom for labels. **3D view** adds drag rotation,
  Shift-drag pan and **Reset rotation**. Toggle off for 2D.
- **Orchestrator** opens the viewer on a matching run. **MEMORY** returns to
  the project. Bookmark `/#project=PROJECT_ID`.

Recall excludes scheduled (`validity_state=scheduled`), revoked, changed
or unverifiable evidence. Validate plain and review-bound proofs separately
from one canonical read per phase. Malformed results exclude only affected
records. See `source_validation` warnings in search, export and vault.

The single-user dashboard uses `127.0.0.1`, random tokens, exact-origin writes,
literal text and no CDN or arbitrary files. Other software under the same
Windows account can still access local data.

## Commands and worker integration

```powershell
python orchestrator.py brain status
python orchestrator.py brain search "quota handoff recovery" --project agent-orchestrator
python orchestrator.py brain propose --file candidate.json
python orchestrator.py brain approve MEMORY_ID --reviewer Astra --note "Checked against the source and current project decision."
python orchestrator.py brain vault --project agent-orchestrator
```

Scoped dispatch searches the task label by default. Refine with `--memory-query`
or disable recall via `--no-memory`. Native workers need approved evidence
explicitly in their prompts. Memory grants no permissions or leadership.

```powershell
python orchestrator.py run claude --prompt-file brief.md --output answer.json --task review --project my-project --assignment-id review-v1 --memory-query "timeout recovery"
```

Policy, query and noncompact depth define assignment identity. Repeats skip
lookup/inference. Fallbacks revalidate project/query. Compare IDs, hashes,
request status and plan changes. Antigravity/VS Code trim memories to byte limits,
keeping guide, task and warnings. Check `delivery.retrieved_count` against
`delivered_count`. Characters differ from tokens. Incomplete briefs skip lookup.
Quota holds prevent sending.

Accepting successful scoped work via CLI or `TaskStore.review` saves a local
episode with job ID and review evidence, without raw answers or inference.
For curated approval match or inherit the task project. Unscoped tasks skip capture.

```powershell
python orchestrator.py review JOB_ID --decision accepted --reviewer Astra --note "Verified the implementation against the acceptance checks." --remember-file episode.json
```

Example `episode.json` (replace with verified facts).

```json
{
  "project_id": "my-project",
  "kind": "episode",
  "title": "Recovered a stopped worker",
  "content": "Inspect the canonical result before repeating an assignment.",
  "tags": ["recovery", "interruption"],
  "episode": {
    "problem": "Worker output export was interrupted.",
    "action": "Inspected the saved task and its finalization evidence.",
    "outcome": "Recovered the completed answer without repeating inference."
  }
}
```

Verify user proposals (`"source":{"type":"user","note":"Evidence"}`) yourself.
Task proposals require final success, approvals an accepted review.

Check `runs/tasks/JOB_ID/memory-outcome.json` for `remembered`, `skipped`,
`error` and memory IDs. Review survives storage failure. Retry only capture
via `python orchestrator.py remember JOB_ID`, repeating `--remember-file episode.json`
if curated. Retries deduplicate and respect Forget. Inspect changed sources,
review notes or interrupted writes first.

Use `brain search "performance duration retry cancellation" --project PROJECT --depth balanced`.
**Task time and usage** shows wall/execution seconds, size, observed models,
input/output/cache tokens, provider prices, verified charges and recall overhead
(unknown `null`). Avoid double-counting cache or treating prices as invoices.
Recheck changed sources. Capture native run time, failures and interruptions
separately from import time.

## Storage, retention and forgetting

| Resource | Default limits |
|---|---|
| Brain / all managed data | 1 GiB / 16 GiB. Optional writes pause at 80% (12.8 GiB total including 16 MiB recovery reserve). |
| SQLite | 256 MiB active pages plus 4 MiB cleanup headroom |
| Records | 10,000 memories, 500 pending, 30,000 relationships, 200 traces, 1,000 adapter changes |
| Text | 3,000 characters per memory. Episodes have problem, action and outcome up to 1,000 each. |

Cooperative limits cover files, WAL, temporary growth, exports, backups and
reservations in `runtime/`, `runs/` and `.orchestration/`. Other writers can
exceed them. Canonical tasks stay intact. Read-only recall survives trace holds.
Exact duplicates collapse only with matching source, tags, importance and validity.
Review semantic overlap. Renewing expired links preserves prior periods. Current
repeats are idempotent.

Traces retain memory IDs and a plain SHA-256 of the JSON-encoded query.
Predictable inputs remain guessable. Raw queries may survive in tasks/startup packets.

**Forget** frees capacity and removes text, FTS entries, relationships, matching
traces and managed vault views. ID-only change events remain. SQLite secure
deletion and WAL cleanup may wait on old transactions. Backups, canonical
evidence, sent prompts and external exports survive. `brain vault` creates
dated project/user Markdown invalidated on edits or forgetting. Use `brain search`
for current evidence. No continuous chat extraction runs.

Storage reservations never time out. Check `runtime/storage-reservations.json`
and the canonical task. Verify writer shutdown before `StorageBudget.release(token)`.
Reconcile provider reservations separately. Preserve corrupt state for repair.
`write_status.cleanup_pending` plus reservation ID indicates a committed write
with cleanup outstanding. Locked exports prevent Forget without changing memory.
Close the viewer and retry. Reopening sweeps orphaned temporary vault files under lock.

## Future Graphiti integration

`app/brain_interface.py` defines the adapter. `brain export --project ID` supplies
records, relationships and `change_cursor`. `brain changes --project ID --after CURSOR`
returns scoped ID-only events. Re-export on `resync_required`. Any future consumer
must revalidate sources, propagate Forget and enforce scope and budgets.
No migration or Graphiti service is active.

[Graphiti](https://github.com/getzep/graphiti) · [SQLite FTS5](https://www.sqlite.org/fts5.html)
· [Page limits](https://www.sqlite.org/pragma.html#pragma_max_page_count)

## Verification

Run `python -m unittest discover -s tests` and `python tests/benchmark_brain.py`.
The offline 10,000-record benchmark measures local synthetic lookup, total
latency and storage only.

## Project continuity and observable memory

Use a stable project for assignments and recall across unique runs.
Set `.orchestration/project.json` to `{"schema_version":1,"project_id":"agent-orchestrator"}`
or override via `init_run.py --project ID`. Existing sources keep their scope.
Select the current run explicitly when viewing pinned history.

Visible tabs poll new changes and a separate recall revision every ten seconds.
Updates defer during dialogs, searches and Relationships. Use **Apply pending
updates** while reading or **Retry now** after errors.

## Reviewed bundles and observable worker use

**Worker memory use** samples up to 50 recent tasks (2,000 indexes or 8 MiB
scanned, five-second cache). It separates preparation, requested execution,
capture receipts and ratings. Task indexes cap at 64 KiB. Full brief-check
sections stay in canonical results. [Repair oversized indexes](task-progress-and-repair.md)
without altering answers or evidence hashes.

`brain use JOB_ID` summarizes context without content. For accepted tasks with
verified supplied context, choose **Review usefulness** or
`brain feedback JOB_ID --rating helped|neutral|harmful --reviewer NAME --note TEXT`.
Ratings bind to answer, source review, project and requested context.

A curated `--remember-file` bundle (16 KiB) accepts 1–24 `memories` with unique
`key`, title, kind, content and optional tags/importance. Up to 64 `relations`
need `from`, `to`, `relation` and a 10–500-character evidence `reason`.
Use bundle keys or current same-project/local-user IDs. Each edge needs at least
one bundle key. Check capture and scope before adding edges to sparse graphs.

For native work the current owner imports reviewed evidence explicitly.

```text
python orchestrator.py brain capture --run RUN --file RUN/review/knowledge.json --owner astra --session SESSION --generation GENERATION --reviewer NAME --note "Verified the implementation and its focused tests."
```

Use an application run ID or absolute external run directory. Keep all files
inside that exact run without links. The bundle (96 KiB maximum) needs stable
`capture_id`, manifest `project_id` and `evidence` listing 1–12 relative files
up to 2 MiB each. The canonical import stores hashes locally, excludes provider
timing and writes nodes/edges atomically. No model runs. Identical retries reuse
receipts. Changed evidence or uncertain writes hold. Forget prevents replay.

### Recover an invalid native capture

Initial and resumed imports validate all candidate fields and relationship
scope, validity and sources. Insertion rechecks evidence atomically.
Changes in time, source, storage or I/O can still hold capture.

For an older accepted import with invalid candidate fields and zero writes,
preserve the artifact and receipt. Capture a corrected bundle with a new
`capture_id`, identical keys and evidence. Then retire the failed import.

```powershell
python orchestrator.py brain retire-capture FAILED_JOB --run EXACT_RUN_DIRECTORY --replacement-job CORRECTED_JOB --source-sha256 FAILED_RESULT_FILE_SHA256 --owner sol --session CURRENT_SESSION --generation CURRENT_GENERATION --reviewer NAME --note "Verified the invalid fields, zero writes, and corrected replacement."
```

Hash exact failed `result.json` bytes with `Get-FileHash -Algorithm SHA256`.
Require current ownership, unchanged source/evidence/journal, retryable `error`
without IDs or sourced rows, reproducible invalid fields at original review time
and active verified replacement in the same run/project. Dynamic relation failures,
partial or uncertain writes, remembered or forgotten imports are ineligible.

Only `runs/tasks/FAILED_JOB/capture-retirement.json` is added. Matching repeats
reuse it. Conflicts hold. Retired tasks cannot retry or earn credit. Closeout
revalidates retirement and replacement, holding on changed or forgotten evidence.

## Review sources and prepare selected context

- **Current source check → Check source again** reads pending evidence.
  Changed/unavailable or unaccepted sources block approval, which rechecks proof.
- **Add a memory → Finalized task evidence** offers up to 100 successful tasks
  from 200 canonical files in this project. Selection proposes by job ID without
  accepting work, importing answers or calling a provider.
- After saved search, choose up to 24 results under **Selected recall context**.
  **Preview selected context** and **Copy freshly checked context** independently
  verify project trace, dates, approval and sources. Check exclusions and
  12,000-character limit. Search again for missing traces. Allow clipboard access
  if required. Copy never dispatches or saves.
- **Tags (comma separated)** supports up to twelve, matching any/all alongside
  status. **Clear tags** resets filtering. Counts cover up to 200 loaded records.
  Filtering stays local and independent of recall.

Token-protected loopback endpoints require `project_id`. `GET /api/source-check`
adds `memory_id`, `GET /api/source-tasks` needs only project and same-origin
`POST /api/context` adds `trace_id` and `memory_ids`. Invalid selections,
other users and extra fields fail.

Run `python tests/brain_features_fixture.py`. Open its temporary origin at
`/#project=alpha`, edit the synthetic accepted response and verify fresh exclusion.
Stop with Ctrl+C. The fixture avoids the user's database.

## Measuring and curating recall

See [ai-memory](https://github.com/akitaonrails/ai-memory) and
[native search and inbox](brain-native-access.md).

## Recall test

```powershell
python orchestrator.py brain eval extract --project openwhispr --workspace C:/Users/jacob/openwhispr
python orchestrator.py brain eval run --cases output/brain-recall-cases-openwhispr.json --baseline jev=off --candidate jev=on shape=choice --allow-jev
```

Extract drafts from canonical and workspace startup queries. Compare supplied
IDs with the local keyword top ten. Label `expected_ids` best first.
Aim for about 100 cases. Unlabelled cases skip.

Read-only comparisons write no traces. Set `strategy`, `depth` (`case` reuses
recorded depth), `jev` and `shape`. Measure hit@1/3, answer presence, reciprocal
rank, recall, latency, context, calls, charges and flipped top results.
`jev=on` requires `--allow-jev` for potential charges. Repeat small gains on
another day to check caching before changing defaults.

## Jev question format

Default rubric grades candidates individually on four levels. Choice asks
which best answers the query. Its probabilities apply within a single request.
One confidence controls reordering the entire list. Multiple requests fall
back to rubric (`shape_note`). Check requested/actual shape and confidence.
Measure `typesafe/jev-1.13` locally before changing defaults.

Set `brain search --jev-shape choice` or `jev configure --rank-shape choice`.
`jev configure --max-in-flight N` limits concurrent requests across this app
root (default four). Waiting one request timeout yields `saturated`, preserves
local ordering and consumes no daily attempt.

## Contradictions and the curator report

Connect current records with `contradicts` in the dashboard or `brain relate`.
Recall warns on both and counts warnings. `brain curator --project ID` reports
without mutation or model calls.

| Finding | Meaning |
|---|---|
| `contradictions` | Current reviewed conflicts until superseded or forgotten |
| `near_duplicates` | Overlap excluding terms common to a third of project records |
| `not_recently_recalled` | Over 30 days old, absent from scanned tasks and retained traces (latest 200 globally) |
| `harmful_rated` | Current harmful task feedback |
| `open_ended_environment` | Transient state without expiry |
| `stale_pending` | Awaiting review over 14 days |

## Summary-first packing

Deliver full records when possible. Otherwise allocate short exact prefixes
in rank order, then deepen in rank order. Excerpts end in `…` for freshness checks.
