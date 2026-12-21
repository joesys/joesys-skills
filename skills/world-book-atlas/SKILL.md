---
name: world-book-atlas
description: "Use when the user invokes /world-book-atlas or asks to design, build, or revise an illustrated fictional world book, interactive lore bible, or political, campaign, or regional atlas with shared reader formatting, vector map symbols, clickable geography, connected timelines, art sequences, and offline HTML/SVG/PDF editions."
---

# World Book & Atlas Skill

Design, build, revise, and verify illustrated fictional world books, interactive lore bibles, and clickable political, campaign, or regional atlases that work completely offline.

Start with the requested deliverable and the setting's current sources. A map revision can stay a single plate. A rules or continuity pass can stay editorial. Use an existing book's renderer, IDs, and publishing process when the project already has one.

## Plugin Root

`${CLAUDE_PLUGIN_ROOT}` is the plugin root. If that is not a real folder path, your host did not fill it in; use the folder two levels above this SKILL.md instead. Every `shared/...`, `scripts/...` and `skills/...` path in this skill is under the plugin root, never under the project's working directory.

## Write for Humans

Write everything a person reads in plain English for a reader who uses English as a second language. Follow `shared/report-style.md`. (In-world fictional prose, witness testimony, and map inscriptions still follow the setting's chosen voice.)

## Context Loading

Read `shared/skill-context.md` for the protocol. Quietly read `.claude/skill-context/preferences.md` and `.claude/skill-context/world-book-atlas.md` if present (in Antigravity, check `.agents/skill-context/` first); otherwise use defaults. Never interview the user about preferences.

## Invocation

| Invocation | Behavior |
|---|---|
| `/world-book-atlas <topic, setting, or path>` | Build a new offline world book & atlas, or revise an existing edition in the project |
| `/world-book-atlas <world.json>` | Validate, extend, compile, and verify an existing world manifest |

## Reference Files & Bundled Starter

| File | Contents | When to read |
|---|---|---|
| `references/reader.md` | Editorial structure, dark book palette, typography, continuity, chapter writing, art sequences, and navigation | Structuring or revising world-book prose, layout, or galleries |
| `references/atlas.md` | Map types, 1800 x 1360 plate geometry, light technical palette, semantic colours, symbols, legends, and hit-target alignment | Designing, editing, or reviewing map plates and interactivity |
| `references/delivery.md` | Starter workflow, manifest schema, offline packaging, and acceptance checks | Starting a fresh pilot build, packaging a portable archive, or running verification |

Bundled starter assets and helpers (under `skills/world-book-atlas/`):
- `assets/example.json` — sample manifest (`The Sounding Isles`) showing pages, sections, map layers, labels, and clickable spots.
- `assets/reader.html` — zero-dependency offline dark reader template.
- `helpers/build.py` — standard-library Python 3.10+ compiler that builds `index.html`, standalone `<map-id>.svg` plates, and a portable `.zip` archive with editable sources.
- `helpers/proof.cjs` — optional Node 18+ / Playwright offline browser verifier (desktop 1440 px + mobile 375 px, SVG text overlap/bounds check, 2x PNG plates, and searchable `atlas.pdf`).

## Core Rules (Carry the Same Decisions Through Every View)

1. **Lock edition state before writing.** Identify edition date, audience, spelling conventions, established facts, proposed changes, and unresolved questions. Prefer the user's latest explicit decisions. Keep historical anchors, alternate history, witness testimony, and designer hypotheses clearly separated.
2. **Use persistent IDs and propagate changes.** Give every place, event, group, and image a permanent ID. Track location, time, authority, occupation, access, and condition independently (a lease or concession does not imply sovereignty). When one fact changes, trace its dependents through prose, maps, dates, registers, captions, hotspots, and links. Preserve superseded studies as labelled archive material.
3. **Keep the dark-reader / light-atlas contrast.** Retain the core visual contrast between a dark, richly illustrated reader (`#100f10` ground, ivory text, gold accents) and a light, legible technical atlas (`#fbf6e9` cream paper, `#dfeced` sea, dark ink `#193540` legend). Adapt motifs, names, and imagery to the setting. Keep the map as evidence a reader can inspect, and the story as a reason to inspect it.
4. **Connect every view bidirectionally.** A reader should be able to select a place on a map, jump to the matching account or plate, and return to the exact same map selection and zoom. Provide equivalent keyboard and narrow-screen controls (`#places` selector, focus outlines, Enter/Space activation). Keep labels and symbols accurate at both overview and zoom.
5. **Validate the requested scope offline.** For an offline handoff, extract the `.zip` archive into a fresh directory away from the source folder, open `index.html` without a server, verify media, hash links, wide and narrow layouts, and SVG text bounds, and report any unavailable checks honestly. Keep editable sources (`world.json`, media) separate from generated files, identify invented details, and leave open mysteries open.

## Fresh Pilot Quick Start

Resolve `skills/world-book-atlas/` under the plugin root (use `python3` where present, `python` on Windows):

```bash
python3 <SKILL_DIR>/helpers/build.py <path/to/world.json> <out_dir>
python3 -m zipfile -e <out_dir>.zip <extracted_dir>
python3 <extracted_dir>/helpers/build.py <extracted_dir>/world.json <rebuilt_dir>
node <SKILL_DIR>/helpers/proof.cjs <extracted_dir>/index.html <proofs_dir>
```

Replace all example names, art, geometry, and narrative from `assets/example.json` with the project's own material before delivering a real edition.
