# Antigravity leads and helper teams

Save Neon/Carbon under **Lead for new runs** (OpenWhispr **Mission Control →
Run controls → Settings**). **Team mix** selects workers.

| Gemini ID | Role |
|---|---|
| `gemini-4-neon-xhigh` | Lead/Best |
| `gemini-4-carbon-high` | Lead/Balanced |
| `gemini-3.8-flash-high` | Economy |

Signed-in CLI checks catalog, disables overage and requires verified text-worker
permissions per build/model. Reject conflicting reports. Compare reported,
metered and configured IDs.

```powershell
python orchestrator.py lead selected
python orchestrator.py lead select carbon
python orchestrator.py antigravity --run $runPath
python orchestrator.py updates verify antigravity --model gemini-4-carbon-high
```

**Open Antigravity lead** starts the recorded watcher even if launch holds.
Google and Claude exchange leadership via pinned claim/resume. External runs
get app access. [Credit needs reviewed evidence and ledger](startup-and-closeout.md).

## Connect either workspace

Check `openwhispr-orchestrator` in `/mcp` or **Customizations → Installed →
MCP Servers**. User `~/.gemini/config/mcp_config.json`, project
`.agents/mcp_config.json`. Guarded profiles stay isolated.

```powershell
python orchestrator.py antigravity --install-mcp .
python orchestrator.py antigravity --install-mcp "$env:USERPROFILE/openwhispr"
```

Check connectivity, tiers or authenticated notes by ID. Run
`python orchestrator.py voice serve --worker neon` or `--worker carbon`.
Say “command switch to orchestrator” to send text.

## Assign a team to a large task

Lead verifies authorization including parent. Save UTF-8
`RUN/helper-plans/design-review.json` matching `lead status`.

```json
{
  "id": "design-review",
  "size": "large",
  "coordinator": {"owner": "neon", "session": "example-session", "generation": 3},
  "parent": "gemini",
  "brief": "Review the supplied public example and combine independent checks.",
  "selected_children": ["math", "wording"],
  "children": [
    {"id": "math", "worker": "gemini", "task": "Check the arithmetic", "brief": "For a sample of 12 at 25 percent, compute the count."},
    {"id": "wording", "worker": "claude", "task": "Check the wording", "brief": "Review this public caption for ambiguity: One quarter of the 12 samples passed."}
  ]
}
```

Call `orchestrator_helper_team` with run ID and `plan_id`, poll
`orchestrator_helper_status` or run

```powershell
python orchestrator.py helpers --run $runPath --plan (Join-Path $runPath 'helper-plans/design-review.json')
```

List 1–12 children and ordered unique `selected_children` IDs (`[]` parent only).
Invalid selection holds. Parent synthesizes selected answers. Each Best stage
has its own ID, quota and receipt. Review Tasks and
`RUN/helper-teams/design-review/team-result.json`. Repeats reuse jobs.
Inspect interruptions first. New selection, brief or identity requires new ID.
