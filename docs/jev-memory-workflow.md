# Jev memory workflow and use-case map

September 25, 2026 source review of [advisory features](jev-workflows.md). Evaluate benefits separately.

## How a bot gets memory

```mermaid
flowchart LR
  A[Task + explicit project + role] --> B[Brain keyword / relationship retrieval]
  B --> C[Current reviewed sources only]
  C --> D[Jev relevance decisions through OpenRouter]
  D --> E[Code checks confidence and revalidates sources]
  E --> F[Bounded evidence packet]
  F --> G[Authorized worker or native lead]
  G --> H[Reviewed result and explicit usefulness rating]
  H --> B
```

Jev [selects](https://docs.typesafe.ai/introduction/coding-agents) reviewed Brain facts, preferences, procedures and outcomes. Workers reason and write. Code checks hashes, scope, expiry, forgetting and permissions.

For authorized projects, read `OPENROUTER_API_KEY` from configured `.env` or process environment. Never copy keys or export file contents to workers.

### Task profiles

Choose by job.

- **general** — applicable facts, current preferences
- **implementation** — interfaces, dependencies, constraints, verified fixes
- **review** — failures, tests, limits, rejected options
- **research** — sources, alternatives, tradeoffs, unknowns
- **handoff** — decisions, progress, remaining steps, constraints

Dispatch uses task category. Override with `--memory-profile`, specify `--memory-query`, or disable with `--no-memory`. Query and nondefault profile bind assignment identity.

```powershell
python orchestrator.py brain search "retry cancellation limits" --project agent-orchestrator --profile review
python orchestrator.py jev packet "recording never starts recovery" --project openwhispr --profile implementation --recipient codex
```

Packets contain context, IDs, hash, profile and receipt. Verify delivery and use separately.

- The dispatcher sends context to guarded Claude, Grok and Antigravity after checking permission, readiness and quota. VS Code Copilot also needs model selection and consent.
- Native leads explicitly supply the packet and worker guide. Standalone chats, Grok Bot desktop and NotebookLM require authorized manual delivery.

## Use cases, in priority order

1. Rank relevant memories. Keep uncertain positions fixed.
2. Tailor evidence to task profile without expanding scope.
3. Prepare comparable source-bound packets across providers.
4. Recommend allowed workers or defer. Lead verifies readiness and permission.
5. Rank ≤100 local hits for 6/12/24 slots. Misses cannot rank.
6. Separate relevance, support and conflicts. Retain disagreements.
7. Flag embedded instructions for quarantine. Treat evidence as untrusted.
8. Classify claims as supported, contradicted or insufficient.
9. Suggest duplicate pairs for review.
10. Propose allowed graph relations or none.
11. Escalate evidence gaps through bounded retrieval or review.
12. Match errors to reviewed problem/action/outcome episodes. Check code and versions.
13. Flag stale records using local dates and versions.
14. Recommend scoped skill descriptions or none. Verify fit.
15. Rank decisions and next steps for lead handoffs. Retain owner and job IDs.
16. Flag durable new findings after review. Lead approves storage.
17. Flag sensitivity after local secret and transmission checks.
18. Verify exact quotes locally before assessing support.
19. Recommend queue, allowed handler or lead review.
20. Reuse decisions matching query, profile, model, rubric and fingerprints. Revalidate scope and forgetting.

See [reranking](https://docs.typesafe.ai/cookbooks/rerank_typesafe), [passages](https://docs.typesafe.ai/cookbooks/classifying_rag_passages), [alignment](https://docs.typesafe.ai/cookbooks/entity_alignment), [citations](https://docs.typesafe.ai/cookbooks/citation_check) and [skill selection](https://docs.typesafe.ai/cookbooks/skill_suggestion).

## Rules for this rollout

Bound batches to related questions, one judgment each. Limit noise, indirection and adversarial input. Check dates, quotas and numbers locally. Confidence never authorizes writes, merges, forgetting or dispatch.

Score/Choice [confidence](https://docs.typesafe.ai/confidence) summarizes a distribution. Noul reports probability only. Calibrate the initial 0.8 threshold on labeled cases and check [model limitations](https://docs.typesafe.ai/model-jaggedness/jev-1.13).

## How we will decide whether it helps

Match corpora and candidates across arms. Measure recall separately. Follow labeled synthetic queries with reviewed normal, ambiguous, empty, conflicting, duplicate, instruction-like, changed and forgotten cases.

By profile, record coverage, top-hit accuracy, grounded answers, harmful omissions, fallbacks, latency, actual model versions, requests, input/output tokens, reported charges and helped/neutral/harmful feedback. Unknowns stay unknown.

Initial live checks retained Agent-Orchestrator order under uncertainty, validated OpenWhispr scores and deferred ambiguous routing. Savings unproven.

The production builder test (`benchmarks/jev_memory_cases.json`) replaced ambiguous numbers with quoted IDs. All six targets ranked first. One cleared the old all-candidate confidence gate. Five kept baseline order. Six calls reported $0.00019992. Distractor-first cases cannot show typical benefit.

Validate offline first.

```powershell
python benchmarks/jev_memory.py --output runtime/jev-diagnostic-offline.json
```

Add `--live --project agent-orchestrator` for six billable synthetic requests. Date outputs by revision. Test wider recall and conflicts before expanding automation. Keep rollback available. See [setup](jev-openrouter.md).
