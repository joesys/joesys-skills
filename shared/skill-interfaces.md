# Cross-Skill Interface Contracts

Some skills auto-invoke or reference other skills. This file documents
the stable interfaces that callers depend on. If you modify these
interfaces, update all callers listed below.

## Devlog Scrap Interface

**Invocation:** `/devlog scrap --from-context [hint]`

**Behavior contract:**
- Captures a devlog scrap using only the current conversation context
- Does NOT dispatch subagents (no Phase 1/2 gathering)
- Writes to `docs/devlog/.scraps/YYYYMMDD-<topic>.md`
- Silently succeeds or fails — callers do not check the result
- If the `.scraps/` directory doesn't exist, creates it

**Callers:**
- `skills/commit/SKILL.md` — Post-Commit: Devlog Scrap Capture section
- `skills/retrospective/SKILL.md` — Final Steps, step 1
- `skills/ai-council/SKILL.md` — Synthesis (suggestion only)
- `skills/teach-me/SKILL.md` — Performance Assessment Report (suggestion only)

## AI Council Interface

**Invocation:** `/ai-council [--deep] [--save] [--path <dir>] [--no-save] <question>`

**Behavior contract:**
- Runs an adaptive multi-stage blind deliberation across four frontier models pinned in `shared/model-defaults.md` § AI Council Seats (Neon `xhigh`, Astra `xhigh`, Fable `high`, Grok 4.7 `xhigh`).
- Auto-detects the host backend in priority order: **T3 Code** first, **Herdr** (`HERDR_ENV=1`) second. Stops with a clear error outside both; does not fall back to headless CLI commands.
- Stage 1 runs independent fresh-context analysis; Stage 2 runs totally blind cross-critique (`Response A-D`, randomized labels, rotated display order, 4-line trailer with `Top Pick`); Stage 3 runs at most once (`Critique 1-4`) when `--deep` is set, seats disagree on `Top Pick`, or any valid Stage 2 trailer reports `New Blocking Evidence != None`, `Formal Dissent != None`, or at least two seats report `Status: Open disagreement`.
- Uses `skills/ai-council/helpers/council_state.py` for split host/seat run folders, working-tree mutation snapshots (supporting dirty repos), label assignment/rotation + blind Markdown output, prompt rendering with `--allow` leak-scan and T3 UTF-16 budget checks, capture verification, label-only Stage 2 trailer evaluation, and end-of-synthesis unblinding.
- Immediately reports and retires any seat that hits quota, rate limits, or a disabled provider; preserves every `Formal Dissent` verbatim.
- Writes no project reports by default (only a temporary git-ignored seat folder for prompt/packet files that `cleanup-run` deletes at run end, while secret label maps stay outside the project); `--save` or `--path <dir>` writes `stage1/`, `stage2/`, optional `stage3/`, `anonymization-map.json`, and `synthesis.md`. `--no-save` is an accepted compatibility no-op.

**Callers:**
- User-invoked directly, or invoked with user confirmation from `skills/blueprint/SKILL.md` (Step 3 Stage A) for first-principles plan review (also named as an option by `/huh`, `/architect`, and `/blast-radius`)


## Review Principles Interface

**Path:** `skills/codereview/principles/*.md`

**Files:** `correctness.md`, `security.md`, `architecture.md`, `clean-code.md`, `performance.md`, `reliability.md`

**Behavior contract:**
- Each file contains review principles for one domain
- Subagents read these files during analysis and use them as a lens, reporting only problems that matter in the change
- Files are short markdown lenses: principle names, heuristics tables, severity guidance, and when not to flag

**Callers:**
- `skills/codereview/SKILL.md` — Phase 2: each domain subagent reads its principle file (story readability reads `shared/story-readability.md`)
- `skills/quick-review/SKILL.md` — Phase 2: the correctness and security subagents read `correctness.md` and `security.md`

**Note:** Quick-review reaches into `skills/codereview/principles/` for its principle files. This is an intentional cross-skill dependency — the principles are shared content, not codereview-exclusive. If the principles directory is moved or restructured, both skills must be updated.

## Commit Skill Interface

**Invocation:** `/commit`

**Behavior contract:**
- Keeps every atomic commit focused on one single unit of work — never squashes
  or bundles distinct units into one commit to keep commit count low.
- Uses OneFlow Option 3 multi-level nested merge bubbles (Book on `main` ->
  Chapters -> Sub-Chapters -> Atomic commits; 3+ levels are desirable, minimum
  bubble size is 2 entries at every level).
- When merging a branch whose parent moved ahead, rebases onto the parent tip
  first with `git rebase --rebase-merges <parent-branch>` (never plain
  `git rebase`, which flattens inner bubbles) before `git merge --no-ff`.
- Never rewrites commits already on the parent branch and never pushes without
  express current-turn authorization.

**Callers:**
- `skills/retrospective/SKILL.md` — Final Steps, step 2 (for committing approved improvements)
- `skills/devlog/references/write-mode.md` — publishing a post
- `skills/restructure-commit/SKILL.md` — reads the commit message format and the
  OneFlow Option 3 merge rules from `skills/commit/SKILL.md`
- `skills/joesys-mode/SKILL.md` — Ask First: every commit that the mode makes

## Restructure Commit Interface

**Invocation:** `/restructure-commit [<commit-range or hashes> | --branch [<base>] | --toc [<base>]]`

**Behavior contract:**
- **Mode A (Tip Regrouping):** groups one continuous run of loose unmerged
  commits ending at `HEAD`, plus any new uncommitted work, into one OneFlow
  Option 3 merge bubble via `git cherry-pick`. Never regroups merge commits or
  commits already inside a bubble.
- **Mode B (Branch Table of Contents, `--branch` / `--toc`):** rebuilds a
  feature or phase branch (`<base>..<branch>`) into a uniform, lossless 3-level
  Book Table of Contents (Chapters -> Semantic Sub-Chapters -> every original
  atomic commit preserved 1-to-1 verbatim) using `git commit-tree` via
  `skills/restructure-commit/helpers/dag_rewrap.py` (`inspect`, `validate`,
  `build`) and the 4-layout guide in
  `skills/restructure-commit/references/book-toc-examples.md`.
- Never squashes or drops atomic single-unit commits (forbids Mistake 1
  over-squashing and Mistake 2 raw dev-time wrapping without semantic
  sub-chapters), audits merge triviality (`merge^{tree} == p2^{tree}`), builds
  on an isolated temp branch, and passes 6 verification invariants (including
  empty diff and lossless commit count) before moving the target branch.
- Uses the message format and OneFlow Option 3 rules (including
  `git rebase --rebase-merges` before `--no-ff`) from `skills/commit/SKILL.md`.
- Shows the full plan (Level 1 Chapters, Level 2 Sub-Chapters with atomic
  counts, and Level 3 atomic sample in Mode B) and waits for approval before
  rewriting history.
- Never pushes. A force push after the rewrite needs its own explicit approval.

**Callers:**
- `skills/commit/SKILL.md` — suggests it in one line when recent commits look
  related; never invokes it automatically

## Interaction Review Interfaces

**Invocation:** `/interaction-review [session <id> | since YYYY-MM-DD | trend]`

**Behavior contract:**
- Analyzes JSONL session transcripts from the active host (`~/.claude/projects/<project-dir>/`, `~/.codex/sessions/`, or Antigravity `<appDataDir>/brain/<conversation-id>/.system_generated/logs/transcript.jsonl`)
- Produces dual-format reports: `docs/interaction-review/YYYYMMDD-interaction-review.md` (and `.html`)
- Reads previous reports from `docs/interaction-review/` for continuity tracking
- Does NOT modify source code, CLAUDE.md, or memory — suggestions only

**Callers:**
- None currently — this skill is user-invoked only

**Outbound interfaces (soft):**
- Devlog scrap: offers `/devlog scrap --from-context interaction-review findings` after report generation
- Preferences: loads shared + skill-specific preferences in Phase 0
- HTML render: calls `scripts/html_render.py` in Phase 4

## Human Review Guide Interface

**Invocation:** `/human-review-guide [PR#<number> | <path>] [--with-review] [--calibrate]`

**Behavior contract:**
- Analyzes diffs, files, or directories to produce a guided reading order for human reviewers
- Classifies chunks into 4 attention tiers: DECIDE, READ, SKIM, SKIP
- Deep analysis only on DECIDE and READ chunks
- `--with-review` checks the current session for `/codereview` output — never auto-triggers `/codereview`
- Produces terminal markdown (≤5 files and ≤200 lines) or HTML report (larger)
- Does NOT modify source code, does NOT perform code review, does NOT make decisions for the reviewer

**Callers:**
- None currently — this skill is user-invoked only

**Outbound interfaces (soft):**
- Preferences: loads shared + skill-specific preferences in Phase 0
- Code-review findings: optionally consumes `/codereview` output from session context (via `--with-review`)
- HTML render: calls `scripts/html_render.py` in Phase 3.7

## Handoff Skill Interface

**Invocation:** `/handoff [--full | --compact] [--interactive] [--for self|agent|human] [--target auto|claude|codex|antigravity|generic] [--include-diff] [--output <path>]`

**Resume:** `/handoff resume [<file>]`

**Behavior contract:**
- Creates a schema-version-1 Markdown checkpoint under `.handoffs/` by default.
- Stores deterministic repository state as compact JSON in the
  `repository_snapshot` frontmatter field.
- Uses one canonical artifact schema for `self`, `agent`, and `human`
  audiences; target differences are confined to Target Bootstrap.
- Without a resume path, selects the newest valid handoff matching the current
  project identity.
- Continues the recorded next action automatically for `exact` and safely
  `advanced` repository states.
- MUST stop before mutation for `drifted` state.
- Treats `unverifiable` state as a warning that requires relevant-file
  inspection before continuation.
- Never overwrites an existing handoff and never edits `.gitignore`
  automatically.
- Does not auto-invoke sibling skills or commit, push, publish, or share the
  artifact.

**Stable enum values:**
- Audience: `self`, `agent`, `human`
- Target: `auto`, `claude`, `codex`, `antigravity`, `generic`
- Detail: `operational`, `full`, `compact`
- Drift: `exact`, `advanced`, `drifted`, `unverifiable`

**Callers:**
- None currently — this skill is user-invoked only

## Create Verification Skill Interface

**Invocation:** `/create-verification-skill [<app or folder>]`

**Behavior contract:**
- Writes one project-local skill, `verify-<app>`, to the project skill folder
  that the running host reads.
- The generated skill has six sections (Launch, Doctor, Drive, Evidence,
  Cleanup, Helpers) and a feature map under `features/`.
- Runs the generated skill once before it reports. Without that run, it
  reports a draft.
- Labels every proof `live` or `fake` for each outside service.
- Never reads secrets, never changes product code, and never commits or pushes.

**Callers:**
- None currently — this skill is user-invoked only

## Create Formal Verification Skill Interface

**Invocation:** `/create-formal-verification-skill [<area, file, or bug>]`

**Behavior contract:**
- Verifies one property of the code with a model checker, a prover, or
  another verifier, and writes one project-local skill, `formal-<area>`, to
  the project skill folder that the running host reads.
- The `formal-` prefix keeps its output apart from the `verify-<app>` skills
  that `/create-verification-skill` writes.
- The generated check command fails when the covered code differs from the
  code at the recorded sync commit.
- Breaks the real code on purpose once, to show that the generated skill
  catches the break, and then restores the code.
- Asks before it installs a tool. Never changes product code unless asked,
  and never commits or pushes.

**Callers:**
- None currently — this skill is user-invoked only

## Joesys Mode Interface

**Invocation:** `/joesys-mode [<task>]`

**Behavior contract:**
- Restates the user's goal first, then follows one of four step lists
  (Investigation, Bug fix, Feature, Refactoring). Each list ends with a check.
- Holds 32 principles in three phases. They come before the step lists.
- The project's own rules and the user's current message win over the mode.
- Never pushes and never opens a pull request without approval in the current
  message.
- Runs `/commit` for every commit. Names `/explain` and
  `/create-verification-skill` as options and never runs them.

**Callers:**
- None currently — this skill is user-invoked only

---

**Rules:**
- Before changing any interface listed above, check all callers.
- If a caller uses "skip silently if skill unavailable," the interface
  is soft — breaking it won't cause errors, just lost functionality.
- If a caller depends on the result, the interface is hard — breaking
  it will cause visible failures.

## Why Interface

**Invocation:** `/why [<question, file, symbol, or line range>]`

**Behavior contract:**
- Answers why code is built the way it is, with a citation and one of five
  confidence tiers (Stated, Supported, Inferred, Guess, Unknown) on every
  claim. The answer comes first.
- Always searches two sources: the version control history, and the
  project's own written record. Searches an outside source only when the
  host already has a connector for it.
- Reports each search that found nothing, including a repository without
  pull requests.
- Reads only. Changes no file in the project and never writes to an outside
  service.

**Callers:**
- None currently — this skill is user-invoked only

## Blast Radius Interface

**Invocation:** `/blast-radius [--commit <hash> | --pr <number> | <description>]`

**Behavior contract:**
- Finds what a change could break outside its own diff, and the one fact
  that the change is safe because of.
- Proves that fact with a script or a test that runs the real code, or
  writes `unproven`. Every fact carries one of five proof levels: Said,
  Pointed, Walked, Ran, Reproduced.
- Names `/why` and `/ai-council` as options. It
  runs none of them by itself.
- Changes no product code. Leaves its proof script uncommitted and names it
  in the reply. Never commits or pushes.

**Callers:**
- None currently — this skill is user-invoked only

## Benchmark Checklist Interface

**Invocation:** `/benchmark-checklist [<claim, script, or two options>]`

**Behavior contract:**
- Tests a measured performance number with seven questions, each answered
  from a run: the limit, the tuning, the arithmetic, the errors, the
  repeat runs, the share of the whole, and whether the work ran at all.
- The verdict is one of four words: faster, slower, no measurable
  difference, or inconclusive. Every number carries its run count and its
  range.
- A rough number needs one run, and still answers the questions about
  errors and about whether the work ran.
- Changes no product code. Asks before it installs a tool, and before it
  puts load on a shared or paid service.

**Callers:**
- None currently — this skill is user-invoked, or loaded when a measured
  number is about to be reported

## Maintain Verification Skill Interface

**Invocation:** `/maintain-verification-skill [<skill name or folder>]`

**Behavior contract:**
- Works on a project-local `verify-<app>` skill that
  `/create-verification-skill` wrote, or on any project skill with launch
  and drive sections and a feature map. Without one, it stops and points to
  `/create-verification-skill`.
- Reads the source of every feature and drives every feature once in the
  real app. Corrects only what a run proved.
- Ends with one outcome: `clean`, `changed`, or `blocked`, and says how
  many features it drove out of how many.
- Updates the `run` and `not run` marks in the feature map index.
- Edits only the verification skill's own folder. Never edits product
  code, and never commits or pushes.

**Callers:**
- `skills/create-verification-skill/SKILL.md` — Step 5 report (a pointer
  only; it does not run this skill)

## Architect Interface

**Invocation:** `/architect [--local] [--save [--path <folder>]] <what to design>`

**Behavior contract:**
- Produces one design package for new code: the caller's usage, a type
  sketch with `not implemented` bodies, the module map, and the reasons.
  The package has the nine sections of
  `skills/architect/references/design-package.md`.
- Compares at least two candidates that differ in their whole shape. One
  comes from a subagent of the host. The others come from other models
  through `shared/cross-model-dispatch.md`, unless `--local` is set.
- Designs and stops. Writes no code file in the project, and never
  implements, commits, or pushes. `--save` writes the package to
  `docs/architect/<short-name>.md`.
- Names `/explain`, `/why`, and `/ai-council` as
  options. It runs none of them by itself.

**Callers:**
- None currently — this skill is user-invoked only

## Security Audit Interface

**Invocation:** `/security-audit [<path>] [--include <ignored path>] [--out <folder>]`

**Behavior contract:**
- Audits a codebase for security flaws by reading its source. It sends no
  request to a running app, changes no file in the project, applies no fix,
  and never commits or pushes.
- Uses the roles of `shared/model-defaults.md` § Security Audit Roles across
  four providers: four finders that work alone (Claude, Codex, Grok,
  Antigravity), the host as the writer that checks every candidate against
  the code, and a reviewer from the other provider. Writer and reviewer
  exchange at most two rounds. What is still open is printed as two views.
  Per-finder prompt rules for Finder 3 (Grok) and Finder 4 (Antigravity), a
  manual run in the interactive Codex program, and two fallback reviewers are
  described in `skills/security-audit/references/extra-runs.md`.
- Runs the other models in the background with no time limit, through
  `skills/security-audit/helpers/finder_runs.py`, which also reports
  whether each run is working, idle, crashed, or ended without a complete
  answer, and why: an error event, a refusal, or a step that needed
  approval. It takes the answer from an answer file, from the last `result`
  event (`--stream-result`), from Grok's `text` events (`--grok-result`), or
  from the whole output (`--stdout-result`).
- Writes one self-contained HTML report with no script into
  `.security-audit/<date>-<commit>/report.html`, from
  `skills/security-audit/references/report-template.html`. The folder holds
  a `.gitignore` file so that git ignores it.
  `skills/security-audit/helpers/report_tools.py` colours the code blocks,
  fills the navigation and the pictures from labels on each finding, and
  checks the page and every code quote. Next to the page it writes
  `report.sarif` (SARIF 2.1.0, for GitHub code scanning). The skill never
  uploads it.
- Never opens a secret file and never prints a secret value. Offers three
  scanner tools and never installs one.

**Callers:**
- None currently — this skill is user-invoked only

## Teach Me Interface

**Invocation:** `/teach-me [<topic> | <path | symbol | codebase question> | resume <slug-or-path>] [--mastery] [--save] [--path <dir>] [--no-html]`

**Behavior contract:**
- Teaches general concepts and codebase topics from first principles using the Socratic method: short diagnostic (with cold-start early exit), 0–5 ASCII skill map across 4–10 subskills, one question at a time, strict earned leveling across 2+ independent checks, unannounced spaced review, and devil's advocate probing.
- Explains every needed fact, rule, syntax detail, and exception first in light ELI5 plain English — one idea at a time, leading with an everyday analogy and a tiny concrete example and naming technical terms last — before asking a reasoning question (with a no-hidden-facts check before every teaching question), and judges mental model rather than English polish (`shared/report-style.md`).
- Stays strictly read-only on tracked project files (allows isolated scratch checks or read-only verification for hands-on exercises) and chat-only by default.
- Ends every completed or early-stopped session with an evidence-backed Performance Assessment Report (Progress Snapshot, What You Did Well, Where You Struggled, Likely Blind Spots, What to Drill Next) and a compact `Resume State` block when incomplete.
- Saves `docs/teach-me/<topic-slug>.md` plus a best-effort HTML companion (`scripts/html_render.py`, unless `--no-html`) only when `--save` is passed or the learner explicitly asks to save progress or the report; `/teach-me resume <slug-or-path>` restores saved state and prior blind spots.

**Callers:**
- None currently — this skill is user-invoked (or auto-selected on explicit tutoring requests after confirming intent)

**Outbound interfaces (soft):**
- Devlog scrap: optionally suggests `/devlog scrap --from-context` in one line on wrap-up if a surprising insight surfaced (never auto-runs)
- Preferences: quietly loads `.claude/skill-context/preferences.md` and `.claude/skill-context/teach-me.md` (checking `.agents/skill-context/` first in Antigravity)
- HTML render: calls `scripts/html_render.py` on opt-in file saves unless `--no-html` or `html_report: off`

## Blueprint Interface

**Invocation:** `/blueprint [<idea, project, or feature> | phase <N> <path-to-blueprint.md>] [--small | --full] [--council | --no-council] [--no-check] [--path <dir>]`

**Behavior contract:**
- Runs a Model Preflight Check against `shared/model-defaults.md` § Planning Approved Models (Neon `xhigh`, Fable `high+`, Astra `xhigh`): silent on confirmed match, hard pause on confirmed mismatch, and strict pause on Full Blueprints / Phase Plans / unknown scope when effort is hidden (1-line notice on `--small` features).
- Explores the codebase or parent blueprint before asking (`Look Before You Ask`, strict facts-vs-decisions split using fresh read-only subagent lookups when needed), sizes the work adaptively (`small-feature`, `full-blueprint` with ordered progressive phases, or `phase-plan` for Phase `<N>`) with **no fixed question cap**, states an inferred **Assumed Baseline** instead of quizzing obvious basics, and interviews one question at a time until the decision frontier is empty — using a dynamic progress bar, a **Question Worthiness Gate** (with Nod-Along Test, Ungrillable escape hatch, and Anti-Passivity Check), 8 **Architectural & Blindspot Lenses**, and plain ESL-friendly decision cards (issue + structural context, viable options with pros/cons, recommendation with stated trade-off).
- On Full Blueprints and Phase Plans, offers `/ai-council` first-principles stress testing (or saves the draft and asks the user whether to run `/ai-council` themselves or skip when outside T3 Code and Herdr), followed by a fresh-eyes Builder Check subagent (`skills/blueprint/references/builder-check-brief.md`) after consensus.
- Writes canonical Markdown (`docs/plans/YYYY-MM-DD-<topic-slug>.md`, or `-phase-<N>.md`) containing an explicit `/joesys-mode` Implementation Handoff section, and renders a zero-dependency single-file self-contained HTML companion via `skills/blueprint/helpers/render_blueprint.py --verify`.
- Hard Gate: writes no product code, scaffolds nothing, installs no packages, and stops after approval (never starts coding in the same turn).

**Callers:**
- None currently — this skill is user-invoked only

**Outbound interfaces (soft):**
- AI Council: offers `/ai-council` first-principles review at Step 3 Stage A on Full Blueprints and Phase Plans
- Implementation handoff: embeds `/joesys-mode` (and optional `/architect` or `/blueprint phase <N>`) inside every generated plan
- Preferences: quietly loads `.claude/skill-context/preferences.md` (checking `.agents/skill-context/` first in Antigravity)

## Field Study Interface

**Invocation:** `/field-study [--teach | --explain | --review] [--voice <speaker>] [--music <path> | --no-music] [--1080p | --720p-only | --4k-only] [--out <dir>] [--since <range>] [--auto] <topic or path>`

**Behavior contract:**
- Clarifies video intent whenever unclear: **Teach** (`teach`), **Explain a process** (`explain`), or **Review guide for a decision** (`review`). Works for game development and general technical/creative topics.
- Mines git history (commits, diffs, reverts, ADRs, devlog scraps), chat/session history (Claude Code, Codex, and Antigravity `transcript.jsonl`), and existing workspace captures/docs first (optionally via parallel read-only subagents for wide histories, scoped by `--since <range>`), checks local tooling via `skills/field-study/helpers/field_study_studio.py doctor`, and asks before downloading Kokoro ONNX models or creating the cached Python 3.12 environment (`~/.cache/field-study/`).
- Writes a declarative `storyboard.json` using the 8 slate-and-gold editorial layouts (`title`, `full`, `callout`, `split`, `trio`, `aside`, `metrics`, `closing`) and pauses for quick script/storyboard approval before rendering unless `--auto` is set.
- Synthesizes narration locally with `kokoro-onnx` (default `af_heart`, content-hash cached, pronunciation overrides kept separate from exact on-screen captions), mixes voice with a subtle ducked procedural ambient bed by default (`--music <path>` or `--no-music` to override), renders a chaptered **4K master + 720p share MP4** pair alongside `.srt` subtitles and `viewing-notes.md`, and verifies output integrity + visually inspects `QC.jpg` before delivery.

**Callers:**
- None currently — this skill is user-invoked only

**Outbound interfaces (soft):**
- Preferences: quietly loads `.claude/skill-context/preferences.md` and `.claude/skill-context/field-study.md` (checking `.agents/skill-context/` first in Antigravity)

## World Book Atlas Interface

**Invocation:** `/world-book-atlas [<topic, setting, or world.json>]`

**Behavior contract:**
- Designs, builds, revises, and verifies illustrated fictional world books, interactive lore bibles, and clickable vector atlases (`references/reader.md`, `references/atlas.md`, `references/delivery.md`).
- Maintains persistent IDs across prose, timelines, factions, captions, and map hotspots; pairs a dark illustrated reader (`assets/reader.html`) with light `1800 x 1360` vector SVG map plates; and compiles a portable offline `file://` edition plus rebuildable `.zip` archive using standard-library Python (`skills/world-book-atlas/helpers/build.py`).
- Optionally runs an offline Playwright verifier (`skills/world-book-atlas/helpers/proof.cjs`) at 1440 px and 375 px to validate links, keyboard/mouse map controls, SVG text bounds and overlaps, 3600 x 2720 PNG plates, and searchable `atlas.pdf` export.

**Callers:**
- None currently — this skill is user-invoked only

**Outbound interfaces (soft):**
- Preferences: quietly loads `.claude/skill-context/preferences.md` and `.claude/skill-context/world-book-atlas.md` (checking `.agents/skill-context/` first in Antigravity)

