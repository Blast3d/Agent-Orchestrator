# See who helped

Choose **More → Contributions**, pick a project and select an agent or work area.
**Compare projects** preserves blank or patterned unassigned shares.

Reviewed weights estimate retained work. Split shared pieces and divide each
agent's points by total points (3/10 = 30%). Attempts and quality are separate.

**Memory recall** badges can appear at 0% credit. **Memory usage** covers
the whole run despite category filters. Check recalls, calls, cache, time,
tokens, reported cost, candidate/return counts and ranking changes.
Cache hits can require zero calls. Low-confidence unchanged rankings still
count as activity. Missing values show **Not recorded**. Partial totals show
coverage. Only dispatched tasks count as **Worker assignments**. Rate usefulness
separately.

The offline map requires reviewed reports. Unavailable projects retain a
labeled saved view.

## For maintaining the app

`python orchestrator.py visuals --open` refreshes locally.
`python orchestrator.py visuals --add-report PATH` imports another report.
Combined `contributions` audits register automatically.

`app/project_visuals.py` recomputes shares. `app/assets/project-map.html`
renders `runtime/project-map.html`. `runtime/project-library.json` stores
report locations and last valid data. Expose names, descriptions, shares and
approved numeric summaries only. Keep prompts, sources, accounts and paths private.

Record `kind: memory_recall` with agent and verified trace `task_id` once
per agent. Optional `jev` receipt fields include `provider_calls`, `elapsed_ms`,
`input_tokens`, `output_tokens`, `cost_usd`, candidate/returned counts,
`order_changed`, `status` and `cache.status`. Top-level tokens remain compatible.
Exclude cached `origin_usage`. Never infer usage from prose or unrelated traces.
