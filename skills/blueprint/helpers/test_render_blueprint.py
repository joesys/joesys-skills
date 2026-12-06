"""Unit tests for the zero-dependency /blueprint HTML renderer and validator."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


HELPER_PATH = Path(__file__).resolve().parent / "render_blueprint.py"
SPEC = importlib.util.spec_from_file_location("render_blueprint", HELPER_PATH)
assert SPEC and SPEC.loader
render_blueprint = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = render_blueprint
SPEC.loader.exec_module(render_blueprint)


FULL_BLUEPRINT_MD = """---
title: "Offline Field Notes App"
plan_type: "full-blueprint"
status: "draft"
created_at: "2026-12-06"
north_star: "Let technicians log inspections offline and sync reliably later."
target_audience: "Field technicians working in basements without cell signal"
council_review: "completed"
builder_check: "completed"
---

# Offline Field Notes App

## North Star (Why We Are Building This)

Technicians currently lose paper notes when working offline. Success means zero lost reports and sync within 10 seconds once signal returns.

## Target Audience (For Whom)

- **Primary user:** Field technicians on mid-range Android phones.
- **Secondary user:** Dispatch managers reviewing synced jobs.

## Scope: Goals, Non-Goals, and Anti-Goals

### Goals
- Capture photos and text offline.
- Auto-sync when online.

### Non-Goals
- Billing and invoicing.

### Anti-Goals
- Silent data overwrite when two edits collide.

## Core User Flows & Constraints

```svg
<svg viewBox="0 0 200 60" xmlns="http://www.w3.org/2000/svg">
  <rect x="4" y="10" width="80" height="40" rx="6" fill="#2563eb"/>
  <text x="44" y="34" fill="#fff" text-anchor="middle" font-size="12">Capture</text>
  <rect x="116" y="10" width="80" height="40" rx="6" fill="#15803d"/>
  <text x="156" y="34" fill="#fff" text-anchor="middle" font-size="12">Sync</text>
</svg>
```

## Approaches Considered & Chosen Direction

| Approach | How It Works | Pros | Cons | Verdict |
|---|---|---|---|---|
| **Local SQLite Queue** | Store edits locally and replay | Reliable offline | Extra sync logic | Chosen |
| **Online-only Web Form** | Direct API calls | Fast to build | Fails offline | Rejected |

## Phased Execution Roadmap

### Phase 1: Offline Capture Core
- **Goal:** Save notes locally and survive app restarts.
- **Why this phase comes first:** Proves the hardest constraint (zero data loss offline) before adding sync.

### Phase 2: Background Sync Engine
- **Goal:** Upload queued notes safely with idempotent retries.
- **Why it comes after Phase 1:** Depends on the local queue format proven in Phase 1.

## Decision Log

| # | Decision | Chosen Option | Key Trade-Off Accepted |
|---|---|---|---|
| 1 | Storage | Local SQLite Queue | More sync code upfront |

## Agent's Calls

- Default retry backoff set to exponential (Agent's call).

## Implementation Handoff

- **How to implement:** Use `/joesys-mode` to build each phase after planning it with `/blueprint phase <N>`.
"""


SMALL_FEATURE_MD = """---
title: "CSV Export Button"
plan_type: "small-feature"
status: "approved"
created_at: "2026-12-06"
north_star: "Let analysts download filtered rows in one click."
target_audience: "Operations analysts"
council_review: "skipped (small feature)"
builder_check: "skipped (small feature)"
---

## North Star (Why We Are Building This)

Analysts copy-paste rows from tables today. One-click CSV export removes manual errors.

## Target Audience (For Whom)

Operations analysts who work in Excel.

## Scope: Goals, Non-Goals, and Anti-Goals

- **Goals:** Export filtered table rows with UTF-8 BOM.
- **Non-Goals:** Scheduled email reports.

## Approaches Considered & Chosen Approach

| Approach | How It Works | Pros | Cons | Verdict |
|---|---|---|---|---|
| **Client-side Blob** | Generate CSV in browser | Instant, no server load | Limited to loaded rows | Chosen |

## Core Data Shapes & Ordered Build Units

1. **Unit 1 — Serializer:** Escape commas and quotes cleanly.
2. **Unit 2 — Download button:** Trigger file download and verify in browser.

## Decision Log

| # | Decision | Chosen Option | Key Trade-Off Accepted |
|---|---|---|---|
| 1 | Export location | Client-side Blob | Exports current filtered dataset only |

## Agent's Calls

None.

## Implementation Handoff

- **How to implement:** Use `/joesys-mode` to build this feature.
"""


def test_full_blueprint_renders_self_contained_html_and_passes_verify(tmp_path: Path) -> None:
    md_path = tmp_path / "2026-12-06-field-notes.md"
    md_path.write_text(FULL_BLUEPRINT_MD, encoding="utf-8")

    exit_code = render_blueprint.main([str(md_path), "--verify"])
    assert exit_code == 0

    html_path = md_path.with_suffix(".html")
    assert html_path.is_file()
    out = html_path.read_text(encoding="utf-8")

    assert "<!DOCTYPE html>" in out
    assert "Offline Field Notes App" in out
    assert "Full Phased Blueprint" in out
    assert "hero-northstar" in out
    assert "phase-card" in out
    assert "diagram-card" in out
    assert "<svg " in out
    assert "pill-green" in out
    assert "pill-muted" in out
    assert "pill-amber" in out
    assert "section-agent-calls" in out
    assert "section-handoff" in out
    assert "/joesys-mode" in out
    assert not render_blueprint.EXTERNAL_ASSET_RE.search(out)


def test_small_feature_plan_passes_verify_without_phased_roadmap(tmp_path: Path) -> None:
    md_path = tmp_path / "2026-12-06-csv-export.md"
    md_path.write_text(SMALL_FEATURE_MD, encoding="utf-8")

    exit_code = render_blueprint.main([str(md_path), "--verify"])
    assert exit_code == 0
    html_out = md_path.with_suffix(".html").read_text(encoding="utf-8")
    assert "Small Feature Plan" in html_out
    assert "badge-approved" in html_out


def test_verify_rejects_missing_required_sections(tmp_path: Path) -> None:
    incomplete = tmp_path / "incomplete.md"
    incomplete.write_text(
        "---\ntitle: \"Broken\"\nplan_type: \"full-blueprint\"\n---\n\n## North Star\n\nJust why.\n",
        encoding="utf-8",
    )
    exit_code = render_blueprint.main([str(incomplete), "--verify"])
    assert exit_code == 1
    assert not incomplete.with_suffix(".html").exists()


def test_renderer_escapes_html_and_strips_svg_scripts(tmp_path: Path) -> None:
    md = """---
title: "Safe <script>alert(1)</script>"
plan_type: "small-feature"
---

## North Star

Keep `<script>evil()</script>` escaped and [bad](javascript:alert(1)) neutralized.

## Target Audience

Reviewers.

## Scope

Goals only.

## Approaches Considered

Option A.

## Ordered Build Units

```svg
<svg onclick="evil()"><script>alert(2)</script><rect width="10" height="10"/></svg>
```

## Decision Log

None.

## Implementation Handoff

Use `/joesys-mode`.
"""
    md_path = tmp_path / "safe.md"
    md_path.write_text(md, encoding="utf-8")

    assert render_blueprint.main([str(md_path), "--verify"]) == 0
    out = md_path.with_suffix(".html").read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in out
    assert "<script>evil()</script>" not in out
    assert "<script>alert(2)</script>" not in out
    assert "onclick=" not in out
    assert "javascript:alert" not in out
