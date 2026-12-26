# Dispatcher audit changes

Success sets `status: awaiting_review`, `execution_status: succeeded`
and `review_status: pending`. Named reviewers verify requirements and
explain decisions.

## Task evidence and outputs

- `runs/tasks/<job_id>/record.json` — lifecycle, timestamps, prompt hash/length,
  worker, requested and observed model details, reservation and export.
- `runs/tasks/<job_id>/result.json` — canonical answer, provider response, usage,
  lifecycle and review.
- `workspaces/tasks/<job_id>/` — temporary material when needed.

Claim output before quota in an existing directory. Detect replacement.
Flush temporary files before atomic swaps. Export failures preserve results
and cleanup. Review canonical data only after cleanup.

## Provider boundaries

At audit time, Claude defaulted to `sonnet`/`medium`. Check current configuration.
Use `--claude-model` and `--claude-effort`, verify `modelUsage` and `usage`.
Native safe mode disabled tools, Chrome, remote startup and automatic approvals
with strict MCP. Avoid API-key `--bare`.

Child processes remove Anthropic API/auth/base URL, Bedrock/Vertex/Foundry
switches and Google/xAI keys. Suppress updates without changing parent.
Grok uses official account CLI without tools, subagents or web.
Automatic Gemini was held because plan mode permitted tools. Require current
verified isolation. Ollama stays loopback-only.

## Turn completion and inactivity

Valid progress including Claude reasoning, Gemini steps and updated Copilot
nonblank fragments renews inactivity. Enforce tool/output limits. Ollama uses
socket inactivity. Antigravity disables supervised print timeout, retaining fixed
probe limits. Voice and skill calls wait for completion.

Default windows are 120/450/900/1350 seconds. Gemini Neon gets 30 minutes
of silence at every size. Buffered Grok gets at least 900 seconds. Other
Gemini models and updated Copilot get at least 450 seconds. Omit
`--timeout-seconds` to keep model defaults. Old batches that request 540
seconds of inactivity now get 1800. The saved request still identifies the
original assignment. Check the original job before any retry.
Older bridges retain fixed deadlines.

When checking a quiet turn, compare the effective silence window to the
last valid provider event. The supervisor also saves progress every two
seconds. These file writes help Mission Control detect a stalled supervisor.
They never extend the provider's window. Keep these cases in regression checks.

| Observed sequence | Expected behavior |
| --- | --- |
| Neon handshake, then a valid final answer at 570 s | Accept the answer for review. The old 540 s cutoff is gone. |
| Only supervisor snapshots for 1800 s after the handshake | Report an inactivity timeout. Leave the remote outcome uncertain. |
| Valid progress at 450 s, then a final answer at 1900 s | The silence was 1450 s. Process the answer and allow the usual CLI cleanup. |
| Explicit 90 s inactivity window, valid event at 45 s | Keep waiting at 90 s. The new silence deadline is 135 s. |
| Old local process exited at 540 s with no final response | Check the saved task and remote outcome before any retry. |

See `tests/test_execution_limits.py` for the numeric limits and
`tests/test_worker_execution.py` for shorter local subprocess checks.

Allow five seconds after final validation before cleanup.
Keep answer/error and usage. Stalls request advisory refresh.
Account readings cannot confirm turns.

## Failure and recovery

Ordinary setup, exit, malformed result and export failures settle reservations.
Rate limits add cooldown. Track estimates until fresh readings. Dashboard failures
preserve answers. Record cleanup errors separately.

Timeouts/interruption stop local children where possible. Save PID, termination
evidence and `recovery_required`. Remote or Ollama generation may continue.
Crashes can leave `running` records. Retain reservations pending verified end
and explicit reconciliation. No automatic retry, switch or paid fallback for
uncertain work. Estimates and timeouts cannot cap spending.

## Commands

```powershell
python app/dispatch_worker.py claude --prompt-file brief.txt --output answer.json --task "Review supplied dispatcher code" --size small
python app/dispatch_worker.py review JOB_ID --decision accepted --reviewer Codex --note "Reproduced each reported defect and checked the source evidence."
```

`accepted` and `rejected` require successful unreviewed execution and cleanup.
Reviews cannot settle uncertainty or prove factual correctness.

## Validation

`python -m unittest discover -s tests -p test_dispatch_worker.py -v` covered
24 offline regressions across output ownership, persistence, failures, quota,
review, model evidence, isolation and child cleanup. Verify live routes separately.
