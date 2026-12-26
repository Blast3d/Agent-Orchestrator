# Task progress, safety limits and summary repair

Check for private text before sharing Tasks or the standalone snapshot.

## Daily workflow

Open **Tasks** or refresh with `python orchestrator.py inbox --open`. Compare timestamps, deadlines, handoffs and recorded milestones. Missing progress, particularly for buffered workers, cannot establish failure or liveness. Unverified predecessors and truncated drafts remain provisional. Keep final answers separate from review.

Preview trimming allows final delivery. A hard limit attempts local termination. Unknown remote completion retains allowance and blocks automatic retry or reassignment.

Ask Codex to investigate stale summaries, unreadable evidence or failed audits. The inbox never mutates tasks.

## Optional manual summary repair

Repair rebuilds only the index for a finalized coherent result. Full brief-check sections stay canonical. All writers preserve diagnostics, identity, review and usage within 64 KiB. Inspection accepts legacy indexes up to 1 MiB.

```powershell
python orchestrator.py summary inspect JOB_ID
```

Use the inspected `expected_result_sha256` for HASH and supply your reviewer name and actual evidence.

```powershell
python orchestrator.py summary repair JOB_ID --expected-result-sha256 HASH --reviewer Codex --note "Checked the finalized canonical result and confirmed that only its summary is stale."
```

Reinspect changed answers. Matching summaries do nothing. Under review lock, repair logs intent before replacing the index and verifies success afterward. Unresolved history still requires inspection even if content matches. Investigate conflicting identities, redirected paths or changed sources. Reopen the inbox afterward.

Repair cannot resolve remote outcomes, change acceptance, fix contributions, release allowance or restart work.

Original draft by Antigravity using Gemini 3.8 Flash Medium, verified by Codex.
