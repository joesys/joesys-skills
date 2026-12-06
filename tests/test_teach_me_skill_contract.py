"""Prompt-as-code contracts for the teach-me Socratic tutor skill."""

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
CANONICAL_DIR = REPO_ROOT / "skills" / "teach-me"
CODEX_DIR = REPO_ROOT / "codex-skills" / "teach-me"
README = REPO_ROOT / "README.md"
INTERFACES = REPO_ROOT / "shared" / "skill-interfaces.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def compact(value: str) -> str:
    return " ".join(value.replace("\n>", "\n").split())


def teach_me_skills() -> tuple[str, str]:
    canonical = CANONICAL_DIR / "SKILL.md"
    codex = CODEX_DIR / "SKILL.md"
    missing = [
        str(path.relative_to(REPO_ROOT))
        for path in (canonical, codex)
        if not path.is_file()
    ]
    assert not missing, f"Missing teach-me skill files: {', '.join(missing)}"
    return read(canonical), read(codex)


def test_teach_me_skill_is_discoverable_on_both_hosts() -> None:
    canonical, codex = teach_me_skills()

    for skill in (canonical, codex):
        frontmatter = skill.split("---", 2)[1]
        assert "name: teach-me" in frontmatter
        assert "Socratic method" in frontmatter
        assert "blind-spot assessment" in frontmatter
        assert "SKIP" in frontmatter

    assert "/teach-me <topic>" in canonical
    assert "/teach-me resume <slug-or-path>" in canonical
    assert "$teach-me <topic>" in codex
    assert "$teach-me resume <slug-or-path>" in codex
    assert "/teach-me <topic>" not in codex
    assert "/teach-me resume" not in codex
    assert "docs/teach-me/<topic-slug>.md" in codex


def test_teach_me_handles_both_general_and_codebase_topics_read_only() -> None:
    for skill in teach_me_skills():
        normalized = compact(skill)
        assert "General concept" in normalized
        assert "Codebase-grounded tutoring" in normalized
        assert "Stay read-only on tracked project files" in normalized
        assert "Never edit repository code" in normalized
        assert "isolated scratch snippets" in normalized


def test_teach_me_explains_facts_first_in_eli5_and_avoids_hidden_facts() -> None:
    for skill in teach_me_skills():
        normalized = compact(skill)
        assert "Explain the facts first in true ELI5 style, then ask" in normalized
        assert "Start with an everyday analogy" in normalized
        assert "Follow with one tiny concrete example" in normalized
        assert "Attach the technical term last" in normalized
        assert "Dense (avoid):" in normalized
        assert "ELI5 (aim for this):" in normalized
        assert "No-hidden-facts check before every question" in normalized
        assert "without guessing an arbitrary language design choice" in normalized
        assert "First principles over trivia" in normalized
        assert "Supply missing facts freely during the loop" in normalized
        assert "give me the fact" in normalized
        assert "give me an analogy" in normalized
        assert "Separate facts from reasoning" in normalized
        assert "does not count as a failed attempt" in normalized
        assert "unstated fact on your side" in normalized


def test_teach_me_keeps_socratic_discipline_and_cold_start_exit() -> None:
    for skill in teach_me_skills():
        normalized = compact(skill)
        assert "One question, hard stop" in normalized
        assert "end your message immediately after the question" in normalized
        assert "Cold-start early exit" in normalized
        assert "2+ independent checks" in normalized
        assert "unprompted recall" in normalized
        assert "Spaced review" in normalized
        assert "devil's advocate" in normalized
        assert "Level 5 bar" in normalized
        assert "No flattery" in normalized


def test_teach_me_writes_plain_english_and_judges_mental_model() -> None:
    for skill in teach_me_skills():
        normalized = compact(skill)
        assert "report-style.md" in normalized
        assert "Judge mental model, not English polish" in normalized
        assert "never penalize non-textbook wording" in normalized


def test_teach_me_produces_evidence_backed_assessment_on_finish_or_stop() -> None:
    for skill in teach_me_skills():
        normalized = compact(skill)
        assert "Performance Assessment Report" in normalized
        assert "Early stop" in normalized
        assert "Progress Snapshot" in normalized
        assert "What You Did Well" in normalized
        assert "Where You Struggled" in normalized
        assert "Likely Blind Spots" in normalized
        assert "What to Drill Next" in normalized
        assert "fact gaps" in normalized
        assert "mental-model gaps" in normalized
        assert "Too few turns to claim recurring blind spots yet" in normalized


def test_teach_me_defaults_to_chat_only_with_opt_in_save_and_resume() -> None:
    for skill in teach_me_skills():
        normalized = compact(skill)
        assert "Stay chat-only by default" in normalized
        assert "save state" in normalized
        assert "resume from:" in normalized
        assert "Opt-In File Save" in normalized
        assert "docs/teach-me/<topic-slug>.md" in normalized
        assert "html_render.py" in normalized
        assert "--no-html" in normalized
        assert "--mastery" in normalized
        assert "--save" in normalized
        assert "--path <dir>" in normalized


def test_teach_me_loads_skill_context_quietly_and_ships_mit_notice() -> None:
    for folder in (CANONICAL_DIR, CODEX_DIR):
        skill = compact(read(folder / "SKILL.md"))
        notice = read(folder / "NOTICE.md")
        assert "skill-context.md" in skill
        assert "Never interview the user about preferences" in skill
        assert "NOTICE.md" in skill
        assert "Jane Street Group, LLC" in notice
        assert "The MIT License" in notice
        assert "https://github.com/janestreet/agent_skills/tree/master/socratic-tutor" in notice


def test_readme_and_interfaces_document_teach_me() -> None:
    readme = compact(read(README))
    interfaces = read(INTERFACES)

    assert "A collection of 26 agent skills" in readme
    assert "| Understand | [`teach-me`](#teach-me) |" in readme
    assert "### teach-me" in readme
    assert "/teach-me" in readme
    assert "Performance Assessment Report" in readme
    assert "## Teach Me Interface" in interfaces
