# Scoped file tools for workers

Default text workers lack tools. Scoped file operations stay inside disposable detached worktrees. No shell, web, external tools, agents, messaging or scheduling.

## Use it

```powershell
python orchestrator.py run claude --run RUN_DIR --prompt-file brief.md --output answer.json `
  --task "Fix the parser bug" --worktree-from C:\path\to\repo [--worktree-ref main]
python orchestrator.py worktree show JOB_ID
python orchestrator.py worktree apply JOB_ID --check
python orchestrator.py worktree apply JOB_ID [--target C:\path\to\repo]
```

After admission create the worktree. Collect `runs/tasks/JOB_ID/scoped/worker.patch` and `collect.json` before cleanup. Review first. Apply stages (`git apply --index`) without committing. Test and record review.

## Route status

Require current `config/scoped-proofs/<worker>.json` matching executable, Python and module fingerprints before admission.

| Worker | How the file tools are provided | Status |
|---|---|---|
| Claude | Built-in Read/Write/Edit/Glob/Grep under `--restricted`, `--safe-mode`, `--strict-mcp-config`, `--permission-prompts none`; cwd is the worktree | Verified |
| Grok | Our MCP server (`app/scoped_files_mcp.py`) as the only server, reached through Grok's `search_tool`/`use_tool`; built-ins removed | Verified |
| Gemini (agy) | AGY's own file tools behind a path-checking pre-tool hook (`app/antigravity_scoped_tools.py`); everything else denied | Verified |
| Codex | Codex 0.164 offers MCP tools only through its code-mode JavaScript host, which would run model-written code | Held |
| VS Code Copilot, local chat | Need a Python tool loop over the same tools | Not built |

Revalidate with `python app/scoped_validation.py claude|grok|gemini`. One synthetic call requires nine passes. Evidence under `runtime/scoped-validation/` receives no credit.

## Path policy

`app/scoped_files.py` bounds operations. Reject traversal, alternate drives/streams, UNC/device paths, short names, trailing spaces/dots and links/reparse points. Atomic UTF-8 writes only. No delete/rename or `.git` access.

Read-only anywhere: `.agents .claude .codex .grok .gemini .cursor .vscode .idea .github .mcp.json .gitmodules .gitattributes AGENTS.md CLAUDE.md CLAUDE.local.md GEMINI.md .cursorrules .windsurfrules`. Claude relies on `--restricted`. Apply rejects protected paths, altered patches or unexpected paths.

## Git hardening

`app/worker_worktree.py` strips `GIT_*`, disables hooks, fsmonitor, maintenance and network transports, rejects symlinks/submodules and uses base `--attr-source`. Fixed-prefix raw patches disable renames. Divergence fails without `--3way`.

## Known limits

Path checks race changes. Base/user filters still run. Grok loads user skills and `~/.claude` hooks. Changed hook digests hold dispatch. Ignored files stay excluded. Regex searches rely on deadlines.
