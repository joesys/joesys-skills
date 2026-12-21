# Intent Playbooks & Visual Sourcing

Every `/field-study` video follows the same clean slate-and-gold editorial grammar, but the **story arc**, **narration tone**, and **layout mix** change based on the user's intent.

---

## 1. Teach (`teach`)

**Goal:** Help the audience truly understand a concept, technique, or workflow and remember how to apply it.

### Narrative Arc

1. **Hook / Everyday Puzzle (1 shot — `split`, `callout`, or `title`)**
   Start with a concrete visual contrast or question that makes the viewer curious before introducing theory ("Why does this shader flicker when the camera zooms out?").
2. **Core Mental Model (1–2 shots — `full` or `aside`)**
   Explain the mechanism in plain ELI5 English using one crisp visual or diagram. Attach technical terms only after the picture is clear.
3. **Step-by-Step Walkthrough (3–6 shots — `full`, `callout`, `aside`)**
   Walk through one concrete example piece by piece. Use `callout` rings to isolate the exact detail the viewer should look at, and `aside` (`detail` or `cards`) to pair motion with a short rule.
4. **Before / After Proof or Common Pitfall (1–2 shots — `split` or `metrics`)**
   Show what breaks when the rule is violated vs. what happens when it is followed, or show measurable before/after results.
5. **Key Takeaways & Next Step (1 shot — `closing`)**
   Summarize 2–3 memorable rules on cards and leave one concrete prompt the viewer can try next.

### Narration Style (`teach`)
- Warm, patient, concrete. One idea per sentence.
- Guide the eyes: "Look at the highlighted ring", "Watch the right panel as the value doubles."
- Spell out jargon on first mention in plain words.

---

## 2. Explain a Process (`explain`)

**Goal:** Tell the honest story of how a feature, visual style, system, or experiment evolved from first attempt to final result — like a documentary field study or devlog.

### Narrative Arc

1. **Cold Open Test or Hook (1–2 shots — `split` or `full` -> `title`)**
   Drop the viewer right into an intriguing test or result ("Can you tell which of these two soldiers is a flat image?"), then reveal the `title` card ("From sprites to illustrated 3D").
2. **Starting Target & Constraints (1–2 shots — `full` or `aside`)**
   Show the original goal, concept art, spec, or benchmark target, and state the constraint that shaped the work ("What survives the zoom out?").
3. **Chronological Experiments & Dead Ends (4–8 shots — `full`, `split`, `trio`, `aside`)**
   Walk through the real iterations in order. For each pass, show what worked AND what broke or forced a pivot ("The figures were easier to move around, but they lost some of the drawing"). Use `split` or `trio` to show consecutive versions side by side.
4. **Breakthrough & Quantitative Proof (1–2 shots — `metrics` or `callout`)**
   Show the key fix and the objective proof (`metrics` cards + side-by-side panels, e.g., `Open edges 19,474 -> 0`, `Silhouette overlap 58.4% -> 66.3%`).
5. **Honest Caveat & What's Next (1–2 shots — `full` or `closing`)**
   Be candid about what the test did *not* prove yet ("Smooth playback tells us nothing about the live frame rate") and point cleanly to the next experiment.

### Narration Style (`explain`)
- Candid, grounded, documentary tone. First-person plural ("we tested", "we went back") or plain observer voice.
- Never hide dead ends — dead ends are what make a field study credible and memorable.

---

## 3. Review Guide (`review`)

**Goal:** Equip a human decision-maker to compare options fairly and make a confident call with their own eyes.

### Narrative Arc

1. **Frame the Decision & Anchor Target (2–3 shots — `title` strip + `callout` + `full`)**
   Introduce all options at a glance (`title` with `strip`), then show one shared anchor detail to watch across every candidate (`callout`, e.g., "Find the wooden barrel beside the crate. Can you still place it when the spell hits?").
2. **Individual Option Walkthroughs (2–6 shots per option — `full`, `aside`)**
   Give every option identical treatment: same camera, same input, same playback speeds (for example, wide establishing shot -> real-time action -> `0.33` slow-motion detail with `aside` freeze-frame -> aftermath). Pair each option with an `aside` card stating **What works** and **Trade-off**.
3. **Matched Head-to-Head Comparisons (`split` with `header_style: "bar"`, or `trio`)**
   Compare finalists side by side with identical crops and synchronized start times. Ask a neutral guiding question on each beat ("Which impact reads more clearly against its own floor?").
4. **Criteria Recap & Final Decision Prompt (`full` or `closing` strip)**
   Map each option to the priority it wins on ("Pick A for clarity", "Pick B for light", "Pick C for movement") and close with one clear decision question.

### Narration Style (`review`)
- Fair, neutral, observational — never rig the vote or editorialize unfairly against one option.
- Pair every praise point with an honest trade-off.
- End comparison shots with an eye-guiding question so the reviewer actively evaluates what they see.

---

## Visual Sourcing Guide

### Game Development
- **Matched captures:** Lock camera transform, lighting seed, viewport resolution, and scripted action timing across every variant before recording.
- **Motion + freeze-frame rhythm:** Play fast combat/VFX once at `speed: 1.0`, then replay the key beat at `speed: 0.33` or `0.25` beside an `aside` detail freeze-frame (`mode: "detail"`).
- **Turntables & rigs:** Use `trio` or `split` with `"fit": "contain"` on dark `#12191f` backgrounds so silhouettes and proportions stay crisp and comparable.
- **Offline capture disclosure:** Whenever captures are fixed-step/offline renders rather than live real-time gameplay, state that plainly in `production_notes` and (when relevant) in the closing shot.

### Software, Architecture, & General Topics
- **Diagrams & slides:** Render clean dark-theme SVGs/HTML diagrams (matching `#12191f` / `#1b262d` / `#eabe7b`) to high-resolution PNGs (`2560x1440` or `3840x2160`) and display with `full` (`"fit": "contain"`) or `callout`.
- **Code & UI comparisons:** Capture before/after terminal runs, profiler flamegraphs, or UI screens at matched window sizes and compare with `split` (`header_style: "bar"`).
- **Benchmarks & numbers:** Put headline numbers on `metrics` cards (`value`, `delta`, `detail`) paired with chart images underneath.
- **Still image motion:** Add `"ken_burns": {"zoom_from": 1.0, "zoom_to": 1.04}` sparingly to wide artwork or establishing stills; keep code, UI screenshots, and diagrams static so text stays razor-sharp.
