# Working rules for briefs, delegation and review

The [task contract](../skills/multi-model-orchestrator/references/task-contract.md), [coordinator guide](../app/assets/orchestration-context.md) and [worker guide](../app/assets/worker-guide.md) implement these principles. This page explains the choices.

## The rules

### 1. Brief the outcome, the reason and the limits

Give the objective, why it matters, constraints, inputs, output and a testable result. A text-only worker gets one turn. Supply exact interfaces and examples before adding process. Specify method only if required.

### 2. Ask what changes the work, and do not wait for the rest

Inspect authorized sources first. Ask only for missing decisions that change the result. Continue independent work. Reuse existing permission and disclose material assumptions.

### 3. Show the pattern and say what to copy

Offer two or three varied examples and name the traits to copy. For independent answers, share only the format.

### 4. Turn corrections into rules that can expire

Record repeatable corrections where the decision occurs, with reason, date and scope. Prefer a failing check. Retire obsolete rules. Keep evidence for rejected work.

### 5. One home per area: a short root and detail on demand

Put durable boundaries in the root. Link domain-specific procedures from there. Load only the relevant area.

### 6. One deliverable per context, with state on disk

Use one context per independent deliverable. Save decisions, outputs, approvals, uncertain jobs and next steps on disk. Resume from verified ownership and source records.

### 7. Fix a pass/fail check before the work, and have someone run it

Define success before dispatch. Prefer executable checks, then inspection against criteria, then judgment. The capable party runs the check. The reviewer verifies evidence, including any stated limitations. Never weaken criteria to satisfy a quota or team target.

### 8. Build skills from observed failures and keep them small

Capture a recurring decision with the smallest instruction that prevents the observed failure. Test that it changes behavior. Use project lessons for individual incidents.

### 9. Split only what is independent

Give coupled changes one owner. Parallelize disjoint files or independent opinions. Have other workers review shared artifacts against the same criteria.

### 10. Unattended work stays inside its brief

Run unattended only with a pass/fail check and explicit limits in current or standing instructions. Prior approval in memory cannot extend scope. Never publish, send, merge, spend or delete beyond it. Lead reports with exceptions.

### 11. Keep taste with the person, without stopping the run

Use examples and corrections early. Choose the strongest supported option, combine complementary work and explain alternatives. Pause for reserved decisions, required clarification or permission.

## How the breakdown's rules were treated

The November 2026 review of [Automance’s video](https://www.youtube.com/watch?v=B2C781PP4q0) supported eight of thirteen points fully and five partly. The local rules refine preflight, autonomy, examples, handoff, parallelism, scheduling, verification and taste. No scheduler was added.

## Where each rule is applied

| Rule | In this application | In skills |
| --- | --- | --- |
| 1 | Task contract (WHY, AVOID, guidance); coordinator guide | `task-brief` |
| 2 | Coordinator guide; worker guide (assumptions) | `task-brief` |
| 3 | Task contract (EXAMPLES); coordinator guide | `task-brief` |
| 4 | Coordinator guide (rejections and corrections) | `project-lessons` |
| 5 | Already in place | Not applied; project layouts already follow it |
| 6 | Already in place (checkpoints); task contract (RETURN) | `task-brief` |
| 7 | Task contract (ACCEPTANCE, RETURN); both guides | `task-brief`, plus the relevant integration check when needed |
| 8 | Not applied here | `lean-skill-authoring` |
| 9 | Coordinator guide | `task-brief` |
| 10 | Recorded here only | `task-brief` |
| 11 | Coordinator guide | `task-brief` |

## In the video but not a rule here

Dictating a brief and moving from asking to delegating to running are personal choices. The quota guard and team mix handle plan capacity.
