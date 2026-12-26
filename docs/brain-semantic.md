# Optional semantic retrieval

Keywords and relationships work independently. Before transmitting approved
memories, authorize an OpenAI-compatible embedding endpoint, exact projects,
model and API charges separately from chat subscriptions.

Copy [example](brain-semantic.example.json) to `runtime/brain/semantic-config.json`.
Replace placeholders, supply the key only via the named process environment
variable and set `enabled` to `true`. Require HTTPS without redirects, embedded
credentials, queries or fragments. Response model must match exactly.
Network timeout defaults to two seconds, maximum five. DNS may take longer.
Failures never retry automatically.

**Indexing** is manual. Each batch sends up to 100 current records (1 MiB total,
32 KiB each) including title, content, tags and episode. Source files stay local.
Scan up to 1,000 rows, skip current embeddings and repeat for more batches.
Reserve storage first. Validate proofs before sending and saving. Release
the Brain lock during network calls.

SQLite stores scoped IDs, configuration/model, content fingerprints and
normalized vectors without duplicating plaintext. Treat vectors as sensitive.
Forget removes them. Reindex after configuration changes.

**Retrieval** checks 1,000 scoped rows and 128 distinct task sources across
stages, flagging incomplete scans. No usable index means no embedding request.
Otherwise send only the query once. Recheck sources, scope, dates and fingerprints
before returning up to 60 candidates. Calibrate cosine threshold (default 0.65).

Fuse validated keyword/vector ranks via `1 / (60 + rank)` per list before graph
expansion. Preserve both signals and prioritize complete matches including paths.
Without vectors keep keyword order. Skip oversized records without stripping
provenance, report `context_omitted_ids` and continue until delivery limit.

Telemetry includes safe errors, attempts, model, known tokens, elapsed time,
fusion method/constant, list sizes, overlap and ranks. Never expose keys,
provider errors or guessed costs. Ranks measure order only.

Run `python benchmarks/brain_hybrid.py --output output/brain-hybrid.json`
for four offline cases. See [October audit](orchestrator-audit-2026-10-14.md).
Mocked checks cover isolation, integrity, empty indexes, failures and accounting.
Measure answer quality, lookup time, supplied tokens and completion on isolated
runs before enabling.
