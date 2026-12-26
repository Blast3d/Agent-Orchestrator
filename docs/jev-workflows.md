# Jev Semantic Decision Workflows Operator Guide

Use Jev on authorized projects only.

## 1. Architectural Boundaries & Core Principles

SQLite retrieves lexical, graph and configured semantic candidates. Embeddings may use another provider. Local secret checks block flagged content before either service, skipping flagged indexing or queries.

OpenRouter/TypeSafe assessments never execute embedded instructions, grant permission, change ownership, dispatch or edit records. Verify proposals against sources before manual Brain operations.

## 2. Configuration & Quick-Start Commands

Run `jev status` first. `jev configure` replaces `runtime/jev-config.json`. Repeat every authorized `--project` and `--purpose`.

### 2.1 Configuration Example

Keep `OPENROUTER_API_KEY` in the specified `.env`, outside source, configuration and logs.

```powershell
python orchestrator.py jev configure --project agent-orchestrator --project openwhispr --purpose memory_rank --purpose memory_passage_review --purpose route --purpose evidence_review --purpose instruction_scan --purpose memory_support --purpose sufficiency --purpose sensitivity --purpose citations --purpose duplicates --purpose relations --purpose stale --purpose durability --purpose recover --purpose skills --purpose handoff --purpose event --enable --env-file .env --cache --cache-ttl 3600 --daily-calls 100
```

### 2.2 Standard CLI Commands

```bash
python orchestrator.py jev status
python orchestrator.py jev workflows
python orchestrator.py jev workflow evidence_review --project agent-orchestrator --file payloads/review.json
python orchestrator.py jev recall "query terms" --project agent-orchestrator --profile implementation
python orchestrator.py jev packet "query terms" --project openwhispr --profile review --recipient claude
python orchestrator.py jev route --project agent-orchestrator --task "Implement feature" --workers-file allowed-workers.json
```

### 2.3 Operator Dashboard

Open **Memory → Jev workflows** or `/jev#project=agent-orchestrator&run=RUN_ID`. Browsing triggers no inference. Choose workflow, IDs and inputs, then **Ask Jev**. Requires same-origin access and active HTTP token.

## 3. Prioritized Capability Table

Recall’s `memory_passage_review` scores ≤16 candidates, flags instructions and checks three conflict pairs. These 14 workflows accept ≤12 reviewed `memory_ids` (dashboard and `evidence_review` ≤6). `skills` and `event` need none.

| Workflow | Inputs | Assessment |
| --- | --- | --- |
| `evidence_review` | `query`, optional `claim`, `answer` | Relevance, support, conflict, instructions |
| `instruction_scan` | Selected passages | Embedded overrides |
| `memory_support` | `claim` | Supported, contradicted, insufficient |
| `duplicates` | Optional `pairs` | Redundancy |
| `relations` | Optional `pairs` | `solves`, `depends_on`, `supports`, `related_to`, `none` |
| `sufficiency` | `question`, `answer` | Evidence gaps |
| `recover` | `error`, `task`, optional versions | Applicable reviewed episodes |
| `stale` | Optional `as_of`, `current_versions`, `memory_versions` | Refresh priorities |
| `durability` | `claim` | Lasting value |
| `sensitivity` | `intended_use` | Reuse risk after authorized transmission |
| `citations` | `answer`, matching `citations[{memory_id, quote, claim}]` | Local quote checks, attribution |
| `skills` | `task`, `catalogue` ID→description | Allowed skills |
| `handoff` | `run_id`, optional `task` | Decisions and outstanding work |
| `event` | `event`, `handlers` map | Queue, handler or lead review |

## 4. Concrete JSON Payload Example

Use current reviewed project IDs in repository-local `payloads/evidence_review_example.json` (≤24 KiB).

```json
{
  "query": "audio device buffer configuration",
  "claim": "The reviewed procedure applies to the current project version.",
  "memory_ids": [
    "MEMORY_ID_1",
    "MEMORY_ID_2"
  ]
}
```

```bash
python orchestrator.py jev workflow evidence_review --project openwhispr --file payloads/evidence_review_example.json
```

## 5. Telemetry, Cache, and Feedback Interpretation

Receipts record judgments, confidence/probability, sources and cache status. For accepted tasks, log **helped**, **neutral** or **harmful** with evidence in **Memory → Recall activity**.

### 5.1 Caching Behavior (`runtime/jev-cache.json`)

128 entries, 512 KiB, TTL. Keys bind root, project, user, purpose, model, rubric, body, fingerprints and confidence policy. Authenticate and scrub before lookup. Revalidate sources, scope and Forget after responses or hits. Never cache failures. Hits add zero calls, tokens or cost. Preserve historical totals.

### 5.2 Confidence and Benchmark Interpretation

Keep uncertain positions fixed. Earlier medium benchmarks showed low confidence. Require verified receipts for gains. Compute dates and version equality locally.

## 6. Operational Limits & Safety Guardrails

Compact/balanced/deep pack 6/12/24 memories within 8k/16k/32k characters from 16/48/100 candidates. Explicit requests may bill eight batches (three parallel). Investigate omitted-conflict warnings before resolving claims.

Native assignments must include worker guide, authorized recall, exact run, deliverable and checks. Preparation alone cannot establish delivery. Verify `owner`, `session`, `generation`, `job_ids` before and after handoff. Stale quotas are advisory. Retain uncertain reservations.

## 7. Primary Reference Documentation

- [Classifying RAG passages](https://docs.typesafe.ai/cookbooks/classifying_rag_passages)
- [Confidence estimates](https://docs.typesafe.ai/confidence)
- [Citation checks](https://docs.typesafe.ai/cookbooks/citation_check)
