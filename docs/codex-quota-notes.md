# Codex quota adapter

`python quota_codex.py --timeout 30` emits JSON. Exit 0 means fresh official
data. Exit 1 means unknown. Never infer allowance from failure.

Codex 0.153.0 `codex-protocol` schemas `ClientRequest.json` and
`v2/GetAccountRateLimitsResponse.json` define `account/rateLimits/read`
(null parameters). Temporary isolated stdio app-server uses existing CLI
authentication without inference, account changes, credential reads or raw
logs. `config/read` confirmed process-only disabling of MCP, apps, plugins,
remote control and analytics. [Schema](https://developers.openai.com/codex/config-schema.json)

Retain every `rateLimitsByLimitId` meter, falling back to `rateLimits` only
when empty/absent. Remaining is max(0, 100−`usedPercent`). Include spend
windows, block explicit denial, exclude credits. Hash extra IDs. Check all
windows until scope known. Reject malformed/unknown schemas. Convert official
Unix resets to UTC. Freshness lasts ten minutes. Recheck after reset.

`codex-quota-validation.json` records sandbox network failure and authorized
live success. `python -m unittest test_quota_codex.py` covers meters, protocol,
errors, redaction and deadlines. Monitoring cannot reserve against other clients.
