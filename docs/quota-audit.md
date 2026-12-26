# Quota admission audit

September 7, 2026. Codex reviewed guard, adapters and cancellation.
Claude reviewed dispatch separately. Despite 34 passing tests, four offline
probes exposed defects. After fixes 46 passed (28 guard, 12 Codex, six TUI).
No inference, credentials or live quota changes.

## Findings and resolution

- **High, stale snapshots.** An older response restored Claude's omitted
  80% weekly window. `Guard.observe` rejects older/equal complete snapshots,
  blocks stale resurrection and preserves newer manual readings.
- Duplicate Gemini windows (2%, 100%) wrongly admitted large jobs.
  Reject duplicate IDs before mutation.
- A −15 estimate admitted work at 2%. Validate policy at load and evaluation.
  Require finite positive estimates ≤100%, valid percentages, warning at least
  floor and valid mappings. Invalid policies cannot reserve.
- Display used 600s for a 30s reading. Expire **QUOTA READY** at earliest
  window/reset including hidden blocks. Label **Quota status**.
- Restart waited 75s against 235s sequential reads. Monitor `refresh` checks
  cancellation between providers and skips canceled dashboard/alerts.
  Direct refresh ignores monitor stop files.

See [guard](../app/usage_guard.py), [tests](../tests/test_usage_guard.py)
and canonical [paths](../app/paths.py).

## Reproducible verification

```powershell
python docs\reproduce_quota_audit.py
python -m unittest discover -s tests -p test_usage_guard.py -v
```

[Reproduction](reproduce_quota_audit.py) uses temporary state without network
or provider launches.

```json
{
  "older_complete_snapshot": {
    "held_after_newer_partial_snapshot": true,
    "incorrectly_reopened_by_older_snapshot": false
  },
  "duplicate_window_ids": {"ambiguous_duplicate_rejected": true},
  "dashboard_expiry": {
    "configured_validity_seconds": 30,
    "dashboard_validity_seconds": 30
  },
  "invalid_policy": {"invalid_policy_rejected": true}
}
```

Regressions include omissions, ordering, atomic duplicate rejection, persisted
and in-memory policy, expiry, cancellation, shared reservations, cooldowns,
pool inheritance, protocols and TUI parsing.

## What remains a product limitation

- Verify capability and answers separately. Historical 10% buffer and estimates
  cannot guarantee completion amid accounting lag, outside usage or outages.
  No automatic paid fallback.
- Missing known pools then stayed held until authoritative restoration.
  Review schema changes explicitly.
- Recheck live freshness and notifications after CLI changes.
- Cancellation waits for current read (up to 65s at subprocess boundary).

No remaining high-priority parser defect surfaced within scope.
