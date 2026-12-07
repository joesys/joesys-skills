"""Prompt-as-code contracts for the blueprint planning skill."""

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
CANONICAL_DIR = REPO_ROOT / "skills" / "blueprint"
CODEX_DIR = REPO_ROOT / "codex-skills" / "blueprint"
README = REPO_ROOT / "README.md"
INTERFACES = REPO_ROOT / "shared" / "skill-interfaces.md"
MODEL_DEFAULTS = REPO_ROOT / "shared" / "model-defaults.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def compact(value: str) -> str:
    return " ".join(value.replace("\n>", "\n").split())


def blueprint_skills() -> tuple[str, str]:
    canonical = CANONICAL_DIR / "SKILL.md"
    codex = CODEX_DIR / "SKILL.md"
    missing = [
        str(path.relative_to(REPO_ROOT))
        for path in (canonical, codex)
        if not path.is_file()
    ]
    assert not missing, f"Missing blueprint skill files: {', '.join(missing)}"
    return read(canonical), read(codex)


def test_blueprint_is_discoverable_on_both_hosts() -> None:
    canonical, codex = blueprint_skills()

    for skill in (canonical, codex):
        frontmatter = skill.split("---", 2)[1]
        assert "name: blueprint" in frontmatter
        assert "one-question-at-a-time" in frontmatter
        assert "self-contained single-file HTML" in frontmatter
        assert "SKIP" in frontmatter

    assert "/blueprint <idea, project, or feature>" in canonical
    assert "/blueprint phase <N> <path-to-blueprint.md>" in canonical
    assert "$blueprint <idea, project, or feature>" in codex
    assert "$blueprint phase <N> <path-to-blueprint.md>" in codex
    assert "/blueprint <idea" not in codex
    assert "/blueprint phase" not in codex


def test_blueprint_enforces_hard_gate_and_plain_english() -> None:
    for skill in blueprint_skills():
        normalized = compact(skill)
        assert "Boundary (Hard Gate):" in normalized
        assert "NEVER writes product code" in normalized
        assert "Approval of a blueprint is NOT approval to build it" in normalized
        assert "Never read, print, or copy a secret value" in normalized
        assert "report-style.md" in normalized


def test_blueprint_has_adaptive_model_preflight_check() -> None:
    defaults = compact(read(MODEL_DEFAULTS))
    assert "## Planning Approved Models" in read(MODEL_DEFAULTS)
    assert "gemini-4-neon" in defaults
    assert "claude-fable-5-2" in defaults
    assert "gpt-6.2-astra" in defaults

    for skill in blueprint_skills():
        normalized = compact(skill)
        assert "Model Preflight Check" in normalized
        assert "Planning Approved Models" in normalized
        assert "Confirmed below bar" in normalized
        assert "Unverifiable" in normalized
        assert "1-line notice above Question 1" in normalized
        assert "Hard pause" in normalized
        assert "steps up mid-interview to a Full Phased Blueprint" in normalized


def test_blueprint_enforces_one_question_decision_card_and_dynamic_progress_bar() -> None:
    for skill in blueprint_skills():
        normalized = compact(skill)
        assert "Dynamic Progress Bar" in normalized
        assert "Progress: [###.......]" in skill
        assert "living estimate" in normalized
        assert "The issue and context:" in normalized
        assert "Options:" in normalized
        assert "Pros" in normalized
        assert "Cons" in normalized
        assert "My recommendation and why:" in normalized
        assert "One question, hard stop" in normalized
        assert "Ask **ONE question per response**" in normalized
        assert "Play It Back" in normalized


def test_blueprint_filters_out_obvious_questions_and_hunts_architectural_blindspots() -> None:
    for skill in blueprint_skills():
        normalized = compact(skill)
        assert "Strict Facts vs. Decisions Split" in normalized
        assert "fresh read-only subagent" in normalized
        assert "No fixed question cap" in normalized
        assert "typically 3-5 questions" not in normalized
        assert "typically 6-10 questions" not in normalized
        assert "typically 4-7 questions" not in normalized
        assert "Assumed Baseline" in normalized
        assert "Question Worthiness Gate" in normalized
        assert "Hard to reverse (one-way door)" in normalized
        assert "Genuine trade-off" in normalized
        assert "Unstated blindspot" in normalized
        assert "Nod-Along Test" in normalized
        assert "Ungrillable escape hatch" in normalized
        assert "Anti-Passivity Check" in normalized
        assert "decision frontier is empty" in normalized
        assert "Tech-Lead Architectural Choices & Blindspots" in normalized
        assert "Architectural & Blindspot Lenses" in normalized
        assert "Source of Truth & State Ownership" in normalized
        assert "Boundaries, Seams & Coupling" in normalized
        assert "Data Lifecycle, Identity & Evolution" in normalized
        assert "Failure Modes, Concurrency & Ordering" in normalized
        assert "Trust, Authority & Blast Radius" in normalized
        assert "Domain Edge Cases & Fuzzy Terms" in normalized
        assert "Scale, Cost & Operational Shape" in normalized
        assert "Axes of Change vs. Simplicity" in normalized
        assert "Hunt for Operator Blindspots" in normalized
        assert "Blindspot check:" in normalized

    for folder in (CANONICAL_DIR, CODEX_DIR):
        brief = compact(read(folder / "references" / "builder-check-brief.md"))
        assert "Structural Blindspots" in brief


def test_blueprint_supports_adaptive_sizing_and_progressive_phasing() -> None:
    for skill in blueprint_skills():
        normalized = compact(skill)
        assert "Look Before You Ask" in normalized
        assert "Small Feature" in normalized
        assert "Full Phased Blueprint" in normalized
        assert "Phase Detail Plan" in normalized
        assert "deliberately leaving detailed implementation plans for later phases" in normalized
        assert "inspect what earlier phases actually built" in normalized


def test_blueprint_runs_council_then_builder_check_with_manual_fallback() -> None:
    canonical, codex = blueprint_skills()

    for skill in (canonical, codex):
        normalized = compact(skill)
        assert "First-Principles Review" in normalized
        assert "When outside T3 Code and Herdr" in normalized
        assert "run" in normalized and "yourself and bring the result back, or skip straight to Builder Check" in normalized
        assert "Fresh-Eyes Builder Check" in normalized
        assert "Let every subagent inherit the parent model and reasoning effort" in normalized
        assert "references/builder-check-brief.md" in normalized
        assert "Answered already" in normalized
        assert "Agent's Calls" in normalized

    assert "/ai-council" in canonical
    assert "$ai-council" in codex
    assert "/ai-council" not in codex


def test_blueprint_outputs_markdown_self_contained_html_and_joesys_mode_handoff() -> None:
    canonical, codex = blueprint_skills()

    for skill in (canonical, codex):
        normalized = compact(skill)
        assert "render_blueprint.py" in normalized
        assert "--verify" in normalized
        assert "Implementation Handoff" in normalized
        assert "docs/plans/" in normalized

    assert "/joesys-mode" in canonical
    assert "$joesys-mode" in codex
    assert "/joesys-mode" not in codex

    for folder, handoff_cmd in (
        (CANONICAL_DIR, "/joesys-mode"),
        (CODEX_DIR, "$joesys-mode"),
    ):
        templates = read(folder / "references" / "plan-templates.md")
        assert templates.count("## Implementation Handoff") == 3
        assert templates.count(handoff_cmd) >= 3
        assert (folder / "references" / "builder-check-brief.md").is_file()
        assert (folder / "helpers" / "render_blueprint.py").is_file()


def test_blueprint_carries_mit_notice_and_docs_registration() -> None:
    for folder in (CANONICAL_DIR, CODEX_DIR):
        notice = read(folder / "NOTICE.md")
        assert "Matt Pocock" in notice
        assert "grill-me" in notice
        assert "obra/superpowers" in notice
        assert "The MIT License" in notice

    readme = compact(read(README))
    interfaces = read(INTERFACES)
    assert "A collection of 27 agent skills" in readme
    assert "| Plan | [`blueprint`](#blueprint) |" in readme
    assert "### blueprint" in readme
    assert "/blueprint" in readme
    assert "## Blueprint Interface" in interfaces
