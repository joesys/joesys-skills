"""Prompt-as-code contracts for the redesigned ai-council skill."""

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_NAME = "ai-council"
CANONICAL = REPO_ROOT / "skills" / SKILL_NAME / "SKILL.md"
CODEX = REPO_ROOT / "codex-skills" / SKILL_NAME / "SKILL.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def compact(value: str) -> str:
    return " ".join(value.split())


def skills() -> tuple[str, str]:
    return read(CANONICAL), read(CODEX)


def test_council_defines_four_seats_in_model_defaults_only() -> None:
    defaults = read(REPO_ROOT / "shared" / "model-defaults.md")
    assert "## AI Council Seats" in defaults
    assert "| Neon | `antigravity` | `gemini-4-neon` | `thought_level: \"xhigh\"` | `agy` |" in defaults
    assert "| Astra | `codex` | `gpt-6.2-astra` | `reasoningEffort: \"xhigh\"` | `codex` |" in defaults
    assert "| Fable | `claudeAgent` | `claude-fable-5-2` | `effort: \"high\"` | `claude` |" in defaults
    assert "| Grok 4.7 | `grok` or `cursor` | `grok-4.7` | `reasoningEffort: \"xhigh\"` (`grok`) / `reasoning_effort: \"xhigh\"` (`cursor`) | `grok` |" in defaults
    assert "Grok 4.7 provider alias (T3 Code)" in defaults
    assert "Never launch both providers for the same Grok 4.7 seat" in defaults
    assert "Never silently substitute" in defaults

    canonical, codex = skills()
    assert "`shared/model-defaults.md` § AI Council Seats" in canonical
    assert "`../shared/model-defaults.md` Section AI Council Seats" in codex

    for skill in (canonical, codex):
        frontmatter = skill.split("---", 2)[1]
        assert "Neon, Astra, Fable, Grok 4.7" in frontmatter
        assert "Requires T3 Code or Herdr" in frontmatter


def test_council_has_no_headless_cli_fallback() -> None:
    for skill in skills():
        for forbidden in ("codex exec", "claude --model", "agy_adapter", "--prompt-file"):
            assert forbidden not in skill, forbidden
        normalized = compact(skill)
        assert "Do not fall back to headless CLI commands" in normalized


def test_backend_priority_and_t3_herdr_contracts() -> None:
    for skill in skills():
        normalized = compact(skill)
        assert "T3 Code" in normalized
        assert "If both T3 Code and Herdr are present, T3 Code wins" in normalized
        assert "Once any T3 launch is attempted, never fall through to Herdr" in normalized
        assert 'test "${HERDR_ENV:-}" = 1' in skill
        assert "orchestrator_capabilities" in skill
        assert "omittedModels" in skill
        assert 'reasoning_effort: "xhigh"' in skill
        assert "never launch both for the same seat" in normalized
        assert "delegate_task" in skill
        assert 'interactionMode: "default"' in skill
        assert "Never use `t3_thread_send` for Stage 2 or Stage 3" in normalized
        assert "acp-mcp-call delegate_task -" in skill
        assert "herdr tab create --no-focus" in skill
        assert "2x2 grid" in normalized
        assert "--direction right" in skill
        assert "--direction down" in skill
        assert "result.root_pane.pane_id" in skill
        assert "result.pane.pane_id" in skill
        assert "result.agent.agent_status" in skill
        assert "result.agent.agent_session.value" in skill
        assert 'a.get("name", "").startswith("council-")' in skill
        assert "--wait --until working --until blocked --timeout 60000" in skill
        assert "herdr agent wait <NAME> --until idle --until done --timeout 2400000" in skill
        assert "read-transcript --kind <KIND> --session <SESSION_ID>" in skill
        assert "transcript_full.jsonl" in skill
        assert "herdr agent read <NAME> --source recent-unwrapped --lines 2000" in skill
        assert "herdr tab close <TAB_ID>" in skill
        assert "herdr tab close --tab" not in skill
        assert "COUNCIL-ANSWER-BEGIN" in skill
        assert "COUNCIL-ANSWER-END" in skill
        assert "<<<COUNCIL-BEGIN>>>" not in skill
        assert "init-run --cwd" in skill
        assert "cleanup-run --meta <HOST_DIR>/run-meta.json" in skill
        assert "render-stage --prep" in skill
        assert "leak-scan" in skill
        assert "vertexaisearch.cloud.google.com" in skill
        assert "from general knowledge, not verified now" in normalized
        assert "<SEAT_DIR>/prompt-s<N>-<idx>.md" in skill
        assert "<HOST_DIR>/stage2-prep.json" in skill
        assert "<RUN_DIR>" not in skill
        assert "stage2-labels.json" not in skill
        assert "Do NOT address the user by name" in normalized
        assert "Never use full-bypass flags" in normalized
        assert "never** pass `--add-dir` to any seat" in normalized

    defaults = read(REPO_ROOT / "shared" / "model-defaults.md")
    seats_section = defaults.split("## AI Council Seats", 1)[1].split("## ", 1)[0]
    assert "--add-dir <RUN_DIR>" not in seats_section
    assert "Do **not** pass `--add-dir` to any seat" in seats_section


def test_blind_multistage_deliberation_and_mechanical_stage3_trigger() -> None:
    for skill in skills():
        normalized = compact(skill)
        assert "totally blind cross-critique" in normalized.lower()
        assert "rotated display orders" in normalized
        assert "Critique 1" in normalized
        assert "120,000 UTF-16" in normalized
        assert "Status: <Converged | Open disagreement>" in skill
        assert "Top Pick: <short canonical name" in skill
        assert "New Blocking Evidence:" in skill
        assert "Formal Dissent:" in skill
        assert "top_pick_split" in skill
        assert "--blind-out" in skill
        assert "unblind --prep" in skill
        assert "--allow <TERM>" in skill
        assert "Skip Stage 3" in normalized
        assert "Hard cap: **3 stages total.**" in normalized
        assert "at least 2 valid seats reported `Status: Open disagreement`" in normalized
        assert "copy **every** `Formal Dissent` verbatim" in normalized
        assert "Host Check" in skill
        assert "Host Note" in skill


def test_seat_bans_dirty_repo_audit_and_quorum_rules() -> None:
    for skill in skills():
        normalized = compact(skill)
        assert "Do NOT edit, create, or delete any files" in normalized
        assert "Do NOT invoke" in normalized
        assert "Do NOT inspect sibling threads" in normalized
        assert "Do NOT reveal or mention which AI model" in normalized
        assert "a clean git status is **not** required" in normalized
        assert "git-snapshot" in skill
        assert "git-compare" in skill
        assert "single-model review (not a council)" in normalized
        assert "degraded (2/4 seats)" in normalized
        assert "0 seats succeeded" in normalized


def test_opt_in_saving_and_no_save_compatibility() -> None:
    for skill in skills():
        normalized = compact(skill)
        assert "Write **nothing** to the project directory unless `--save` or `--path <dir>` was passed" in normalized
        assert "`--no-save`" in skill
        assert "compatibility no-op" in normalized
        assert "anonymization-map.json" in skill

    why_brief = compact(read(REPO_ROOT / "skills" / "why" / "references" / "investigator-brief.md"))
    assert "docs/ai-council/` (when a run was saved with `--save` or `--path`)" in why_brief


def test_helper_is_packaged_and_docs_match() -> None:
    assert (REPO_ROOT / "skills" / "ai-council" / "helpers" / "council_state.py").is_file()
    assert (REPO_ROOT / "codex-skills" / "ai-council" / "helpers" / "council_state.py").is_file()
    assert not (REPO_ROOT / "codex-skills" / "ai-council" / "helpers" / "test_council_state.py").exists()

    readme = compact(read(REPO_ROOT / "README.md"))
    assert "Neon, Astra, Fable, and Grok 4.7" in readme
    assert "T3 Code / Herdr" in readme

    interfaces = compact(read(REPO_ROOT / "shared" / "skill-interfaces.md"))
    assert "## AI Council Interface" in interfaces
    assert "Delegation Skill Resume Interfaces" not in interfaces
