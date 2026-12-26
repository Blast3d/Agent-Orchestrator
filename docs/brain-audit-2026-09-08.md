# Eight-worker brain audit — September 8, 2026

Eight guarded assignments finished without timeout. Six reviewed supplied
source and two tested live recall. Astra reproduced issues, integrated fixes
and ran tests including three adapted B05 cases. No Graphiti, local model,
new paid route or publishing.

## Panel and observed execution

| Seat | Worker | Focus | Seconds |
|---|---|---|---:|
| B01 | Grok 4.6 Build | Source isolation | 70.0 |
| B02 | Claude Fable 5.1 | Storage | 171.2 |
| B03 | Grok 4.6 Build | Dashboard | 104.8 |
| B04 | Claude Sonnet 5 | Dispatch/handoff | 158.4 |
| B05 | Grok 4.6 Build | Adversarial tests | 101.1 |
| B06 | Claude Sonnet 5 | Deadlines | 79.5 |
| B07 | Grok 4.6 Build | Live challenge | 6.8 |
| B08 | Claude Sonnet 5 | Live challenge | 4.6 |

Local execution times include overhead. Auxiliary Haiku activity added no seats.

## Confirmed findings and repairs

- Continue bounded recall past 60 stale sources. Flag incomplete scans,
  omitted IDs and `validity_state=scheduled`. Weight graph seeds.
- Preserve committed writes or original errors despite release failures.
  Report pending cleanup and reservation ID. Locked vaults prompt retry
  without forgetting. Sweep orphan temporary files under lock.
- Migrate change-only scopes and request resync for unknown nonzero cursors.
  Schema v3 preserves expired periods while allowing idempotent renewal.
- Store exact bounded context, hash and execution-request status. Validate
  briefs before retrieval. Mark quota-held context unsent. Record fallback
  changes after revalidation.
- Return JSON on 503, explain unreadable replies and pin `127.0.0.1`.
  Share pending lists, scope metadata by user and hide forgotten projects.

## Findings not accepted as defects

HTTP/1.0 closed rejected connections. Reconnect after oversized requests
and hyphenated tags passed. Graph neighbors may outrank lexical hits.
Reviewed cycles are valid. Provenance limits explain omissions.
No automatic semantic contradiction inference was promised.
Freeze briefs but recheck memory. Paired project/assignment IDs prevented
the alleged query bypass. Check query bounds before creation.
Dispatcher already supplied deadlines.

## Deadline changes

Tiny stayed two minutes. Small/medium/large rose from 5/10/15 to
7.5/15/22.5. `run --timeout-seconds 1200` accepts 30–1,800 seconds before
admission. Overrides follow fallback plans and require new assignment IDs
when changed. Local timing and uncertain holds remained. No timeout retry
or paid fallback. Prior 180s and 600s timeouts and a 372–472s replay
motivated changes without guaranteeing success.

## Functional and validation evidence

Both live readers passed six checks, citing `CORAL-71` and linked procedure
while rejecting `BANANA-999`. Recall excluded superseded, pending, expired,
foreign-project and other-user fixtures. This was one controlled challenge.

534 tests in 33.956s, 530 passed and four platform/privilege skips.
All 11 integration checks passed after renaming. Windows locks, junctions,
doctor, JS syntax and browser search, pending items and 503 handling passed.

Offline 10,000-record/100-query fixture occupied 18,907,137 bytes.
Caller p50/p95/max 30.29/36.46/37.87 ms. Ten app searches including storage
scan measured median 138.75 ms, maximum 183.30 ms. Earlier concurrent
outlier 501 ms. No model calls during benchmarks.

Forgot eight fixtures. Four original decisions remained in 118,785 bytes.
ID history, canonical evidence, sent prompts and backups survive Forget.

## Evidence location

`.orchestration/brain-audit-eight-20260909T040051Z-a3d6c55f` contains sources,
briefs, answers, jobs, checks, benchmark, reviews and audit. Credit applies
only to retained findings/tests. Estimates exclude measured usage.
Unknown native usage remains unknown.
