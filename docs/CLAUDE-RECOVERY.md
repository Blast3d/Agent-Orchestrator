# Claude recovery and better work sharing

September 7–8, 2026. The dispatcher discarded output at 180 seconds, leaving
execution and allowance uncertain. An instrumented Claude Code 2.1.263 replay
(Sonnet 5, medium) answered after 371.959 seconds and finished at 472.458
without retries or stderr. F09 stayed unchanged.

At low effort Claude delivered deadline code/tests in 15.6 seconds, reviewed
Grok's parser and drafted the guide. Grok delivered parser/tests in 61 seconds.
Codex implemented transport, integrated and tested repairs. Native reviewers
checked routing and execution boundaries. These timings describe individual jobs.

## What changed

- Size deadlines then were 2/5/10/15 minutes. See [current defaults](../README.md#quota-protection-and-recovery).
- Preserve streamed Claude answers and private errors without saving reasoning.
  Grok buffers output. Require successful terminal completion before review.
- Missing terminal events retain reservations even after nonzero exit. Only
  confirmed terminal quota failures permit guarded handoff. Earlier retries
  cannot override authentication errors.
- Assign concrete deliverables, interfaces, owner, reviewer, estimate, checks
  and authorized alternate.

## What the percentages mean

Prior panel Codex share was 73.4/95 points (77.3%). Adding voters left
production concentrated. Weight retained work separately from calls, tokens
and reported prices. Duplicate reviews consume allowance. Verify charges separately.

Original Claude and Grok timeouts retained uncertain reservations.
Diagnostics used fresh admission.

See the [illustrated guide](worker-handoffs.md),
[streaming documentation](https://code.claude.com/docs/en/headless)
and `.orchestration/claude-recovery-work-balance-20260908T013945Z-c98dbbed`
for `contribution-audit.md`, `contributions-ledger.json`, `project-map.html`,
diagnostics and reviews.
