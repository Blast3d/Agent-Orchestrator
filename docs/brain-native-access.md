# Brain access for native agents

Include approved recall in native prompts. Named reviewers activate memory.

## Read-only search server

`app/brain_mcp.py` offers `brain_projects` counts, `brain_search` scoped
recall (logs hash/IDs) and `brain_get` current reviewed text/links.
Authorize `--project` disclosures to agent providers. `--allow-jev` enables
paid OpenRouter ranking.

Claude Code registration

```powershell
claude mcp add --scope user brain -- python "C:\Users\jacob\Documents\Agent-Orchestrator\app\brain_mcp.py" --project openwhispr --project agent-orchestrator
```

Codex `~/.codex/config.toml`

```toml
[mcp_servers.brain]
command = "python"
args = ["C:\\Users\\jacob\\Documents\\Agent-Orchestrator\\app\\brain_mcp.py", "--project", "openwhispr", "--project", "agent-orchestrator"]
```

## Session inbox

`app/brain_session_inbox.py` summarizes activity under
`runtime/brain/session-inbox/` (200 pending outside recall). It redacts
obvious secrets like `password=` and flags removed blanket claims.
Scope uses `.orchestration/project.json` or known Git root.

Skip codes include `non_interactive` (SDK/print/`codex exec`), `no_requests`,
`no_activity`, `too_short` (<30s unchanged), `smoke_test` (`echo`, `git status`,
`--version`), `setup_failure`, `unknown_project`, `rejected_before`,
`already_reviewed`.

### Capture

Merge `SessionEnd` into hooks in `~/.claude/settings.json`.

```json
"SessionEnd": [{"hooks": [{"type": "command", "timeout": 30,
  "command": "python C:/Users/jacob/Documents/Agent-Orchestrator/app/brain_session_inbox.py hook"}]}]
```

Hook reads stdin, exits 0 and logs `runtime/brain/session-inbox/recent-captures.json`.
Missing events skip capture. Repeat idle Codex scans safely.

```powershell
python orchestrator.py brain inbox scan-codex --hours 24
```

### Review

```powershell
python orchestrator.py brain inbox list
python orchestrator.py brain inbox show CANDIDATE_ID
python orchestrator.py brain inbox accept CANDIDATE_ID --reviewer Jacob --note "Checked the summary against the diff and tests."
python orchestrator.py brain inbox reject CANDIDATE_ID --reviewer Jacob --reason "One-off chat, nothing durable."
```

Adjust `--project`/`--title` before approval. Episodes cite agent/session/reviewer.
For mixed sessions, supply a verified `--title` and an `--episode` JSON object
containing only `problem`, `action` and `outcome`. Only those reviewed details
enter recall. The original candidate remains available for review.
Rejection deletes candidates and suppresses repeats.
