---
name: desktop-regression
description: "Traces multi-process Windows desktop regressions across Electron, preload, VS Code, Python sidecars and model selection. Includes isolated test and packaging checks. Not for: routine coding, generic reviews, pure web pages, or OS hook diagnosis (windows-hook-debugging)."
---

# Reproduce a desktop regression

Choose the checks that distinguish the failure. Skip generic planning, debugging and review recipes when the host already provides them.

- Trace one request across the renderer, preload, sender check, main process and actual receiver. Log only safe IDs, timestamps and state. Isolate the first differing boundary with a failing example and a neighboring non-trigger.
- For routing bugs compare the picker, saved identifier, generated command and reported model separately. A family alias can track the current catalog. An explicit model or stored handoff must round-trip exactly. Never dispatch to test an identifier mapping.
- Exercise double activation, stale responses after navigation, close during startup, missing services and retry after failure where relevant. Verify hidden and remounted windows independently. Check origin, frame, payload shape and allowlists at each receiving boundary.
- Native modules must match the runtime under test. On Windows use the installed Electron executable in Node mode for Electron-ABI database tests. Clear ELECTRON_RUN_AS_NODE in a child that needs real Electron APIs. Browser fixtures should use an isolated profile, synthetic data and a blocked network.
- For a reproducible browser symptom, prefer an existing browser test. When a deeper trace is warranted, the chrome-devtools-mcp package includes specialist guides for accessibility, Largest Contentful Paint and memory leaks. Read only the relevant guide from that installation.
- Confirm a targeted failure before editing where practical. Rerun it, nearby tests, then the project's appropriate build and broader suite. Inspect packaged includes, generated assets and skill mirrors. Review the diff against the user's existing changes.
- A test double demonstrates behavior at its boundary. Distinguish command parsing, renderer behavior, live audio and external effects. Preserve active dictation sessions, unsaved forms and unrelated edits.
