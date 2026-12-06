# Blueprint Plan Templates

Use the template matching the chosen `plan_type`. Keep YAML front-matter keys exact so `helpers/render_blueprint.py --verify` can parse and validate the document deterministically.

Write all prose in plain ESL-friendly English (`../shared/report-style.md`). Optional architecture or phase-flow diagrams can use fenced ` ```svg ` blocks — the HTML renderer embeds them inline with zero external libraries.

---

## Template 1: Full Phased Blueprint (`plan_type: full-blueprint`)

```markdown
---
title: "<Project or Initiative Name>"
plan_type: "full-blueprint"
status: "draft"
created_at: "YYYY-MM-DD"
north_star: "<One crisp sentence stating why we are building this>"
target_audience: "<Who this is built for>"
council_review: "completed | skipped (reason) | manual"
builder_check: "completed | self-check | skipped (reason)"
---

# <Project or Initiative Name>

## North Star (Why We Are Building This)

Plain-language statement of the core problem, why it matters now, and what success looks like.

## Target Audience (For Whom)

- **Primary user:** Who uses this directly, their context, and what experience matters most.
- **Secondary users / maintainers:** Anyone else who operates, consumes, or maintains it.

## Scope: Goals, Non-Goals, and Anti-Goals

### Goals
- Concrete outcome 1
- Concrete outcome 2

### Non-Goals (Out of Scope for Now)
- Explicitly excluded item 1 (and why)

### Anti-Goals (What Counts as Failure Even If It Works)
- Failure condition 1 (for example: "Fast, but requires manual config edits on every run")

## Core User Flows & Constraints

Short, concrete walkthrough of the main journeys and the hard technical, operational, or business constraints.

```svg
<!-- Optional clean inline SVG diagram showing system components or user flow -->
```

## Approaches Considered & Chosen Direction

| Approach | How It Works | Pros | Cons | Verdict |
|---|---|---|---|---|
| **Option A** | ... | ... | ... | Chosen |
| **Option B** | ... | ... | ... | Rejected |

**Why we chose Option A:** Plain explanation of the reasoning and the trade-off we accepted.

## Phased Execution Roadmap

Explain the overall phasing strategy: why the work is split this way, and what earlier phases prove before later phases are planned in detail.

### Phase 1: <Phase Name>
- **Goal:** What this phase delivers and proves on the real surface.
- **Why this phase comes first:** Risk retired, dependency unlocked, or user value proven early.
- **Key deliverables:** High-level outcomes (2–5 bullets).
- **Done check:** How we know Phase 1 truly works before planning Phase 2.
- **Next step:** Run `$blueprint phase 1 <path-to-this-file.md>` when ready to start.

### Phase 2: <Phase Name>
- **Goal:** ...
- **Why it comes after Phase 1:** What it depends on or learns from Phase 1.
- **Key deliverables:** High-level outcomes (intentionally not over-specified yet).
- **Done check:** ...

## Decision Log

| # | Decision | Chosen Option | Key Trade-Off Accepted |
|---|---|---|---|
| 1 | ... | ... | ... |

## Agent's Calls

Explicit list of smaller defaults settled by the agent (none if every detail came from the user).

## Implementation Handoff

- **How to implement:** Use `$joesys-mode` when implementing each phase of this blueprint.
- **Before starting a phase:** Run `$blueprint phase <N> <path-to-this-file.md>` to plan that phase against the current repository state.
- **Optional code-shape step:** Run `$architect` before coding if a phase introduces tricky types, public APIs, or module boundaries.
- **AI Council Review:** Summary of key consensus improvements and any verbatim `Formal Dissent` (or why skipped).
- **Builder Check:** Summary of gaps caught and resolved (or why skipped).
```

---

## Template 2: Phase Detail Plan (`plan_type: phase-plan`)

```markdown
---
title: "<Project Name> — Phase <N>: <Phase Name>"
plan_type: "phase-plan"
status: "draft"
created_at: "YYYY-MM-DD"
north_star: "<How this phase advances the project's North Star>"
target_audience: "<Who benefits from this phase>"
parent_blueprint: "<relative-or-repo-path-to-parent-blueprint.md>"
phase_number: "N"
council_review: "completed | skipped (reason) | manual"
builder_check: "completed | self-check | skipped (reason)"
---

# <Project Name> — Phase <N>: <Phase Name>

## North Star (Why This Phase Matters)

Link back to the parent blueprint's North Star and state the exact outcome this phase proves.

## Target Audience (For Whom)

Who sees or consumes the result of Phase <N>.

## Reality Check (What Changed Since the Overall Blueprint)

What earlier phases actually built in the repository, and any adjustments made to Phase <N> based on real evidence.

## Scope: Goals, Non-Goals, and Anti-Goals

### Goals
- ...

### Non-Goals
- ...

### Anti-Goals
- ...

## Approaches Considered & Chosen Design

| Approach | How It Works | Pros | Cons | Verdict |
|---|---|---|---|---|
| **Option A** | ... | ... | ... | Chosen |
| **Option B** | ... | ... | ... | Rejected |

**Why we chose Option A:** Plain explanation and accepted trade-off.

## Core Data Shapes & Boundaries

Describe the main data structures, state transitions, and system boundaries before logic (matching `$joesys-mode` Foundational Thinking and Boundary Discipline). Note if `$architect` should design tricky interfaces before coding.

## Ordered Build Units & Verification

Sequence the phase into small, verifiable units (matching `$joesys-mode` TDD and Prove It Works):

1. **Unit 1 — <Name>:** What it builds, key files touched, and the real check/test that proves it works.
2. **Unit 2 — <Name>:** ...

## Decision Log

| # | Decision | Chosen Option | Key Trade-Off Accepted |
|---|---|---|---|
| 1 | ... | ... | ... |

## Agent's Calls

Explicit list of smaller defaults settled by the agent.

## Implementation Handoff

- **How to implement:** Use `$joesys-mode` to build this phase (data shapes first, TDD, small verifiable units, prove it works on the real surface).
- **Optional code-shape step:** Run `$architect` first if this phase introduces complex types or module boundaries.
- **AI Council Review:** Summary + verbatim `Formal Dissent` if any (or why skipped).
- **Builder Check:** Summary of gaps caught and resolved (or why skipped).
```

---

## Template 3: Small Feature Plan (`plan_type: small-feature`)

```markdown
---
title: "<Feature Name>"
plan_type: "small-feature"
status: "draft"
created_at: "YYYY-MM-DD"
north_star: "<One crisp sentence stating why we are building this feature>"
target_audience: "<Who this feature serves>"
council_review: "skipped (small feature)"
builder_check: "skipped (small feature)"
---

# <Feature Name>

## North Star (Why We Are Building This)

Plain-language explanation of the problem and what success looks like.

## Target Audience (For Whom)

Who uses this feature and what experience matters most.

## Scope: Goals, Non-Goals, and Anti-Goals

- **Goals:** ...
- **Non-Goals:** ...
- **Anti-Goals:** ...

## Approaches Considered & Chosen Approach

| Approach | How It Works | Pros | Cons | Verdict |
|---|---|---|---|---|
| **Option A** | ... | ... | ... | Chosen |
| **Option B** | ... | ... | ... | Rejected |

**Why we chose Option A:** Plain explanation and accepted trade-off.

## Core Data Shapes & Ordered Build Units

Key data/boundary shapes followed by small verifiable build steps and how we will prove the feature works on the real surface.

1. **Unit 1 — <Name>:** ...
2. **Unit 2 — <Name>:** ...

## Decision Log

| # | Decision | Chosen Option | Key Trade-Off Accepted |
|---|---|---|---|
| 1 | ... | ... | ... |

## Agent's Calls

Explicit list of smaller defaults settled by the agent (or "None").

## Implementation Handoff

- **How to implement:** Use `$joesys-mode` to build this feature (data shapes first, TDD, small verifiable units, prove it works on the real surface).
```
