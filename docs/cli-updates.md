# Worker CLI updates

```powershell
python orchestrator.py updates status            # installed vs last verified, all CLIs
python orchestrator.py updates verify antigravity  # re-verify the Gemini tool boundary
python orchestrator.py updates accept grok --evidence "task 1234... accepted on grok 0.9"
```

`updates status` hashes binaries and checks `--version` offline
(`current`, `updated`, `unverified`, `missing`, `error`).

## Antigravity (Gemini)

`config/antigravity-boundary.json` pins `agy.exe`, Python and handler hashes.
Drift holds dispatch. Gemini, `run auto` and `balance` can reverify once per
changed executable.

Inspect `/hooks` and `/config` locally. Probe legacy/model tools, timeout
and local MCP (restore config exactly). Match each wildcard PreToolUse denial
to logs. Require untouched markers and working MCP counter. Verify timeout
tags, event pairs, timing, effects and command after exit. Publish only full
success. Archive prior proof in `runtime/antigravity-verification/`.

Four synthetic sessions (~150,000 input tokens on 1.5.3) earn no credit.
Disable automatic checks via `"policy":{"auto_verify_cli_updates":false}`
in `config/workers.json`. Fix cached failures before
`python orchestrator.py updates verify antigravity --force`. Retry operational errors
after one hour. Verify overall status.

## Other CLIs

Grok, Claude and Codex rely on launch flags. Review a real updated job before
`updates accept NAME --evidence ...`.

## Manual commands

Always suppress updates with applicable `AGY_CLI_DISABLE_AUTO_UPDATE=true`,
`--no-auto-update` or `DISABLE_AUTOUPDATER=1`. Plain `agy models` upgraded
1.2.16 to 1.5.3 on 2026-11-07.
