# Production workflows

Checked December 12, 2026. Open **Mission Control → Workshop → Task tools**
or **More → Skill packs**. Shortcuts filter only. See [selection](skill-packs.md)
for preview, paid ranking and delivery.

## Start with the capability you need

[Load guides selectively](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra)
for integrations, evidence and recurring failures.

- “Clanker open video skills” — `video-production` for capture through delivery.
- “Clanker open Blender skills” — `blender-animation` for shots,
  `blender-reference-sculpt` for anatomy.
- “Clanker open coding skills” — `desktop-regression` for Windows integrations,
  dedicated hook guide for low-level input.

Check **Tool compatibility** and actual host capabilities. Text workers cannot
capture, render or invoke MCP. Require authorization before transmitting local
recordings, paths or project data.

## Editing with GPT-6.3 Astra

1. Define audience and beats. Tie claims to dated evidence. Separate upstream,
   fork, reconstruction and current behavior. Use synthetic demonstration profiles.
2. Inspect [audio/video](https://openai.com/index/introducing-gpt-6-3-astra/)
   together where [host transport](https://developers.openai.com/api/docs/models/gpt-6.3-astra)
   permits. Otherwise inspect local frames, audio and transcripts. Identify
   unsupported lines, timestamps, reading time and exact cuts.
3. Preserve preferences and IDs. New `gpt-6.3-astra` and
   [`gpt-6.2-sol`](https://developers.openai.com/api/docs/models/gpt-6.2-sol)
   choices follow local catalogs. [API](https://developers.openai.com/api/docs/guides/latest-model)
   fixed effort through `max` excludes persistent reasoning.
4. Set viewport and recording sizes. Compare [Playwright](https://github.com/microsoft/playwright-mcp)
   clicks with first changed frames and [DevTools](https://github.com/ChromeDevTools/chrome-devtools-mcp)
   traces. Time motion, captions, music and effects to speech.
   Keep sources, lossless stems and timecodes.
5. Decode delivery fully. Check chapters, captions, frames, sample rate,
   shot starts/middles/ends, normal-speed sound and seeking in target player.

### Checked browser and media connections

[Playwright 0.0.87](https://github.com/microsoft/playwright-mcp/releases/tag/v0.0.87)
(`target`) and [DevTools 1.16.0](https://github.com/ChromeDevTools/chrome-devtools-mcp/releases/tag/chrome-devtools-mcp-v1.16.0)
(`pageId`, fresh `uid`) verified local clicks in isolated
[Chrome](https://googlechromelabs.github.io/chrome-for-testing/).
Recheck schemas. Load `a11y-debugging`, `debug-optimize-lcp` or
`memory-leak-debugging` from installed package as needed.

Video Understanding sample returned two frames and two tones. Metadata can
upload files. Keep private footage local. For approved clips inspect sparse
frames then revisit cuts with sound at source rate.

## Blender and rendering

Compare [`blender` MCP](https://www.blender.org/lab/mcp-server/),
[releases](https://projects.blender.org/lab/blender_mcp/releases), add-on,
SDK, Python and executable separately. [1.0.3](https://projects.blender.org/lab/blender_mcp/releases/tag/v1.0.3)
worked on Blender 5.2.2 LTS despite main metadata 1.0.2.

Start fresh or preserve accepted scenes. Test background read and saved frame.
Inherited input hung Windows children. Recheck `subprocess.DEVNULL` after upgrades.
See `%LOCALAPPDATA%\CodexMCP\blender\README.md`. Render long jobs outside request
timeouts. Check sequence continuity and exported chapters. 48,000 ticks/s aligns
24 fps and milliseconds while avoiding excessive MP4 timescales.

### Hand over a cut someone can change

In Video Editing, pair each standardized shot with narration. Separate score,
effects, captions and 3D source. Set display transform and relative paths.
Reopen delivery to check media, pairings, markers, cuts and sync.
Mux selectable subtitles and chapters separately.

At 24 fps/48 kHz expect 2,000 samples/channel/frame.
`bpy.ops.sound.mixdown` returned `FINISHED` early. Wait with deadline for WAV
header and sample count. Check padding silence (64 samples observed) and full render.

## Coding and optional tools

Use local tests and versioned [Context7](https://context7.com/docs/installation),
[OpenAI](https://developers.openai.com/resources/docs-mcp),
[Microsoft](https://learn.microsoft.com/en-us/training/support/mcp) or
[GitHub](https://github.com/github/github-mcp-server) evidence.
Verify integrations without interrupting dictation.

Optional connections require separate checks.

- [Resolve](https://github.com/CiprianSpiridon/davinci-resolve-mcp) — disposable timeline first.
- [ElevenCreative](https://elevenlabs.io/docs/eleven-creative/mcp) — approve script, workspace and credits.
- [fal](https://fal.ai/docs/documentation/setting-up/mcp) — verify model, visibility and price.
- [Meshy](https://docs.meshy.ai/en/api/remote-mcp) — check rights, credits, scale and mesh.
- [Figma](https://developers.figma.com/docs/figma-mcp-server/) — restrict file scope.
- [Sentry](https://github.com/getsentry/toolkit) — limit project and inspect event privacy.

For templates use [Remotion](https://www.remotion.dev/docs/agents/skills-over-mcp)
with React or [HyperFrames](https://hyperframes.heygen.com/) with HTML.
Capture, Blender, narration and FFmpeg suffice for one-offs.
