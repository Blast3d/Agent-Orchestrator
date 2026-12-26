# Orchestrator audit: Brain memory and model switching

October 14, 2026. One Codex agent audited the Windows checkout with automatic
orchestration Off. No dispatch, embedding requests, JEV, accounts, live provider
qualification or penetration test. Preserved pending changes before editing.
The user later requested publication including earlier changes.

## Findings and implemented changes

- **Medium, hybrid ranking.** `1.5 + cosine` replaced lexical scores and let weak
  vectors beat exact paths. Fuse reciprocal ranks with constant 60, preserve
  complete matches, expose ranks and retain keyword fallback. Verified
  agreement, path priority, score independence, invalidated sources, trace
  and fallback in `tests/test_brain_hybrid_fusion.py`.
- **Medium, packing.** Early count limits let large episodes exclude usable
  results. Limit delivered records while scanning the bounded shortlist with
  provenance and omitted IDs. A 950-character one-result fixture now returns
  the smaller fact.
- **Medium, frozen handoffs.** Changing default Claude or Codex lead previously
  conflicted with saved assignments. Read contracts under lock, reuse omitted
  model choices and verify hash, brief, assignment, support and pause policy.
  `tests/test_handoff_resume_models.py` covers reuse, explicit changes, tampering,
  paused models and uncertain holds.
- **Low, discovery.** Backed up and synchronized only `.codex/model-workers.json`
  from `config/workers.json`. All 108 doctor checks passed.
- **Low, documentation.** Corrected admission, recorded leadership, service
  boundaries and validation history against source.

No `runtime/brain/semantic-config.json` existed. Hybrid ranking stayed inactive.
Packing and resume work independently. No schema or memory migration.
Embedding endpoint, disclosure and fees require separate choices.

## Research and design decisions

[Microsoft](https://learn.microsoft.com/en-us/azure/search/hybrid-search-ranking)
informed local fusion of differently scaled lists. Constant 60 remains provisional.
[Anthropic context](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
supports compact sourced records.
[LangGraph](https://docs.langchain.com/oss/python/langgraph/persistence)
distinguishes checkpoints from durable knowledge. Keep execution in task records
and reviewed knowledge in Brain.
[LiteLLM](https://docs.litellm.ai/docs/proxy/reliability) informed ordered
fallbacks using portable briefs. Reconcile uncertainty before switching.
[Anthropic harnesses](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)
support explicit progress, incremental checks and reviewed receipts.

## Coverage and architecture assessment

Checked startup, family policy, reviewed sources, validity, supersession,
Forget, capture and bounded post-provider source revalidation.
SQLite/FTS5 read-only integrity returned `ok`. Retain that store.
Dispatch requires accepted reviews separately from transport. Check
owner/session/generation, intent, prepare, claim and transfer before changing
leadership. ASTRA/Sol share allowance. UI, voice, Relay, editor and packaging
coverage was automated only.

## Validation evidence

Under ignored `output/audit-2026-10-14/`:

- Baseline Python ran 1,927, targeted passed 167. Final Python ran 1,940
  in 192.707s. Both full suites had zero failures and seven Windows symlink
  skips. See `final-cli-tests.json` and `final-cli-tests.log`.
- Node passed 12, doctor 108. Seven Python files compiled.
  `git diff --check` passed. Initial stdin harness failed Windows multiprocessing
  because children could not import `<stdin>` (`final-tests.log`).
  Standard `python -m unittest` worked unchanged.
- Offline retrieval passed 16 cases. Hybrid fixtures improved expected first
  hits from 1/4 to 4/4 within bounds. Synthetic loopback `/api/search` returned
  HTTP 200 with expected first hit and fusion metadata. No provider calls.

```powershell
python benchmarks/brain_hybrid.py --output output/brain-hybrid.json
python benchmarks/brain_retrieval.py --output output/brain-retrieval.json
python -m unittest discover -s tests -p "test_*.py"
node --test tests/test_vscode_bridge.cjs tests/test_vscode_usage_monitor.cjs
python orchestrator.py doctor
```

## Remaining limits and follow-up decisions

- Simulated switching and real receipts require separate live checks of auth,
  quotas, versions and returned models. Pin supported versions when needed.
  `opus` can resolve differently.
- Review dates and supersession for changing facts. Avoid blanket expiry.
  Reconcile remote completion before replacement despite local stop or timeout.
- Fixtures cannot establish production quality, speed or savings. Evaluate
  representative queries before migration. No new service, model, scheduler,
  automatic summary or release was added.
- Final descriptor lacked a live dashboard. New CLI launches load edits.
  Running services may retain earlier code. No restart or device testing.

## Review and recovery

Consult audit diff, manifest, hashes and original dirty snapshot before
reversing `brain_fusion.py`, `brain_recall.py`, `brain_retrieval_metadata.py`,
`task_handoff.py`, two regression files, `brain_hybrid.py` or documentation.
Preserve unrelated work. Avoid blanket reset. Mirror backup is
`global-model-workers.before.json`.
