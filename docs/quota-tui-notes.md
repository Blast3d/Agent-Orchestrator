# Grok quota adapter

Run `python quota_tui.py grok` for hidden ConPTY `/usage` outside Git roots to avoid trust prompts. Close only that process. No inference, token extraction, private billing calls or account changes. `--output FILE` saves normalized JSON only. Override workspace only for isolated paths. Hold unknown upgrades beyond verified Grok Build 1.0.13. Restore dependencies with

```powershell
python -m pip install --target .quota-deps --index-url https://pypi.org/simple pywinpty==3.0.5 pyte==0.8.2 wcwidth==0.8.3
```

## Correctness and freshness

Weekly usage rounds down. Conservative remaining is `max(0, 99 - displayed_used)`. Apply shared reservations. `max_age_seconds` is 600. Reject stale readings as fresh evidence. Keep `reset_display` and `reset_at: null` because year and zone are missing.

Require a fresh `--minimal` process, no-model-calls marker and complete post-fetch weekly/reset summary. Fullscreen can show stale balances on failure. September 7, 2026 checks included three `python -m unittest test_quota_tui -v` methods and a ~2.5s zero-call sample in `grok-quota-validation.json`.

## Claude status

Claude 2.1.263 required onboarding, screen-reader `/usage`, Refreshing → loaded and zero model tokens. Read five-hour and account-week limits. Exclude analytics, promotions and credits.

Removing `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` restored child-only fetching. Use `--settings` with `remoteControlAtStartup=false`, disable auto-update and revalidate upgrades. Keep global settings unchanged. See `claude-quota-validation.json`. Both readers accept `--provider <name>` and exit 2 when unavailable.

## Reference links

[Slash-command dispatch](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/src/slash/commands/usage.rs) · [Minimal-mode usage fetch](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/src/app/dispatch/status.rs) · [Successful result emits summary](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/src/app/dispatch/billing.rs) · [Used percentage and floor rounding](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/src/views/credit_bar.rs) · [Fullscreen cached-balance rendering](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/src/views/usage_modal.rs)
