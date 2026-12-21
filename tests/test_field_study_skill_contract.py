"""Prompt-as-code contracts for the field-study narrated video skill."""

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
CANONICAL_DIR = REPO_ROOT / "skills" / "field-study"
CODEX_DIR = REPO_ROOT / "codex-skills" / "field-study"
README = REPO_ROOT / "README.md"
INTERFACES = REPO_ROOT / "shared" / "skill-interfaces.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def compact(value: str) -> str:
    return " ".join(value.replace("\n>", "\n").split())


def field_study_skills() -> tuple[str, str]:
    canonical = CANONICAL_DIR / "SKILL.md"
    codex = CODEX_DIR / "SKILL.md"
    missing = [
        str(path.relative_to(REPO_ROOT))
        for path in (canonical, codex)
        if not path.is_file()
    ]
    assert not missing, f"Missing field-study skill files: {', '.join(missing)}"
    return read(canonical), read(codex)


def test_field_study_is_discoverable_on_both_hosts() -> None:
    canonical, codex = field_study_skills()

    for skill in (canonical, codex):
        frontmatter = skill.split("---", 2)[1]
        assert "name: field-study" in frontmatter
        assert "Kokoro ONNX" in frontmatter
        assert "review guide" in frontmatter or "review-guide" in frontmatter

    assert "/field-study <topic or path>" in canonical
    assert "/field-study --teach <topic>" in canonical
    assert "/field-study --explain <topic>" in canonical
    assert "/field-study --review <topic>" in canonical

    assert "$field-study <topic or path>" in codex
    assert "$field-study --teach <topic>" in codex
    assert "$field-study --explain <topic>" in codex
    assert "$field-study --review <topic>" in codex
    assert "/field-study " not in codex


def test_field_study_clarifies_three_intents_when_unclear() -> None:
    for skill in field_study_skills():
        normalized = compact(skill)
        assert "Clarify Intent & Scope" in normalized
        assert "Teach (`teach`)" in normalized
        assert "Explain (`explain`)" in normalized
        assert "Review Guide (`review`)" in normalized
        assert "stop and ask one short question" in normalized
        assert "report-style.md" in normalized


def test_field_study_uses_kokoro_toolkit_defaults_and_approval_gate() -> None:
    for skill in field_study_skills():
        normalized = compact(skill)
        assert "field_study_studio.py" in normalized
        assert "doctor" in normalized
        assert "bootstrap --with-fonts" in normalized
        assert "--reuse-models-from" in normalized
        assert "Pause for quick script approval" in normalized
        assert "4K" in normalized and "720p" in normalized
        assert "procedural ambient bed" in normalized
        assert "Mandatory Visual & Audio QC" in normalized
        assert "QC.jpg" in normalized


def test_field_study_mines_git_and_chat_history_for_context() -> None:
    for skill in field_study_skills():
        normalized = compact(skill)
        assert "Mine git history, chat history, and workspace evidence" in normalized
        assert "references/context-mining.md" in normalized
        assert "--since <range>" in normalized
        assert "transcript.jsonl" in normalized
        assert "Let every subagent inherit the parent model and reasoning effort" in normalized

    for folder in (CANONICAL_DIR, CODEX_DIR):
        mining = compact(read(folder / "references" / "context-mining.md"))
        assert "Git History Sources" in mining
        assert "Chat / Session History Sources" in mining
        assert "transcript.jsonl" in mining
        assert "USER_INPUT" in mining
        assert "PLANNER_RESPONSE" in mining
        assert "Git Miner Brief" in mining
        assert "Chat History Miner Brief" in mining


def test_field_study_ships_all_references_helper_and_docs_registration() -> None:
    for folder in (CANONICAL_DIR, CODEX_DIR):
        assert (folder / "helpers" / "field_study_studio.py").is_file()
        assert (folder / "references" / "context-mining.md").is_file()
        assert (folder / "references" / "intent-playbooks.md").is_file()
        assert (folder / "references" / "storyboard-schema.md").is_file()
        assert (folder / "references" / "kokoro-voice-guide.md").is_file()

        playbooks = compact(read(folder / "references" / "intent-playbooks.md"))
        for heading in ("1. Teach (`teach`)", "2. Explain a Process (`explain`)", "3. Review Guide (`review`)"):
            assert heading in playbooks

        schema = compact(read(folder / "references" / "storyboard-schema.md"))
        for layout in ("`title`", "`full`", "`callout`", "`split`", "`trio`", "`aside`", "`metrics`", "`closing`"):
            assert layout in schema

    readme = compact(read(README))
    interfaces = read(INTERFACES)
    assert "A collection of 29 agent skills" in readme
    assert "| Preserve and publish | [`field-study`](#field-study) |" in readme
    assert "### field-study" in readme
    assert "/field-study" in readme
    assert "## Field Study Interface" in interfaces
