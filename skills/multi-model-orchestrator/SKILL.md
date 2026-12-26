---
name: multi-model-orchestrator
description: "Coordinate multiple LLMs, coding agents, and creative tools on substantial projects: split bounded tasks, route approved context, integrate outputs, review claims, and package verified deliverables. Use for multi-model orchestration or large projects with useful independent research, implementation, design, or review work. Not for: routine questions, ordinary Git operations, or manual takeover of an existing run."
---

# Multi-Model Orchestrator

## Automatic startup switch

Routine questions, Git pulls, merges, commits, pushes and other small tasks stay
with the current agent unless the user explicitly requests orchestration.
If the user requests direct work, skip startup and delegation. Otherwise, before automatically starting substantial work, run
`python "C:\Users\jacob\Documents\Agent-Orchestrator\orchestrator.py" automatic status`.
The persistent **Automatic orchestration** switch defaults **Off**. If `enabled`
is false, unreadable or unavailable, work directly: do not create a run, dispatch
workers or perform orchestration bookkeeping. User-requested manual runs remain
available with the switch Off. Automatic startups use `start --automatic` to
recheck the switch; a `disabled` result means continue directly. Explicit manual
startups omit `--automatic`. Turning the switch Off does not cancel existing runs
or change their ownership, provider permissions or closeout requirements.

The remaining instructions apply when an orchestration run is actually requested
or an eligible automatic startup is enabled.

Turn several tools' contributions into one coherent deliverable. The user's
lead-orchestrator switch selects who leads new runs: Claude (Opus 5.5,
`claude-opus-5-5`), ASTRA (Codex `gpt-6.3-astra`, the default), Sol (Codex
`gpt-6.2-sol`), Neon (`gemini-4-neon-xhigh`) or Carbon (`gemini-4-carbon-high`).
Check it with `python orchestrator.py lead selected`. Start a run
with `--lead` set to your own identity. The runner-up takes over when the lead
reaches 5% remaining. Saving `lead checkpoint` checks the allowance and launches
the runner-up when eligible. Claude hands back to the last selected Codex or Google lead.
ASTRA and Sol share one Codex allowance. Fable is paused until
further notice (user instruction, 2026-09-11); honor the current model policy in
`config/workers.json`. The legacy `fable` owner key is the Claude slot, not a model selection. Read [coordinator-handoff.md](references/coordinator-handoff.md).
Only the owner/session recorded in the run's coordinator.json may coordinate.
A worker assignment does not transfer leadership. Workers return to the current
lead. After a low-usage transfer, the outgoing lead remains a worker on bounded
assignments from the new lead while its provider permits work. At exhaustion it
pauses until allowance returns, still as a worker. Check `lead role` with the actual
session identity; quota reset never restores leadership. References to Codex's
coordination duties below apply to the recorded lead. The skill is reusable across
repositories and creative projects; no particular provider, editor, or model is
required. Availability across projects does not mean every request needs a team.

## Use the current capabilities

For active runs, read [operating procedures](references/operating-procedures.md) and the application's startup and closeout guide before assignments. Preserve ownership, accepted cross-family work, the saved team mix and authorization. A catalog is a set of choices. Load only the instructions for a concrete gap. Use the model's native reasoning, audiovisual review and code edits when available. A skill never enables a server or gives a text-only worker tools.

- For exact model options and efforts consult the live picker and worker_models.py. Family names follow current defaults. Saved model IDs must remain exact.
- For screen films use video-production. Use blender-animation for scene motion and blender-reference-sculpt for measured likeness. For desktop integration failures use desktop-regression. Check the host's actual tools before committing to a route.
- Compare provider and tool output against accepted evidence. Keep user-facing completion concise. State limitations when the real device, file, surface or service was not exercised.
