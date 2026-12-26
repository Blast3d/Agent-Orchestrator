# Orchestrator application audit — September 7, 2026

Historical Windows assessment. Codex integrated `Documents/Agent-Orchestrator`.
Two native helpers reviewed quota and dispatcher reliability. A guarded,
authenticated Claude CLI reviewed supplied source. This prototype lacked
a complete installer, scheduler and task GUI.

## Later panel implementation update

The [13-seat panel](../.orchestration/democratic-panel-20260907T233109Z-6dbc6824/panel-results.html)
produced 26 proposals, discussion and 13 valid ballots. The team implemented
the winning inbox, assignment reuse and brief checker, then added requested
quota handoffs with frozen plans, linked jobs and suitability checks.
After two handoff fixes, 206 checks plus installation/discovery passed.

Participants included Grok Build, Claude, local Qwen, supervised Antigravity,
Grok Bot Atlas and native Codex. Codex completed Claude's timed-out module.
That reservation remained held. Automatic Antigravity and unknown NotebookLM
allowances stayed blocked. Atlas required a fresh manual reading.

## Verified findings and disposition

| Priority | Defect and response |
|---|---|
| High | Late snapshots restored omitted windows. Enforce provider ordering and omission protection (`quota-audit.md`). |
| High | Reject duplicate pool IDs before mutation to prevent inflated balances. |
| High | Validate policy, finite percentages and nonnegative estimates before admission. |
| High | Claim export before inference. Save canonical results separately and record export/cleanup failures. |
| High | Require `awaiting_review` after execution and separate acceptance/rejection after cleanup. |
| High | `--mode plan` allowed file tools. Hold automatic Gemini text dispatch before reservation pending verified isolation. Manual access and quota reading remained. |
| Medium | Track and reap local processes. Preserve uncertain reservations after timeout or interruption. |
| Medium | Replace fixed 600-second dashboard expiry with configured lifetime and reset. QUOTA READY covers allowance only. |
| Medium | Separate `app/`, `runtime/`, `runs/tasks/` and `archive/`. Redirect old commands and global skills. |
| Medium | Serialize monitor launches, acknowledge initialization, check stop between providers, report delays and redirect sign-in entry. |
| Medium | Move Claude trust only to the isolated workspace. Fresh read passed without tool grants. Reject incomplete trust/auth prompts. |

Antigravity sources checked during the audit —
[execution modes](https://antigravity.google/docs/cli/modes/),
[headless permissions](https://antigravity.google/docs/cli/headless/) and
[permission rules](https://www.antigravity.google/docs/cli/permissions/).

## Claude contribution and independent review

The broad audit timed out at 180 seconds. A smaller review returned
`claude-sonnet-5` and auxiliary `claude-haiku-4-5-20251001` metadata.
List price alone cannot prove charges.

Codex verified Claude's export, acceptance and tool-scope findings. It rejected
a suspected paid fallback because the pinned loopback Ollama route disabled
cloud and lacked alternate provider calls. Environment unchanged.

Two live answers failed review. One misread floor units despite three correct
examples. The second passed four decisions and fixed floor but mishandled
`[None, 80]`. Neither replacement ran or merged. Codex implemented and tested
the correction locally.

## Validation performed

- Original 70 offline checks passed (28 guard, 12 Codex parser/protocol,
  six Grok/Claude parser, 24 dispatch/review). Reproductions covered stale
  snapshots, duplicate IDs, actual expiry and malformed estimates.
- Doctor, global skill validation, forwarding and monitor startup passed.
  Live Codex, Antigravity, Grok and Claude quota reads avoided inference.
- Claude review jobs retained metadata and rejection reasons. Ordinary
  completion settled reservations.

See `docs/validation.json`. Recheck balances. Visible notifications, new
local-model loads and live dictation latency were unverified.

## Remaining work

At audit time, priorities were verified Antigravity denial, NotebookLM feature
allowances, crash reconciliation and cancellation with provider evidence.
Retain uncertain holds. Calibrate estimates against concurrent use, checkpoint
long jobs, test clean installs and upgrades, validate new adapters beyond registry
entries and add role-specific fixtures.

See [roadmap](ROADMAP.md) and [project guide](../README.md).
