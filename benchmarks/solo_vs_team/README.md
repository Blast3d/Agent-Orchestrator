# Solo versus mixed-provider audit pilot

Use [isolated children](../ISOLATED_EXPERIMENTS.md) under a fresh parent. **Experiment runs** separates normal and edge checks. Keep historical combined pilots immutable and `report.py` for their export.

Eight attempts cover two workloads × solo/team × two repetitions. OpenAI (`gpt-6-astra`) implements, receives public feedback and revises once. Solo self-audits. Teams add independent reviews.

| Workload | Auditors | Effort |
| --- | --- | --- |
| Usage aggregation | Claude Opus | Low |
| Dependency/budget scheduler | Claude Opus and Grok in parallel | Medium except Grok low |

Match prompts, source, contracts and feedback access. Record observed identities separately. Extra calls, prompts and transport costs prevent equal-compute comparisons.

## Fixed evaluation

Freeze defective `fixtures/`, `contracts/` and `grader.py` hashes before inference. Keep hidden checks, references and other answers private. Check behavior, invalid inputs, mutation, cycles, deterministic order and seeded DAGs. Cases are correlated.

Disable recall. Use fresh ephemeral read-only Codex with execution, delegation, browsing, app, plugin and memory features disabled. Verify no recorded tools. Guarded text audits disable automatic fallback. Grade only trusted synthetic output. Deadlines and import/builtin limits provide no OS isolation.

## Reuse

Run offline checks.

```powershell
python benchmarks/solo_vs_team/grader.py --task small --self-test
python benchmarks/solo_vs_team/grader.py --task medium --self-test
python benchmarks/solo_vs_team/grader.py --task medium --candidate PATH_TO_COPY.py
```

For authorized live calls with normal quota checks, start a new `orchestration-benchmark` run with `--no-memory`.

```powershell
python benchmarks/solo_vs_team/run_pilot.py --run .orchestration/EXACT_RUN_ID
```

Use `--only small-solo-r1` for one attempt. Reuse successes. Reconcile held, running or uncertain calls. Preserve receipts. Controller checkpoints and reloads guidance before dispatch. Lead reviews, captures native work and verifies contributions and closeout.

## Measurements

- Require every final check. Record initial and final counts and regressions.
- Time initial call + longest audit + revision including admission and startup. Exclude grading, checkpoints and setup pauses. Save raw wall time separately. Exclude interrupted attempts from wall-time comparisons.
- Claude input combines fresh, cache creation and reads. OpenAI already includes cached input. Reconcile xAI input with total minus output, accounting for separate cache. Never double-count reasoning. Tokenizers differ. Inconsistencies remain unknown.
- Record official pre/post meters by provider and window. Shared activity confounds readings. Separate reservations, estimates, reported costs and unknown charges. No new billing.
- Count benchmark, trial and linked task storage. Retain source, prompts, answers and measurements.

Perfect results may reflect a ceiling. Two workloads cannot rank providers generally.
