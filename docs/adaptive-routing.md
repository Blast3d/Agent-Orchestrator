# Adaptive routing and shared Brain guidance

**Workspace → More → Team mix → Adaptive routing** adjusts new runs by up
to eight points per family by default. Shares total 100% with floor and
tolerance intact. Read-only **Preview route** shows profile, tier, shares,
sources and a selected run's next worker. Startup saves decisions and mix.
Sliders adjust individual runs.

```powershell
python orchestrator.py routing preview --objective "Debug a multi-file regression"
python orchestrator.py routing preview --objective "Research legal case law" --profile research
python orchestrator.py routing show
python orchestrator.py routing set --max-shift 4
python orchestrator.py routing set --no-enabled
```

Override via `start --routing-profile coding` or choose `general`, `research`,
`visual-analysis` or `image-generation`. Family tiers cap suggestions.
Dispatch verifies models, availability and permissions.

Automatic `tiny`/`small` Opus 5.5 jobs reduce xhigh/max to medium without
changing model or shares. Explicit `--tier` and `--claude-effort` keep precedence.
Check receipts and [effort guidance](https://platform.claude.com/docs/en/build-with-claude/effort).

## Public research reviewed December 2, 2026

[Catalog](../config/routing-evidence.json) preferences are provisional.
Intervals overlap and harnesses differ.

- [Terminal-Bench 4.1](https://www.tbench.ai/) — Opus 5.5 max 65.8% ±3.1,
  GPT-6.2 Astra max 62.1% ±2.3 and Sol 61.5% ±2.8 (lower reported cost).
  Carbon high 64.5% ±3.2 and Neon xhigh 61.2% ±2.8.
  [OpenAI release](https://openai.com/index/introducing-gpt-6-2-astra-sol/)
- [Vals legal](https://www.vals.ai/comparison) — Neon 56.25% ±3.45,
  Opus 50.48% ±3.48. [LVBench](https://storage.googleapis.com/deepmind-media/Model-Cards/Gemini-4-Neon-Model-Card.pdf#page=5)
  — Neon/Sol/Opus 89/87.6/83.7%. Chartography favored Sol. Legal/video
  adjustments require named subjects.
- [Vals Index](https://www.vals.ai/benchmarks/vals_index_v2) — Grok 4.6 scored
  59.17%. Verified Build route stayed neutral pending separate
  [4.7](https://x.ai/news/grok-4-7) verification. Unverified image generation
  keeps baseline shares.

## What Brain learns

Verified closeouts record project class, worker, exact hosted model and review.
Run-averaged acceptance affects routing after three verified runs across two
projects per worker/model plus comparable evidence from another eligible family.
Reclosing replaces observations. Forgetting accepted memory or withdrawing
closeout removes signals on next aggregation.

Approve reusable procedures in **Universal workflows** (`universal-workflows`)
and routing evidence in **Universal routing** (`project_id: universal-routing`).
Startup labels up to four relevant verified items separately from project recall.
Omitting recall skips both. Only aggregates inform shared learning.
Prompts, answers, searches and exports stay scoped.
