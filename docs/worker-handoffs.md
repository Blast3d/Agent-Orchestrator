# How a Team of AI Workers Shares a Project

The [lead](coordinator-handoff.md) assigns by [team mix](team-mix.md), checks results and integrates accepted work. Each attempt has quota checks and a deadline.

First dispatch freezes the brief, worker order and model selectors. Reuse project and assignment IDs to replay saved settings despite changed defaults. Explicit model changes require revision. Enforce pauses and hold unsupported models. Check actual versions behind aliases.

Confirmed limits allow checked replacements. Save partial text. For uncertain completion, retain the job and reservation pending inspection. Never retry automatically.

Contribution estimates measure accepted work only.

```mermaid
flowchart TD
    A[Brief] --> B[Assign to worker]
    B --> C[Create the work]
    C --> D[Review]
    D --> E[Finish and combine]
    C -->|Confirmed allowance limit| F[Checked replacement worker]
    F --> C
```
