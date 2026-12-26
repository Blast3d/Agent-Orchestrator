# Orchestrator audit: Gemini participation, balanced workers and rule efficiency

October 21, 2026. Claude Opus 5.5 led
`bot-voice-and-team-balance-20261022T020611Z-abf8443e`. Codex, Grok and Gemini
each contributed three accepted tasks (parallel rounds of three, two and four).
Synthetic Gemini verification earned no credit. See OpenWhispr handoff for
helper readback.

## Why Gemini stopped getting work

After October 9, successful tasks totaled Claude 14, Grok 12, Codex five,
Gemini zero (two held). Four October 7/10 transport holds exposed a 12,000-byte
cap with ~6 KB left after guidance. Two-family policy, routing rules and
`--fallback-worker` choices omitted Gemini. `antigravity_boundary.command_for`
fixed `--print-timeout 90s`. `agy models` showed `gemini-3.8-flash-high` above
pinned `-medium`.

## What changed

- Schema 2 required every non-lead family with accepted task count spread
  ≤`max(1, ceil(0.15 x highest))`. Legacy two-family runs retained policy.
  Verified `provider_policy.py`, `orchestration_lifecycle.py` and `run_operations.py`.
- Codex added `team_balance.py`. `orchestrator.py balance --run RUN` and
  `run auto` prioritized least-used eligible families, Gemini on ties.
  19 tests and live use. `team_planner.py` ensured representation.
  `team --type audit` suggested Gemini/Grok/Codex 3/3/2.
- `orchestration_context.py` and `dispatch_worker.py` checked both hashes.
  `app/assets/worker-guide.md` used 957 bytes versus 6.5 KB.
  `memory_delivery.py` and `antigravity_boundary.py` allowed 28,000 bytes
  within 32,000 quoted UTF-16 units. Size deadlines added 15s margin.
  Live high-tier reviews used 8/20 KB.
- Probe `63ebb491...` denied seven attempts without marker, canary or hash
  changes. `config/antigravity-boundary.json` recorded both tiers.
- `usage_guard.py`, `task_handoff.py`, `runtime/policy.json` and `config/workers.json`
  routed Claude/Codex through Grok then Gemini, Grok through Gemini then
  Codex, Gemini through Grok then Codex. Tested Gemini fallback.
- Grok's `worker_readback.py` used loopback without proxy/redirect for Claude
  leads. 13 tests. Disable with `AGENT_ORCHESTRATOR_WORKER_READBACK=off`.
  Synced guidance, `README.md` and `docs/startup-and-closeout.md` via `install_global.py`.

## Do the worker tool limits help?

Maintain supplied-text limits. Unsupplied code remains unknown. Four reviews
produced 18 findings, 15 adopted. Reject false speaker-role loss outside excerpt,
intentional default and accepted-only dispatch ranking. Require per-provider
canaries for external/private files, writes, escapes, web and delegation before
adding access. Lead supplies authorized sources.

## Rule efficiency

`start --no-memory` skipped `--query` and took 139/141 ms without providers
versus ~7s and four relevance calls. Validate before creation to avoid orphan
`bot-voice-and-team-balance-20261022T020551Z-f1894721`. All Gemini F1–F5
changes adopted.

## Defects found by cross-family review

Codex prevented redirect forwarding of `Authorization`. Grok (7/8 adopted)
corrected legacy policy via `policy_for`, planner floor, truncation and rounding.
Gemini (7/9) addressed spoken paths, late `SubagentHandback`, empty transcripts
and duplicate voices.

## Verification

Orchestrator ran 2,015 tests (10 skipped), `doctor` 108/108. OpenWhispr ran
5,824 (265 skipped) from `C:\Users\jacob\openwhispr`. Both had zero failures.
Lowercase `c:\users\...` duplicated React, failing 35 files and hanging one.
See `docs/agent-lessons.md`.

## Limits

Live readback returned 404 before restart. No audible playback, live
`SubagentStop` or legacy closeout. High tier inherited MCP/timeout proof.
`run auto` counted non-rejected dispatches, closeout accepted work.
Lead changes updated required families on reload.
