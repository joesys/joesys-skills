# Storyboard Manifest Schema (`storyboard.json`)

`field_study_studio.py` reads one declarative JSON file per video. Relative paths inside `storyboard.json` resolve against the folder containing `storyboard.json`.

---

## Top-Level Structure

```json
{
  "schema_version": 1,
  "project": "Armyswarm",
  "slug": "sprites-to-illustrated-3d",
  "title": "From sprites to illustrated 3D",
  "subtitle": "A game art field study",
  "intent": "explain",
  "audience": "Game dev team and devlog viewers",
  "fps": 30,
  "output": {
    "master": "4k",
    "share": "720p"
  },
  "theme": {
    "bg": "#12191f",
    "panel": "#1b262d",
    "ivory": "#fff6e5",
    "ink": "#f0f4f4",
    "muted": "#c6d1d2",
    "gold": "#eabe7b",
    "bronze": "#a78353",
    "mint": "#9ccdc3",
    "progress_style": "bar"
  },
  "voice": {
    "engine": "kokoro",
    "speaker": "af_heart",
    "lang": "en-us",
    "speed": 1.02,
    "sentence_pause": 0.23,
    "max_fit_speed": 1.16,
    "pronunciations": {
      "C2": "See two",
      "3D": "three D"
    }
  },
  "audio": {
    "music": "procedural",
    "music_file": null,
    "music_level": 0.019,
    "music_seed": 183,
    "duck_ratio": 0.68,
    "fade_out_seconds": 3.5
  },
  "production_notes": "Captured at 3840x2160 30 fps. Narration generated locally with Kokoro ONNX.",
  "shots": []
}
```

### Top-Level Fields

| Field | Values / Default | Notes |
|---|---|---|
| `intent` | `"teach"` \| `"explain"` \| `"review"` | Required narrative mode |
| `fps` | `24`, `25`, `30` (default), `60` | Frame rate for all rendered shots |
| `output.master` | `"4k"` (default), `"1080p"`, `"720p"` | Master MP4 resolution |
| `output.share` | `"720p"` (default), `"1080p"`, `"none"` / `null` | Smaller share copy encoded from master |
| `theme.progress_style` | `"bar"` (default) \| `"pills"` | Continuous bottom gold progress bar, or segmented chapter pills (up to 16 shots) |
| `theme.font_dir` | optional folder path | Custom folder with `SourceSerif4-*.ttf` / `SourceSans3-*.ttf` |
| `audio.music` | `"procedural"` (default) \| `"file"` \| `"none"` | Built-in ambient piano/strings bed, external track, or silence |
| `audio.music_file` | path (required if `music == "file"`) | Auto-looped with smooth crossfade and RMS-matched to `music_level` |

---

## Common Shot Fields

Every entry in `shots[]` supports:

| Field | Type | Notes |
|---|---|---|
| `id` | string (optional) | Unique slug (defaults to `"00"`, `"01"`, ...) |
| `chapter` | string (optional) | Starts a new MP4 chapter marker and Viewing Notes section when it changes |
| `eyebrow` | string (optional) | Top-left uppercase gold breadcrumb (e.g., `"01  THE SPRITE TEST"`) |
| `heading` | string (optional) | Top-left ivory serif title |
| `meta` | string (optional) | Top-right muted sans metadata (e.g., `"A  /  B"`, `"1/3 SPEED"`) |
| `narration` | string | Exact spoken line AND bottom caption (use `""` for a silent beat) |
| `spoken` | string (optional) | Per-shot TTS override if spoken phrasing differs beyond global `pronunciations` |
| `duration` | `"auto"` (default) or positive number (sec) | `"auto"` fits voice duration + `breathing_pad` (default `1.1s`, min `2.5s–3.0s`) snapped to exact frame count; fixed numbers lock to clip length and speed-fit voice up to `max_fit_speed` |
| `speaker` / `speed` | optional overrides | Override voice speaker or base speed for one shot |
| `audio_src` / `audio_start` / `audio_level` | optional | Mix external ambience/SFX or source video clip audio under the ducking curve |
| `layout` | required string | One of the 8 layouts below |

### Media Object Format (`media`, `panels[]`, `strip[]`)

```json
{
  "src": "assets/courtyard_c2.mp4",
  "start": 4.5,
  "speed": 0.33,
  "loop": false,
  "fit": "cover",
  "crop": [0.15, 0.1, 0.7, 0.8],
  "ken_burns": { "zoom_from": 1.0, "zoom_to": 1.04 }
}
```

- `src`: `.mp4`, `.mov`, `.mkv`, `.webm`, or still `.png`, `.jpg`, `.webp`.
- `crop`: `[x, y, w, h]` — values in `[0, 1]` are normalized (resolution-independent); values `> 1` are source pixels.
- `fit`: `"cover"` (default, fills frame cleanly) or `"contain"` (letterboxes on dark `#12191f` canvas so screenshots/diagrams/sprites never clip).
- `speed`: video playback multiplier (`1.0` normal, `0.5` half speed, `0.33` one-third speed, `2.0` timelapse).
- `time`: for static extracts (`title`, `callout`, `aside.inset`, `metrics.panels`), timestamp in seconds if `src` is a video.

---

## The 8 Editorial Layouts

### 1. `title` — Hero Cover or Multi-Panel Strip
Darkened/desaturated hero background (`media`) OR multi-panel preview strip (`strip`), no top header bar, bottom caption bar.
```json
{
  "id": "cover",
  "chapter": "Opening",
  "layout": "title",
  "eyebrow": "A GAME ART FIELD STUDY",
  "heading": "Armyswarm",
  "subtitle": "From sprites to illustrated 3D",
  "media": { "src": "assets/hero.png" },
  "narration": "That little trick nearly settled the wrong question."
}
```
Or with a multi-option strip:
```json
{
  "id": "opening",
  "chapter": "Five ways to paint a battle",
  "layout": "title",
  "eyebrow": "WAYSTAGE  /  ART DIRECTION STUDY",
  "heading": "Five ways to paint a battle",
  "strip": [
    { "src": "assets/g.mp4", "time": 6.5, "label": "Default", "caption": "Gothic Naturalism" },
    { "src": "assets/c2.mp4", "time": 6.5, "label": "Option C2", "caption": "Before the Ink Dries" },
    { "src": "assets/d.mp4", "time": 6.5, "label": "Option D", "caption": "The Shape That Stays" }
  ],
  "narration": "One courtyard. One spell. Three ways to tell the same story."
}
```

### 2. `full` — Full-Bleed Media Stage
Header + full stage video or still + bottom caption bar.
```json
{
  "id": "pixel3d",
  "chapter": "Three ways to render one fight",
  "layout": "full",
  "eyebrow": "03  THREE WAYS TO RENDER ONE FIGHT",
  "heading": "3D pixel art",
  "meta": "02 / 03   480 x 270 enlarged",
  "media": { "src": "assets/pixel3d.mp4", "start": 0.0, "speed": 1.0 },
  "duration": 5,
  "narration": "Second, blocky meshes rendered at 480 by 270, then enlarged."
}
```

### 3. `callout` — Annotated Focus Ring + Pill Label
Static frame (or extracted video frame at `media.time`) with normalized `[0..1]` focus ring(s), leader line, and pill badge.
```json
{
  "id": "barrel-target",
  "layout": "callout",
  "eyebrow": "THE TEST  /  COURTYARD",
  "heading": "Find the barrel",
  "meta": "Courtyard",
  "media": { "src": "assets/courtyard.mp4", "time": 5.9 },
  "callouts": [
    { "x": 0.67, "y": 0.74, "radius": 0.065, "label": "Barrel", "label_x": 0.85, "label_y": 0.50 }
  ],
  "narration": "Find the wooden barrel beside the crate."
}
```

### 4. `split` — 2-Up Side-by-Side Comparison
Supports two header styles:
- `"header_style": "badge"` (default): floating dark `A` / `B` badges over the panels (Armyswarm style).
- `"header_style": "bar"`: dual slate sub-headers with gold/mint accent bars (Waystage duel / folio style).
```json
{
  "id": "sprite-test",
  "chapter": "The Sprite Test",
  "layout": "split",
  "header_style": "badge",
  "eyebrow": "01  THE SPRITE TEST",
  "heading": "Which soldier is a sprite?",
  "meta": "A  /  B",
  "panels": [
    { "src": "assets/sprite.mp4", "badge": "A" },
    { "src": "assets/live3d.mp4", "badge": "B" }
  ],
  "narration": "Can you tell which of these two soldiers is a flat image?"
}
```

### 5. `trio` — 3-Up Side-by-Side Comparison
Three matched panels with optional captions below each panel.
```json
{
  "id": "rig-lineup",
  "chapter": "Measuring the cleanup",
  "layout": "trio",
  "eyebrow": "08  MEASURING THE CLEANUP",
  "heading": "Change the stride and shoulder width",
  "meta": "Compass  /  Tripo  /  Refined",
  "panels": [
    { "src": "assets/compass.png", "fit": "contain", "caption": "Compass sprite" },
    { "src": "assets/first_rig.png", "fit": "contain", "caption": "First rig" },
    { "src": "assets/refined_rig.png", "fit": "contain", "caption": "Refined rig" }
  ],
  "narration": "Both models here are empty-handed."
}
```

### 6. `aside` — Media Left + Editorial Panel Right
Two panel modes:
- `"mode": "cards"`: stacked `eyebrow` + `body` blocks (e.g., `What works` / `Trade-off`).
- `"mode": "detail"`: cropped freeze-frame zoom inset on top + heading & guiding question below.
```json
{
  "id": "c2-slowmo",
  "layout": "aside",
  "eyebrow": "STUDY  /  OPTION C2  /  INK AND WATERCOLOR",
  "heading": "Before the Ink Dries",
  "meta": "Fireball  /  1/3 speed",
  "media": { "src": "assets/c2_fireball.mp4", "start": 2.0, "speed": 0.33 },
  "aside": {
    "mode": "detail",
    "inset": {
      "src": "assets/c2_fireball.mp4",
      "time": 3.4,
      "crop": [0.46, 0.22, 0.36, 0.34],
      "eyebrow": "IMPACT  /  FREEZE FRAME",
      "heading": "Broken contour",
      "body": "Follow the ink ring, then find the fighter on the right."
    }
  },
  "narration": "That ragged ink circle can draw your eye away from the fighters."
}
```

### 7. `metrics` — Quantitative Proof & Stat Cards
Clean dark stage with optional `headline_stat`, metric `cards[]`, and optional comparison `panels[]` underneath.
```json
{
  "id": "silhouette-score",
  "layout": "metrics",
  "eyebrow": "08  MEASURING THE CLEANUP",
  "heading": "Soldier 58.4% -> 66.3%",
  "meta": "Mean silhouette overlap  /  32 poses each",
  "cards": [
    { "eyebrow": "BEFORE CLEANUP", "value": "58.4%", "detail": "First auto-rigged mesh across 32 poses" },
    { "eyebrow": "AFTER CLEANUP", "value": "66.3%", "delta": "+7.9 pts", "detail": "Matched shoulder width and stride" }
  ],
  "panels": [
    { "src": "assets/silhouette_compare.png", "fit": "contain", "caption": "32-pose overlap against Compass reference" }
  ],
  "narration": "We compared 32 poses per character, matching height and horizontal center."
}
```

### 8. `closing` — Summary Cards or Option Strip + Prompt
Either uses `strip` (just like `title`) or 2–4 `takeaways[]` cards plus a centered italic `prompt`.
```json
{
  "id": "closing",
  "chapter": "Summary",
  "layout": "closing",
  "eyebrow": "ARMYSWARM  /  NEXT STEPS",
  "heading": "Our choice is illustrated 3D",
  "takeaways": [
    { "eyebrow": "WHY IT WON", "heading": "Full camera freedom", "body": "Works across every facing and elevation without hand-painting every angle." },
    { "eyebrow": "WHAT TO PROVE NEXT", "heading": "Live crowd frame rate", "body": "Measure real-time performance with 200 animated enemies on target hardware." }
  ],
  "prompt": "Which visual detail matters most when the swarm fills the screen?",
  "narration": "Smooth playback tells us nothing about the live frame rate. That is our next test."
}
```
