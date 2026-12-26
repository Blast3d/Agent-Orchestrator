# OpenWhispr voice gateway (opt-in migration path)

Start manually. The gateway handles guarded dispatch, quota, Brain recall and stable voice assignments under `openwhispr`. Answers remain unreviewed.

```powershell
python orchestrator.py voice serve --worker codex
```

Restart to change worker. `--worker neon` and `--worker carbon` pin [Antigravity models](antigravity-leads.md) including clarifications. `gemini` follows the Google tier.

Say `Clanker switch to orchestrator`, then dictate. Next ordinary dictation answers one pending question. `Clanker answer question` repeats it. Two active requests maximum. The inbox retains questions and finals until read or skipped. Restart recovery is silent. Failure never falls through to a window or contact.

## Contract

Loopback `127.0.0.1` only. Every route requires `Authorization: Bearer <token>` from per-start `%LOCALAPPDATA%\Agent-Orchestrator\voice-gateway.json` and rejects browser `Origin`.

- `POST /v1/requests` accepts `{schema_version:1, request_id, text, project_id}`. Replays are idempotent. Changed content returns 409.
- `GET /v1/requests/{id}` returns status. Append `/events?after=N` for ordered accepted, started, question, answered, final, failed and outcome_unknown events.
- `POST /v1/requests/{id}/answers` accepts idempotent `{question_id,text}`.

Optional reviewed `skill_plan_id` uses `use skill plan <id>: <exact reviewed task>` or `submit(text, requestId, { skillPlanId })`. Check scope, task and hashes before acceptance and dispatch. Start isolated hosted runs with `--skill-plan` and `--no-auto-fallback`. [Skill packs](skill-packs.md) cover review.

Restart marks interrupted jobs `outcome_unknown`. Inspect sibling `voice-jobs.sqlite`, canonical tasks and provider state before reissuing.

## Current boundary and migration

Stop `voice serve` and say `Clanker switch to codex` to revert. Existing direct routes, watchers and archives persist. Migrate one opt-in adapter at a time after supervised targeting, question, readback, interruption and failure checks. Synthetic tests cannot verify live devices, providers or UI.
