"""Unit tests for skills/ai-council/helpers/council_state.py."""

import json
import subprocess
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import council_state as cs


def test_sentinels_are_markdown_safe_without_angle_brackets() -> None:
    # Antigravity's Markdown renderer strips <...> as HTML tags (turning
    # <<<COUNCIL-BEGIN>>> into <<>>). Sentinels must be plain lines.
    assert "<" not in cs.BEGIN_SENTINEL and ">" not in cs.BEGIN_SENTINEL
    assert "<" not in cs.END_SENTINEL and ">" not in cs.END_SENTINEL
    assert cs.BEGIN_SENTINEL == "COUNCIL-ANSWER-BEGIN"
    assert cs.END_SENTINEL == "COUNCIL-ANSWER-END"


def test_sanitize_strips_self_id_operator_greeting_and_sentinels_but_keeps_subject_models() -> None:
    raw = (
        "COUNCIL-ANSWER-BEGIN\n"
        "joesys, As the Claude representative on this council: keep Fable at high and Astra at xhigh.\n"
        "session id: 12345678-1234-1234-1234-123456789abc\n"
        "Grok 4.7 should use xhigh.\n"
        "COUNCIL-ANSWER-END\n"
    )
    cleaned = cs.sanitize_response(raw, operator_name="joesys")
    assert "joesys," not in cleaned.lower()
    assert "As the Claude representative" not in cleaned
    assert "session id:" not in cleaned
    assert cs.BEGIN_SENTINEL not in cleaned
    assert "keep Fable at high and Astra at xhigh." in cleaned
    assert "Grok 4.7 should use xhigh." in cleaned

    astra_style = "joesys, I support the redesign for three clear reasons.\n"
    cleaned_astra = cs.sanitize_response(astra_style, operator_name="joesys")
    assert cleaned_astra.startswith("I support the redesign")


def test_assign_labels_and_rotated_display_orders() -> None:
    responses = {"neon": "n1", "astra": "a1", "fable": "f1", "grok": "g1"}
    stage2 = cs.assign_labels_and_rotations(responses, stage=2, seed=42)
    assert set(stage2["label_to_seat"].keys()) == {
        "Response A",
        "Response B",
        "Response C",
        "Response D",
    }
    first_items = [order[0] for order in stage2["display_orders"].values()]
    assert len(set(first_items)) == 4
    for order in stage2["display_orders"].values():
        assert set(order) == set(stage2["label_to_seat"].keys())

    stage3 = cs.assign_labels_and_rotations(responses, stage=3, seed=99)
    assert set(stage3["label_to_seat"].keys()) == {
        "Critique 1",
        "Critique 2",
        "Critique 3",
        "Critique 4",
    }


def test_stage2_unanimous_convergence_same_top_pick_skips_stage3() -> None:
    ok_a = (
        "Analysis...\n\n"
        "Status: Converged\n"
        "Top Pick: Tianhe Mercure\n"
        "New Blocking Evidence: None\n"
        "Formal Dissent: None\n"
    )
    ok_b = (
        "Analysis...\n\n"
        "Status: Converged\n"
        "Top Pick: tianhe mercure.\n"
        "New Blocking Evidence: None\n"
        "Formal Dissent: None\n"
    )
    result = cs.evaluate_stage2({"neon": ok_a, "astra": ok_b, "fable": ok_a, "grok": ok_a})
    assert result["quorum"] == "healthy"
    assert result["voting_denominator"] == 4
    assert result["converged_count"] == 4
    assert result["distinct_top_picks"] == 1
    assert result["run_stage3"] is False
    assert result["stage3_reasons"] == []
    assert result["dissents"] == []


def test_stage2_all_converged_but_different_top_picks_triggers_stage3() -> None:
    # Live Herdr bug #1: 4/4 seats wrote Status: Converged, but Neon picked Sofitel
    # while the other three picked Tianhe Mercure. Must trigger Stage 3!
    mercure = (
        "Analysis...\n\n"
        "Status: Converged\n"
        "Top Pick: Tianhe Mercure\n"
        "New Blocking Evidence: None\n"
        "Formal Dissent: None\n"
    )
    sofitel = (
        "Analysis...\n\n"
        "Status: Converged\n"
        "Top Pick: Sofitel Guangzhou\n"
        "New Blocking Evidence: None\n"
        "Formal Dissent: None\n"
    )
    result = cs.evaluate_stage2(
        {"neon": sofitel, "astra": mercure, "fable": mercure, "grok": mercure},
        seat_labels={"neon": "Response A", "astra": "Response B", "fable": "Response C", "grok": "Response D"},
    )
    assert result["converged_count"] == 4
    assert result["distinct_top_picks"] == 2
    assert result["run_stage3"] is True
    assert "top_pick_split" in result["stage3_reasons"]
    assert result["top_picks"]["Response A"] == "Sofitel Guangzhou"
    assert result["top_picks"]["Response B"] == "Tianhe Mercure"


def test_stage2_missing_top_pick_marks_seat_partial() -> None:
    missing_pick = (
        "Looks good.\n"
        "Status: Converged\n"
        "New Blocking Evidence: None\n"
        "Formal Dissent: None\n"
    )
    parsed = cs.parse_stage2_trailer(missing_pick)
    assert parsed["valid"] is False
    assert "top_pick" in parsed["error"]


def test_stage2_compound_failure_fixture_objection_quota_drop_and_truncation() -> None:
    stage2 = {
        "seat1": (
            "Looks good.\n"
            "Status: Converged\n"
            "Top Pick: Option X\n"
            "New Blocking Evidence: None\n"
            "Formal Dissent: None\n"
        ),
        "seat2": (
            "Found critical cap.\n"
            "Status: Open disagreement\n"
            "Top Pick: Option X\n"
            "New Blocking Evidence: T3 caps delegate_task.task at 120000 UTF-16 units -> changes: must measure packet\n"
            "Formal Dissent: Clean git status misses edits to already-dirty files.\n"
        ),
        "seat3": "Truncated mid-sentence before trailer ever printed...",
    }
    prior_dissents = [{"label": "Response D", "round": 1, "text": "Earlier dissent survives dropout."}]
    result = cs.evaluate_stage2(stage2, prior_dissents=prior_dissents)

    assert result["quorum"] == "degraded"
    assert result["voting_denominator"] == 2
    assert result["partial_labels"] == ["seat3"]
    assert result["run_stage3"] is True
    assert "new_blocking_evidence" in result["stage3_reasons"]
    assert "formal_dissent" in result["stage3_reasons"]
    assert len(result["dissents"]) == 2
    assert any("Earlier dissent survives dropout." in d["text"] for d in result["dissents"])
    assert any("Clean git status misses edits" in d["text"] for d in result["dissents"])


def test_stage2_two_open_disagreements_trigger_stage3_but_one_alone_with_same_pick_does_not() -> None:
    converged = "Status: Converged\nTop Pick: Option A\nNew Blocking Evidence: None\nFormal Dissent: None\n"
    disagree = "Status: Open disagreement\nTop Pick: Option A\nNew Blocking Evidence: None\nFormal Dissent: None\n"

    one_split = cs.evaluate_stage2({"a": converged, "b": converged, "c": converged, "d": disagree})
    assert one_split["run_stage3"] is False

    two_split = cs.evaluate_stage2({"a": converged, "b": converged, "c": disagree, "d": disagree})
    assert two_split["run_stage3"] is True
    assert two_split["stage3_reasons"] == ["open_disagreement_quorum"]


def test_stage2_single_survivor_never_triggers_stage3_even_with_deep() -> None:
    disagree = (
        "Status: Open disagreement\n"
        "Top Pick: Option A\n"
        "New Blocking Evidence: Major issue -> changes: everything\n"
        "Formal Dissent: Blocking objection.\n"
    )
    result = cs.evaluate_stage2({"a": disagree}, deep=True)
    assert result["quorum"] == "single_review"
    assert result["run_stage3"] is False


def test_evaluate_stage2_cli_prints_labels_only_and_never_leaks_seat_names(tmp_path: Path, capsys) -> None:
    prep = cs.assign_labels_and_rotations({"neon": "n1", "astra": "a1"}, stage=2, seed=7)
    prep_path = tmp_path / "stage2-prep.json"
    prep_path.write_text(json.dumps(prep), encoding="utf-8")

    s2 = {
        "neon": "Body.\nStatus: Open disagreement\nTop Pick: Sofitel\nNew Blocking Evidence: None\nFormal Dissent: Hold the line.\n",
        "astra": "Body.\nStatus: Converged\nTop Pick: Mercure\nNew Blocking Evidence: None\nFormal Dissent: None\n",
    }
    resp_path = tmp_path / "stage2-responses.json"
    resp_path.write_text(json.dumps(s2), encoding="utf-8")

    rc = cs.main(["evaluate-stage2", "--responses", str(resp_path), "--labels", str(prep_path)])
    assert rc == 0
    raw_out = capsys.readouterr().out
    # Host must stay blind: zero seat names in evaluate-stage2 output!
    assert "neon" not in raw_out.lower()
    assert "astra" not in raw_out.lower()
    out = json.loads(raw_out)
    assert out["dissents"][0]["label"] == prep["seat_to_label"]["neon"]
    assert out["run_stage3"] is True
    assert "top_pick_split" in out["stage3_reasons"]


def test_prepare_stage_writes_blind_markdown_and_unblind_prints_legend(tmp_path: Path, capsys) -> None:
    s1 = {"neon": "Pick Sofitel.", "astra": "Pick Mercure."}
    resp_path = tmp_path / "s1.json"
    resp_path.write_text(json.dumps(s1), encoding="utf-8")
    prep_path = tmp_path / "stage2-prep.json"
    blind_path = tmp_path / "stage2-blind.md"

    rc = cs.main([
        "prepare-stage",
        "--responses", str(resp_path),
        "--stage", "2",
        "--seed", "5",
        "--out", str(prep_path),
        "--blind-out", str(blind_path),
    ])
    assert rc == 0
    blind_text = blind_path.read_text(encoding="utf-8")
    assert "### Response A" in blind_text and "### Response B" in blind_text
    assert "neon" not in blind_text.lower()
    assert "astra" not in blind_text.lower()

    # Dedicated unblind subcommand reveals the legend only when called at the end.
    capsys.readouterr()
    rc_u = cs.main(["unblind", "--prep", str(prep_path)])
    assert rc_u == 0
    legend = json.loads(capsys.readouterr().out)
    assert set(legend["stage2_legend"].values()) == {"neon", "astra"}


def test_utf16_packet_budget_counts_surrogate_pairs_accurately() -> None:
    assert cs.utf16_length("hello") == 5
    assert cs.utf16_length("\U0001f680") == 2

    small = cs.check_packet_budget("x" * 1000)
    assert small["fits_inline"] is True
    assert small["exceeds_hard_limit"] is False

    huge = cs.check_packet_budget("x" * 120_001)
    assert huge["fits_inline"] is False
    assert huge["exceeds_hard_limit"] is True


def test_extract_captured_body_rejects_prompt_echo_and_short_garbage() -> None:
    echo_only = (
        "Read /tmp/council-123/prompt-s1-1.md and wrap your answer between "
        "COUNCIL-ANSWER-BEGIN and COUNCIL-ANSWER-END.\n"
        "Working...\n"
    )
    res = cs.extract_captured_body(echo_only)
    assert res["complete"] is False

    tiny = "COUNCIL-ANSWER-BEGIN\nand\nCOUNCIL-ANSWER-END\n"
    res_tiny = cs.extract_captured_body(tiny)
    assert res_tiny["complete"] is False
    assert res_tiny["reason"] == "body_too_short"

    full = (
        "Prompt: wrap your answer between COUNCIL-ANSWER-BEGIN and COUNCIL-ANSWER-END.\n"
        "Assistant:\n"
        "COUNCIL-ANSWER-BEGIN\n"
        "TOML is better for hand-edited CLI configs because it supports comments and clean tables.\n"
        "COUNCIL-ANSWER-END\n"
    )
    ok = cs.extract_captured_body(full)
    assert ok["complete"] is True
    assert ok["body"].startswith("TOML is better")


def test_read_transcript_extracts_full_answers_for_claude_grok_and_codex(tmp_path: Path) -> None:
    home = tmp_path / "home"
    cwd = Path("/home/tester/Projects/demo")
    session_id = "01a23ec4-bd1b-7a50-99b8-f9b48d7633a0"
    long_answer = (
        "COUNCIL-ANSWER-BEGIN\n"
        + ("Detailed analysis of TOML vs JSON configuration formats. " * 20)
        + "\nStatus: Converged\nTop Pick: TOML\nNew Blocking Evidence: None\nFormal Dissent: None\n"
        "COUNCIL-ANSWER-END"
    )

    # 1. Claude transcript
    claude_dir = home / ".claude" / "projects" / "-home-tester-Projects-demo"
    claude_dir.mkdir(parents=True)
    claude_file = claude_dir / f"{session_id}.jsonl"
    claude_file.write_text(
        "\n".join(
            [
                json.dumps({"type": "user", "message": {"role": "user", "content": "Wrap between COUNCIL-ANSWER-BEGIN and COUNCIL-ANSWER-END"}}),
                json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "thinking", "thinking": "hmm"}]}}),
                json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": long_answer}]}}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    c_res = cs.read_transcript("claude", session_id, cwd, home=home, expect_trailer=True)
    assert c_res["complete"] is True
    assert "Detailed analysis of TOML vs JSON" in c_res["body"]
    assert c_res["trailer"]["status"] == "Converged"
    assert c_res["trailer"]["top_pick"] == "TOML"

    # 2. Grok transcript
    grok_cwd_key = urllib.parse.quote(str(cwd), safe="")
    grok_dir = home / ".grok" / "sessions" / grok_cwd_key / session_id
    grok_dir.mkdir(parents=True)
    (grok_dir / "chat_history.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"type": "reasoning", "summary": [{"type": "summary_text", "text": "thinking"}]}),
                json.dumps({"type": "assistant", "content": "", "tool_calls": [{"name": "read"}]}),
                json.dumps({"type": "assistant", "content": long_answer}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    g_res = cs.read_transcript("grok", session_id, cwd, home=home, expect_trailer=True)
    assert g_res["complete"] is True
    assert "Detailed analysis of TOML vs JSON" in g_res["body"]

    # 3. Codex transcript
    codex_dir = home / ".codex" / "sessions" / "2026" / "12" / "04"
    codex_dir.mkdir(parents=True)
    (codex_dir / f"rollout-2026-12-04T09-12-45-{session_id}.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "prompt"}]}}),
                json.dumps({"payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": long_answer}]}}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    x_res = cs.read_transcript("codex", session_id, cwd, home=home, expect_trailer=True)
    assert x_res["complete"] is True
    assert "Detailed analysis of TOML vs JSON" in x_res["body"]

    # 4. Missing transcript fails loudly
    missing = cs.read_transcript("claude", "does-not-exist", cwd, home=home)
    assert missing["complete"] is False
    assert missing["reason"] == "transcript_not_found"


def test_git_snapshot_detects_edits_to_already_dirty_files(tmp_path: Path) -> None:
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)

    f = tmp_path / "tracked.txt"
    f.write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)

    f.write_text("v1 + user wip\n", encoding="utf-8")
    before = cs.capture_git_snapshot(tmp_path)
    after_same = cs.capture_git_snapshot(tmp_path)
    assert cs.compare_git_snapshots(before, after_same)["unchanged"] is True

    f.write_text("v1 + user wip + sneaky agent edit\n", encoding="utf-8")
    after_mutated = cs.capture_git_snapshot(tmp_path)
    diff = cs.compare_git_snapshots(before, after_mutated)
    assert diff["unchanged"] is False
    assert "working_tree_diff_changed" in diff["changes"]


def test_agy_transcript_prefers_transcript_full_and_rejects_truncation_marker(tmp_path: Path) -> None:
    home = tmp_path / "home"
    cwd = Path("/home/tester/Projects/demo")
    session_id = "0556a62f-93b7-43e0-8b88-1b4711c8a022"
    logs_dir = home / ".gemini" / "antigravity-cli" / "brain" / session_id / ".system_generated" / "logs"
    logs_dir.mkdir(parents=True)

    truncated_answer = (
        "COUNCIL-ANSWER-BEGIN\n"
        "First paragraph of the analysis.\n"
        "<truncated 5255 bytes>\n"
        "Closing paragraph.\n"
        "COUNCIL-ANSWER-END"
    )
    full_answer = (
        "COUNCIL-ANSWER-BEGIN\n"
        + ("Complete untruncated Mistborn vs Stormlight analysis paragraph. " * 25)
        + "\nCOUNCIL-ANSWER-END"
    )

    (logs_dir / "transcript.jsonl").write_text(
        json.dumps({"type": "PLANNER_RESPONSE", "source": "MODEL", "content": truncated_answer}) + "\n",
        encoding="utf-8",
    )
    bad = cs.read_transcript("agy", session_id, cwd, home=home)
    assert bad["complete"] is False
    assert bad["reason"] == "truncated_marker_detected"

    direct_bad = cs.extract_captured_body(truncated_answer)
    assert direct_bad["complete"] is False
    assert direct_bad["reason"] == "truncated_marker_detected"

    (logs_dir / "transcript_full.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"type": "USER_INPUT", "source": "USER", "content": "Wrap in COUNCIL-ANSWER-BEGIN and COUNCIL-ANSWER-END"}),
                json.dumps({"type": "GENERIC", "source": "MODEL", "content": "tool output"}),
                json.dumps({"type": "PLANNER_RESPONSE", "source": "MODEL", "content": full_answer}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    ok = cs.read_transcript("agy", session_id, cwd, home=home)
    assert ok["complete"] is True
    assert ok["path"].endswith("transcript_full.jsonl")
    assert "Complete untruncated Mistborn vs Stormlight" in ok["body"]


def test_init_run_and_cleanup_run_split_host_and_git_ignored_seat_folders(tmp_path: Path) -> None:
    repo_a = tmp_path / "repo_a"
    repo_a.mkdir()
    subprocess.run(["git", "init"], cwd=repo_a, check=True, capture_output=True)
    before = cs.capture_git_snapshot(repo_a)

    host_a = tmp_path / "host_a"
    host_a.mkdir()
    meta_a = cs.init_run(repo_a, host_dir=host_a, run_id="run001")
    seat_a = Path(meta_a["seat_dir"])
    assert seat_a.is_dir()
    assert seat_a.parent == repo_a / ".ai-council-tmp"
    assert (repo_a / ".ai-council-tmp" / ".gitignore").read_text(encoding="utf-8").strip() == "*"
    assert meta_a["created_parent"] is True

    (seat_a / "prompt-s1-1.md").write_text("Prompt content\n", encoding="utf-8")
    after = cs.capture_git_snapshot(repo_a)
    assert cs.compare_git_snapshots(before, after)["unchanged"] is True

    cs.cleanup_run(meta_a)
    assert not seat_a.exists()
    assert not (repo_a / ".ai-council-tmp").exists()
    assert not host_a.exists()

    repo_b = tmp_path / "repo_b"
    repo_b.mkdir()
    subprocess.run(["git", "init"], cwd=repo_b, check=True, capture_output=True)
    (repo_b / ".gitignore").write_text("temp/\n", encoding="utf-8")
    (repo_b / "temp").mkdir()
    (repo_b / "temp" / "keep.txt").write_text("user file\n", encoding="utf-8")

    host_b = tmp_path / "host_b"
    host_b.mkdir()
    meta_b = cs.init_run(repo_b, host_dir=host_b, run_id="run002")
    seat_b = Path(meta_b["seat_dir"])
    assert seat_b == repo_b / "temp" / "ai-council-run002"
    assert meta_b["created_parent"] is False

    cs.cleanup_run(meta_b)
    assert not seat_b.exists()
    assert (repo_b / "temp" / "keep.txt").is_file()
    assert not host_b.exists()

    repo_c = tmp_path / "repo_c"
    repo_c.mkdir()
    subprocess.run(["git", "init"], cwd=repo_c, check=True, capture_output=True)
    (repo_c / "temp").mkdir()
    host_c = tmp_path / "host_c"
    host_c.mkdir()
    meta_c = cs.init_run(repo_c, host_dir=host_c, run_id="run003")
    assert Path(meta_c["seat_dir"]).parent == repo_c / ".ai-council-tmp"
    cs.cleanup_run(meta_c)
    assert (repo_c / "temp").is_dir()

    non_git = tmp_path / "plain_dir"
    non_git.mkdir()
    host_d = tmp_path / "host_d"
    host_d.mkdir()
    meta_d = cs.init_run(non_git, host_dir=host_d, run_id="run004")
    assert Path(meta_d["seat_dir"]).is_dir()
    cs.cleanup_run(meta_d)
    assert not (non_git / ".ai-council-tmp").exists()


def test_sanitize_strips_redirect_urls_and_keeps_subject_models() -> None:
    raw = (
        "Visit [Canton Tower](https://vertexaisearch.cloud.google.com/grounding-api-redirect/ABC123) "
        "or check https://vertexaisearch.cloud.google.com/grounding-api-redirect/XYZ789 directly.\n"
        "Compare GPT-5 with official [Travel Guide](https://example.com/gz).\n"
    )
    cleaned = cs.sanitize_response(raw)
    assert "vertexaisearch.cloud.google.com" not in cleaned
    assert "Visit Canton Tower" in cleaned
    assert "GPT-5" in cleaned
    assert "[Travel Guide](https://example.com/gz)" in cleaned


def test_leak_scan_supports_allowlist_and_does_not_block(tmp_path: Path, capsys) -> None:
    prompt_file = tmp_path / "prompt.md"
    prompt_file.write_text(
        "Line one mentions Google Hotels as a review source.\n"
        "Line two mentions Gemini as a leaked provider.\n"
        "Line three has https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc.\n",
        encoding="utf-8",
    )
    rc = cs.main(["leak-scan", "--file", str(prompt_file), "--allow", "Google"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    matches = [m["match"].lower() for m in out["matches"]]
    assert "google" not in matches
    assert "gemini" in matches
    assert "vertexaisearch.cloud.google.com" in matches


def test_cursor_self_id_and_leak_scan_are_handled() -> None:
    cleaned = cs.sanitize_response("As Cursor, I recommend PostgreSQL for strict transactions.")
    assert cleaned == "I recommend PostgreSQL for strict transactions."

    scan = cs.scan_for_leaks("Powered by Cursor on this run.\n")
    assert scan["leak_count"] == 1
    assert scan["matches"][0]["match"] == "Cursor"

    allowed = cs.scan_for_leaks("Compare Cursor and VS Code.\n", allow=["Cursor"])
    assert allowed["leak_count"] == 0


def test_grok_joined_begin_marker_passes_transcript_but_fails_screen_capture(tmp_path: Path) -> None:
    home = tmp_path / "home"
    cwd = Path("/home/tester/Projects/demo")
    session_id = "grok-joined-001"
    grok_cwd_key = urllib.parse.quote(str(cwd), safe="")
    grok_dir = home / ".grok" / "sessions" / grok_cwd_key / session_id
    grok_dir.mkdir(parents=True)

    joined_msg = (
        "I will verify dates before ranking the four answers.COUNCIL-ANSWER-BEGIN\n\n"
        "Checked on 2026-12-04: Shamian Island and Canton Tower are both open for New Year.\n\n"
        "Status: Converged\n"
        "Top Pick: Shamian Island\n"
        "New Blocking Evidence: None\n"
        "Formal Dissent: None\n\n"
        "COUNCIL-ANSWER-END"
    )
    (grok_dir / "chat_history.jsonl").write_text(
        json.dumps({"type": "assistant", "content": joined_msg}) + "\n",
        encoding="utf-8",
    )

    tr = cs.read_transcript("grok", session_id, cwd, home=home, expect_trailer=True)
    assert tr["complete"] is True
    assert tr["body"].startswith("Checked on 2026-12-04")
    assert tr["trailer"]["status"] == "Converged"
    assert tr["trailer"]["top_pick"] == "Shamian Island"

    screen = cs.extract_captured_body(joined_msg)
    assert screen["complete"] is False
    assert screen["reason"] == "missing_begin_sentinel"


def test_read_transcript_reports_newest_marker_bearing_message_reason(tmp_path: Path) -> None:
    home = tmp_path / "home"
    cwd = Path("/home/tester/Projects/demo")
    session_id = "grok-reason-002"
    grok_cwd_key = urllib.parse.quote(str(cwd), safe="")
    grok_dir = home / ".grok" / "sessions" / grok_cwd_key / session_id
    grok_dir.mkdir(parents=True)

    early_preamble = "Let me check the files first."
    broken_final = (
        "Here is my full answer without a begin line.\n"
        "Lots of detailed analysis across several sentences to exceed minimum length.\n"
        "COUNCIL-ANSWER-END"
    )
    (grok_dir / "chat_history.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"type": "assistant", "content": early_preamble}),
                json.dumps({"type": "assistant", "content": broken_final}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    res = cs.read_transcript("grok", session_id, cwd, home=home)
    assert res["complete"] is False
    assert res["reason"] == "missing_begin_sentinel"


def test_render_stage_writes_rotated_prompts_respects_allowlist_and_hides_label_map(tmp_path: Path, capsys) -> None:
    responses = {
        "neon": "Recommend place 1 per Google Hotels and Gemini knowledge.",
        "astra": "Recommend place 2 with clear transit links.",
    }
    prep = cs.assign_labels_and_rotations(responses, stage=2, seed=11)
    prep_path = tmp_path / "stage2-prep.json"
    prep_path.write_text(json.dumps(prep), encoding="utf-8")

    ctx_path = tmp_path / "context.md"
    ctx_path.write_text("Original question from the user: Best winter destination?\n", encoding="utf-8")

    seat_dir = tmp_path / "seat"
    seat_dir.mkdir()

    rc = cs.main([
        "render-stage",
        "--prep", str(prep_path),
        "--context", str(ctx_path),
        "--out-dir", str(seat_dir),
        "--allow", "Google",
    ])
    assert rc == 0
    raw_out = capsys.readouterr().out
    assert "label_to_seat" not in raw_out
    assert "seat_to_label" not in raw_out

    summary = json.loads(raw_out)
    assert summary["stage"] == 2
    assert len(summary["prompts"]) == 2

    p1 = Path(summary["prompts"][0]["prompt_path"]).read_text(encoding="utf-8")
    p2 = Path(summary["prompts"][1]["prompt_path"]).read_text(encoding="utf-8")
    assert "Do NOT address the user by name." in p1
    assert "Status: <Converged | Open disagreement>" in p1
    assert "Top Pick: <short canonical name" in p1
    assert "Response A" in p1 and "Response B" in p1
    assert p1.index("### Response A") < p1.index("### Response B")
    assert p2.index("### Response B") < p2.index("### Response A")

    # --allow Google silenced Google Hotels, while Gemini was still caught!
    matched_tokens = [m["match"].lower() for m in summary["prompts"][0]["leaks"]["matches"]]
    assert "google" not in matched_tokens
    assert "gemini" in matched_tokens
    assert summary["prompts"][0]["budget"]["fits_inline"] is True

    prep3 = cs.assign_labels_and_rotations(responses, stage=3, seed=19)
    prep3_path = tmp_path / "stage3-prep.json"
    prep3_path.write_text(json.dumps(prep3), encoding="utf-8")
    items_path = tmp_path / "stage3-items.md"
    items_path.write_text("- Resolve hotel split between Critique 1 and Critique 2.\n", encoding="utf-8")
    rc3 = cs.main([
        "render-stage",
        "--prep", str(prep3_path),
        "--context", str(ctx_path),
        "--items", str(items_path),
        "--out-dir", str(seat_dir),
    ])
    assert rc3 == 0
    out3 = json.loads(capsys.readouterr().out)
    p3 = Path(out3["prompts"][0]["prompt_path"]).read_text(encoding="utf-8")
    assert "Critique 1" in p3
    assert "Resolve hotel split" in p3
