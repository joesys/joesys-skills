#!/usr/bin/env python3
"""Zero-dependency Markdown-to-standalone-HTML renderer and validator for /blueprint.

Converts a canonical blueprint Markdown file (with YAML front-matter) into a
single, truly self-contained HTML file with inline CSS, responsive mobile/desktop
layout, sticky sidebar navigation, light/dark mode support, styled North Star and
Phase cards, inline SVG diagrams, and deterministic structure verification.

No external packages, no pandoc, and no git repository required.

Usage:
    python3 render_blueprint.py <input.md> [--output <output.html>] [--verify]
    python3 render_blueprint.py <input.md> --check-only
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


PLAN_TYPE_LABELS: dict[str, str] = {
    "full-blueprint": "Full Phased Blueprint",
    "phase-plan": "Phase Detail Plan",
    "small-feature": "Small Feature Plan",
}

REQUIRED_SECTION_GROUPS: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "common": [
        ("North Star", ("north star",)),
        ("Target Audience", ("target audience", "for whom")),
        ("Scope", ("scope", "goals")),
        ("Approaches", ("approach",)),
        ("Decision Log", ("decision log",)),
        ("Implementation Handoff", ("implementation handoff", "handoff")),
    ],
    "full-blueprint": [
        ("Phased Execution Roadmap", ("phased", "roadmap", "phases")),
    ],
    "phase-plan": [
        ("Ordered Build Units", ("build units", "verifiable units", "execution units")),
    ],
    "small-feature": [
        ("Ordered Build Units", ("build units", "verifiable units", "build steps")),
    ],
}

EXTERNAL_ASSET_RE = re.compile(
    r"""<(?:link|script|img)\b[^>]*(?:href|src)\s*=\s*["'](?:https?:|//|\.\./|docs/\.assets/)""",
    re.IGNORECASE,
)


@dataclass
class TocEntry:
    level: int
    title: str
    slug: str


@dataclass
class Section:
    title: str
    slug: str
    body_lines: list[str] = field(default_factory=list)


@dataclass
class ParsedBlueprint:
    meta: dict[str, str]
    title: str
    intro_lines: list[str]
    sections: list[Section]


def slugify(text: str, used: set[str] | None = None) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"
    if used is None:
        return base
    candidate = base
    counter = 2
    while candidate in used:
        candidate = f"{base}-{counter}"
        counter += 1
    used.add(candidate)
    return candidate


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", text, re.DOTALL)
    if not match:
        return {}, text
    meta: dict[str, str] = {}
    for raw_line in match.group(1).splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, raw_val = line.split(":", 1)
        val = raw_val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        meta[key.strip()] = val
    return meta, match.group(2)


def parse_blueprint(markdown_text: str, fallback_title: str = "Blueprint") -> ParsedBlueprint:
    meta, body = parse_frontmatter(markdown_text)
    title = meta.get("title", "").strip()
    intro_lines: list[str] = []
    sections: list[Section] = []
    used_slugs: set[str] = set()
    current_section: Section | None = None
    in_fence = False

    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            target = current_section.body_lines if current_section else intro_lines
            target.append(line)
            continue

        if not in_fence and line.startswith("# ") and not title and current_section is None:
            title = line[2:].strip()
            continue

        if not in_fence and line.startswith("## "):
            heading = line[3:].strip()
            current_section = Section(title=heading, slug=slugify(heading, used_slugs))
            sections.append(current_section)
            continue

        if not in_fence and line.startswith("# ") and current_section is None:
            # H1 already captured via frontmatter; skip duplicate top heading.
            continue

        target = current_section.body_lines if current_section else intro_lines
        target.append(line)

    if not title:
        title = fallback_title

    return ParsedBlueprint(meta=meta, title=title, intro_lines=intro_lines, sections=sections)


def _format_inline(text: str) -> str:
    """Format inline Markdown safely (HTML-escaped first)."""
    tokens: list[str] = []

    def stash(snippet: str) -> str:
        idx = len(tokens)
        tokens.append(snippet)
        return f"\x00TOK{idx}\x00"

    # Extract inline code spans first so inner symbols are not re-formatted.
    def replace_code(match: re.Match[str]) -> str:
        return stash(f"<code>{html.escape(match.group(1))}</code>")

    working = re.sub(r"`([^`]+)`", replace_code, text)

    # Extract links [label](url) with safe URL validation.
    def replace_link(match: re.Match[str]) -> str:
        label = _format_inline_emphasis(html.escape(match.group(1)))
        url = match.group(2).strip()
        lower = url.lower()
        if lower.startswith(("javascript:", "data:", "vbscript:")):
            return stash(label)
        safe_url = html.escape(url, quote=True)
        return stash(f'<a href="{safe_url}">{label}</a>')

    working = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", replace_link, working)
    working = html.escape(working)
    working = _format_inline_emphasis(working)

    for idx, snippet in enumerate(tokens):
        working = working.replace(f"\x00TOK{idx}\x00", snippet)
    return working


def _format_inline_emphasis(escaped: str) -> str:
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    out = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", out)
    out = re.sub(
        r"\b(Agent&#x27;s call|Agent's call)\b",
        r'<span class="pill pill-amber">\1</span>',
        out,
        flags=re.IGNORECASE,
    )
    return out


def _sanitize_svg(raw_svg: str) -> str:
    cleaned = re.sub(r"<script\b[^>]*>.*?</script>", "", raw_svg, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"\son[a-z]+\s*=\s*\"[^\"]*\"", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\son[a-z]+\s*=\s*'[^']*'", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"javascript:", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def _is_table_separator(line: str) -> bool:
    stripped = line.strip()
    if "|" not in stripped:
        return False
    cells = [c.strip() for c in stripped.strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells)


def _split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _format_table_cell(cell_text: str) -> str:
    lower = cell_text.strip().lower()
    if lower == "chosen":
        return '<span class="pill pill-green">Chosen</span>'
    if lower == "rejected":
        return '<span class="pill pill-muted">Rejected</span>'
    return _format_inline(cell_text)


def render_markdown_blocks(
    lines: list[str],
    toc: list[TocEntry],
    used_slugs: set[str],
    *,
    phase_cards: bool = False,
) -> str:
    out: list[str] = []
    i = 0
    n = len(lines)
    open_phase_card = False

    def close_phase_if_open() -> None:
        nonlocal open_phase_card
        if open_phase_card:
            out.append("</div>")
            open_phase_card = False

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Horizontal rule
        if re.fullmatch(r"[-*_]{3,}", stripped):
            close_phase_if_open()
            out.append("<hr />")
            i += 1
            continue

        # Fenced code or inline SVG diagram
        if stripped.startswith("```"):
            lang = stripped[3:].strip().lower()
            fence_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                fence_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1  # consume closing fence
            content = "\n".join(fence_lines)
            if lang == "svg":
                svg_body = _sanitize_svg(content)
                out.append(f'<div class="diagram-card">{svg_body}</div>')
            else:
                cls = f' class="lang-{html.escape(lang)}"' if lang else ""
                out.append(f"<pre><code{cls}>{html.escape(content)}</code></pre>")
            continue

        # Sub-headings (H3 / H4)
        h_match = re.match(r"^(#{3,4})\s+(.*)$", line)
        if h_match:
            level = len(h_match.group(1))
            heading_text = h_match.group(2).strip()
            slug = slugify(heading_text, used_slugs)
            if level == 3:
                toc.append(TocEntry(level=3, title=heading_text, slug=slug))
                if phase_cards and heading_text.lower().startswith("phase"):
                    close_phase_if_open()
                    out.append('<div class="phase-card">')
                    open_phase_card = True
                    out.append(f'<h3 id="{slug}">{_format_inline(heading_text)}</h3>')
                else:
                    close_phase_if_open()
                    out.append(f'<h3 id="{slug}">{_format_inline(heading_text)}</h3>')
            else:
                out.append(f'<h4 id="{slug}">{_format_inline(heading_text)}</h4>')
            i += 1
            continue

        # Markdown pipe table
        if "|" in line and i + 1 < n and _is_table_separator(lines[i + 1]):
            headers = _split_table_row(line)
            i += 2
            rows: list[list[str]] = []
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append(_split_table_row(lines[i]))
                i += 1
            out.append('<div class="table-wrap"><table><thead><tr>')
            for h in headers:
                out.append(f"<th>{_format_inline(h)}</th>")
            out.append("</tr></thead><tbody>")
            for row in rows:
                out.append("<tr>")
                for col_idx in range(len(headers)):
                    val = row[col_idx] if col_idx < len(row) else ""
                    out.append(f"<td>{_format_table_cell(val)}</td>")
                out.append("</tr>")
            out.append("</tbody></table></div>")
            continue

        # Blockquote
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip()[1:].lstrip())
                i += 1
            joined = " ".join(quote_lines)
            out.append(f"<blockquote><p>{_format_inline(joined)}</p></blockquote>")
            continue

        # Unordered list
        if re.match(r"^\s*[-*+]\s+", line):
            out.append("<ul>")
            while i < n and re.match(r"^\s*[-*+]\s+", lines[i]):
                item_text = re.sub(r"^\s*[-*+]\s+", "", lines[i]).strip()
                cb_match = re.match(r"^\[([ xX])\]\s+(.*)$", item_text)
                if cb_match:
                    checked = " checked" if cb_match.group(1).lower() == "x" else ""
                    out.append(
                        f'<li class="task-item"><input type="checkbox" disabled{checked} /> '
                        f'{_format_inline(cb_match.group(2))}</li>'
                    )
                else:
                    out.append(f"<li>{_format_inline(item_text)}</li>")
                i += 1
            out.append("</ul>")
            continue

        # Ordered list
        if re.match(r"^\s*\d+\.\s+", line):
            out.append("<ol>")
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                item_text = re.sub(r"^\s*\d+\.\s+", "", lines[i]).strip()
                out.append(f"<li>{_format_inline(item_text)}</li>")
                i += 1
            out.append("</ol>")
            continue

        # Paragraph
        para_lines: list[str] = []
        while (
            i < n
            and lines[i].strip()
            and not lines[i].strip().startswith(("```", ">", "## ", "### ", "#### "))
            and not re.match(r"^\s*[-*+]\s+", lines[i])
            and not re.match(r"^\s*\d+\.\s+", lines[i])
            and not re.fullmatch(r"[-*_]{3,}", lines[i].strip())
            and not ("|" in lines[i] and i + 1 < n and _is_table_separator(lines[i + 1]))
        ):
            para_lines.append(lines[i].strip())
            i += 1
        out.append(f"<p>{_format_inline(' '.join(para_lines))}</p>")

    close_phase_if_open()
    return "\n".join(out)


def verify_blueprint(parsed: ParsedBlueprint, rendered_html: str | None = None) -> list[str]:
    """Deterministically verify required blueprint structure and HTML self-containedness."""
    errors: list[str] = []

    if not parsed.title.strip():
        errors.append("Missing blueprint title (set `title` in front-matter or an H1 heading).")

    plan_type = parsed.meta.get("plan_type", "full-blueprint").strip().lower()
    if plan_type not in PLAN_TYPE_LABELS:
        errors.append(
            f"Unknown `plan_type`: {plan_type!r}. Expected one of: {', '.join(sorted(PLAN_TYPE_LABELS))}."
        )

    section_titles = [s.title.lower() for s in parsed.sections]
    section_map = {s.title.lower(): "\n".join(s.body_lines).strip() for s in parsed.sections}

    required = list(REQUIRED_SECTION_GROUPS["common"]) + list(
        REQUIRED_SECTION_GROUPS.get(plan_type, [])
    )
    for label, keywords in required:
        matched = [t for t in section_titles if any(k in t for k in keywords)]
        if not matched:
            errors.append(f"Missing required section: {label}")
        else:
            if not any(section_map[t] for t in matched):
                errors.append(f"Required section is empty: {label}")

    if rendered_html is not None:
        if EXTERNAL_ASSET_RE.search(rendered_html):
            errors.append("Rendered HTML references an external stylesheet, script, or asset.")
        if "<html" not in rendered_html.lower() or "</html>" not in rendered_html.lower():
            errors.append("Rendered HTML is missing top-level <html> document tags.")

    return errors


def _section_class(title: str) -> str:
    lower = title.lower()
    if "north star" in lower:
        return "section-card section-northstar"
    if "agent" in lower and "call" in lower:
        return "section-card section-agent-calls"
    if "handoff" in lower:
        return "section-card section-handoff"
    return "section-card"


def render_html(parsed: ParsedBlueprint) -> str:
    plan_type = parsed.meta.get("plan_type", "full-blueprint").strip().lower()
    plan_label = PLAN_TYPE_LABELS.get(plan_type, plan_type.title())
    status = parsed.meta.get("status", "draft").strip().lower()
    status_cls = "badge-approved" if status == "approved" else "badge-draft"
    created_at = parsed.meta.get("created_at", "").strip()
    north_star = parsed.meta.get("north_star", "").strip()
    target_audience = parsed.meta.get("target_audience", "").strip()
    council_review = parsed.meta.get("council_review", "").strip()
    builder_check = parsed.meta.get("builder_check", "").strip()
    parent_blueprint = parsed.meta.get("parent_blueprint", "").strip()

    toc: list[TocEntry] = []
    used_slugs: set[str] = {s.slug for s in parsed.sections}

    body_chunks: list[str] = []
    if any(line.strip() for line in parsed.intro_lines):
        intro_html = render_markdown_blocks(parsed.intro_lines, toc, used_slugs)
        body_chunks.append(f'<section class="section-card">{intro_html}</section>')

    for section in parsed.sections:
        toc.append(TocEntry(level=2, title=section.title, slug=section.slug))
        is_phase_section = any(k in section.title.lower() for k in ("phased", "roadmap", "phases"))
        section_html = render_markdown_blocks(
            section.body_lines,
            toc,
            used_slugs,
            phase_cards=is_phase_section,
        )
        cls = _section_class(section.title)
        body_chunks.append(
            f'<section class="{cls}" id="{section.slug}">'
            f'<h2>{_format_inline(section.title)}</h2>'
            f"{section_html}"
            f"</section>"
        )

    toc_items: list[str] = []
    for entry in toc:
        indent_cls = "toc-sub" if entry.level == 3 else "toc-main"
        toc_items.append(
            f'<li class="{indent_cls}"><a href="#{entry.slug}">{html.escape(entry.title)}</a></li>'
        )
    toc_html = "\n".join(toc_items)

    meta_pills: list[str] = [
        f'<span class="badge badge-type">{html.escape(plan_label)}</span>',
        f'<span class="badge {status_cls}">Status: {html.escape(status.title())}</span>',
    ]
    if created_at:
        meta_pills.append(f'<span class="badge badge-meta">Date: {html.escape(created_at)}</span>')
    if council_review:
        meta_pills.append(
            f'<span class="badge badge-meta">AI Council: {html.escape(council_review)}</span>'
        )
    if builder_check:
        meta_pills.append(
            f'<span class="badge badge-meta">Builder Check: {html.escape(builder_check)}</span>'
        )
    if parent_blueprint:
        meta_pills.append(
            f'<span class="badge badge-meta">Parent: {html.escape(parent_blueprint)}</span>'
        )

    summary_cards: list[str] = []
    if north_star:
        summary_cards.append(
            '<div class="hero-card hero-northstar">'
            '<div class="hero-card-label">North Star (Why)</div>'
            f'<div class="hero-card-text">{_format_inline(north_star)}</div>'
            "</div>"
        )
    if target_audience:
        summary_cards.append(
            '<div class="hero-card hero-audience">'
            '<div class="hero-card-label">Target Audience (For Whom)</div>'
            f'<div class="hero-card-text">{_format_inline(target_audience)}</div>'
            "</div>"
        )
    hero_grid = f'<div class="hero-grid">{"".join(summary_cards)}</div>' if summary_cards else ""

    safe_title = html.escape(parsed.title)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{safe_title} — Blueprint</title>
<style>
  :root {{
    --bg: #f6f7fb;
    --surface: #ffffff;
    --surface-soft: #f0f3f9;
    --border: #dfe4ee;
    --text: #1b2230;
    --muted: #5a657a;
    --accent: #2563eb;
    --accent-soft: #eff6ff;
    --green: #15803d;
    --green-soft: #ecfdf5;
    --amber: #b45309;
    --amber-soft: #fffbeb;
    --amber-border: #f59e0b;
    --code-bg: #f1f5f9;
    --shadow: 0 2px 10px rgba(15, 23, 42, 0.05);
  }}
  @media (prefers-color-scheme: dark) {{
    :root:not([data-theme="light"]) {{
      --bg: #0f141e;
      --surface: #171e2c;
      --surface-soft: #1f293b;
      --border: #2a364c;
      --text: #e6edf7;
      --muted: #9aa7bd;
      --accent: #60a5fa;
      --accent-soft: #172554;
      --green: #4ade80;
      --green-soft: #052e16;
      --amber: #fbbf24;
      --amber-soft: #2a1d08;
      --amber-border: #d97706;
      --code-bg: #1e293b;
      --shadow: 0 2px 14px rgba(0, 0, 0, 0.35);
    }}
  }}
  :root[data-theme="dark"] {{
    --bg: #0f141e;
    --surface: #171e2c;
    --surface-soft: #1f293b;
    --border: #2a364c;
    --text: #e6edf7;
    --muted: #9aa7bd;
    --accent: #60a5fa;
    --accent-soft: #172554;
    --green: #4ade80;
    --green-soft: #052e16;
    --amber: #fbbf24;
    --amber-soft: #2a1d08;
    --amber-border: #d97706;
    --code-bg: #1e293b;
    --shadow: 0 2px 14px rgba(0, 0, 0, 0.35);
  }}
  * {{ box-sizing: border-box; }}
  html {{ scroll-behavior: smooth; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 16px;
    line-height: 1.68;
  }}
  .layout {{
    display: grid;
    grid-template-columns: 260px minmax(0, 1fr);
    max-width: 1200px;
    margin: 0 auto;
    gap: 28px;
    padding: 28px 24px 64px;
  }}
  .sidebar {{
    position: sticky;
    top: 24px;
    align-self: start;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 18px 16px;
    box-shadow: var(--shadow);
    max-height: calc(100vh - 48px);
    overflow-y: auto;
  }}
  .sidebar-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 12px;
    padding-bottom: 10px;
    border-bottom: 1px solid var(--border);
  }}
  .sidebar-title {{
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--muted);
  }}
  .theme-btn {{
    background: var(--surface-soft);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 4px 9px;
    font-size: 12px;
    cursor: pointer;
  }}
  .toc-list {{
    list-style: none;
    margin: 0;
    padding: 0;
  }}
  .toc-list li {{ margin: 4px 0; }}
  .toc-list a {{
    display: block;
    color: var(--muted);
    text-decoration: none;
    font-size: 14px;
    padding: 4px 8px;
    border-radius: 6px;
    line-height: 1.35;
  }}
  .toc-list a:hover {{
    background: var(--surface-soft);
    color: var(--accent);
  }}
  .toc-sub a {{
    padding-left: 20px;
    font-size: 13px;
  }}
  main {{ min-width: 0; max-width: 820px; }}
  .hero {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 28px 30px;
    margin-bottom: 22px;
    box-shadow: var(--shadow);
  }}
  .hero h1 {{
    margin: 0 0 14px;
    font-size: 2rem;
    line-height: 1.22;
    letter-spacing: -0.02em;
  }}
  .badge-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 18px;
  }}
  .badge {{
    display: inline-block;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid var(--border);
  }}
  .badge-type {{
    background: var(--accent-soft);
    color: var(--accent);
    border-color: transparent;
  }}
  .badge-draft {{
    background: var(--amber-soft);
    color: var(--amber);
    border-color: var(--amber-border);
  }}
  .badge-approved {{
    background: var(--green-soft);
    color: var(--green);
    border-color: transparent;
  }}
  .badge-meta {{
    background: var(--surface-soft);
    color: var(--muted);
  }}
  .hero-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 14px;
  }}
  .hero-card {{
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid var(--border);
    background: var(--surface-soft);
  }}
  .hero-northstar {{
    border-left: 4px solid var(--accent);
    background: var(--accent-soft);
  }}
  .hero-card-label {{
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--muted);
    margin-bottom: 4px;
  }}
  .hero-card-text {{
    font-size: 15px;
    font-weight: 500;
  }}
  .section-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 24px 28px;
    margin-bottom: 20px;
    box-shadow: var(--shadow);
  }}
  .section-northstar {{
    border-left: 4px solid var(--accent);
  }}
  .section-agent-calls {{
    border-left: 4px solid var(--amber-border);
    background: var(--amber-soft);
  }}
  .section-handoff {{
    border-left: 4px solid var(--green);
    background: var(--green-soft);
  }}
  h2 {{
    margin: 0 0 14px;
    font-size: 1.35rem;
    line-height: 1.3;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--border);
  }}
  h3 {{
    margin: 20px 0 10px;
    font-size: 1.08rem;
  }}
  h4 {{
    margin: 16px 0 8px;
    font-size: 0.98rem;
    color: var(--muted);
  }}
  p {{ margin: 0 0 12px; }}
  ul, ol {{ margin: 0 0 14px; padding-left: 22px; }}
  li {{ margin: 5px 0; }}
  .task-item {{ list-style: none; margin-left: -18px; }}
  .phase-card {{
    background: var(--surface-soft);
    border: 1px solid var(--border);
    border-left: 4px solid var(--accent);
    border-radius: 12px;
    padding: 16px 20px;
    margin: 16px 0;
  }}
  .phase-card h3 {{
    margin-top: 0;
    color: var(--accent);
  }}
  blockquote {{
    margin: 12px 0;
    padding: 10px 16px;
    border-left: 3px solid var(--accent);
    background: var(--surface-soft);
    border-radius: 0 8px 8px 0;
  }}
  blockquote p:last-child {{ margin-bottom: 0; }}
  code {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-size: 0.88em;
    background: var(--code-bg);
    padding: 2px 5px;
    border-radius: 5px;
  }}
  pre {{
    background: var(--code-bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
    overflow-x: auto;
    margin: 14px 0;
  }}
  pre code {{
    background: none;
    padding: 0;
    font-size: 0.86em;
  }}
  .table-wrap {{ overflow-x: auto; margin: 14px 0; }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 14.5px;
  }}
  th, td {{
    text-align: left;
    padding: 10px 12px;
    border-bottom: 1px solid var(--border);
    vertical-align: top;
  }}
  th {{
    background: var(--surface-soft);
    font-weight: 700;
    font-size: 13px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--muted);
  }}
  .pill {{
    display: inline-block;
    font-size: 12px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    white-space: nowrap;
  }}
  .pill-green {{ background: var(--green-soft); color: var(--green); }}
  .pill-muted {{ background: var(--surface-soft); color: var(--muted); }}
  .pill-amber {{ background: var(--amber-soft); color: var(--amber); border: 1px solid var(--amber-border); }}
  .diagram-card {{
    background: var(--surface-soft);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px;
    margin: 16px 0;
    overflow-x: auto;
    text-align: center;
  }}
  .diagram-card svg {{ max-width: 100%; height: auto; }}
  .footer {{
    text-align: center;
    color: var(--muted);
    font-size: 13px;
    margin-top: 28px;
  }}
  @media (max-width: 920px) {{
    .layout {{
      grid-template-columns: 1fr;
      padding: 16px 14px 48px;
      gap: 16px;
    }}
    .sidebar {{
      position: static;
      max-height: none;
    }}
    .hero, .section-card {{ padding: 20px 18px; }}
  }}
  @media print {{
    body {{ background: #fff; color: #000; }}
    .sidebar, .theme-btn {{ display: none; }}
    .layout {{ display: block; padding: 0; }}
    .section-card, .hero {{ box-shadow: none; break-inside: avoid; }}
  }}
</style>
</head>
<body>
<div class="layout">
  <aside class="sidebar" aria-label="Blueprint navigation">
    <div class="sidebar-header">
      <span class="sidebar-title">Contents</span>
      <button class="theme-btn" id="theme-toggle" type="button">Theme</button>
    </div>
    <ul class="toc-list">
      {toc_html}
    </ul>
  </aside>
  <main>
    <header class="hero">
      <h1>{safe_title}</h1>
      <div class="badge-row">
        {"".join(meta_pills)}
      </div>
      {hero_grid}
    </header>
    {"".join(body_chunks)}
    <footer class="footer">Generated by /blueprint — self-contained offline review copy</footer>
  </main>
</div>
<script>
(function () {{
  var btn = document.getElementById("theme-toggle");
  if (!btn) return;
  btn.addEventListener("click", function () {{
    var root = document.documentElement;
    var current = root.getAttribute("data-theme");
    var prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    if (!current) {{
      root.setAttribute("data-theme", prefersDark ? "light" : "dark");
    }} else {{
      root.setAttribute("data-theme", current === "dark" ? "light" : "dark");
    }}
  }});
}})();
</script>
</body>
</html>
"""


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render a /blueprint Markdown file to a standalone self-contained HTML page."
    )
    parser.add_argument("input", type=Path, help="Path to the canonical blueprint .md file")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output .html path")
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify required blueprint sections and HTML self-containedness",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Run verification without writing an HTML file",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not args.input.is_file():
        print(f"Error: input file not found: {args.input}", file=sys.stderr)
        return 2

    markdown_text = args.input.read_text(encoding="utf-8")
    parsed = parse_blueprint(markdown_text, fallback_title=args.input.stem)
    rendered = render_html(parsed)

    if args.verify or args.check_only:
        errors = verify_blueprint(parsed, rendered)
        if errors:
            for err in errors:
                print(f"Verification failed: {err}", file=sys.stderr)
            return 1

    if not args.check_only:
        output_path = args.output or args.input.with_suffix(".html")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered, encoding="utf-8", newline="\n")
        print(f"Rendered self-contained HTML blueprint: {output_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
