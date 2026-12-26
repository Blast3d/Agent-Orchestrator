---
name: tool-compatibility
description: "Checks a proposed MCP, model or editor upgrade against this machine's installed version, connector inventory and an isolated compatibility probe. Not for: ordinary research, simple documentation lookups or general coding."
---

# Verify a tool upgrade

Produce one row per proposed change with the upstream source and date, installed version, active host capability, test result and rollback location. Keep unknowns visible.

1. Identify the exact vendor, repository and release channel. Compare the local binary, add-on and package metadata with an official release or pinned revision. Use the vendor documentation for supported settings and the installed command's help for available flags. A repository tip can differ from a stable release.
2. Read only the relevant non-secret settings. Check the executable path, active host, enabled state and any separate service or editor version. Keep API, CLI and extension options distinct. A configured server can be absent from the current session.
3. Verify progressively. Inspect exposed tools, perform a read-only operation, then test a disposable fixture if writes are authorized. Check the saved output independently. For background tools also check clean shutdown and redirected input. Skip billed calls, uploads and live app reloads unless authorized.
4. Prefer an existing native capability when it meets the requirement. If a new dependency would help, name the missing operation, data leaving the machine, write scope, cost and maintenance owner. Keep candidates separate from verified tools.
5. Back up only the affected files for approved changes, preserve unrelated settings and repeat the failing probe after the fix. Report the difference between a locally patched install and an upstream release. Recheck after upgrades.
