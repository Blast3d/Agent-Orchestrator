# Isolated experiment conditions

Each design needs a fresh parent and authorized model allowance. Preserve combined pilots.

```powershell
python orchestrator.py start --workspace . --name memory-comparison --objective "Controlled isolated memory comparison" --project memory-comparison --no-memory
python benchmarks/memory_control/run_experiment.py --run ".orchestration/<exact-new-parent-id>" --phase all
```

Start another parent for audits.

```powershell
python benchmarks/solo_vs_team/run_pilot.py --run ".orchestration/<exact-new-parent-id>"
```

`--only small-solo-r1` leaves other attempts planned.

- Parent `experiment.json` links one child per condition/repetition for normal and edge checks. Each `condition.json` lists roles, roster, unique count, requested models, memory and stage. Solo uses OpenAI alone. Teams use three implementers or labeled auditors.
- Isolate Brain projects, workspaces, outputs, summaries and `calls/`. Keep streams local. Inspect dashboard failures. Exclude setup and controller usage. Unknowns stay unknown.
- Finish both cold runs before seeding identical frozen facts under distinct warm IDs. Exclude answers. Disable native memory and delegation. Supply warm recall explicitly.
- The locked `.orchestration/experiment-active.json` lease serializes conditions across processes. Teammates can overlap. Unrelated manual calls remain possible. Preserve leases, evidence and reservations after failure, crash or timeout. Neither PID death nor elapsed time clears uncertainty. Reconcile calls and provider state manually. Repeat only in fresh experiments.

Offline tests use temp workspaces, saved Brain/startup state and synthetic responses and tokens.

```powershell
python -m unittest discover -s benchmarks -p test_experiment_runs.py -v
```
