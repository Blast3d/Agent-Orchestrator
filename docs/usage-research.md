# Usage monitoring and dispatch protection

September 7, 2026 research snapshot. The parent verified Antigravity separately. No credential extraction, private endpoints or account requests by the reviewer.

## Supported monitoring surfaces

Use vendor reports for allowance, token and cost records for consumption. Timestamp every observation. Missing windows stay unknown.

## Antigravity: suitable for automatic preflight

Engine 1.1.11 introduced standalone TSV/JSON reports without agent turns. 1.1.12 fixed stale status output. The parent tested 1.1.27.

```powershell
agy -p /usage --output-format json
agy -p /credits --output-format json
```

Run separately, outside conversations. `/quota` also works. Observed `num_turns: 0` and `command.data.groups[].buckets[]` with `id`, `window`, `remaining_fraction`, `reset_time`. Prefer returned timestamps. Flash/Pro share weighted pools. Other models have separate limits. Free refreshes weekly, Pro and Ultra have five-hour and weekly constraints. Keep `useG1Credits: false` and overages separate.

## Claude Code: preserve account-wide and multiple-window limits

Use interactive `/usage`. After responses, status-line `rate_limits.five_hour.used_percentage` and `rate_limits.seven_day.used_percentage` give remaining as `100 - used_percentage`. `resets_at` is Unix seconds. Missing fields and display refreshes cannot establish freshness.

Preserve SDK `rate_limit_event` statuses `allowed`, `allowed_warning`, `rejected`. Verify `utilization` units and bucket before conversion. Distinguish subscription exhaustion from HTTP 429, prepaid balances and API authentication. June 15’s paused credit proposal left SDK and `claude -p` sharing subscription limits at review.

## Grok: no verified headless remaining-quota report

Use interactive `/usage` or Settings → Usage. Avoid prompting with `grok -p /usage`. Status-line context and `usage`, `modelUsage`, `total_cost_usd` cannot establish headroom. Distinguish shared SuperGrok weekly usage, free Chat/Voice schedules, top-ups and RPS/TPM throttles. Verify account status.

Only separately authorized API teams use `GET /v1/billing/teams/{team_id}/prepaid/balance`. Interpret signed USD-cent `total.val` separately from spending limits.

## NotebookLM: track feature budgets, not one model percentage

The table then listed 50 chats and three audio overviews per free day. Slides and infographics had qualitative limits. Track features separately over 24 hours or 30 days without assuming midnight. Initial automatic artifacts were excluded. Collaborators retain separate limits. UI observations outrank local counts. No official consumer quota endpoint established.

## Implications for the guard (implementation recommendations)

Separate known, stale, unknown, blocked and throttled states. Check all account windows after shared reservations. Historical recommendation was to warn early and stop substantial work near 2%. Apply current configured policy. Respect confirmed rejection until reset or verified recovery. Predicted resets require refresh. Bound retries, honor retry timing and preserve partial results. Never enable overages or switch accounts to bypass limits.

## Reference links

[Engine changelog](https://antigravity.google/changelog?tab=engine) · [Quota command](https://antigravity.google/docs/cli/commands/usage) · [Headless behavior](https://antigravity.google/docs/cli/headless) · [Shared pools](https://antigravity.google/blog/changes-to-antigravity-plans) · [plans](https://antigravity.google/docs/plans) · [Credit controls](https://antigravity.google/docs/cli/credits) · [Status-line JSON](https://code.claude.com/docs/en/statusline) · [SDK reference](https://code.claude.com/docs/en/agent-sdk/typescript) · [Commands](https://code.claude.com/docs/en/commands) · [error reference](https://code.claude.com/docs/en/errors) · [Paused change](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan) · [shared subscription usage](https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-or-max-plan) · [TUI commands](https://docs.x.ai/build/modes-and-commands) · [CLI reference](https://docs.x.ai/build/cli/reference) · [Status-line schema](https://docs.x.ai/build/features/status-line) · [Official headless guide](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/14-headless-mode.md) · [Usage FAQ](https://docs.x.ai/grok/faq) · [Billing API](https://docs.x.ai/developers/rest-api-reference/management/billing) · [API rate limits](https://docs.x.ai/developers/rate-limits) · [Current official limits](https://support.google.com/notebooklm/answer/16213268?hl=en)
