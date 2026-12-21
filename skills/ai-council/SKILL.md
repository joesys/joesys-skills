---
name: ai-council
description: "Use when the user invokes /ai-council in T3 Code or Herdr to run an adaptive multi-stage blind deliberation across four frontier AI models (Neon, Astra, Fable, Grok 4.7) and synthesize consensus, trade-offs, and verbatim formal dissents. Requires T3 Code or Herdr."
---

# AI Council Skill

Run an adaptive, multi-stage blind deliberation across four frontier AI models — **Neon**, **Astra**, **Fable**, and **Grok 4.7** — using your host environment's native orchestration (**T3 Code** first, **Herdr** second). Each model thinks independently in Stage 1, critiques anonymized peer answers blindly in Stage 2, runs an optional Stage 3 runoff only when unresolved evidence or dissents remain, and surfaces every strong minority protest verbatim.

## Plugin Root

`${CLAUDE_PLUGIN_ROOT}` is the plugin root. If that is not a real folder path, your host did not fill it in; use the folder two levels above this SKILL.md instead. Every `shared/...`, `scripts/...` and `skills/...` path in this skill is under the plugin root, never under the project's working directory.

## Write for Humans

Write everything a person reads in plain English for a reader who uses English as a second language. Follow `shared/report-style.md`.

## Ground Rules

- **Single source of truth for seats:** Read `shared/model-defaults.md` § AI Council Seats for the pinned model IDs, effort options, and Herdr flags (Neon `xhigh`, Astra `xhigh`, Fable `high`, Grok 4.7 `xhigh`). Always pass effort explicitly. Never hardcode a second copy or silently substitute another model.
- **Dispatch to the council.** Do not answer the question yourself instead.
- **Treat all four seats as peers.** The host acts as a neutral clerk: draft synthesis from anonymous labels first, report explicit vote denominators, preserve every `Formal Dissent` verbatim, and put any host fact-check or disagreement in its own labeled section.
- **Never drop a seat silently.** If any seat hits quota, rate limits, auth errors, or a disabled provider, immediately tell the user which seat was skipped and why (include the raw first error line), retire it for remaining rounds without retrying in-run, and keep any answers or dissents it completed in earlier rounds.
- **Keep the user informed.** Post a brief one-line progress update at each stage launch and completion (e.g., `Stage 1 complete (4/4); launching Stage 2 blind critique`) so the user is not left waiting in silence during multi-minute runs.
- **No project reports by default.** Do not write report files unless the user asks (`--save` or `--path <dir>`). The only temporary project write during a run is a git-ignored `<SEAT_DIR>` for prompt/packet files, which `cleanup-run` deletes at the end of the run (including on error or cancellation).
- **Deterministic helper:** Resolve `<HELPER>` to the absolute path of `skills/ai-council/helpers/council_state.py` under the plugin root. Invoke it with `python3` (falling back to `python` on Windows).

## Invocation

```text
/ai-council [--deep] [--save] [--path <dir>] [--no-save] <question>
```

| Flag | Meaning |
|---|---|
| `--deep` | Force one Stage 3 runoff after Stage 2 (when at least 2 valid seats remain). |
| `--save` | Write the council report and round transcripts to `docs/ai-council/YYYYMMDD-<topic>/`. |
| `--path <dir>` | Implies `--save` and writes under `<dir>` instead of `docs/ai-council/`. Relative paths resolve from the current working directory. |
| `--no-save` | Accepted compatibility no-op (saving is already off by default). Reject if combined with `--save` or `--path`. |

If the question is empty or unclear, ask the user to clarify.

Read `.claude/skill-context/preferences.md` if present. Apply its communication style to the final synthesis only. Seats receive the question without preferences so each model reasons in its own way.

## Phase 0: Detect Backend, Context, and Audit Snapshot

### 1. Environment Detection (`T3 Code` -> `Herdr`)

Check in strict priority order:

1. **T3 Code (highest priority):** Use T3 Code when T3 orchestration tools (`orchestrator_capabilities`, `delegate_task`) are present, OR when `T3CODE_THREAD_ID` / `T3_ACP_MCP_NODE` is set in the environment. **If both T3 Code and Herdr are present, T3 Code wins.** Once any T3 launch is attempted, never fall through to Herdr (falling through risks double-launching seats).
2. **Herdr (second priority):** Use Herdr ONLY when T3 Code is absent AND `test "${HERDR_ENV:-}" = 1` succeeds with `herdr` on `PATH`. Do not control an external Herdr session when `HERDR_ENV` is unset. Announce to the user that `/ai-council` is using Herdr before creating a tab.
3. **Neither available:** Stop immediately and tell the user clearly: `/ai-council` requires T3 Code or Herdr (`HERDR_ENV=1`). Do not fall back to headless CLI commands.

### 2. Run Folders (Split Host vs. Seat) & Working-Tree Audit Snapshot

Initialize two separate folders via the helper:

```bash
python3 <HELPER> init-run --cwd "$PWD"
```

Read `host_dir` (`<HOST_DIR>`) and `seat_dir` (`<SEAT_DIR>`) from the printed JSON:
- **`<HOST_DIR>` (outside the project, never shared with any seat):** holds `run-meta.json`, `git-before.json`, secret label maps (`stage*-prep.json`), `stage*-responses.json`, raw captures, and Herdr tab IDs. Keeping this outside `<SEAT_DIR>` ensures no seat can peek at which model wrote which response.
- **`<SEAT_DIR>` (inside the project, verified git-ignored):** holds **only** non-secret prompt and packet files (`prompt-s*.md`, `stage2-packet-*.md`). `init-run` reuses an existing git-ignored `temp/`, `tmp/`, or `.tmp/` folder if one exists, otherwise creates a self-ignoring `.ai-council-tmp/<run>/` (with its own `.gitignore` containing `*`) and prunes stale runs older than 24 hours. Because seats already operate in the project cwd, no `--add-dir` flag is needed.

Capture a working-tree snapshot before Stage 1 (works cleanly on dirty repositories — a clean git status is **not** required):

```bash
python3 <HELPER> git-snapshot --cwd "$PWD" --out <HOST_DIR>/git-before.json
```

Note honestly to yourself and in any failure note:
- On **T3 Code**, `interactionMode: "default"` relies on prompt prohibitions plus this before/after diff check, not a kernel read-only sandbox.
- On **Herdr**, only Codex runs in `--sandbox read-only`; Neon, Fable, and Grok run in `auto` mode (which can auto-approve edits) and rely on prompt prohibitions, Grok's `--deny` rules, Neon's `--sandbox`, and this before/after `git-compare` audit (see `shared/model-defaults.md` § AI Council Seats). Never use full-bypass flags (`--dangerously-skip-permissions`, `bypassPermissions`, `--always-approve`) by default.

### 3. Gather Context Bundle

Gather the shared facts all seats need before Stage 1; this needs no approval. For a project question, inspect relevant files and record `git rev-parse HEAD` if in a git repository. For a general technical question, gather recent facts if available. Keep the context bundle concise and identical for every seat, and save the context bundle plus the refined and verbatim original question to `<HOST_DIR>/context.md` so `render-stage` can reuse it cleanly in Stages 2 and 3.

## Seat Prompt Safety Bans (Every Stage)

Include these rules verbatim in every seat prompt across Stages 1, 2, and 3:

- Do NOT edit, create, or delete any files in the repository. Read-only analysis only.
- Answer directly in your final response. Do NOT ask the user questions, do NOT write a plan artifact, and do NOT stop for approval.
- Do NOT invoke `/ai-council`, `delegate_task`, or any subagents or child threads.
- Do NOT inspect sibling threads, sibling Herdr panes, or T3 provider logs.
- Do NOT reveal or mention which AI model, lab, or provider you are.
- Do NOT address the user by name.

## Backend Dispatch Contracts

### Backend A: T3 Code

1. **Preflight capabilities:** Call `orchestrator_capabilities` once. Check each seat pinned in `shared/model-defaults.md` § AI Council Seats.
   - If a pinned model ID is missing from the shortened list (`omittedModels > 0`), run a targeted `orchestrator_capabilities` call with `search` for that ID before treating it as missing.
   - Judge a disabled provider from its `constraints` field (e.g., `Provider instance is disabled.`), never from an empty `models` array.
   - For the **Grok 4.7** seat, accept either enabled provider serving `grok-4.7`: check `grok` (`reasoningEffort: "xhigh"`) first, then `cursor` (`reasoning_effort: "xhigh"`). Both serve the same pinned `grok-4.7` model — pick one and never launch both for the same seat.
   - Skip any disabled or missing pinned seat immediately, notify the user with the exact reason, and never substitute another model.
2. **Parallel async launch:** Launch every eligible seat in one turn via `delegate_task` — **including the host's own model family** (so every seat gets identical isolation and its pinned effort).
   - Required fields: `mode: "async"`, `interactionMode: "default"`, explicit `target.providerInstanceId`, `target.model`, and `target.options` from `shared/model-defaults.md` § AI Council Seats.
   - **Opaque identifiers (prevent anonymity leaks):** Use neutral titles (`Council Stage <N> - Seat <1..4>`) and opaque `clientRequestId` values (`council-<run>-s<N>-<1..4>`). Never put a model or provider name in `title` or `clientRequestId` because T3 embeds them in child thread IDs.
   - Always start a **fresh `delegate_task`** for every stage. Never use `t3_thread_send` for Stage 2 or Stage 3.
   - **ACP stdin bridge:** If `delegate_task` is not directly bound as a tool and `T3_ACP_MCP_NODE` is set, pass the JSON payload on stdin (`acp-mcp-call delegate_task -`) so large prompts avoid shell argument limits.
3. **Wakeup collection:** Follow the returned `next` instruction. Do **not** poll (`task_status`, `sleep`, timers). End your turn after launching a stage. As each wakeup arrives, record the result in `<HOST_DIR>`, read `task_status` (or `t3_thread_read` with `nextTextOffset` if `textTruncated` is true) when a wakeup omits or truncates the body, tell the user which seats remain pending, and advance only once every launched seat reaches a terminal state.
   - If a seat stops on a pending question or approval, `task_cancel` it and treat it as skipped.
   - If a seat fails (quota, rate limit, auth, timeout, error), notify the user immediately with the first error line and retire it for the rest of the run.

### Backend B: Herdr (`HERDR_ENV=1`)

1. **Dedicated 2x2 grid tab per stage:** Create one background tab without stealing focus, then split into a **2x2 grid** (never 4 narrow side-by-side columns):
   ```bash
   # TL = result.root_pane.pane_id from `herdr tab create`
   herdr tab create --no-focus --cwd "$PWD"
   herdr pane split --pane <TL> --direction right --cwd "$PWD" --no-focus   # -> TR (result.pane.pane_id)
   herdr pane split --pane <TL> --direction down  --cwd "$PWD" --no-focus   # -> BL (for 3-4 active seats)
   herdr pane split --pane <TR> --direction down  --cwd "$PWD" --no-focus   # -> BR (for 4 active seats)
   ```
   - Seat order: seat 1 = TL, seat 2 = TR, seat 3 = BL, seat 4 = BR. For 3 active seats omit `BR`; for 2 active seats make only the right split (`TL` + `TR`).
   - Run `herdr pane layout` once if you need to confirm roughly equal panes (adjust with `--ratio <FLOAT>` only if uneven).
   - Record the created tab ID (`result.tab.tab_id`) in `<HOST_DIR>` so cleanup closes **only** council-owned tabs.
2. **Start fresh interactive agents & handle first-run dialogs:** Before Stage 1, tell the user: *"First runs may show login, folder-trust, or permission dialogs in Herdr tab `<TAB_ID>`. Please answer them there; I will not answer dialogs automatically."*
   Launch each active seat with `herdr agent start <name> --kind <KIND> --pane <PANE_ID> -- <FLAGS>` using the exact `--kind` (`agy`, `codex`, `claude`, `grok`) and flags from `shared/model-defaults.md` § AI Council Seats (**never** pass `--add-dir` to any seat — prompts live inside the git-ignored `<SEAT_DIR>` in cwd). Choose opaque names matching `[a-z][a-z0-9_-]{0,31}` (e.g., `council-s1-1`). Record each seat's session ID from `result.agent.agent_session.value`.
   - If a seat returns `agent_not_ready` at startup, do **not** retire it immediately: name the tab and pane, ask the user to clear the startup dialog there, and re-check status until `idle` / ready (when inspecting `herdr agent list`, filter safely with `a.get("name", "").startswith("council-")` because agents in other workspaces may omit `name`). Retire the seat only if the user asks to skip or it remains unready.
3. **File-backed prompt delivery & two-step wait:** Write each seat's full prompt to `<SEAT_DIR>/prompt-s<N>-<idx>.md` and send a short prompt (under 500 bytes, never starting with `/`) telling the agent to read that file completely and place the plain lines `COUNCIL-ANSWER-BEGIN` and `COUNCIL-ANSWER-END` alone on their own lines around its complete final answer (no angle brackets, which Markdown renderers strip). Use a two-step wait so a brief `blocked` state is never mistaken for completion:
   ```bash
   herdr agent prompt <NAME> "Read <SEAT_DIR>/prompt-s<N>-<idx>.md in full and follow every instruction inside it. Put COUNCIL-ANSWER-BEGIN on its own line before your final answer and COUNCIL-ANSWER-END on its own line after it." --wait --until working --until blocked --timeout 60000
   herdr agent wait <NAME> --until idle --until done --timeout 2400000
   ```
   Read each seat's status and session ID directly from its `herdr agent wait` JSON (`result.agent.agent_status`, `result.agent.agent_session.value`), or filter `herdr agent list` safely via `a.get("name", "").startswith("council-")`. If a seat is still `blocked`, tell the user which pane needs attention instead of treating it as finished; never type approvals automatically and never blindly resend a stalled prompt.
4. **Capture transcript-first, screen-fallback second:** Alternate-screen TUIs (`claude`, `grok`) truncate long answers in terminal scrollback, and Antigravity's `transcript_full.jsonl` holds full responses that compact `transcript.jsonl` shortens. Read the CLI's own session transcript first:
   ```bash
   python3 <HELPER> read-transcript --kind <KIND> --session <SESSION_ID> --cwd "$PWD" [--expect-trailer]
   ```
   Only if `read-transcript` reports `transcript_not_found`, fall back to screen capture:
   ```bash
   herdr agent read <NAME> --source recent-unwrapped --lines 2000 > <HOST_DIR>/raw-s<N>-<idx>.txt
   python3 <HELPER> check-capture --file <HOST_DIR>/raw-s<N>-<idx>.txt [--expect-trailer]
   ```
   `read-transcript` accepts a trailing begin marker joined to a preamble line and reports errors from the newest marker-bearing message; `check-capture` keeps strict standalone sentinel lines for screen output. Both reject truncation markers (`<truncated N bytes>`), enforce a minimum body length, and validate the 4-line trailer when `--expect-trailer` is set. Treat any failure (`complete: false`), timeout, or `agent_prompt_stalled` as skipped or partial.
5. **Cleanup:** Close the council-owned tab using the positional syntax:
   ```bash
   herdr tab close <TAB_ID>
   ```
   Close the tab before starting the next stage (ensuring fresh context and zero cross-pane peeking) and at run end, including on errors or cancellation. Never close tabs the council did not create.

## Stage 1: Independent Analysis (Fresh Context)

1. Build one shared Stage 1 prompt containing:
   - Role line: `"You are an independent advisor on a 4-model AI council. Give your candid, rigorous analysis. State your position, assumptions, and confidence clearly."`
   - The **Seat Prompt Safety Bans** above.
   - Evidence & length rule: `"For repository questions, cite exact file:line paths or verified command output for every factual claim. For claims outside the repository, cite the source page's own URL (never a search-engine redirect or grounding link), or mark the claim 'from general knowledge, not verified now'. Keep your response concise and focused (target 800-1,400 words) so all peer responses fit cleanly into Stage 2."`
   - Shared context bundle (same for all seats).
   - Refined question + verbatim `"Original question from the user: <verbatim>"`.
2. Dispatch all eligible seats in parallel.
3. When all Stage 1 seats settle, run `python3 <HELPER> git-compare --cwd "$PWD" --before <HOST_DIR>/git-before.json`. If anything mutated, warn the user immediately with the changed paths/diffs (do not auto-revert).
4. **Quorum check:**
   - **0 seats succeeded:** Report all failures plainly and stop.
   - **1 seat succeeded:** Do not run Stage 2. Present that answer clearly labeled as a **single-model review (not a council)** along with the skip reasons for the other seats.
   - **2 seats succeeded:** Warn that the council is **degraded (2/4 seats)** and proceed to Stage 2.
   - **3-4 seats succeeded:** Proceed to Stage 2.

## Stage 2: Totally Blind Cross-Critique (Fresh Context)

1. Write `<HOST_DIR>/stage1-responses.json` mapping active seats to their completed Stage 1 answers (via script, without printing seat-to-answer mappings in your reasoning), then run:
   ```bash
   python3 <HELPER> prepare-stage --responses <HOST_DIR>/stage1-responses.json --stage 2 --out <HOST_DIR>/stage2-prep.json --blind-out <HOST_DIR>/stage2-blind.md
   python3 <HELPER> render-stage --prep <HOST_DIR>/stage2-prep.json --context <HOST_DIR>/context.md --out-dir <SEAT_DIR> [--allow <TERM>...]
   ```
   `prepare-stage` sanitizes explicit self-ID boilerplate, leading operator-name greetings, search-redirect URLs (such as `vertexaisearch.cloud.google.com`), and sentinels (preserving model names that are part of the subject), assigns randomized labels (`Response A`, `Response B`, `Response C`, `Response D`) once for the round, writes seat-name-free `<HOST_DIR>/stage2-blind.md` for blind host reading, and computes **rotated display orders** across reviewers.
   `render-stage` writes `<SEAT_DIR>/prompt-s2-<idx>.md` for every active seat using the exact safety bans, rotated order, and 4-line trailer, and prints **only** paths, `budget`, and `leaks` — **never** the label map (so do not open `stage2-prep.json` directly before synthesis). Pass repeatable `--allow <TERM>` (for example `--allow Google` when Google Hotels is a review source) to silence known subject-matter false alarms in `leak-scan`.
2. **Leak scan & packet budget check (T3 120,000 UTF-16 cap):**
   - Review every warning reported in `leaks` (or run `python3 <HELPER> leak-scan --file <prompt_file> [--allow <TERM>...]` directly) before dispatching Stage 2. Keep mentions that are genuinely part of the question's subject; remove or scrub any accidental seat/provider/redirect leak.
   - Check `budget.fits_inline` (against the safe `115,000` UTF-16 code unit budget, below T3's `120,000` cap). Never silently clip answers mid-text (which destroys trailers and dissents). On T3 Code, if `fits_inline` is `false`, send a short `delegate_task` prompt directing the seat to read `<SEAT_DIR>/prompt-s2-<idx>.md` in full.
   - Each rendered Stage 2 prompt requires every seat to critique every response (strongest claim + weakest assumption or `"no material objection"`), check `Bundle errors`, verify disputed citations, propose one **Best Joint Answer**, and end with the exact 4-line trailer:
     ```text
     Status: <Converged | Open disagreement>
     Top Pick: <short canonical name of your #1 recommendation, 2-6 words>
     New Blocking Evidence: <None | one-line claim absent from every Stage 1 response -> changes: what decision or safeguard changes>
     Formal Dissent: <None | verbatim blocking objection you refuse to concede and insist the human operator hear>
     ```
     Definitions: `Converged` means the evidence supports one top recommendation; `Open disagreement` means two or more options remain that evidence cannot rank; `Top Pick` is the short canonical name of your #1 choice so splits between seats that both wrote `Converged` are caught mechanically; `Formal Dissent` is a blocking objection not adopted by the leading/joint recommendation.
3. Dispatch all surviving seats in parallel (fresh tasks / fresh Herdr tab).
4. After all Stage 2 seats settle, run `python3 <HELPER> git-compare --cwd "$PWD" --before <HOST_DIR>/git-before.json`.
5. Write `<HOST_DIR>/stage2-responses.json` and evaluate mechanically (passing `stage2-prep.json` directly for `--labels` — output uses anonymous labels only and never prints seat names):
   ```bash
   python3 <HELPER> evaluate-stage2 --responses <HOST_DIR>/stage2-responses.json --labels <HOST_DIR>/stage2-prep.json [--deep]
   ```
   - Any seat missing a valid 4-line trailer (including `Top Pick`) is marked **partial** (disclosed in synthesis, excluded from vote counts, triggers nothing).
   - Retain all earlier answers and dissents from any seat that failed or dropped in Stage 2.

## Stage 3: Adaptive Runoff (At Most One Runoff, Fresh Context)

Use the boolean `run_stage3` returned by `evaluate-stage2`:

- **Skip Stage 3** when all completing Stage 2 seats report `Status: Converged`, **agree on the same `Top Pick`** (`distinct_top_picks == 1`), `New Blocking Evidence: None`, and `Formal Dissent: None` (and `--deep` is not set). Go directly to Synthesis.
- **Run Stage 3 once** when at least 2 valid Stage 2 seats remain AND any of:
  - `--deep` is set, OR
  - seats disagree on `Top Pick` (`distinct_top_picks > 1`, `top_pick_split`), OR
  - any valid seat reported `New Blocking Evidence != None`, OR
  - any valid seat reported `Formal Dissent != None`, OR
  - at least 2 valid seats reported `Status: Open disagreement`.
- Hard cap: **3 stages total.** Never run a Stage 4.

When Stage 3 runs:
1. First anonymize Stage 2 answers into a **brand-new label namespace** (`Critique 1` .. `Critique 4`) with blind host output:
   ```bash
   python3 <HELPER> prepare-stage --responses <HOST_DIR>/stage2-responses.json --stage 3 --out <HOST_DIR>/stage3-prep.json --blind-out <HOST_DIR>/stage3-blind.md
   ```
2. **Read `<HOST_DIR>/stage3-blind.md` and `evaluate-stage2`'s `top_picks` BEFORE writing `<HOST_DIR>/stage3-items.md`** (never read seat-keyed JSON). List every `top_pick_split`, `New Blocking Evidence`, `Formal Dissent`, and unresolved split in `<HOST_DIR>/stage3-items.md` so seats explicitly adjudicate every split.
3. Render the rotated Stage 3 prompts and review `leak-scan` output before dispatching:
   ```bash
   python3 <HELPER> render-stage --prep <HOST_DIR>/stage3-prep.json --context <HOST_DIR>/context.md --items <HOST_DIR>/stage3-items.md --out-dir <SEAT_DIR> [--allow <TERM>...]
   ```
4. Dispatch all surviving seats in parallel (fresh tasks / fresh Herdr tab), verify `git-compare` after completion, and proceed to Synthesis.

## Synthesis (Host as Neutral Clerk)

Draft the synthesis **blind first** by reading the deciding round's seat-name-free file (`<HOST_DIR>/stage2-blind.md`, `<HOST_DIR>/stage3-blind.md`, or `<SEAT_DIR>/prompt-s<N>-1.md`) together with the label-only `evaluate-stage2` output — do **not** read `stage*-responses.json` or `stage*-prep.json` until Step 7. Follow `shared/report-style.md`:

1. **Summary** - 2-3 sentences: what was asked, how many rounds ran, and the overall outcome.
2. **Participation & Quorum** - seats completing each round (e.g., `Stage 1: 4/4`, `Stage 2: 3/4 — Astra skipped on quota`), plus any partial/truncated seats excluded from voting.
3. **Recommendation & Consensus** - the joint recommendation with explicit support, opposition, and silence counts over the deciding round's denominator (e.g., `3/4`). Reserve the word **Consensus** strictly for unanimous agreement on the same `Top Pick` among all completing seats of the deciding round.
4. **Key Trade-offs & Disagreements** - open splits framed fairly with each side's evidence.
5. **Formal Dissents** - copy **every** `Formal Dissent` verbatim with its round (and note if a later round withdrew it). Never omit a dissent from a seat that dropped in a later round. If none, write `None.`
6. **Host Check / Host Note** *(optional, only when needed)* - keep strictly separate from council positions:
   - `Host Check`: direct factual verification of a contested claim, with exact `file:line` or command evidence.
   - `Host Note`: any host-only view not endorsed by a council seat, clearly labeled as host opinion.
7. **Unblinding Legend & Links** - only after drafting sections 1-6, run:
   ```bash
   python3 <HELPER> unblind --prep <HOST_DIR>/stage2-prep.json [--prep3 <HOST_DIR>/stage3-prep.json]
   ```
   Map Stage 1 (`Response A-D`) and optional Stage 3 (`Critique 1-4`) labels back to seat names (`Neon`, `Astra`, `Fable`, `Grok 4.7`) and include clickable T3 thread links for each seat run.

If any seat failed or hit quota, offer a user-driven retry after the report. Optionally suggest `/devlog scrap --from-context` only when something genuinely surprising surfaced.

## Opt-In Report Saving

Write **nothing** to the project directory unless `--save` or `--path <dir>` was passed.

When saving is requested:
- Write to `docs/ai-council/YYYYMMDD-<topic>/` (or under `--path`), adding `-2`, `-3` on collision.
- `<topic>` is 3-5 kebab-case words from the question.
- Save:
  ```text
  docs/ai-council/YYYYMMDD-<topic>/
  ├── stage1/              # raw Stage 1 answers per seat
  ├── stage2/              # raw Stage 2 answers per seat
  ├── stage3/              # raw Stage 3 answers per seat (only if Stage 3 ran)
  ├── anonymization-map.json
  └── synthesis.md
  ```
- Note in the reply that backend T3 threads may still exist even when no project report was saved.

Finally, clean up only run-owned folders (both `<SEAT_DIR>` and `<HOST_DIR>`, plus `.ai-council-tmp/` if this run created it and it is now empty) after presenting (and optionally saving) the synthesis, and also on errors or cancellation:

```bash
python3 <HELPER> cleanup-run --meta <HOST_DIR>/run-meta.json
```
