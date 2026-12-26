# Jev through OpenRouter

Jev ranks [memories](jev-memory-workflow.md) and suggests workers. Default off.

## Set up your account and key

Check `jev status`. **Configure replaces settings.** Repeat each allowed `--project`, `--purpose` and custom `--env-file`, `--rank-shape`, `--max-in-flight`. Omit `--enable` to disable.

Create a capped [key](https://openrouter.ai/settings/keys) at [OpenRouter](https://openrouter.ai). Use `--env-file` or copy [`.env.example`](../.env.example) to ignored `.env` beside `orchestrator.py`. Edit only the copy.

```dotenv
OPENROUTER_API_KEY=your-key-goes-here
```

Only this key loads. No shell or worker export. Process environment overrides the file. For PowerShell, launch services in the same session.

```powershell
$env:OPENROUTER_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'OpenRouter API key' -AsSecureString)).Password
```

The smoke test spends credit, sends no source or memories and tests connectivity only. Check model, provider, usage and cost.

```powershell
python orchestrator.py jev configure --project jev-demo --purpose route --daily-calls 10 --enable
python orchestrator.py jev smoke
```

First authorize sending queries, IDs, titles and excerpts via OpenRouter to TypeSafe.

```powershell
python orchestrator.py jev configure --project agent-orchestrator --purpose memory_rank --purpose route --daily-calls 100 --enable
python orchestrator.py jev status
python orchestrator.py jev recall "How does memory retrieval work?" --project agent-orchestrator
```

Restart Brain/viewer after updates. File keys reload per lookup. No startup task. Disable as follows.

```powershell
python orchestrator.py jev disable
Remove-Item Env:OPENROUTER_API_KEY -ErrorAction SilentlyContinue
```

## Brain behavior

Keyword, graph and optional semantic search yield [16/48/100 candidates for 6/12/24 slots](brain.md#adaptive-retrieval). Only positions with ≥0.8 confidence reorder. Keep baseline order for fewer than two confident scores, missing keys, exhausted budgets or errors.

Call outside Brain locks. Check scope, validity, acceptance, content and forgetting before and after. Up to 8 billed batches (3 concurrent, 16 candidates each) cache by fingerprint and sample conflicts within batches.

**How this memory was found** shows application, model, latency and cost. Validate confidence. Test [`configure --rank-shape choice`](brain.md#jev-question-format) against defaults within one batch.

## Orchestrator routing advice

List permitted capabilities in `workers-for-jev.json`.

```json
{
  "claude": "Review code and draft implementation explanations.",
  "grok": "Provide an independent technical review."
}
```

```powershell
python orchestrator.py jev route --project agent-orchestrator --task "Review this task's retry design" --workers-file workers-for-jev.json
```

`recommended_worker` may be null. Check readiness, permission and quota before dispatch.

## API and limits

[Decisions](https://openrouter.ai/blog/insights/what-is-jev/) uses `POST https://openrouter.ai/api/alpha/decisions`, `typesafe/jev-1.13`. [Recheck prices](https://openrouter.ai/typesafe/jev-1.13). Sept 25, 2026 listed $0.042/M input tokens, free output.

`runtime/jev-config.json` sets limits. `runtime/jev-usage.json` counts all attempts per UTC day, even uncertain ones. Cap spending separately. Unknowns stay unknown. Request/response ≤16/64 KiB. Default timeout 10s. No retries, redirects or fallback.

Per-root `max_in_flight` defaults to 4 (1–16). Exit releases `runtime/jev-flight-N.lock`. One timeout returns `saturated`, preserving local results without billing. Mock HTTP/SQLite tests verify integration only.

## Production workflows

See [14 workflows, passage flags and caching](jev-workflows.md) under **Memory → Jev workflows**.
