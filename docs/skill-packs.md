# Task skill packs

Open **Workspace → More → Skill packs** (viewer **More → Skill packs**). Choose project and task. An optional run ID is a reference. Sending creates a separate run.

1. **Start manual plan** stays local. **Ask JEV for a suggestion** can bill two calls (pack, then skill). Select manually.
2. Preview up to three skills totaling 24 KiB including headings and paths. Inspect disclosure. Selection changes clear preview and review note.
3. Give reviewer and reason (≥4 words and ≥20 characters). **Review and load** locks choices without sending.
4. **Copy loaded context**, **Copy OpenWhispr request** or **Send once**. Workers receive reviewed text with local paths, excluding referenced files. Recall may incur JEV charges.
5. Review saved answers before acceptance. Record helped/neutral/harmful with evidence separately. Check **Run closeout** and `closeout.json` for [multi-family requirements](startup-and-closeout.md).

## Pick the smallest useful set

Use **Mission Control → Workshop → Task tools** or the updated VS Code extension.

| Spoken command | Filter | When to load instructions |
| --- | --- | --- |
| Clanker open video skills | Video | Build an edit with recorded interactions, sound, animation, captions and export checks. |
| Clanker open Blender skills | 3D | Animate a fresh scene or preserve an existing reference sculpt. |
| Clanker open coding skills | Coding | Diagnose a desktop regression, test an actual browser, or follow a repository-specific process. |

Filters preserve choices. **All** clears filtering. Projects reset plans. URLs retain named filters only. Search optional connectors by name. MCP, local and candidate cards describe [lead options](production-workflows.md), confer no access and stay outside worker context.

Run `python scripts/check_task_packs.py` for scope, size, availability, duplicates and combined production previews. Relay copies must match yet stay project-specific. Review overlap of 85% of the smaller set (≥40 five-word phrases). Never auto-merge.

## How the set is built

[Manifest](../config/skill-packs.json) defines project scope. Catalog checks metadata, hashes, size and availability, including archived sources in place. Manual choices can span packs. JEV shortlists up to 12 available choices per step by word overlap, then ID. Exclude `Not for:` text. Inspect **Decision receipts** and warnings. Reviewers decide.

Preview and execution bind project, task, whole manifest, ordered skills and complete text. Any manifest change can invalidate plans.

## How editors decide independently

Editor discovery is independent. Front-load distinctive tasks in [Codex](https://learn.chatgpt.com/docs/build-skills) metadata. Mirror `.agents/skills/` into `.claude/skills/`. [Claude](https://code.claude.com/docs/en/skills) supports `disable-model-invocation: true`. Follow [portable metadata](https://agentskills.io/specification).

For OpenWhispr run `node scripts/check-skills.mjs`, add one pack reference and check intended and excluded projects with representative previews.

## OpenWhispr

```powershell
python orchestrator.py voice serve --worker codex
```

Manual gateway startup leaves mic and target unchanged. Say `Clanker switch to orchestrator`. Confirm **New request → Orchestrator**. Copy the reviewed request into **Use a reviewed skill plan** and choose **Send reviewed plan**.

```text
use skill plan <32-character plan id>: <the exact reviewed task>
```

Repeated submissions reuse the ID. **Send once** creates a separate job. Use one route. Before isolated dispatch validate scope, exact task and hashes. Review canonical voice results via inbox or `review`. Dashboard acceptance covers dashboard jobs only. Transport tests exclude live speech and Piper.

## Command line and native coding agents

```powershell
python orchestrator.py skills catalog --project openwhispr
python orchestrator.py skills recommend --project openwhispr --task "Investigate a failing test"
```

Add `--jev` only for requested advice. Repeat `--skill` in order. Check preview text and use its `sha256` for CONTEXT_SHA.

```powershell
python orchestrator.py skills preview --project openwhispr --plan PLAN_ID --manifest MANIFEST_SHA --skill desktop-regression
python orchestrator.py skills review --project openwhispr --plan PLAN_ID --manifest MANIFEST_SHA --skill desktop-regression --context CONTEXT_SHA --reviewer "Lead" --note "Read the instructions and checked their fit for this exact task."
python orchestrator.py skills context --project openwhispr --plan PLAN_ID
```

Supply native workers packet `text`, worker guide and authorized recall. The lead keeps operating guidance. Follow [startup](startup-and-closeout.md). Guarded assignments use `--run EXACT_RUN --skill-plan PLAN_ID --no-auto-fallback`.

```powershell
python orchestrator.py skills use --project openwhispr --job JOB_ID
python orchestrator.py skills feedback --project openwhispr --job JOB_ID --rating helped --source SOURCE_SHA --context CONTEXT_SHA --reviewer "Lead" --note "Describe the observed contribution of the supplied procedure."
```

Use returned source and context hashes. Feedback requires finalized acceptance and matching requested context.

## Freshness and recovery

Reselect and review changed instructions. Oversized plans fail intact. Large skills remain accessible natively. Replays reuse existing execution. Inspect interrupted runs, canonical tasks and incomplete feedback before replacement. Closing the dashboard or gateway preserves plans, tasks and memory.
