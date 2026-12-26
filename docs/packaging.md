# Portable Windows release

Download `Agent-Orchestrator-1.01-windows-x64.zip` and `SHA256SUMS.txt` from
Releases. Verify and extract fully to a writable folder. Run **Setup.cmd**.
It creates missing settings only, preserving malformed files for repair.
Python 3.13.15, terminal dependencies, dashboards, launchers and VSIX are bundled.

**Open Brain Dashboard.cmd** and **Open Orchestrator Viewer.cmd** share
one loopback service. Choose **Usage** or run `Orchestrator.cmd --help`.

## Connect OpenWhispr

Check `%USERPROFILE%\Documents\Agent-Orchestrator` for `orchestrator.py` and
`app\workspace_desktop.py`. Check nested ZIP folders too. For other locations
set Windows user `OPENWHISPR_RELAY_ORCHESTRATOR_ROOT` to their directory.
Changes apply next launch. Finish dictation before quitting via tray.

Verify **Workspace → Tasks** and **Memory**. **More** includes
[Skill packs](skill-packs.md) and [Team mix](team-mix.md#where-to-change-it).
Start [voice gateway](skill-packs.md#openwhispr) separately.

## Provider setup

Install and authenticate Codex, Claude Code (npm under AppData) or Grok
(`.grok/bin`). Revalidate readers after updates. For Copilot/Usage monitor,
install `extensions/agent-orchestrator-bots-0.1.1.vsix` through
**Extensions: Install from VSIX**. [Enable bot](vscode-bots.md), select model
and grant access. Toggle checks in **Bot readiness**.

Optional global discovery edits user skills, registry and Codex/Claude
[startup guidance](startup-and-closeout.md) for `start`/`closeout`.
Run only from the chosen installation.

```bat
"Run Python.cmd" scripts\install_global.py
```

`doctor` checks global integrations. `Setup.cmd` and `scripts/check_package.py`
test portable components without models, global installs or browser.

Validate upgrades alongside existing installations. Preserve `runtime/`,
`runs/`, `.orchestration/`, `config/` and historical panel records.
Stop services before replacing files. Review moved paths and register again
if needed. Never share one writable database between copies.

## Build from source

Use Windows x64, Python 3.13, pip and fresh output.

```powershell
python scripts/package_app.py --output dist/release
```

Build verifies [Python digest](https://www.python.org/downloads/release/python-31315/),
uses [isolated paths](https://docs.python.org/3/using/windows.html#the-embeddable-package)
and bundles `requirements.txt` wheels, VSIX, hashes and
[licenses](../THIRD-PARTY-NOTICES.md). Both archives include
`config/skill-packs.json` and Relay triage. Missing external guides warn
in Skill packs. Use `--source-only` for source. Install requirements
and run Setup before use.

## Release verification

Run `python scripts/smoke_package.py PATH_TO_ZIP "dist/smoke with spaces"`.
See [1.01 results](release-1.01.md).

1. Inspect sources and archives for private state, credentials and unexpected files.
2. Verify hashes. Test CMD without system Python on PATH. Confirm FTS5 secure
   delete, imports, subprocesses, bundled `sys.executable` and `__file__`.
3. Rerun with custom settings and compare bytes. Probe two temporary dashboards
   without browsers, checking pages, health, independent ports and IDs.
   Stop only test processes.
4. Record source/extension tests, hashes, smoke results and skips.
   Verify live login, inference, consent and visible UI separately.
