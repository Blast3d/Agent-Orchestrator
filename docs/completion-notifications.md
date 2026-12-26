# Completion calls and questions through OpenWhispr

Off by default. Activate Away and configure the approved recipient through
OpenWhispr's authenticated `PUT /v1/completion-notifications/settings`.

```json
{"mode":"call","trigger":"project","contactAlias":"<approved-recipient-alias>"}
```

OpenWhispr handles Discord, greeting, availability, Piper and delivery.
`Clanker busy` or `Clanker message only` selects messages.
`trigger: "project"` keeps ordinary turns in the inbox. `trigger: "turn"`
risks duplicate calls.

## Enable and inspect

```powershell
python orchestrator.py notifications enable
python orchestrator.py notifications status
python orchestrator.py notifications disable
```

Enabling persists without replay or services. Preserve `%LOCALAPPDATA%\Agent-Orchestrator\completion-notifications.sqlite`
(settings, IDs, hashes, types and outcomes without contacts, tokens or reports)
and OpenWhispr's private full-content history.

## Finish a project

Save the complete lead answer including limitations as UTF-8.

```powershell
python orchestrator.py closeout --run <exact-run-directory> --owner astra --session <current-session> --generation <current-generation> --final-report final.txt
```

Verify ownership, accepted work, memory receipts, audit and map first.
Held runs never notify. Delivery failure leaves success intact.
Inspect `completion_notification` and `notifications status`.
Explicit results repeat checks.

```powershell
python orchestrator.py notifications notify result --run <exact-run-directory> --owner astra --session <current-session> --generation <current-generation> --text-file final.txt
```

Omitting `--final-report` skips automatic delivery. Worker answers, partials
and tools never trigger it. `orchestrator:<run-id>:final` deduplicates
identical reports and rejects changed content, title or type.

## Ask a question

Current lead only, during planning or progress. Choose a stable unique ID
per question.

```powershell
python orchestrator.py notifications notify question --run <exact-run-directory> --owner astra --session <current-session> --generation <current-generation> --question-id drawing-choice-1 --text-file question.txt
```

Questions always use messages. Changed content needs new IDs.
Replies never resume runs automatically.

## Delivery boundaries

- `~/.openwhispr/cli-bridge.json` or `OPENWHISPR_CLI_BRIDGE_FILE` supplies
  version/port/token only. Literal `127.0.0.1` ports 8200–8219, no proxy or redirect.
- Commit attempt before one authenticated POST. `accepted` proves durable
  admission only. Verify Discord delivery, audibility and recognition live.
- Interruptions, timeouts, invalid receipts, inactive service and uncertainty
  stay held. Inspect both histories before recovery. Never erase history,
  invent replacement IDs or expect re-enabling to retry.
- Stop at 1,000 identities. Preserve full Markdown, links and line endings
  within 100,000 UTF-16 units.

## Rollback

Run `python orchestrator.py notifications disable` and omit `--final-report`.
Keep the ledger. OpenWhispr controls admitted deliveries. Closeout remains available.
