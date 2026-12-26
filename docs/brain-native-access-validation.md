# Native Brain access review, October 24, 2026 UTC

Claude connected. Codex MCP and Claude SessionEnd were configured locally
without replacing speech hooks. New sessions load changes. Stdio exposed
only `brain_projects`, `brain_search` and `brain_get`. Scoped recall succeeded,
unlisted access failed, Jev stayed unused. Isolated capture produced a pending
candidate. No client restart or live audio.

Regressions reproduced expired peers and stale contradictions after rejection
or source drift. Validate both endpoints within budget.

## Compact ranking comparison

Codex labelled 67/70 drafts, skipping three without answers. Freeze 24 per
project by hash before results. Shared settings, cache and 100 daily UTC limit.

| 48 cases | Rubric | Choice |
|---|---:|---:|
| Hit@1 | 35 | 36 |
| Hit@3 | 40 | 41 |
| Returned | 47 | 46 |
| Median ms | 2,396 | 2,532 |
| Ranked | 22 | 15 |
| Attempts | 48 | 33 |
| Reported USD | 0.010665 | 0.007954 |

Choice held 15 `sensitive_input` cases locally. Low confidence retained
26 rubric and 18 choice rankings. Unequal exposure and non-independent
labels limit inference. **Rubric stayed default**. Private evidence remains
in `output/brain-review/`.
