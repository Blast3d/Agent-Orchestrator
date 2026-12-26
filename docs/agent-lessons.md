# Verified project lessons

## Check the launcher and heartbeat before changing a timeout, December 21, 2026

Two Gemini jobs timed out after 541 seconds because a batch launcher passed
an explicit 540-second silence window. Two others kept showing as working
after their progress writes stopped. Compare requested and effective limits,
watchdog mode, file timestamps and terminal evidence. A fresh progress file
shows the supervisor is active. Only valid provider activity resets its timer.
Never infer remote cancellation or release a reservation from silence.
See `tests/test_worker_status.py` and `tests/test_dispatch_worker.py`.

## Check the denial log after the client exits

Antigravity 1.5.30 logged denial 0.72s after exit. Collect late events
within deadline. Match both events, command, timeout, error, timing and side
effects per probe. Ordinary denial alone fails. Eight [update checks](cli-updates.md)
passed with 0.70s delay (`tests/test_antigravity_verification.py`).

## Confirm that a background audio export reached the last frame

Blender 5.2.2 reported success but left only 42 ms of audio on early exit.
Keep the process alive until the WAV header, expected sample count (11,672,000
stereo here) and silent padding check out, with a deadline.
[Render delivered picture and audio](production-workflows.md#hand-over-a-cut-someone-can-change).

## Compare procedures as well as skill names

The Relay files differed but shared 94% of the shorter guide's five-word
phrases. One lacked session and generation checks. Mirror one procedure under scoped IDs. Compare bytes and inspect
`python scripts/check_task_packs.py` overlaps.

## Let the caller receive a rejected voice request

Unread POSTs caused Windows 10053 instead of 403. Drain bounded unambiguous
bodies without parsing. Require declared length before journaling even valid
JSON (`app/request_body.py`, `tests/test_voice_gateway.py`).

## Exercise the next interaction after a dashboard opens

2026-12-12 — Path-only navigation reused stale project filters. Compare full
routes including project and filters. After a second interaction, check the active
journey and selected node on narrow lists and desktop maps (`tests/orchestrator_pages.browser.cjs`, OpenWhispr routes).

## Keep exclusions out of a skill's relevance score

“Not for” inflated excluded matches. Preserve descriptions but score only
positive triggers before truncation. Test more candidates than fit using `tests/test_skill_flow.py`.

## Parse the full viewer script after label edits

2026-12-11 — Separator replacement broke two ternaries despite HTTP 200.
Parse delivered script with Node. Verify runs and efforts in Electron
(`tests/test_viewer_team_mix.py`).

## Separate relevance from the direction of a memory link

2026-12-11 — JEV direction cleared 80% on 2/12 known links.
Relevance surfaced 8/32 different pairs. Compare like controls before claiming
gains. Exclude repeated timing footers (`tests/test_brain_link_cases.py`,
`tests/test_brain_suggestions.py`).

## A saved helper result can outlive a failed Windows console write

2026-12-11 — Redirected cp1252 failed after four successes. Escape non-ASCII
JSON stdout. Check team receipts before retry (`tests/test_antigravity_integration.py`).

## A Claude login-renewal reminder can hide the 5% threshold

2026-12-02 — Two checkpoints missed handoff. Inspect `lead status` collector
errors. Ignore only future-expiry reminders in Claude 2.1.288. Require zero-token
loading transition. Live readings recovered both windows December 3.
`tests/test_claude_handoff_end_to_end.py` simulates pinned Neon takeover.

## A lead may reach zero before it can save another checkpoint

Compare checkpoint, fresh usage, intent and claim separately. Exact-session
watcher checks independently every two minutes at ≤20%. Outgoing process
may persist. Eight simulated directions passed 2026-11-30
(`tests/test_lead_usage_monitor.py`).

## Check the model at dispatch and in the running dashboard

Best selected Flash, then stale service labeled everything Neon.
Compare signed-in catalog, worker receipts and refreshed controls.
Distinct Neon, Carbon and Flash displayed 2026-11-28.

## Keep ancillary Claude usage tips out of quota freshness checks

2.1.288 analytics tip falsely triggered `cached`. Ignore only that exact tip
after its heading (`app/quota_tui.py`). Retest each version live.
2026-11-07 — 45 checks passed, zero-token `/usage` refreshed both windows.

## Keep advisory quota preference separate from admission

`evaluate_advisory` blocked workers with positive balances at or below 20%.
Prefer authorized alternates before reserving. Let the last worker continue
with positive allowance. Maintain holds for zero until reset, exhausted
reservations, cooldowns and uncertain repeats. Keep strict rules and the 5%
leadership trigger separate. Sync policy and guidance. Verify rejected preflight
reuse against shared evidence of no execution. On 2026-10-03, 373 checks passed.
At 15%, Codex routed to Grok and repeats reused the answer (`.orchestration/quota-advisory-continuity-20261004T031734Z-935f2ed8/`).

## Drain a modestly oversized POST before returning 413 on Windows

Unread bytes triggered `WinError 10053`. Above 64 KiB, `app/brain_dashboard.py` drains
≤8 KiB extra under deadline without parsing. Client received 413 three times.
1,678 tests passed 2026-09-28.

## Count quota reservations in the same window as the held percentage

Old jobs inflated counts. `Guard.status()` uses admission's limiting pool
and `window_period_start`. Checked 2026-09-28 in `tests/test_usage_guard.py`
and `tests/test_usage_readiness.py`.

## A Brain seed import must not look like a lost worker assignment

`assignment_project_id` alone misled `_existing_assignment`. Exempt only
matching accepted canonical `native-review`/`memory-curation` imports without
provider calls, reservation or assignment ID. Keep missing-index holds.
2026-09-26 — 29 checks passed (`app/assignment_receipts.py`,
`tests/test_assignment_receipts.py`). Verify hosted receipts separately.

## Keep Grok quota-only sessions outside the checkout

`runtime/workspaces/grok` inherited the enclosing Git trust prompt. Keep `/usage` tool-free in an
empty external temporary directory (`app/quota_tui.py`). Never approve checkout
trust for quota. `python orchestrator.py refresh --provider grok` succeeded
2026-09-26 in 2.8s without inference.

### Jev returns valid decisions with extended billing details

2026-11-17 — Validate `usage.is_byok` and `usage.cost_details` alongside
pinned model, provider, distribution and tokens. Replay synthetic shapes
offline (`tests/test_jev_openrouter.py`).

## 2026-12-11 - Worker model picker and the shared Codex catalog

0.177.0 overwrote 0.177.1 cache, hiding Astra 6.3. Compare `codex debug models`,
use supported workers for older caches and test fallback effort overrides
(`tests/test_codex_worker.py`, `tests/test_handoff_resume_models.py`).
