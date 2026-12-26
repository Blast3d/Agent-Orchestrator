# Application boundaries

```mermaid
flowchart TD
  U[User brief] --> C[Recorded lead and integrator]
  C --> B[Check brief and look up assignment receipt]
  B --> D[Dispatcher: claim output and create task record]
  D --> Q[Configured quota admission and atomic reservation]
  Q --> W[One bounded specialist worker]
  Q -->|Confirmed allowance limit| F[Frozen handoff plan]
  F -->|Next suitable approved worker| D
  W --> R[Durable result: awaiting review]
  R --> V[Codex validates against sources and acceptance criteria]
  V --> A[Accepted or rejected decision]
  M[Background quota monitor] --> Q
  M --> H[Local usage dashboard and silent warnings]
```

The lead assigns tasks and reviewers, checks artifacts and integrates accepted
work. Supplied-text workers cannot edit app files. Manual chats bypass reservations.
Monitoring, dashboards and optional voice services never assign work.

**Paths.** `app/paths.py` maps `runtime/` state, `runs/tasks/` results and
`.orchestration/` briefs. `config/workers.json` references external accounts
and weights. Old launchers and skills forward here. Sync guidance and registry
via `scripts/install_global.py`.

**Admission.** `brief_check.py` reports structural issues or holds required
checks. `assignment_receipts.py` locks project intent before task creation.
Repeats reuse canonical results. Interrupted claims hold. Revisions require
finalized predecessors. Dispatcher creates task and claims export before quota.
Guard serializes updates, validates budgets, rejects duplicate pools and stale
snapshots, and tracks reservations. Admission cannot cap provider spending.

**Execution.** `execution_limits.py` sets deadlines. `worker_execution.py` drains
both streams. `worker_progress.py` summarizes Claude events in
`execution-progress.json` and answer-only `partial-response.txt` without reasoning.
Grok buffers output. `output_limits.py` bounds streams, events, payloads, errors
and previews. Preview cuts allow complete answers. Hard overflow raises
`WorkerInterrupted` (`output_limit`), retaining uncertain reservations without retry.

**Handoffs.** `task_handoff.py` locks brief and routes. Only confirmed quota
failures advance through normal checks. Missing Claude terminal results,
nonzero exits alone, earlier stderr retries and permission failures cannot
authorize replacement. Stale readings alone allow advisory startup.
Gate local alternatives by capability and size. Include progress in continuations.

**Evidence.** Check model, result and review separately. Reopen `task_inbox.py`
for read-only snapshots. `task_progress_view.py` bounds drafts and ancestry
with fixed paths and reparse checks.

`task_summary_repair.py` flags stale indexes/audits. For finalized tasks,
`summary inspect` precedes `summary repair` with inspected hash and reviewer
note. Under `review.lock` recheck identities/versions, record intent, replace
only the index and verify before recording success. Inspect interrupted writes.
Canonical answers, decisions, quotas and receipts remain intact.

Health skips login. Quota refresh skips inference. Verify dispatch with
reviewed live work. See [audit](orchestrator-audit-2026-10-14.md)
and [repair](task-progress-and-repair.md).
