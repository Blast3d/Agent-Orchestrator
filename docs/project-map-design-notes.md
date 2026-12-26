# Project stories visual design

The local contribution view omits private account, model, token and path
details. No network resources or analytics.

## Visual language

Use warm white over navy with stable teal, violet and earth accents.
Center the project. Equal cards and lines distinguish participants without
implying effort. Keep Codex identities separate and label providers.

Rings show reviewed shares by category. Missing values use dashed rings
and `Share not recorded`. Compare at fixed 100%, stripe unassigned portions,
never zero-fill or rescale. Separate usage from finished work.

## Interaction and accessibility

Use buttons, visible focus and announced changes. Tabs support arrows,
Home and End. Close details visibly or with Escape, restoring focus.
Reflow crowded layouts and respect reduced motion. Save escaped SVG locally
or use browser print.

## Implementation boundary

`app/assets/project-map.html` renders Python's dated catalog through DOM text
operations. No arbitrary files, model calls or edits. Grok informed layout,
missing shares and focus. Attempts cannot establish extra drafts or justify
merging identities.
