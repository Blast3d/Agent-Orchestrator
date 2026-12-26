# Original setup guide (historical)

Use [current README](../README.md) for installation and policy. This snapshot
predates shared dashboards. Codex coordinated through `multi-model-orchestrator`.

## Open these

- [Viewer](orchestrator-viewer.md) → **Usage** for holds, allowance and reservations.
- Manual [Qwen](../launchers/Local%20Chat.cmd),
  [Antigravity](../launchers/Gemini%20Chat.cmd) (overage disabled) or
  [SuperGrok](../launchers/Grok%20Chat.cmd) chats consume quota independently
  of guarded assignments.
- [Unload Ollama](../launchers/Unload%20Local%20Models.cmd) or
  [start](../launchers/Start%20Usage%20Monitor.cmd) /
  [stop](../launchers/Stop%20Usage%20Monitor.cmd) monitoring.

## Who does what

Codex built, integrated and checked. Gemini provided research and creative
direction with verified headless response. xAI Grok handled drafting and review.
Anthropic Claude handled narrative/code with verified session and weekly readings.
NotebookLM needed feature allowances for maps/slides/audio.
Local Qwen passed two basic chat/extraction checks. Record actual models
across interfaces.

## Usage protection

Original `CodexModelUsageMonitor` refreshed every five minutes from sign-in.
Check dashboard if Windows hides warnings. `%USERPROFILE%\.codex\orchestrator`
held `policy.json` and state. Strict policy warned at 20%, preserved 10%,
reserved 1/3/8/15 points by size and held stale, unknown, rejected or
insufficient windows. Count shared pools together. Refresh before/after
dispatch and retain finished estimates until newer readings. Checkpoint
long jobs. Estimates cannot guarantee cost.

Readers used Codex account protocol, Antigravity JSON and Grok/Claude terminal
reports. Require dated NotebookLM feature readings.

## Local models and computer responsiveness

RTX 5090, Ryzen 9 9950X3D2, 64 GB RAM. `X:\AI-Models\Ollama` weights,
`X:\AI-Tools\Ollama\v0.33.3` runtime. `codex-chat-light` pinned
`qwen3:4b-instruct-2507-q4_K_M`. At 4K context model used ~3 GB.
GPU peaked 21.2/31.8 GiB, ~10.7 free. Typical cold load ~1.5s,
first initialization slower.

One model/request, four threads, unload after two idle minutes.
8 GiB scheduler allowance cannot guarantee responsiveness. Dictation latency
unmeasured. Unload leaves Gemma llama.cpp separate. No Ollama sign-in
startup or monitor loading.

## Google and Grok setup notes

After [June 18 retirement](https://developers.google.com/gemini-code-assist/docs/deprecations),
Gemini used `agy`. Signed Grok Build 1.0.13 at
`%USERPROFILE%\.grok\bin\grok.exe` returned `grok-4.6-build`. Extraction
and four planted defects passed. Creative draft needed trimming.
Separate [Grok Bot](grok-research.md) external control unverified.
No permanent linking, trial or spending.

Evidence includes `local-model-validation.json`, `antigravity-gemini-validation.json`,
`grok-validation.json`, `guarded-grok-smoke.json`,
`orchestrator-install-validation.json` and adapter tests.
