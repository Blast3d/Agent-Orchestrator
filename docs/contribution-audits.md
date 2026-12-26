# Contribution audits after every orchestrated task

Finalization saves `contribution-audit.json` and `contribution-audit.md`.
Review refreshes both. Include integration/review.

Estimate `sum(accepted item weight × agent allocation) / total accepted weight`
overall and by category. Include unattributed shares (100%, one decimal).
Count retained work and top-level tokens once. Rejections affect usage only.
Codex agents share a provider. Verify charges separately.

## Team ledger and audit

`init_run.py` creates `contributions-ledger.json`. Illustrative allocation only.

```json
{
  "schema_version":1,"scope_id":"example","title":"Example coding task",
  "basis":"Estimated accepted allocation, reviewed against the patch and corrections.",
  "contributors":[
    {"id":"claude","name":"Claude","provider":"Anthropic","model":"unknown"},
    {"id":"codex","name":"Codex","provider":"OpenAI","model":"unknown"}
  ],
  "work_items":[{
    "id":"code","label":"Accepted implementation","category":"coding","status":"accepted","weight":1,
    "allocations":[
      {"agent_id":"claude","percent":90,"evidence":"Accepted initial implementation"},
      {"agent_id":"codex","percent":10,"evidence":"Verified integration corrections"}
    ]
  }],
  "activity":[]
}
```

Activity needs unique `id`, `agent_id`, `kind`, `status`, `task_id`, nullable
`input_tokens`/`output_tokens` and `actual_models` list. One `kind: delegation`
per assignment. Exclude polls.

```powershell
python orchestrator.py contributions --ledger PROJECT_RUN/contributions-ledger.json --output-dir PROJECT_RUN --require-complete
```

Missing allocations or accepted weight hold delivery. Failed tasks report activity.

## Individual task attribution

Use job `scope_id` and evidenced `worker:claude`, `worker:grok` or
`reviewer:Codex`. Observed usage prevails.

```powershell
python orchestrator.py review JOB_ID --decision accepted --reviewer Codex --note "Verified the accepted patch and integration corrections." --contributions-file attribution.json
python orchestrator.py contributions --task JOB_ID --ledger attribution.json --require-complete
```

`contributions --task JOB_ID` refreshes activity. Verify weights and
resolve `needs_attribution` before delivery.

## Who did what, and how much (summary for dashboards)

`app/contribution_summary.py` totals run shares, delegations and canonical
usage locally. Exclude prompts, answers and evidence. Missing lead tokens
stay unknown.

```powershell
python app\contribution_summary.py --markdown                 # every run + per-worker totals
python app\contribution_summary.py --run RUN_NAME --markdown  # one run's agents and tasks
python app\contribution_summary.py --run RUN_NAME             # JSON for a dashboard panel
```
