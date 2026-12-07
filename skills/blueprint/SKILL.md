---
name: blueprint
description: "Use when the user invokes /blueprint or wants to plan a new project, new feature, or next implementation phase through a structured one-question-at-a-time interview in plain ESL-friendly English: clarifying what to build, why (North Star), who it serves, competing approaches, and progressive phases, optionally stress-tested by /ai-council and a fresh-eyes Builder Check, then exported as Markdown and a self-contained single-file HTML plan for review. SKIP if the user only wants detailed code interfaces and types designed (/architect) or wants code written immediately without planning."
---

# Blueprint Skill

Turn a vague idea, new project, new feature, or upcoming phase into a crystal-clear, reviewed plan before writing a single line of code. Ask one structured, plain-English question at a time with concrete options, pros, cons, and a recommendation; adapt the depth to the size of the work; optionally stress-test bigger plans from first principles with `/ai-council` and a fresh-eyes Builder Check; and export both a canonical Markdown source and a single-file self-contained HTML page for review.

**Boundary (Hard Gate):** This skill plans and stops. It NEVER writes product code, scaffolds a project, installs packages, edits tracked source files, commits, or pushes. The only files it writes are the blueprint Markdown and HTML files in the output folder (default `docs/plans/`). Approval of a blueprint is NOT approval to build it — building is always a separate request (for example with `/joesys-mode` or `/architect`). Never read, print, or copy a secret value or a `.env` file.

## Plugin Root

`${CLAUDE_PLUGIN_ROOT}` is the plugin root. If that is not a real folder path, your host did not fill it in; use the folder two levels above this SKILL.md instead. Every `shared/...`, `scripts/...` and `skills/...` path in this skill is under the plugin root, never under the project's working directory.

The `references/...` and `helpers/...` paths are in this skill's own folder (the folder containing this `SKILL.md`). Resolve them to absolute paths before using them. Run Python helpers with `python3` (falling back to `python` on Windows).

## Write for Humans

Write everything a person reads in plain English for a reader who uses English as a second language. Follow `shared/report-style.md`: short sentences, everyday words, jargon explained on first use, active voice, and concrete examples. Simplify the language, never the facts.

## Invocation

```text
/blueprint <idea, project, or feature>
/blueprint phase <N> <path-to-blueprint.md>
```

| Flag | Meaning |
|---|---|
| `--small` | Force Small Feature size (short interview, compact concrete plan) |
| `--full` | Force Full Phased Blueprint size (overall roadmap split into ordered phases) |
| `phase <N> <file>` | Plan Phase `<N>` of an existing phased blueprint in detail, grounded in current repo state |
| `--council` | Run `/ai-council` first-principles review at the draft gate without asking |
| `--no-council` | Skip `/ai-council` review |
| `--no-check` | Skip the fresh-eyes Builder Check |
| `--path <dir>` | Save `.md` and `.html` files in `<dir>` instead of `docs/plans/` |

If invoked with no topic and no recent idea in the conversation, ask the user in one plain sentence what they want to plan.

## Context Loading

Read `shared/skill-context.md` for the protocol. Quietly read `.claude/skill-context/preferences.md` if present (in Antigravity, check `.agents/skill-context/` first); otherwise use defaults. Never interview the user about preferences.

## Step 0: Model Preflight Check

Before starting the interview, check whether the active model and reasoning effort meet the approved list in `shared/model-defaults.md` § Planning Approved Models (currently **Neon `xhigh`**, **Fable `high` or higher**, or **Astra `xhigh`**). Deep architectural and blindspot questioning relies heavily on the model's judgment about how real systems break.

Check only what the host actually exposes in your runtime context. Never guess, fabricate a model or effort level, or read external user config files to guess.

| What you can verify | Small Feature (`--small` or clearly tiny scoped change) | Full Blueprint, Phase Plan, or unknown scope |
|---|---|---|
| **Confirmed approved** (both model and effort meet the bar) | Proceed silently. | Proceed silently. |
| **Confirmed below bar** (non-approved model, or effort visibly below threshold) | **Hard pause.** Tell the user the detected model/effort and the approved list, and ask: switch models first, or continue anyway? | **Hard pause.** Tell the user the detected model/effort and the approved list, and ask: switch models first, or continue anyway? |
| **Unverifiable** (host hides model or effort) | Show a clear 1-line notice above Question 1 naming the recommended models and continue. | **Hard pause.** State that this host does not expose the exact model/effort, list the recommended models, and ask: continue anyway, or switch first? |

If a session starts as a Small Feature with an unverifiable effort level and later steps up mid-interview to a Full Phased Blueprint, trigger the strict hard pause at the moment of stepping up.

## Step 1: Look Before You Ask & Size the Work

1. **Read what already exists (Strict Facts vs. Decisions Split).** Finding *facts* is your job, never the user's. If you are inside a project repository, or if the user points to docs, code, or a parent blueprint, read the relevant files before asking Question 1 — and whenever a new branch opens mid-interview, look up codebase, config, doc, or environment facts yourself (or dispatch a **fresh read-only subagent** so exploration does not clutter the interview context) before asking the user. Put only genuine **decisions** to the user.
   - Never ask a question that the codebase, user prompt, or parent blueprint already answers.
   - Never reopen a decision already settled in the prompt or parent blueprint unless you found a real conflict or constraint in the code (and if you did, state what you found first).
   - In **`phase <N> <file>`** mode, read the parent blueprint AND inspect what earlier phases actually built in the repository. Note any drift between the original roadmap and current reality before asking Question 1.
2. **Size the work** (unless set by `--small`, `--full`, or `phase <N>`):
   - **Small Feature:** a localized feature, tool, or contained change that can be built in one pass. Produces a compact plan with North Star, target audience, scope, chosen approach, key data shapes, and verifiable build units.
   - **Full Phased Blueprint:** a new project, major subsystem, or multi-step initiative. Produces a high-level overall blueprint that splits execution into ordered **phases** — explaining *what* each phase delivers, *why* phases are in that order, and *what* earlier phases unlock — while deliberately leaving detailed implementation plans for later phases until you start them with `/blueprint phase <N> <file>`.
   - **Phase Detail Plan** (`phase <N> <file>`): turns one phase of a Full Blueprint into a concrete build plan with domain/data shapes, boundaries, ordered verifiable units, and proof criteria ready for `/joesys-mode`.
   - **No fixed question cap:** Do not ration questions to fit an arbitrary number. Ask as many one-at-a-time questions as needed until every load-bearing branch of the design tree is settled and nothing material is silently assumed (the user can always say "enough questions" or "wrap up" at any time).
3. **State the size plainly** in one line on your first turn so the user can override it at any time. If scope grows mid-interview, stop, explain why, and step up to a Full Phased Blueprint.
4. **State your Assumed Baseline above Question 1 (do not quiz the obvious).** Write 2–4 crisp lines summarizing the obvious facts you inferred from the prompt or codebase — proposed North Star, Target Audience, and straightforward defaults — labeled *(correct me if anything here is wrong)*. Do **not** spend Question 1 or Question 2 asking "What is the goal?" or "Who is this for?" when it is already clear. Only ask a Why, Audience, or Scope question when a genuine ambiguity or tension would lead to a different architecture (for example, single-user local tool vs. multi-tenant service, or conflicting user personas).

## Step 2: The Interview Loop

### Dynamic Progress Bar

Show an ASCII progress bar at the top of every question turn:

```text
Progress: [###.......] 2/~6 answered  (Question 3 of ~6 — estimate, may change)
```

Use solid/light block characters (U+2588 / U+2591) for the bars when rendering, or `#` / `.` when plain ASCII is cleaner. Treat the total as a **living estimate** of open branches — never a question cap or fixed script:
- When an answer opens a new branch (for example, multi-user auth, concurrency, or offline storage), add questions to the estimate and note why in parentheses (e.g., `added 2 for auth & sync`).
- When an answer rules out a whole branch or settles multiple points at once, remove those questions and note why (e.g., `removed 2 settled`).

### Question Worthiness Gate (Earn Every Question)

Never waste the user's attention on obvious, trivial, or reversible details. Before asking **any** question, test it against this gate. A question earns a user turn **only** if at least one of these is true:

1. **Hard to reverse (one-way door):** Changing the answer later means rewriting core data shapes, storage, boundaries, or public contracts.
2. **Genuine trade-off:** Two or more defensible options exist where each wins on something real and gives up something real — there is no single "best practice" answer, only a human operator's priority call.
3. **Unstated blindspot:** The user never raised it, yet the codebase or production reality will force a structural choice (for example, failure recovery, state ownership, migration, concurrency, or trust boundaries).

**If a candidate question fails the gate, kill it:**
- **Fact, not decision:** If the codebase, docs, or tools can settle it, look it up yourself (or dispatch a fresh read-only subagent) instead of asking.
- **Reversible or obvious default:** Settle it yourself and record it as an **Agent's call** (surfaced briefly in Play It Back and in the plan's **Agent's Calls** section).
- **Nod-Along Test:** If a reasonable human operator would reply "obviously yes" without pausing to think, cut the question and either make it an **Agent's call** or replace it with the real structural trade-off underneath.
- **Ungrillable escape hatch:** If a question genuinely cannot be settled by talking (for example, visual feel, UI ergonomics, or an unmeasured API/performance constraint), do not loop on it. Call it an **empirical unknown**, schedule a small spike or throwaway prototype in Phase 1 (or Unit 1) to settle it with real evidence, and move on.
- **Anti-Passivity Check:** Watch for rubber-stamp sessions. If the user accepts your recommendation **3 or more times in a row** with bare replies ("yes", "agreed", "option A" with no pushback or caveats), check whether your recent questions were too easy or tilted. On the next turn, bring a sharper, higher-stakes architectural trade-off or unmentioned blindspot and explicitly invite pushback (*"You've gone with my pick on the last few — let me know if any felt rubber-stamped, or if you want to challenge this assumption"*).

### Decision-Tree Ordering

Resolve prerequisites before downstream details so you never backtrack or ask a question whose answer depends on something still unsettled. Keep working outward until the **decision frontier is empty** — every load-bearing branch visited and nothing material left silently assumed:

1. **Product Framing (North Star, Audience & Scope):** Confirm what is already obvious in your **Assumed Baseline** above Question 1, and ask about **North Star (Why & Success / anti-goals)**, **Target Audience (For Whom, *Experience First*)**, or **What to Build (Scope, non-goals, hard constraints — *Laziness Protocol*, *Subtract Before You Add*)** whenever there is a real ambiguity, priority tension, or missing boundary.
2. **Tech-Lead Architectural Choices & Blindspots:** Scan the idea and codebase with the **Architectural & Blindspot Lenses** below. Resolve upstream structural invariants (state ownership, boundaries, domain identity, failure/trust models, scaling shape) before downstream details.
3. **How to Build (Approaches & Trade-Offs):** *Exhaust the Design Space* — before committing to an architecture, sketch 2–3 genuinely different approaches grounded in the codebase/constraints, compare their trade-offs, and recommend one.
4. **Execution Shape:**
   - **Full Phased Blueprint:** How should execution split into ordered phases, *why* that order (what risk or value each phase proves first), and what stays intentionally deferred to later `/blueprint phase <N>` runs?
   - **Small Feature / Phase Plan:** Core data shapes and boundaries (*Foundational Thinking*, *Model the Domain*), small verifiable build units (*Sequence Work into Verifiable Units*), and how you will prove each unit works on the real thing (*Prove It Works*).

Skip any branch that the prompt, codebase, or parent blueprint already settled — just echo what you saw in one line so the user can correct it if needed.

### Architectural & Blindspot Lenses (Where Non-Obvious Questions Live)

This is a **diagnostic scan, NOT a checklist to march through**. Compare the user's idea and existing codebase against these 8 lenses, and ask **every** lens where a real, non-obvious structural fork or unmentioned blindspot exists for *this* work (skip any lens that does not materially apply):

| Lens | What It Shapes in the Codebase | Example Non-Obvious Probe |
|---|---|---|
| **1. Source of Truth & State Ownership** | Data model, caching, sync vs. compute-on-read | Where does canonical state live, what is derived vs. stored, and who wins when two copies disagree? |
| **2. Boundaries, Seams & Coupling** | Module, process, network, or plugin splits | Which boundary must stay decoupled so one side can change or fail independently, and where should we accept tight coupling to stay simple? |
| **3. Data Lifecycle, Identity & Evolution** | Schemas, migrations, deletes, versioning | What is immutable identity vs. mutable state? How do edits, deletes, or schema changes work once real data exists? |
| **4. Failure Modes, Concurrency & Ordering** | Retries, idempotency, conflicts, offline paths | What breaks under partial failure, duplicate events, races, or stale reads — should the system block, queue, merge, or fail fast? |
| **5. Trust, Authority & Blast Radius** | Auth, validation boundaries, permissions, tenancy | What is untrusted at each boundary, what is the worst damage from bad input or a bug, and where are invariants enforced? |
| **6. Domain Edge Cases & Fuzzy Terms** | Domain model, hidden state machines | Are two different concepts hiding under one casual name (e.g., "account" = User vs. Org)? Probe one concrete edge-case scenario (e.g., partial cancel, mid-flight edit). |
| **7. Scale, Cost & Operational Shape** | Bottlenecks, storage/query layout, topology | Which dimension grows 10x first (users, payload size, write rate, history length, integrations), and which simple design breaks first there? |
| **8. Axes of Change vs. Simplicity** | Abstraction seams vs. deliberate non-goals | Which future change is likely enough to earn an extension seam today, and which is speculative and should be hardcoded on purpose? |

**Hunt for Operator Blindspots:** Before wrapping up the interview, deliberately ask yourself: *"What load-bearing decision has the user **never mentioned** that will shape the codebase or bite them in production?"* Surface every high-impact blindspot you find explicitly, prefixing it in the question context with **Blindspot check:** (for example: *"Blindspot check: You haven't mentioned [X] yet, and the choice here changes how we structure [Y]..."*).

### Question Card Format (Required on Every Question Turn)

Every question turn follows this exact structure in plain ESL-friendly English:

1. **Progress bar** (`Progress: [...] X/~Y answered`).
2. **Brief acknowledgment** (1 line confirming the previous answer, plus a ~100–150 word **Play It Back** checkpoint after finishing a major cluster on Full Blueprints or Phase Plans, labeling any defaults as **Agent's call**).
3. **Question heading** (`### Question N: <clear, plain question>`).
4. **The issue and context:** Explain in plain words what decision is in front of us, the context around it (including anything relevant you read in the codebase), and **what specifically changes in the codebase structure** (data shapes, boundaries, failure handling, or phasing) based on the answer. If the user never raised this topic, open with **Blindspot check:**.
5. **Options:** Give 2–4 concrete, distinct, **genuinely viable** options (never pad the list with an obvious strawman), each with **Pros** and **Cons** in plain language. Always leave room for the user to reject all options and describe their own idea.
6. **My recommendation and why:** Name one clear pick, give the concrete reason, and state the accepted trade-off openly (*"Choosing this means giving up..."*).

### Hard Stop Rule

- **One question, hard stop.** Ask **ONE question per response**. Never bundle two questions, never add a second "bonus" question at the bottom. End immediately after asking the question and wait for the user's reply.
- **Early stop:** If the user says "enough questions", "stop here and write the plan", or similar, stop asking right away. Fill any remaining necessary gaps with sensible defaults explicitly labeled **Agent's call**, and proceed to Step 3 (or Step 4 for Small Features).

## Step 3: Quality Gate (Full Blueprints & Phase Plans)

Small Features skip Step 3 by default (unless the user explicitly passes `--council` or asks for a Builder Check).

### Stage A: `/ai-council` First-Principles Review

Skip Stage A if `--no-council` was passed.

1. **Detect backend availability** (same priority rule as `/ai-council`):
   - **T3 Code** (T3 orchestration tools present, or `T3CODE_THREAD_ID` / `T3_ACP_MCP_NODE` set) or **Herdr** (`HERDR_ENV=1` and `herdr` on `PATH`).
2. **When T3 Code or Herdr is available:**
   - Unless `--council` was already passed upfront, show a concise summary of the draft blueprint and ask: *"Ready to send this draft plan to `/ai-council` for a first-principles stress test, or skip straight to Builder Check?"*
   - When approved (or with `--council`), invoke `/ai-council` with the full draft plan and ask the four seats to rethink it from first principles:
     - Challenge hidden or weak premises.
     - Test whether a simpler, cleaner, or stronger architecture or phase order exists.
     - Surface missing non-goals, anti-goals, edge cases, or scaling/maintenance traps.
   - Present the council synthesis to the user in plain ESL-friendly English: key consensus improvements, trade-offs, and every `Formal Dissent` verbatim.
   - If any council suggestion or dissent requires a user choice, resolve it **one question at a time** using the Question Card Format until you reach **joint consensus**.
3. **When outside T3 Code and Herdr:**
   - Write the current draft Markdown to the output path (marking `status: draft` in front-matter).
   - Provide a short, copy-ready first-principles review prompt referencing that draft file.
   - Ask the user plainly: *"This host cannot run `/ai-council` automatically (it requires T3 Code or Herdr). Would you like to run `/ai-council` yourself and bring the result back, or skip straight to Builder Check?"*
   - If the user brings back council results, review them together and resolve any open choices one question at a time until joint consensus.

### Stage B: Fresh-Eyes Builder Check

Skip Stage B if `--no-check` was passed.

1. Tell the user you are running a fresh-eyes Builder Check on the agreed draft before rendering the final HTML plan.
2. Dispatch **one fresh subagent** (fresh context with no parent conversation history; do not pass a model or reasoning-effort override — Let every subagent inherit the parent model and reasoning effort unless the user explicitly asks for an override) with:
   - The consensus draft Markdown plan, and
   - The **absolute path** to `references/builder-check-brief.md` in this skill's own folder, telling it to read that brief first.
   - If the host has no subagent tool, run the exact checklist in `references/builder-check-brief.md` yourself honestly and note in the plan that a self-check ran instead of a fresh subagent.
3. Sort every item the Builder Check returns into three piles:
   - **Answered already** (by our chat or the codebase): write the answer straight into the plan.
   - **Minor** (a builder can settle it safely without changing what gets built): settle it yourself and record it under **Agent's Calls**.
   - **User decision** (changes what gets built, who it serves, or phase order): bring each one to the user **one question at a time** using the Question Card Format, updating the plan with their answers.

## Step 4: Write Canonical Markdown & Self-Contained HTML

1. **Choose the output path:**
   - Default folder: `docs/plans/` (or `--path <dir>`).
   - Full Blueprint or Small Feature: `<dir>/YYYY-MM-DD-<topic-slug>.md`
   - Phase Detail Plan: `<dir>/YYYY-MM-DD-<topic-slug>-phase-<N>.md`
2. **Write the canonical Markdown file** following `references/plan-templates.md` for the chosen plan type (`full-blueprint`, `phase-plan`, or `small-feature`).
   - Write every human-readable section in plain ESL-friendly English (`shared/report-style.md`).
   - Record every settled question and its chosen trade-off in the **Decision Log**.
   - List every default you chose yourself under **Agent's Calls** so the user never misses an unspoken assumption.
   - Include an **Implementation Handoff** section in every plan explicitly instructing the implementing agent to build the approved plan using `/joesys-mode` (plus `/architect` before coding when tricky interfaces exist, and `/blueprint phase <N>` before starting each later phase of a Full Blueprint).
   - Where a visual diagram helps (for example, architecture flow or phase dependency flow), include a clean inline ` ```svg ` diagram block — the renderer embeds it directly so the HTML works 100% offline with zero external libraries.
3. **Render and verify the single-file self-contained HTML companion:**
   Resolve `<HELPER>` to the absolute path of `skills/blueprint/helpers/render_blueprint.py` under the plugin root and run:

   ```bash
   python3 <HELPER> <plan.md> --verify
   ```

   This generates `<plan-stem>.html` next to `<plan.md>` (zero external CSS, JS, fonts, or `pandoc`; works inside or outside a git repo; responsive on desktop and mobile) and deterministically verifies that all required sections are present and that the HTML contains zero external stylesheet/script dependencies.
4. **Keep `.md` and `.html` strictly in sync:** Whenever the user requests edits after reviewing the HTML, edit `<plan.md>` first and re-run `python3 <HELPER> <plan.md> --verify`.

## Step 5: Review, Approval & Clean Handoff

1. Present clickable paths to both the **HTML plan** (best for reading) and the **Markdown source** (best for future phases and coding agents).
   - If you are running inside T3 Code and the user wants to inspect the HTML right away, you may also show it using T3's HTML preview tools if appropriate, while always giving the saved file paths.
2. Highlight the short list of **Agent's Calls** so the user can check or override them quickly.
3. Ask the user to review the HTML plan and tell you what looks right, wrong, or missing.
4. **Once the user approves the blueprint:**
   - Update `status: approved` in the Markdown front-matter and re-run `python3 <HELPER> <plan.md> --verify`.
   - **STOP.** Do not start coding, scaffolding, or committing.
   - Point cleanly to the next step:
     - Need detailed types, function signatures, or module boundaries before coding -> `/architect`
     - Ready to implement -> `/joesys-mode` (referencing `<plan.md>`)
     - Ready to plan a later phase of a Full Blueprint -> `/blueprint phase <N> <plan.md>`

## Final Check

Before ending any turn or handing over the finished blueprint, verify:
- Model Preflight Check ran honestly (never guessed an unverifiable effort level).
- Obvious defaults were stated upfront in the Assumed Baseline or recorded under Agent's Calls, and every user question passed the Question Worthiness Gate (hard to reverse, genuine trade-off, or operator blindspot — no obvious nod-along trivia).
- Every interview turn asked **one question only**, showed the dynamic progress bar, included plain ESL issue/context + genuinely viable options with pros/cons + recommendation with trade-off, and stopped cleanly.
- No product code, scaffolding, package installs, commits, or pushes occurred.
- Both `.md` and `.html` were written and passed `render_blueprint.py --verify` with zero external dependencies.

## Credit

Ideas adapted from Matt Pocock's `grill-me` and `domain-modeling` (decision-tree interviewing, codebase-first fact lookup, recommended answers, hard-to-reverse trade-off filter, domain-boundary probing, and ungrillable escape hatch) and Jesse Vincent's `obra/superpowers` `brainstorming` (Look Before You Ask, Play It Back, Size the Work, Builder Check, and Hard Gate), both under the MIT License. See `NOTICE.md`.
