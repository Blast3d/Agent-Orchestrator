# Worker readiness diagnosis - September 8, 2026

Historical results. The previous KM package used native Codex helpers by choice.
Claude, Grok and Antigravity received no assignments there.

## Current result

| Route | Evidence on September 8 | Limitation then |
|---|---|---|
| Claude Code | Quota and exact synthetic JSON passed in 2.34s (low effort, claude-sonnet-5) | Two uncertain reservations. Large jobs still risky. |
| Grok Build | Quota and exact JSON passed in 4.85s (grok-4.6-build) | One uncertain reservation |
| Local Ollama | Restarted SSD profile, exact JSON in ~3s including load | Small Qwen suited basic extraction/chat. Prior audit rejected. |
| Antigravity | Official quota read and earlier supervised panel | Automatic dispatch held pending tool checks |
| Grok Bot | Prior handoff inspected, no new request | Window failed, separate allowance unknown, external control unverified |
| NotebookLM | Configuration inspected without inference | Feature allowances unknown, no automatic reader verified |

Near 22:48 UTC Claude and Grok Build had 92% and 97% remaining,
about 76% and 94% after reservations. Antigravity showed 82.26%.
Refresh before planning.

## What actually failed

- Monitor PID was dead after invalid JSON. Repairing damaged usage data
  left monitoring stopped. Corruption cause unknown. Stale readings then held
  cloud work.
- Initial Claude/Grok reads failed but retries succeeded. UI failure uncaptured.
  Earlier generic messages hid collector causes.
- Claude job `4fe475847ca044a98d1b06da06d4cb1c` reached 600s after 805 events
  without answer text. Local stop left provider completion unknown. Earlier
  472s replay exceeded the old 180s cutoff.
- Grok Bot B1 lacked a usable window. No request or allowance use occurred.
  Work moved elsewhere. Grok Build operates independently.
- Antigravity plan mode allowed tools. The hold was deliberate. Retired Gemini
  CLI offered no remedy.
- Malformed briefs and missing output directories blocked starts. Unsupported
  local claims and existing-feature proposals failed review. Claude and Grok
  both had accepted earlier work.

## Changes made in this session

Restarted monitoring, verified Codex, Antigravity, Grok Build and Claude refreshes,
then restarted after changes. Ollama needed no download or dictation changes.

`app/usage_guard.py` exposed timeout, setup/trust, freshness and missing executable
causes while suppressing private output. Failed readers stayed held despite
success-shaped output. Passed 33 guard and six reader tests, synced global
guidance and passed installation doctor. Accepted three diagnostic responses
with contribution audits. Kept uncertain holds. No billing, automatic Antigravity
or account-link changes.

## Operating rules from this diagnosis

Distinguish unselected, held, failed, rejected and accepted work.
Check `status` for allowance and verify route separately. Scope jobs, select
effort and preserve partial evidence before transfer.
Outstanding then were Bot window/allowance checks, Antigravity isolation,
monitor recovery and unified readiness.

## Evidence and contribution breakdown

[Snapshot](../.orchestration/worker-diagnosis-20260908/readiness-evidence.json) ·
[Report](../.orchestration/worker-diagnosis-20260908/contribution-audit.md) ·
[Ledger](../.orchestration/worker-diagnosis-20260908/contributions-ledger.json) ·
[Claude recovery](CLAUDE-RECOVERY.md)

Estimated accepted work was 97% Codex (investigation, fixes, validation) and
1% each Claude, Grok Build and Ollama (diagnostics). Time, tokens and charges
are separate. Private captures stayed local.
