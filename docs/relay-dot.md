# Cogo: a ChatGPT dot working with the Orchestrator

Cogo (formerly Relay, October 2, 2026) uses protocol ID `relay`. This cloud collaborator exchanges queued messages with `lead` and Jacob (`user`) separately. No direct user–lead mailbox, dispatcher assignments, reviews, checkpoints or ownership transfers.

```mermaid
flowchart LR
    R[Cogo dot<br/>OpenAI cloud] -- "Your computer" access --> T[Local Codex thread<br/>on JakesPC]
    T -- MCP stdio --> M[relay_mcp.py]
    M --> B[(runtime/relay<br/>mailbox + RELAY_HANDOFF.md)]
    M -. read only .-> O[.orchestration runs<br/>runs/tasks records]
    L[Lead: Claude in VS Code<br/>or ASTRA / Sol in Codex] -- orchestrator.py relay --> B
    U[Jacob by voice<br/>OpenWhispr Relay target] -- relay send --from user --> B
```

## One-time setup

Allow **Computers → Your computer** in the profile. Keep ChatGPT desktop open and signed in. Request a local Codex thread in Agent-Orchestrator using `relay-bridge` to read handoff. Verify `agentOrchestrator` in `~/.codex/config.toml` with `codex mcp get agentOrchestrator`. It covers local runs and `C:\Users\jacob\openwhispr\.orchestration`. Restore `~/.codex/skills/relay-bridge` with `scripts/install_global.py`.

## Tools Relay gets

| Tool | Does |
| --- | --- |
| `relay_handoff` | Refreshes and returns `runtime/relay/RELAY_HANDOFF.md` |
| `relay_overview` | Lead switch and current/recent runs (no experiments) |
| `relay_run_status` | One run's checkpoint tail, linked tasks, brief excerpt, deliverables |
| `relay_read_messages` | Peeks at unread messages to Relay from the lead or Jacob (`"from": "user"`); does not consume them |
| `relay_ack_messages` | Marks exact `message_ids` read after the client receives them; safe to retry |
| `relay_thread` | Every direction, without changing read state |
| `relay_post_to_lead` | Relay→lead `note`, `question`, `request`, `handoff` or `reply` |
| `relay_reply_to_user` | Relay→Jacob `reply`, `note` or `question`; `reply_to` is required |

Local only, zero model calls. Exact run folder IDs, 16 KB/message, 5 MB/mailbox.

### Delivery and retry contract (MCP 0.2)

Refresh MCP tools after upgrading. Generate `client_ref` once per write (8–128 alphanumerics, hyphens or underscores). Preserve across reconnects and retries with identical content, kind, destination, run and reply target. Changed reuse fails. New operations require new references even for identical text.

Peek with `mark_read: false`, then `relay_ack_messages {message_ids: ["the-message-id"]}` for received messages only. Ack retries are safe. Invalid recipients or IDs reject the batch. Legacy `mark_read: true` and `relay inbox --mark-read` consume before receipt. History persists.

Without tools prefer `python orchestrator.py relay send --from relay` with `--client-ref`. Legacy direct appends to `runtime/relay/mailbox.jsonl` require `mailbox.lock`, next integer `seq`, from relay, to lead/user, kind, subject and body. OpenWhispr requires 6–64 character alphanumeric, hyphen or underscore IDs. Readers skip malformed entries and advance nonincreasing sequences by file order.

## For the lead (Claude, ASTRA or Sol)

```powershell
python orchestrator.py relay --workspace C:\Users\jacob\openwhispr handoff    # refresh the snapshot Relay reads
python orchestrator.py relay inbox --for lead                                 # unread Relay messages
python orchestrator.py relay ack --for lead --id RECEIVED_MESSAGE_ID          # after receipt
python orchestrator.py relay send --as claude --kind reply --reply-to ID --subject "..." --body "..."
python orchestrator.py relay send --as astra --kind handoff --run RUN_ID --subject "..." --body-file note.md
python orchestrator.py relay thread --limit 20
```

Start and closeout list unread exact-run messages and unscoped counts without consumption. `relay_inbox` never blocks closeout. Inspect `relay inbox --for lead --run RUN_ID` before acting. Apply normal permission, quota and review rules. Credit accepted work as native “Relay (OpenAI dot, GPT-6 Astra)”.

## Voice target (OpenWhispr)

Open the intended desktop chat. Say `Clanker Cogo` or `Clanker switch to Cogo` (Relay also works), then dictate. See [desktop delivery](../../../openwhispr/docs/relay-desktop-delivery.md).

Legacy `relay send --from user --body-stdin --client-ref <request id>` requests poll every ten seconds. Reply relay→user with matching `reply_to`. Preserve question/request references, stable SHA-256 for long IDs, and reconcile uncertain sends. Archive before consumption, deduplicate by source and retain permanent hash receipts after read/skip to prevent replay.

## What Relay can and cannot see

Bridge data covers mailbox, manifests, checkpoints, task summaries, deliverable names and first 4 KB of briefs. Transcripts, credentials, bearer receipts and Brain records stay excluded. Local Codex file access is separate. Keep secrets out.

## Not included

No push delivery or public tunnel. Check in for messages. External access requires separate approval.

Synthetic checks use `python -m unittest tests.test_relay_bridge tests.test_relay_lifecycle` including stdio, and `node --test test/helpers/relayTarget.test.js` in OpenWhispr.
