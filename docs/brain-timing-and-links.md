# Brain timing, bot delivery, and linked projects

## When a bot receives memory

1. Read startup guidance and scoped recall. Include approved excerpts in native
   assignments. Independent chats skip lookup.
2. Validate hosted brief, run, project, profile and policy. Reuse skips inference
   and recall.
3. Search FTS5 keywords and aliases, current relationships and optional
   embeddings (unconfigured September 26). Verify scope, review, dates and
   sources. Jev ranks only local candidates under the task profile.
4. Fit evidence without trimming guide or task. Recheck memories and originals
   after quota/setup. Drift holds dispatch with a freshness receipt. No automatic
   Jev retry.
5. Canonical evidence retains supplied text. New saves and Forget cannot
   change sent prompts. Accepted reviews usually save one outcome with
   available usage, independent of memories supplied.

```mermaid
flowchart LR
 A[Task + project + profile] --> B[Local keyword / optional graph / configured semantic candidates]
 B --> C[Current source checks]
 C --> D[Jev bounded scoring or validated cache]
 D --> E[Recheck sources and pack evidence]
 E --> F[Quota and setup]
 F --> G[Final freshness check]
 G --> H[Bot input snapshot]
 H --> I[Lead review]
 I --> J[Outcome + measured performance memory]
 J --> B
```

## More memories and more bots

| Depth/size | Jev ceiling | Delivered | Characters |
|---|---:|---:|---:|
| Compact, tiny/small | 16 | 6 | 8,000 |
| Balanced, medium | 48 | 12 | 16,000 |
| Deep, large | 100 | 24 | 32,000 |

Delivery depends on source and transport limits. Prioritize precise queries,
aliases, current links and feedback.

Calls overlap. Release the shared Brain lock during provider requests.
Jev allows three concurrent requests per lookup, four app-wide by default.
`saturated` keeps local order. Team sizing is advisory. Attempts share a
daily limit per root. Concurrent misses can duplicate calls. Revalidate cache
hits locally. Socket timeouts cannot bound entire lookups.

## What the clocks mean

- **Run** spans start to completion/checkpoint. **Worker wall** includes
  recall, setup, quota, execution and cleanup. Summed workers may exceed elapsed.
- **Provider execution** uses monotonic timing or labeled legacy timestamps.
  Default windows from execution are 120/450/900/1350 seconds, override
  30–1,800. Local timeout leaves remote outcome uncertain.
- **Recall preparation** includes more than lookup. Jev measures batch wall time,
  tokens and charges separately. Unknown queue, tokens or costs stay unknown.
  Import timing cannot establish native execution.
- Viewer peak overlap excludes unknown, native and inconsistent intervals.
  Concurrent work alone cannot demonstrate speedup.

## Connect memories by dragging

Check the [review queue](brain.md#find-and-review-connections).
Only approved links appear. Drag green **+** to target or choose
**Connect memory**. Save `supports`, `solves`, `depends_on`, `contradicts`
or `related_to`. Escape cancels.

Choose **Connection project**, select one original and explain relevance.
**Reuse and connect memory** exposes that snapshot to destination recall and
configured providers. Other source records remain private. References retain
identity and support local and graph search. Recheck originals before recall,
export, Jev and delivery.

References cannot chain. Forgetting originals clears dependent copies/indexes.
Supersession expires references and signals destinations. Expiry or drift
excludes old evidence on read. Review replacements explicitly.
Deleting a reference preserves the original. Map titles and edges can lag
source edits. Open full evidence separately.

## Audit findings and next development priorities

September 26 snapshot — 307 records in 26 projects (256 active including
113 production, 43 superseded, eight forgotten). Verified 277 task proofs,
22 user hashes, 256 FTS entries and 86 relationships structurally.

Fixed post-quota drift, clock jumps, Unicode index overflow and validation counts.
Canonical results retain text, indexes hashes. Next proposals included merging
identical lookups, measuring lock waits, bounding recall latency with fallback
and testing vocabulary/ranking via `brain eval`. Measure retrieval, scoring,
delivery and usefulness separately.
