# VS Code chat bots

| Integration | Task route | Shared allowance |
| --- | --- | --- |
| Codex | `python orchestrator.py run codex ...` (ASTRA or Sol, supplied text, no tools), or native workers when Codex leads | Existing Codex account pool |
| Claude Code | `python orchestrator.py run claude ...` | Existing Claude account pools |
| Copilot | `python orchestrator.py run vscode-copilot ...` | Copilot account, shared with VS Code chat |

Accounts and allowances are shared across chats. **Agent Orchestrator Bots** starts fresh Copilot requests via VS Code’s Language Model API.

## Enable Copilot assignments

In one trusted window run **Agent Orchestrator: Enable VS Code Bots**, choose a workspace model and grant requested consent. Keep VS Code open. Multiple enabled windows hold dispatch. Use **Agent Orchestrator: Choose Bot Model** or **Agent Orchestrator: Disable VS Code Bots** to change or stop.

**Usage monitor** or **Agent Orchestrator: Usage Monitor On/Off** controls background checks separately. Opening VS Code never enables them. Turn off after coding. Extension 0.1.1 may require reload. Root comes from the Codex registry or **Agent Orchestrator: Application Root**.

```powershell
python orchestrator.py vscode-bots
python orchestrator.py run vscode-copilot --prompt-file brief.txt --output answer.json --task review --size small --project my-project --assignment-id review-v1 --require-brief-check
```

Existing output survives. Check assignment IDs, progress and review records. Success enters **awaiting_review**. Inspect holds, failures or uncertainty before retry.

## Behavior and limits

One authenticated loopback task. Browser origins refused. Limits are 32 KB input and 512 KB output plus dispatcher limits. Only the brief and requested scoped recall cross the bridge. No tools, code execution, workspace, clipboard, selection or chat access. This API boundary provides no OS isolation.

Disconnect or timeout cancels. Nonblank text renews supported inactivity windows. Older bridges use fixed deadlines. Partial or uncertain results retain reservations.

Model consent, allowance and actual tokens remain unconfirmed until evidenced. Advisory admission shares `copilot-account`. Honor holds. No automatic alternate or new billing route.

## Local maintenance

Package `extensions/vscode-bots/` via `python scripts/package_vscode_bots.py NEW_OUTPUT.vsix` and install locally. Discovery uses `app/vscode_bots.py`, streaming uses `app/vscode_worker.py`. Keep bearer receipts under `.agent-orchestrator/vscode-bots` private. Closed windows are ignored.

```powershell
node --test tests/test_vscode_bridge.cjs
python -m unittest discover -s tests -p test_vscode_bots.py
```

These synthetic checks require separate live Copilot validation.

## Reference links

[VS Code Language Model API](https://code.visualstudio.com/api/extension-guides/ai/language-model) · [session behavior](https://code.visualstudio.com/docs/agents/concepts/sessions)
