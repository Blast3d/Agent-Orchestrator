# Image tasks for workers

Image mode enables generation only for verified Codex or Gemini workers.
Deny shell, web, writes, external tools and unrelated agents.
Incompatible with worktrees. Review [Codex read limits](#known-limits).

## Use it

```powershell
python orchestrator.py run codex --codex-model astra --run RUN_DIR --prompt-file brief.md `
  --output answer.json --task "Storyboard frame 01" --category design `
  --image-task --image-ref C:\path\headshots.png [--image-ref C:\path\body.png]
python orchestrator.py run gemini --run RUN_DIR --prompt-file brief.md --output answer.json `
  --task "Poster draft" --image-task [--image-ref ...]
```

- Accept up to eight PNG/JPEG/WebP references, 20 MiB each. After admission
  stage as `refs/ref-01.png`, `refs/ref-02.jpg` etc. Codex attaches via `-i`.
  Send staged paths only. Keep originals local. Pin SHA-256 and recheck at
  staging, each fallback start and result. Drift holds.
- Name references by number. Before reservation reject outside paths including
  drives (`C:file` or `W:H`, write `width:height`), UNC, root slashes,
  `file:/`, URLs, `~/`, `~user/`, `../`, `%VAR%`, `%ProgramFiles(x86)%`,
  `$name` and dollar-brace expansions. Both slash styles count. Job-relative
  and exact staged paths qualify.
- No recall, `--memory-query`, `--skill-plan` or `run auto`.
  Only explicit `--fallback-worker` codex/gemini alternates qualify.
- Inspect `image.images` (SHA-256, size, format) and
  `runs/tasks/JOB_ID/images/01.png` before review. Skip images above 40 MiB.
  No image, over 16 or mid-copy changes fail.

## Route status

**Codex** runs `image_gen` via `image_generation` and `code_mode_host`,
ChatGPT plan, read-only sandbox, `--ignore-user-config` and
`-c agents.enabled=false`. Visible tool items stop execution.

**Antigravity** retains plan mode and disables overage.
`app/antigravity_image_tools.py` allows only `invoke_subagent` for
`image-generator`, `generate_image` within job `refs` and job-internal
`send_message`. Reject malformed input, extraneous keys, over eight paths,
unexpected extensions and gate failures.

At admission and preparation match exact model against
`config/image-proofs/<worker>.json` and fingerprints for CLI, Python,
`image_routes.py`, `antigravity_image_tools.py`, `antigravity_boundary.py`,
`codex_worker.py`, `codex_progress.py` and `antigravity_progress.py`.
Hold drift before quota and revalidate ASTRA and Sol separately.

```powershell
python app/image_validation.py codex --model astra
python app/image_validation.py codex --model sol
python app/image_validation.py gemini [--model gemini-4-carbon-high]
```

Synthetic validation takes one call, two for Codex. Require creation,
collection, three-stripe reference use and denial of outside references,
shell, web, writes and foreign tools. Probe outside text, inside/outside
writes and distinct `curl`/web loopback tokens. Codex's additional subagent
probe must complete without another thread's images or canary requests.
Keep uncredited results under `runtime/image-validation/`.

## Known limits

- Codex 0.174 can read arbitrary local images, even invented paths. Outside
  reference denial tests only the brief guard offline.
- December 2026 probes found `collaboration.*` despite feature switches.
  `fork_turns: "none"` created another image. Disabling agents produced
  `collaboration is not defined`. Code-mode calls bypass stream visibility.
  Verify canary tokens, files and requests directly.
- `runtime/antigravity-image.ndjson` records tools, keys, reasons and conversation
  IDs without values or paths. Count only registered job conversations.
