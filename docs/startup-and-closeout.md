# Startup and verified closeout

**Automatic orchestration** persists (default Off). Use the viewer,
`python orchestrator.py automatic on|off` or `python orchestrator.py automatic status`.
Orchestrate questions, Git and small tasks only on explicit request.
For substantial work use `start --automatic`. Off, missing or unreadable settings return `disabled`
before creation, recall or provider calls. Manual starts omit the flag.
Existing runs continue.

## Which rule applies to this run?

Resume retains the startup receipt's `provider_policy`.

| Schema | Required accepted work |
|---|---|
| 3 (new) | Hosted work per non-lead family. All weighted shares within [team mix](team-mix.md) tolerance, including lead. |
| 2 | Every non-lead family. Worker task counts differ by ≤ `max(1, ceil(0.15 × highest))`. |
| 1 | Two families minimum. |

`python orchestrator.py balance --run RUN` suggests assignments.
`run auto` favors the eligible family furthest below target. Only users adjust mix.

## Start or resume

```powershell
python orchestrator.py start --workspace C:\path\to\workspace --name feature-review --objective "Review the feature" --project my-project
```

Check `python orchestrator.py lead selected`. Pass your actual
`--lead claude|astra|sol|neon|carbon`. Inspect `lead_selection` and runner-up.
Startup may launch a [watcher](coordinator-handoff.md) without assigning workers.

Use absolute external run paths. After generation changes, check
`python orchestrator.py lead status --run <exact-run-directory>` and resume
your exact `coordinator` identity before dispatch. Tasks and ledgers persist.

```powershell
python orchestrator.py start --run <exact-run-directory> --owner astra --session <current-session> --generation <current-generation>
```

- `--dry-run` checks only resume identity and manifest (`ready`/`held`)
  without writes, recall, quotas or provider calls.
- Read guidance and exact-project recall. Use objective or `--query`
  (≤500 characters, checked before creation). Empty results qualify.
  `--memory-depth compact|balanced|deep` caps records at 6/12/24 (balanced default).
  `--no-memory` retains guidance for provider-free reload.
- Atomic `startup-context.md` then `startup-context.json` writes bind UTF-8
  packet hash, guide revision, evidence, identity and policy. Check
  `project_memory.startup_delivery` for 64 KiB receipt trimming. Warnings persist.
  Dispatch checks policy integrity, lead family and worker-guide hash regardless.
- Preparation cannot prove reading. Supply worker guide and authorized
  recall in each native prompt.

### Review and capture

Review results and check separate memory receipts. `native_work: true`
defaults on creation and resume. Use `false` only for hosted-only work.
Native assignments always require reviewed capture with immutable in-run evidence.

```powershell
python orchestrator.py brain capture --run <run-id> --file <reviewed-bundle.json> --owner astra --session <current-session> --generation <current-generation> --reviewer ASTRA --note "Verified the reviewed knowledge against the final evidence."
```

Check `memory_outcome.status`. Separate later updates. For accepted invalid
candidates [replace before retirement](brain.md#recover-an-invalid-native-capture).
Preserve failed evidence without credit and keep replacements active.

### Audit and close

Generate `contribution-audit.json` from reviewed allocations. Each accepted
hosted job needs canonical `work_items[].id`, positive observed worker credit
and one `activity` delegation matching `task_id`, provider, status, tokens and
`actual_models`. Aggregate one worker per contributor. Join observed `model`
names with comma-space or use `unknown`. Exclude native imports from delegations.

```powershell
python orchestrator.py closeout --run <exact-run-directory> --owner astra --session <current-session> --generation <current-generation>
```

- Verify ownership, guide and packet bytes. Match `run_id`, manifest jobs
  or in-run outputs. Unverifiable indexes hold. Limits are 2,000 entries,
  16 MiB indexes and 8 MiB/result.
- Resolve missing/unfinished results, reviews, invalid captures, source
  drift and ledger gaps. Closeout never accepts tasks or restores forgotten memories.
- `provider_family_coverage` requires positive accepted evidence across OpenAI,
  Anthropic, xAI and Google per schema. Copilot follows actual model. Native
  lead credit requires exact-run reviewed capture. Labels, synthetic checks,
  JEV and imports cannot substitute. Report unavailable families and hold.
- Ledger must reproduce audit before `ProjectLibrary` rebuilds the map.
  Recheck entry, ownership and sources. Locks cover supported writers.
  Inspect `closeout.json`. Only success completes `run.json`. Failed revalidation
  restores `in_progress`, preserving evidence and prior completion time.

Optional [OpenWhispr notifications](completion-notifications.md) use
`closeout --final-report final.txt` (full lead report). Off by default.
Only verified closeout triggers delivery. Failures leave success intact.
