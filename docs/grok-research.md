# Grok orchestration research

September 7, 2026 research only. No installation, execution, sign-in or
skill changes. User confirmed a free account. Avoid paid access.

## Recommended route

Qualify **Grok Build CLI** with a bounded synthetic task.
Historical interfaces (use verified executable, suppress updates,
avoid `--always-approve`). Model keys or `XAI_API_KEY` can override login.

```powershell
grok login
grok models
grok --no-auto-update -p "Your bounded task" --output-format json --max-turns 2 --no-subagents --no-memory
grok agent stdio
```

[Headless/ACP](https://docs.x.ai/build/cli/headless-scripting) ·
[Controls](https://docs.x.ai/build/cli/reference) ·
[Authentication](https://docs.x.ai/build/enterprise)

## Official Windows installer and verification

[Windows instructions](https://docs.x.ai/build/overview) referenced
`irm https://x.ai/cli/install.ps1 | iex`. Inspected [script](https://x.ai/cli/install.ps1)
as text. Missing `grok-install-reviewed.ps1.txt` snapshot SHA-256
`3a4ee2b1d744252c00827abbdeb2589f6b3dae80e73d88e0a81e08dc0ee747e7`
identifies script only. It executed downloads for completions before
SHA-256 or Authenticode checks. Verify against trusted publisher evidence first.

`%USERPROFILE%\.grok\bin` contains `grok.exe` and `agent.exe`.
Installer uses `.grok\downloads`, `.grok\config.toml` and user PATH.
Overrides include `GROK_BIN_DIR`, `GROK_VERSION` and `-Version`.
Sources were `https://x.ai/cli` and
`https://storage.googleapis.com/grok-build-public-artifacts/cli`.

[Stable](https://x.ai/cli/stable) [1.0.13 x64](https://x.ai/cli/grok-1.0.13-windows-x86_64.exe)
returned HTTP 200, 140,810,568 bytes, modified 2026-08-28 22:45:02 UTC.
CRC32C `V2kpDQ==`, MD5 `b6a/OMwaMCuonIAuSCvn4A==`.
Both sibling SHA-256 paths returned 404. Binary and signature unverified.

## Account and cost caveats

[CLI launch](https://x.ai/news/grok-build-cli) specified SuperGrok or X Premium+.
[Every-plan](https://x.ai/news/grok-build-for-everyone) covered web/mobile.
[API](https://docs.x.ai/developers/quickstart) uses credits and a key.
[FAQ](https://docs.x.ai/grok/faq) left credential coverage unclear.
Verify entitlement, top-ups and costs before inference.

## Grok Bot versus CLI subagents

[Bots](https://docs.x.ai/grok-bot/bots) share cloud files and sessions.
Cursor selects models. No verified public control endpoint.
[Settings](https://docs.x.ai/grok-bot/settings-and-notifications) ·
[Billing](https://cursor.com/help/grok-bot/plans). Paid Cursor/Teams or linked
eligible plans, seven-day trial window, possible on-demand spend.
Account linking is permanent.

[CLI children](https://docs.x.ai/build/features/subagents) use `.grok/agents/`
or `~/.grok/agents/`. `explore`/`plan` lack shell/edit. Personas can share
models. [Skills](https://docs.x.ai/build/features/skills-plugins-marketplaces)
include `~/.agents/skills/` and Claude-compatible guides.

## API and MCP capabilities

[Functions](https://docs.x.ai/developers/tools/function-calling) ·
[Structured output](https://docs.x.ai/developers/model-capabilities/text/structured-outputs) ·
[Research API](https://docs.x.ai/developers/model-capabilities/text/multi-agent).
Beta `grok-4.20-multi-agent` bills tokens/tools across four or sixteen agents.
`https://docs.x.ai/api/mcp` offers [docs search](https://docs.x.ai/developers/docs-mcp).
[Remote MCP](https://docs.x.ai/developers/tools/remote-mcp) exposes tools to Grok.

## Initial capability test

Request five public/synthetic slides and a separate claim audit.
Disable browsing, writes, messaging, publication and delegation.
Check content and format. Record version, returned model, latency and usage.
