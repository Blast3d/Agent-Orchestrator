# Team mix: participation sliders and model tiers

Schema 3 targets accepted contribution weight, including the lead. Shares total 100% (5–85% each). Moving one redistributes the difference proportionally above the 5% floor. Default tolerance is ±10 points.

Presets in OpenAI/Anthropic/xAI/Google order are `balanced` 25/25/25/25, `code` 30/40/15/15, `visual` 40/20/15/25 and `research` 25/20/20/35.

## Where to change it

Choose **Workspace → More → Team mix**, **Dashboards → Team mix** in the visualizer, or **More → Team mix** or **Run settings** in the viewer. Select **New runs** or **Project run → Selected run**. Adjust sliders, tolerance or tiers. Save the intended scope and verify. **Lead for new runs** is separate.

### Command line

```powershell
python orchestrator.py mix show                       # default for new runs
python orchestrator.py mix set --preset code
python orchestrator.py mix set --family claude --value 40     # rebalances the rest
python orchestrator.py mix set --shares OpenAI=30,Anthropic=40,xAI=15,Google=15 --tolerance 15
python orchestrator.py mix set --tier Anthropic=economy --tier xAI=balanced
python orchestrator.py mix show --run RUN_DIR         # one run
python orchestrator.py mix set --run RUN_DIR --preset visual
python orchestrator.py mix runs --json                # runs the visualizer can retune
```

Startup copies `runtime/team-mix.json` to `RUN_DIR/team-mix.json`, optionally applying [adaptive routing](adaptive-routing.md). Default changes affect future runs. Only the user can retune an unfinished run. History keeps startup and up to 200 entries with source.

## What closeout checks

Each non-lead family needs accepted hosted work. All shares must meet tolerance. Reviewed native capture proves lead work. Unverified weight stays in the denominator. Concurrent retuning holds closeout.

Plan with `orchestrator.py team`. Refresh the ledger and audit. `orchestrator.py balance --run RUN` and `run auto` prioritize missing families then largest shortfall, using matching preview and audit evidence or provisional counts. Inspect `provider_family_coverage`, `participation.targets`, `actual`, `deltas`, `within` and `unverified_pct`.

Schema 2 balances task counts. Schema 1 requires two families.

## Model tiers

**Worker model** and **Effort** pin choices through adaptive routing. Editing preset effort fixes the model. Gemini encodes effort in its ID. Unavailable choices stay visible but blocked. Check `python orchestrator.py mix show --json` for `model_choices`. Refresh Codex via `codex debug models`. Example pin: `mix set --tier OpenAI=gpt-6_3-astra-medium`.

| Worker | Best | Balanced | Economy |
| --- | --- | --- | --- |
| codex | GPT-6.3-Astra, ultra | GPT-6.2-Sol, medium | GPT-6.2-Sol, low |
| claude | Opus 5.5, max | Sonnet, medium | Haiku, low |
| grok | grok-4.6, high | grok-4.6, low | grok-4.6, low |
| gemini | gemini-4-neon-xhigh | gemini-4-carbon-high | gemini-3.8-flash-high |

Inspect `orchestrator.py tiers`. Precedence runs from `--tier` through explicit model/effort (`--claude-model`, `--codex-model`), run mix, default mix and Best. Paused or unverified models hold before reservation. Overrides in `config/workers.json` → `model_tiers` must satisfy route proofs and `verified_models`. [Google leads](antigravity-leads.md) share one slider.
