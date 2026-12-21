# Local AI Voice Guide (Kokoro ONNX)

`/field-study` generates all narration locally on CPU with **`kokoro-onnx`** (`kokoro-v1.0.onnx` + `voices-v1.0.bin`). There are no cloud API keys, no per-character fees, and every generated line is cached by content hash so iterating on one shot takes seconds.

---

## One-Time Setup & Model Reuse

1. Run `doctor` first to see what is already available on the machine:
   ```bash
   python3 <STUDIO> doctor
   ```
2. If you already have `kokoro-v1.0.onnx` and `voices-v1.0.bin` in another project (for example, an existing `.cache/` folder), symlink them into the shared cache so you do not download ~350 MB again:
   ```bash
   python3 <STUDIO> bootstrap --reuse-models-from /path/to/existing/kokoro-folder --with-fonts
   ```
3. Otherwise, run `bootstrap --with-fonts` once (after confirming the one-time download with the user). This installs:
   - Cached Python 3.12 runtime at `~/.cache/field-study/venv` (`kokoro-onnx`, `onnxruntime`, `soundfile`, `numpy`, `pillow`). Python 3.12 is pinned because `onnxruntime` and `kokoro-onnx` wheels are reliably available there even when system Python is newer.
   - `kokoro-v1.0.onnx` (~310 MB) and `voices-v1.0.bin` (~27 MB) at `~/.cache/field-study/kokoro/`.
   - Optional `Source Serif 4` and `Source Sans 3` (SIL OFL) TTFs at `~/.cache/field-study/fonts/` (falls back cleanly to Noto/Liberation/DejaVu if omitted).

Override paths via environment variables if needed:
- `FIELD_STUDY_CACHE_DIR` — base cache directory (default `~/.cache/field-study`)
- `FIELD_STUDY_KOKORO_DIR` or `KOKORO_MODEL_DIR` — folder holding `kokoro-v1.0.onnx` and `voices-v1.0.bin`
- `FIELD_STUDY_VENV` — custom Python venv folder

---

## Recommended Kokoro Voices (`lang: "en-us"` / `"en-gb"`)

| Voice ID | Accent / Character | Best Fit |
|---|---|---|
| `af_heart` *(default)* | Warm, natural US female | Clear documentary narrator; works well across teach, explain, and review |
| `af_bella` | Smooth, calm US female | Measured art direction and design studies |
| `af_nova` | Crisp, modern US female | Fast-paced technical explainers and product demos |
| `am_michael` | Grounded, steady US male | Engineering postmortems and architecture deep dives |
| `am_adam` | Clear, direct US male | Concise teaching walkthroughs |
| `bf_emma` | Polished British female (`en-gb`) | Editorial field studies and design critiques |
| `bm_george` | Warm documentary British male (`en-gb`) | Long-form field studies and historical/process stories |

Always match `lang` to the voice prefix (`af_*` / `am_*` -> `"en-us"`, `bf_*` / `bm_*` -> `"en-gb"`).

---

## Pronunciation Overrides

Kokoro reads prose naturally, but single-letter option labels, version codes, and compact tech abbreviations can sound awkward unless mapped. Put them in `voice.pronunciations` so the **on-screen caption and `.srt` stay exact** while the **spoken audio sounds human**:

```json
"pronunciations": {
  "Pick A ": "Pick Ay ",
  "Pick B ": "Pick Bee ",
  "Option D": "Option Dee",
  "C2": "See two",
  "C3": "See three",
  "4K": "four K",
  "3D": "three D",
  "2D": "two D",
  "60fps": "sixty frames per second",
  "UI": "U I",
  "API": "A P I",
  "SQL": "sequel",
  "README": "read me"
}
```

For one-off lines where punctuation or numbers read strangely (for example, `480 x 270` or `58.4% -> 66.3%`), add `"spoken"` on that shot:
- `"narration"`: `"Second, blocky meshes rendered at 480 × 270, then enlarged."`
- `"spoken"`: `"Second, blocky meshes rendered at 480 by 270, then enlarged."`

---

## Pacing & Handling Overflows

- **Default pace:** `speed: 1.02`, `sentence_pause: 0.23` gives a natural documentary cadence (~145–160 words per minute).
- **Flexible shots (`"duration": "auto"`):** Preferred for still images, diagrams, metrics, title/closing cards, and looping captures. `field_study_studio.py` measures the real WAV duration, adds `breathing_pad` (default `1.1s`), and snaps cleanly to exact frame boundaries.
- **Fixed-duration shots (`"duration": 5`):** When locked to a specific video clip, `voice` checks if `vo_duration > duration - 0.32`. If so, it gently speeds up that line (capped at `max_fit_speed: 1.16` with `sentence_pause: 0.17`).
- **If `voice` still reports `LONG`:** Do not force speech faster than `1.16x` — it sounds rushed. Either cut 3–5 words from `narration`, split the beat into two shots, or extend the shot's `duration`.
