# Choosing a useful team

Read-only `python orchestrator.py team` uses the default [team mix](team-mix.md) and selected lead unless overridden by `--lead`. Check existing runs with `balance --run RUN`. Plan one role per non-lead family. Schema 3 splits roles by `participation_targets` but checks accepted weight. Unavailable required families hold closeout.

| Task | Independent production scopes | Later review assignments | Total roles including one lead | Initial simultaneous worker cap |
| --- | ---: | ---: | ---: | ---: |
| Simple command or small edit run | 0; lead does it | 3, one per non-lead family | 4 | 3 |
| Debugging | 1 diagnosis/fix | 2 | 4 | 2 |
| Implementation | 2 disjoint areas | 1 | 4 | 2 |
| Research or comparison | 4 separate questions | 1 | 6 | 4 |
| Broad audit | 6 separate audit areas | 2 | 9 | 4, in waves |
| Independent batch work | Up to 8 batches | 1 | Up to 10 | 4, in waves |

Routine work stays direct unless requested. Give coupled work one owner. Independent review follows production and counts against the same cap. Four workers exclude the lead. Four total native slots allow three workers. Increase to 6–10 only with independent work, route capacity, quota and measured benefit.

```powershell
python orchestrator.py team --type implementation --independent-workstreams 2 --cap 2
python orchestrator.py team --type audit --independent-workstreams 6 --cap 4
python orchestrator.py team --type research --independent-workstreams 4 --cap 3 --size small --json
python orchestrator.py team --type simple --history-limit 0
```

`--independent-workstreams` defaults to 1. Repeat `--provider` to restrict hosted pools. Use `--cap` 1–10 and `--history-limit` 0–1000 (default 300 newest modified indexes). JSON includes waves, roles, allowances and timings.

## Allowance and admission

Planning simulates shared-pool reservations against cached policy including unsettled estimates. No calls or reservations. Advisory readings at or below 20% favor another eligible provider. Missing, stale or failed readings warn. Malformed evidence cannot authorize. Confirmed zero, exhausted reservations or active rejection cooldowns hold. Strict policy still applies.

**Held** means no slots. **Ready** still requires real reservation, route, billing and content checks. Collection runs in background. No paid fallback or local model.

## What the timing records show

September 9, 2026 baseline from 221 indexes. Median seconds for preparation/execution/postprocessing were 4.40/14.22/4.46 for Claude (59), 2.55/31.98/2.62 for Grok (56). Different workloads prevent speed rankings. Execution time was unknown for 34 Codex artifact imports.

Creation to start includes setup and quota checks. Queue wait remains unknown. Measure execution from start to end and cleanup through finalization. Earlier strict collection ran synchronously. Check `quota_before`, `background_quota_refresh` and phases before scaling. Collector timeouts alone do not establish worker failure.

Exclude reconciled cleanup and total times, and unsuccessful runs from successful latency distributions. Preserve status counts. Aggregate only known labels and numeric timings from `record.json`. Report skipped data. Bounds are 512 KiB/index, 32 MiB/request and 5,000 entries. Tiny/small/medium/large deadlines default to 120/450/900/1,350 seconds.

## Establishing the best count for this workload

Compare repeated, order-balanced trials at 1, 2 and 4 workers with fixed inputs, model, effort, scope, memory and checks. Use isolated copies or supplied text with distinct assignment IDs. Track total latency, phases, review, failures, quality and usage. Keep missing values null. Choose the smallest count meeting targets. Scale beyond four only for repeatable gains.

[OpenAI](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf) and [Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system) inform the approach. The planner itself runs no experiments.
