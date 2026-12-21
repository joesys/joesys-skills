---
name: field-study
description: "Use when the user invokes /field-study or asks to create a narrated documentary, explainer, teaching, or decision review-guide video on a topic (game dev or any other domain): clarifies intent (teach, explain a process, or review guide), mines git history, chat history, and workspace assets for real context, writes the narration script and storyboard, generates local AI voiceover with Kokoro ONNX, renders editorial slate-and-gold 4K master and 720p share MP4s with captions, chapters, ducked ambient music, viewing notes, and QC contact-sheet verification."
---

# Field Study Skill

## Purpose

Turn a topic, project milestone, or set of options into a crisp, documentary-style narrated video — complete with a written script, local AI narration (Kokoro ONNX), clean slate-and-gold editorial framing, synced bottom captions, chapter markers, subtle ducked background music, companion viewing notes, and automated visual QC.

Designed first for game development (art direction bake-offs, shader/rig comparisons, devlogs, feature walkthroughs), and built so the exact same editorial grammar works for any technical or creative topic (software architecture, UI/UX reviews, benchmarks, onboarding lessons, or product demos).

## Plugin Root

`${CLAUDE_PLUGIN_ROOT}` is the plugin root. If that is not a real folder path, your host did not fill it in; use the folder two levels above this SKILL.md instead. Every `shared/...`, `scripts/...` and `skills/...` path in this skill is under the plugin root, never under the project's working directory.

## Write for Humans

Write every script line, caption, on-screen heading, and chat update in plain English that a reader or listener who uses English as a second language can follow effortlessly. Follow `shared/report-style.md`.

Spoken narration must sound natural out loud:
- One idea per sentence; aim for 8 to 18 words per shot.
- Show first, explain second — point the viewer's eyes at what is on screen ("Watch the top step", "Compare the shadow on the left").
- Name exact numbers, labels, and trade-offs instead of vague hype.
- Never cram dense paragraphs onto the screen or into the caption bar.

## Reference Files

| File | Contents | When to read |
|---|---|---|
| `references/context-mining.md` | Cross-host chat history (Claude Code, Codex, Antigravity `transcript.jsonl`) and git history mining rules + subagent briefs | Before gathering context from git and past sessions |
| `references/intent-playbooks.md` | Story arcs, pacing, shot recipes, and visual sourcing for `teach`, `explain`, and `review` (game dev + general domains) | Before drafting the script and shot list |
| `references/storyboard-schema.md` | Complete `storyboard.json` format, all 8 editorial layouts, crop/callout/motion controls, and audio options | Before writing `storyboard.json` |
| `references/kokoro-voice-guide.md` | Local Kokoro ONNX setup, speaker catalog, pronunciation override patterns, and overflow fixes | Before running voice generation or debugging TTS |

Helper script (under the plugin root): `skills/field-study/helpers/field_study_studio.py`.

## Invocation

| Invocation | Behavior |
|---|---|
| `/field-study <topic or path>` | Full workflow: clarify intent if unclear -> gather visuals -> script & storyboard -> review gate -> local voice + render + QC |
| `/field-study --teach <topic>` | Skip intent question; use the **Teach** playbook |
| `/field-study --explain <topic>` | Skip intent question; use the **Explain a process** playbook |
| `/field-study --review <topic>` | Skip intent question; use the **Review guide** playbook |
| `--voice <speaker>` | Override Kokoro narrator voice (default `af_heart`, e.g., `am_michael`, `bm_george`, `bf_emma`) |
| `--music <path>` | Use a local music track instead of the built-in procedural ambient bed |
| `--no-music` | Voice (and optional clip audio) only — no background music bed |
| `--1080p` / `--720p-only` / `--4k-only` | Override default output pair (`4K` master + `720p` share copy) |
| `--out <dir>` | Output directory for storyboard, videos, SRT, viewing notes, and QC sheet (default `.cache/field-study/<slug>/` in a git repo, or `./field-study-<slug>/` outside git) |
| `--since <range>` | Limit git history and chat history mining to a timeframe (e.g., `yesterday`, `3 days ago`, `2026-12-01`, `beginning`) |
| `--auto` | Run straight through without pausing at the script review gate |

Flags can be combined. If an unrecognized flag is passed, name the flag and list the supported flags above.

## Context Loading

Read `shared/skill-context.md` for the protocol. Quietly read `.claude/skill-context/preferences.md` and `.claude/skill-context/field-study.md` if present (in Antigravity, check `.agents/skill-context/` first); otherwise use defaults. Never interview the user about preferences.

Optional keys in `field-study.md`:
- `voice_speaker`: default `af_heart`
- `kokoro_model_dir`: local directory containing `kokoro-v1.0.onnx` and `voices-v1.0.bin`
- `output_dir`: default output folder
- `music_mode`: `procedural` (default), `none`, or path to a local track
- `master_resolution`: `4k` (default), `1080p`, or `720p`
- `share_resolution`: `720p` (default) or `none`
- `pronunciations`: reusable project glossary (for example, `C2: See two`)

---

## Workflow

### Phase 1: Clarify Intent & Scope

1. **Check the user's request for intent.**
   The video's intent determines its entire narrative structure and shot grammar. There are three core intents:
   - **Teach (`teach`)** — teach the audience a concept, technique, or system step by step.
   - **Explain (`explain`)** — explain a process, build journey, architecture, or how a project moved from A to B (documentary field study).
   - **Review Guide (`review`)** — guide a human reviewer through competing options side by side to make a concrete decision.
   If the intent is not already explicit (via flag or clear wording in the prompt), **stop and ask one short question** offering these three intents (plus an option for a custom goal).
2. **Mine git history, chat history, and workspace evidence (look before asking).**
   Read `references/context-mining.md` and gather real context before asking questions or drafting the script:
   - **Workspace assets & docs:** Search the project for existing captures, screenshots, clips, renders, ADRs, plans, devlog scraps (`docs/devlog/.scraps/`), and relevant source code.
   - **Git history:** Inspect topic-relevant commits, diffs, reverts, branch merges, and commit intent/review bodies (scoped by `--since <range>` when given) to recover real milestones, dead ends, pivots, and before/after numbers.
   - **Chat / session history:** Check the active host's session logs — Claude Code (`~/.claude/projects/`), Codex (`~/.codex/sessions/`), or Antigravity (`transcript.jsonl`) — for this project to recover user corrections, decision criteria, surprises, and exact trade-offs already discussed.
   - For narrow scopes, read directly. For wide histories, dispatch parallel read-only subagents (Git Miner + Chat History Miner). Let every subagent inherit the parent model and reasoning effort unless the user explicitly asks for an override.
   - Label any inferred reasoning as an inference, and ask the user only for source files, target audience, or missing story beats that are not already in the workspace or histories.
3. **Check local tooling early (`doctor`).**
   Resolve `skills/field-study/helpers/field_study_studio.py` to its absolute path under the plugin root and run:
   ```bash
   python3 <STUDIO> doctor
   ```
   - Confirm `ffmpeg` and `ffprobe` are installed.
   - Check whether the cached Python 3.12 environment (`~/.cache/field-study/venv`) and Kokoro ONNX models (`kokoro-v1.0.onnx`, `voices-v1.0.bin`) are ready.
   - If Kokoro models already exist elsewhere on disk (for example, in `kokoro_model_dir` or an existing `.cache/` folder the user pointed to), link them with `--reuse-models-from <dir>` instead of downloading again.
   - If models or the cached venv are missing, ask the user before downloading (~350 MB one-time cache under `~/.cache/field-study/`) and then run:
     ```bash
     python3 <STUDIO> bootstrap --with-fonts
     ```

### Phase 2: Gather or Prepare Visual Assets

Read `references/intent-playbooks.md` before collecting assets.

Every shot needs real visual grounding — never pad a video with generic filler text slides when concrete evidence can be shown:
- **Game dev:** Matched camera captures (Godot, Unity, Unreal, Blender), real-time + slow-motion (`speed: 0.5` / `0.33` / `0.25`) replays, freeze-frame zoom insets (`aside` detail mode), A/B (`split`) or 3-way (`trio`) matched crops, sprite vs. 3D rig turnarounds, or quantitative metric plates (`metrics`). Note honestly in production notes and narration when offline captures do not measure live frame rate.
- **Software / architecture / general topics:** Real screenshots, short screen recordings, clean high-resolution rendered diagrams (HTML/SVG/Pillow rendered at 4K/2K PNG), before/after diffs, terminal outputs, or benchmark charts (`metrics`). Use `"fit": "contain"` on UI screenshots and diagrams so edges are never cropped.
- **Asset hygiene:** Keep working builds, intermediate clips, and cached WAVs inside the output folder's `.build/` directory (and prefer `.cache/field-study/<slug>/` inside a git repo so raw video binaries do not pollute git status). Never commit large binary drafts unasked.

### Phase 3: Write the Script & Storyboard (Approval Gate)

Read `references/storyboard-schema.md` and `references/kokoro-voice-guide.md`.

1. **Choose the narrative arc** from `references/intent-playbooks.md` for `teach`, `explain`, or `review`.
2. **Draft the shot-by-shot script:**
   - Open with a concrete hook or visual question (`title` or immediate `split` test like "Which soldier is a sprite?").
   - Assign clear `chapter` titles whenever the section shifts (these become MP4 chapter markers and `viewing-notes.md` headings).
   - Write short, direct `eyebrow` (`01  THE SPRITE TEST`), `heading` (4 to 8 words), `meta` (right-aligned context like `A  /  B` or `1/3 SPEED`), and `narration` lines (1 to 2 short spoken sentences per shot).
   - Build a `voice.pronunciations` dictionary for codes, letter labels, acronyms, and domain names (`C2 -> See two`, `Pick A -> Pick Ay`, `API -> A P I`) so the **caption stays exact** while Kokoro speaks naturally.
   - Leave `"duration": "auto"` for still/diagram/flexible shots so timing fits the real voiceover cleanly with breathing room; set explicit numeric `duration` only when matching a fixed video clip length.
3. **Write `<out_dir>/storyboard.json`** and validate it:
   ```bash
   python3 <STUDIO> validate <out_dir>/storyboard.json
   ```
4. **Pause for quick script approval (unless `--auto` is set).**
   Show the user a concise shot table (chapter, shot heading, layout, estimated duration, narration line, and pronunciation overrides) and ask if they want any wording, voice, music, or shot changes before rendering.

### Phase 4: Local Voiceover, Audio Mix, & Video Render

Run the pipeline using `<STUDIO>` (either stage by stage or via `build`):

```bash
python3 <STUDIO> voice <out_dir>/storyboard.json
python3 <STUDIO> audio <out_dir>/storyboard.json
python3 <STUDIO> render <out_dir>/storyboard.json --out-dir <out_dir>
python3 <STUDIO> verify <out_dir>/storyboard.json
```

Or in one command (passing any user overrides such as `--speaker`, `--no-music`, `--music-file`, `--resolution 1080p`, `--no-share`):

```bash
python3 <STUDIO> build <out_dir>/storyboard.json --out-dir <out_dir>
```

**Handling voice overflows:**
- If any fixed-duration shot prints `LONG` (voiceover exceeds `duration - 0.24s` even after automatic speed fit up to `1.16x`), tighten the narration wording or raise that shot's duration, then re-run `voice`. Because `voice` caches unchanged shots by hash, only edited lines re-synthesize.

### Phase 5: Mandatory Visual & Audio QC

Never deliver a video without checking the rendered output:

1. **Confirm `verify` passed** with zero failures (exact resolution, exact frame count, audio/video duration sync `< 0.12s`, chapter count match, and SRT cue count match).
2. **Visually inspect `<out_dir>/<slug>-QC.jpg`** by reading the image directly. Check every shot tile for:
   - Clipped, overlapping, or unreadable titles, captions, or callout badges.
   - Misaligned A/B or 3-way crops (especially in `review` videos where fairness matters).
   - Wrong frame timestamps, dark/blank frames, or cropped UI edges (switch to `"fit": "contain"` if UI/diagram edges were cut).
3. If anything looks off, fix `storyboard.json`, re-run `render` (use `--force` on affected rebuilds) and `verify`, and inspect `QC.jpg` again.

### Phase 6: Deliver Results

Present a concise summary with clickable file paths for every output:
- **Master video:** `<out_dir>/<slug>-4K.mp4` (or selected master resolution)
- **Share copy:** `<out_dir>/<slug>-720p.mp4` (when enabled; ready for chat/WhatsApp/Slack)
- **Subtitles:** `<out_dir>/<slug>.srt`
- **Viewing notes:** `<out_dir>/<slug>-viewing-notes.md`
- **QC sheet:** `<out_dir>/<slug>-QC.jpg`
- **Storyboard manifest:** `<out_dir>/storyboard.json` (editable for fast re-renders)

Where the host supports inline media preview, embed the share MP4 (or `QC.jpg`) so the user can watch immediately. Offer one-line next actions: tweak a line (only that shot's voice regenerates), swap narrator voice (`--speaker`), switch music (`--music-file` / `--no-music`), or export another resolution.

## Error Handling

| Situation | Behavior |
|---|---|
| `ffmpeg` or `ffprobe` missing | Stop and give the OS install command (`pacman -S ffmpeg`, `brew install ffmpeg`, `apt install ffmpeg`). |
| Kokoro models or cached venv missing | Show `doctor` output and ask before running `bootstrap --with-fonts` (or ask for `--reuse-models-from <dir>` if models exist locally). |
| Missing media asset in `storyboard.json` | Report the exact shot ID and missing path from `validate`; never substitute a blank frame silently. |
| Fixed-duration voice overflow (`LONG`) | List every overflowing shot with `vo` vs `slot` duration; tighten copy or extend slot duration before rendering. |
| Visual defect spotted in `QC.jpg` | Fix the layout, crop, or copy in `storyboard.json`, re-render, and re-verify before delivering. |
| Unrecognized flag | Name the flag and list: `--teach`, `--explain`, `--review`, `--voice <speaker>`, `--music <path>`, `--no-music`, `--1080p`, `--720p-only`, `--4k-only`, `--out <dir>`, `--since <range>`, `--auto`. |
