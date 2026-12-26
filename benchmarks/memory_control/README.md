# Brain memory control pilot

Use a fresh authorized parent with [isolated children](../ISOLATED_EXPERIMENTS.md). Compare normal/edge under **Experiment runs**. Preserve historical pilots. Use `report.py` only for combined archives.

Order is `solo-cold`, `team-cold`, `solo-warm`, `team-warm`. Add `--jev-comparison` for `solo-jev-warm`, `team-jev-warm`. Each needs a fresh Brain project. Use Astra/medium solo or split modules across Astra/medium, Opus/medium and Grok/low.

```powershell
python benchmarks/memory_control/run_experiment.py --run EXACT_PARENT --jev-comparison --phase preflight --condition solo-cold
python benchmarks/memory_control/run_experiment.py --run EXACT_PARENT --jev-comparison --phase freeze
python benchmarks/memory_control/run_experiment.py --run EXACT_PARENT --jev-comparison --phase cold
python benchmarks/memory_control/run_experiment.py --run EXACT_PARENT --jev-comparison --phase seed
python benchmarks/memory_control/run_experiment.py --run EXACT_PARENT --jev-comparison --phase ordinary
# Authorize the two JEV project IDs shown by preflight through the guarded config path.
python benchmarks/memory_control/run_experiment.py --run EXACT_PARENT --jev-comparison --phase preflight
python benchmarks/memory_control/run_experiment.py --run EXACT_PARENT --jev-comparison --phase jev
```

Preflight checks source and policy only. Verify owner, accounts and quota separately. Freeze creates children and hashes. `--phase trial --condition NAME` enforces order.

Among trials, authorize only the two Jev children. Preserve other approvals, purposes, confidence and cache. Restore prior projects afterward. Runner checks policy without edits. Enabled `memory_passage_review` affects treatment.

Offline checks cover 280 cases. Grader `--self-test` excludes generated `group` metadata for older JSON, resolving `public fixture drift`.

```powershell
python benchmarks/memory_control/test_jev_comparison.py -v
```

## Controls

- Freeze source, contracts, grader, models, transport and four hashed notes with public facts on navigation, tests, conventions and one prior subproblem before inference. Exclude solutions and hidden data.
- Disable startup/background recall. Finish both cold trials before seeding identical notes per warm project. Only warm contestants retrieve notes. Never share chats, outputs or grades. Defer acceptance and capture until all finish.
- Allow four turns per worker, six bounded list/search/read operations each. Read owned modules before replacement. Allow one public-feedback revision. Controller mediates fixture reads and literal searches. No arbitrary files, shell or network.
- Reconcile uncertain/failed calls. Preserve receipts. Reuse successes only for identical inputs. No paid fallback.

## Measurements and limits

Keep `memory_ids`, `memory_sha256`, `memory_context`, `memory_lookup_ms`, `memory_elapsed_ms`, `memory_trace_id`, `memory_trace_status`, `memory_retrieval`, `memory_receipt` and `memory_execution_requested`. Inspect `memory_retrieval.jev` for candidates, batches, scores, applications, order changes, promotions, latency, requests, cache, tokens and charges. Applied ranking can preserve order.

Compare initial/final correctness, successful/failed operations, turns and provider input/cache/output. Include public tests and integration in elapsed time. Separate longest parallel call from cumulative provider duration. Keep controller usage separate and missing values unknown.

One cold-first run confounds load, cache, tokenizer and history overhead. Avoid native latency or causal claims. Separate retrieval, delivery, claimed use and grades. Verify recall against files.

## Reuse

Copy only `fixture/`. Keep `fixture-spec.json` and `memory-seeds.json` controller-only. Grading runs locally. ASTRA reviews tasks, captures final evidence and verifies contributions and closeout.

```powershell
python benchmarks/memory_control/grader.py --self-test
python benchmarks/memory_control/grader.py --workspace PATH_TO_CANDIDATE --role all
python benchmarks/memory_control/report.py --run EXACT_EXISTING_RUN_DIRECTORY
python benchmarks/memory_control/run_experiment.py --help
```

The September 13 grader omitted allowed `divmod`, falsely failing 26 allocation checks in both initial solo submissions. Afterward all eight snapshots scored 280/280 with that sole correction. Revision timing remains affected. Preserve `review/frozen-grader.py`, feedback and hashes in `review/corrected-grades.json`. Reuse the corrected grader only with fresh runs and projects.
