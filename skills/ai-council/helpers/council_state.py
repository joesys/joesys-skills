#!/usr/bin/env python3
"""Deterministic state, anonymization, transcript capture, trailer parsing, and git audit helpers for /ai-council.

Standard-library only so it runs on any host with Python 3.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any


T3_TASK_UTF16_LIMIT = 120_000
T3_SAFE_UTF16_BUDGET = 115_000

# Plain-line sentinels without angle brackets so Markdown renderers (e.g. agy)
# never strip them as HTML tags.
BEGIN_SENTINEL = "COUNCIL-ANSWER-BEGIN"
END_SENTINEL = "COUNCIL-ANSWER-END"

DEFAULT_MIN_CAPTURE_CHARS = 40
STALE_SEAT_DIR_SECONDS = 86_400

_NONE_VALUES = {"none", "n/a", "na", "-", ""}
_TRUNCATION_MARKER_RE = re.compile(r"<truncated\s+\d+\s+bytes>", re.IGNORECASE)

REDIRECT_HOSTS = ("vertexaisearch.cloud.google.com",)
_REDIRECT_HOST_PATTERN = "|".join(re.escape(h) for h in REDIRECT_HOSTS)
_REDIRECT_MD_LINK_RE = re.compile(
    rf"\[([^\]]+)\]\(https?://(?:{_REDIRECT_HOST_PATTERN})/[^\s)]+\)",
    re.IGNORECASE,
)
_REDIRECT_BARE_URL_RE = re.compile(
    rf"https?://(?:{_REDIRECT_HOST_PATTERN})/[^\s)>\"']+",
    re.IGNORECASE,
)

_LEAK_TOKEN_RE = re.compile(
    rf"(?:{_REDIRECT_HOST_PATTERN})"
    r"|\b(?:Neon|Astra|Fable|Grok|Gemini|Google|OpenAI|GPT|Codex|Claude|Anthropic|xAI|Antigravity|Cursor)\b",
    re.IGNORECASE,
)

SEAT_SAFETY_BANS = """IMPORTANT RULES:
- Do NOT edit, create, or delete any files in the repository. Read-only analysis only.
- Answer directly in your final response. Do NOT ask the user questions, do NOT write a plan artifact, and do NOT stop for approval.
- Do NOT invoke `/ai-council`, `delegate_task`, or any subagents or child threads.
- Do NOT inspect sibling threads, sibling Herdr panes, or T3 provider logs.
- Do NOT reveal or mention which AI model, lab, or provider you are.
- Do NOT address the user by name."""

STAGE_TRAILER_TEMPLATE = """```text
Status: <Converged | Open disagreement>
Top Pick: <short canonical name of your #1 recommendation, 2-6 words>
New Blocking Evidence: <None | one-line claim absent from every Stage 1 response -> changes: what decision or safeguard changes>
Formal Dissent: <None | verbatim blocking objection you refuse to concede and insist the human operator hear>
```"""

_SELF_ID_LINE_PATTERNS = (
    re.compile(
        r"^\s*As\s+(?:the\s+)?(?:Claude|GPT|Codex|Antigravity|Gemini|Neon|Astra|Fable|Grok|Cursor)\b[^.,:\n]*[.,:]\s*",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\s*I\s+am\s+(?:the\s+)?(?:Claude|GPT|Codex|Antigravity|Gemini|Neon|Astra|Fable|Grok|Cursor)\b[^.,:\n]*[.,:]\s*",
        re.IGNORECASE,
    ),
    re.compile(r"^\s*session\s+id:\s*[0-9a-f-]+\s*$", re.IGNORECASE),
)

_TRAILER_KEY_RE = re.compile(
    r"^(Status|Top Pick|New Blocking Evidence|Formal Dissent)\s*:\s*(.*)$",
    re.IGNORECASE,
)


def utf16_length(text: str) -> int:
    """Return the exact UTF-16 code unit count (matching JS/T3 schema string length)."""
    return len(text.encode("utf-16-le")) // 2


def _default_operator_name(operator_name: str | None) -> str | None:
    candidate = operator_name if operator_name is not None else (os.environ.get("USER") or os.environ.get("USERNAME"))
    if not candidate:
        return None
    cleaned = candidate.strip()
    return cleaned if len(cleaned) >= 2 else None


def _strip_standalone_sentinels(text: str) -> str:
    extracted = extract_captured_body(text, require_sentinels=True, min_chars=1)
    if extracted["complete"]:
        return extracted["body"]
    return text


def sanitize_response(text: str, *, operator_name: str | None = None) -> str:
    """Strip transport sentinels, operator greetings, redirect links, and explicit self-ID boilerplate without erasing subject model names."""
    cleaned = _strip_standalone_sentinels(text.replace("\r\n", "\n").strip())
    # Rewrite search-redirect Markdown links to their link text only, and drop bare redirect URLs.
    cleaned = _REDIRECT_MD_LINK_RE.sub(r"\1", cleaned)
    cleaned = _REDIRECT_BARE_URL_RE.sub("", cleaned)

    op_name = _default_operator_name(operator_name)
    greeting_re = (
        re.compile(rf"^\s*{re.escape(op_name)}\s*[:,]\s*", re.IGNORECASE)
        if op_name
        else None
    )

    out_lines: list[str] = []
    saw_content = False
    for line in cleaned.splitlines():
        stripped = re.sub(r" {2,}", " ", line).rstrip()
        if not saw_content and greeting_re and stripped.strip():
            stripped = greeting_re.sub("", stripped)
        for pattern in _SELF_ID_LINE_PATTERNS:
            if pattern.pattern.endswith("$"):
                if pattern.match(stripped):
                    stripped = ""
                    break
            else:
                stripped = pattern.sub("", stripped)
        if stripped.strip():
            saw_content = True
            out_lines.append(stripped)
        elif out_lines and out_lines[-1]:
            out_lines.append("")

    return "\n".join(out_lines).strip()


def scan_for_leaks(text: str, *, allow: list[str] | None = None) -> dict[str, Any]:
    """Scan an assembled prompt for seat, provider, product, or redirect-host mentions."""
    allowed = {item.strip().lower() for item in (allow or []) if item and item.strip()}
    matches: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.replace("\r\n", "\n").splitlines(), start=1):
        for m in _LEAK_TOKEN_RE.finditer(line):
            token = m.group(0)
            if token.lower() in allowed:
                continue
            matches.append(
                {
                    "line": line_no,
                    "match": token,
                    "excerpt": line.strip()[:160],
                }
            )
    return {
        "leak_count": len(matches),
        "matches": matches,
    }


def extract_captured_body(
    raw_output: str,
    *,
    require_sentinels: bool = True,
    min_chars: int = DEFAULT_MIN_CAPTURE_CHARS,
    allow_trailing_begin: bool = False,
) -> dict[str, Any]:
    """Extract assistant response between standalone sentinel lines, ignoring echoed prompts."""
    text = raw_output.replace("\r\n", "\n")
    if not require_sentinels:
        body = text.strip()
        if not body:
            return {"complete": False, "body": "", "reason": "empty_output"}
        if _TRUNCATION_MARKER_RE.search(body):
            return {"complete": False, "body": body, "reason": "truncated_marker_detected"}
        if len(body) < min_chars:
            return {"complete": False, "body": body, "reason": "body_too_short"}
        return {"complete": True, "body": body, "reason": None}

    lines = text.splitlines()
    # Require each sentinel to stand alone on its own trimmed line so an inline
    # prompt echo ("between COUNCIL-ANSWER-BEGIN and COUNCIL-ANSWER-END") never matches.
    # In transcript mode only (allow_trailing_begin=True), also accept a begin marker
    # joined to the end of a preamble line (e.g. "...ranking.COUNCIL-ANSWER-BEGIN").
    end_indices = [i for i, ln in enumerate(lines) if ln.strip() == END_SENTINEL]
    if not end_indices:
        return {"complete": False, "body": "", "reason": "missing_end_sentinel"}

    end_idx = end_indices[-1]
    begin_indices = [
        i
        for i in range(end_idx)
        if lines[i].strip() == BEGIN_SENTINEL
        or (allow_trailing_begin and lines[i].rstrip().endswith(BEGIN_SENTINEL))
    ]
    if not begin_indices:
        return {"complete": False, "body": "", "reason": "missing_begin_sentinel"}

    begin_idx = begin_indices[-1]
    body = "\n".join(lines[begin_idx + 1 : end_idx]).strip()
    if not body:
        return {"complete": False, "body": "", "reason": "empty_between_sentinels"}
    if _TRUNCATION_MARKER_RE.search(body):
        return {"complete": False, "body": body, "reason": "truncated_marker_detected"}
    if len(body) < min_chars:
        return {"complete": False, "body": body, "reason": "body_too_short"}

    return {"complete": True, "body": body, "reason": None}


def _resolve_transcript_path(kind: str, session_id: str, cwd: Path, home: Path) -> Path | None:
    if kind == "claude":
        project_dir = re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
        candidate = home / ".claude" / "projects" / project_dir / f"{session_id}.jsonl"
        return candidate if candidate.is_file() else None

    if kind == "grok":
        encoded = urllib.parse.quote(str(cwd), safe="")
        direct = home / ".grok" / "sessions" / encoded / session_id / "chat_history.jsonl"
        if direct.is_file():
            return direct
        matches = sorted((home / ".grok" / "sessions").glob(f"*/{session_id}/chat_history.jsonl"))
        return matches[-1] if matches else None

    if kind == "codex":
        matches = sorted(
            (home / ".codex" / "sessions").glob(f"*/*/*/rollout-*-{session_id}.jsonl"),
            key=lambda p: p.stat().st_mtime,
        )
        return matches[-1] if matches else None

    if kind == "agy":
        logs_dir = home / ".gemini" / "antigravity-cli" / "brain" / session_id / ".system_generated" / "logs"
        # Prefer transcript_full.jsonl because compact transcript.jsonl truncates long messages.
        for name in ("transcript_full.jsonl", "transcript.jsonl"):
            candidate = logs_dir / name
            if candidate.is_file():
                return candidate
        return None

    raise ValueError(f"Unsupported transcript kind: {kind}")


def _extract_assistant_messages(kind: str, path: Path) -> list[str]:
    messages: list[str] = []
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        try:
            record = json.loads(raw_line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict):
            continue

        if kind == "claude":
            if record.get("type") != "assistant":
                continue
            msg = record.get("message") or {}
            content = msg.get("content") or []
            if isinstance(content, str) and content.strip():
                messages.append(content)
            elif isinstance(content, list):
                parts = [
                    blk.get("text", "")
                    for blk in content
                    if isinstance(blk, dict) and blk.get("type") == "text" and isinstance(blk.get("text"), str)
                ]
                joined = "\n".join(p for p in parts if p.strip()).strip()
                if joined:
                    messages.append(joined)

        elif kind == "grok":
            if record.get("type") != "assistant":
                continue
            content = record.get("content")
            if isinstance(content, str) and content.strip():
                messages.append(content)
            elif isinstance(content, list):
                parts = [
                    blk.get("text", "")
                    for blk in content
                    if isinstance(blk, dict) and isinstance(blk.get("text"), str)
                ]
                joined = "\n".join(p for p in parts if p.strip()).strip()
                if joined:
                    messages.append(joined)

        elif kind == "codex":
            payload = record.get("payload")
            if not isinstance(payload, dict):
                continue
            if payload.get("type") != "message" or payload.get("role") != "assistant":
                continue
            content = payload.get("content")
            if isinstance(content, str) and content.strip():
                messages.append(content)
            elif isinstance(content, list):
                parts = [
                    blk.get("text", "")
                    for blk in content
                    if isinstance(blk, dict)
                    and blk.get("type") in {"output_text", "text"}
                    and isinstance(blk.get("text"), str)
                ]
                joined = "\n".join(p for p in parts if p.strip()).strip()
                if joined:
                    messages.append(joined)

        elif kind == "agy":
            rec_type = record.get("type")
            if rec_type == "PLANNER_RESPONSE":
                val = record.get("content")
                if isinstance(val, str) and val.strip():
                    messages.append(val)
                continue
            if rec_type in {"USER_INPUT", "GENERIC"}:
                continue
            for key in ("plannerResponse", "PLANNER_RESPONSE", "response", "text"):
                val = record.get(key)
                if isinstance(val, str) and val.strip():
                    messages.append(val)
                elif isinstance(val, dict):
                    nested = val.get("response") or val.get("text")
                    if isinstance(nested, str) and nested.strip():
                        messages.append(nested)

    return messages


def read_transcript(
    kind: str,
    session_id: str,
    cwd: Path,
    *,
    home: Path | None = None,
    require_sentinels: bool = True,
    expect_trailer: bool = False,
    min_chars: int = DEFAULT_MIN_CAPTURE_CHARS,
) -> dict[str, Any]:
    """Read a seat's complete final answer directly from its CLI session transcript."""
    base_home = home if home is not None else Path.home()
    path = _resolve_transcript_path(kind, session_id, cwd, base_home)
    if path is None:
        return {
            "complete": False,
            "body": "",
            "reason": "transcript_not_found",
            "path": None,
        }

    messages = _extract_assistant_messages(kind, path)
    if not messages:
        return {
            "complete": False,
            "body": "",
            "reason": "no_assistant_messages",
            "path": str(path),
        }

    newest_marker_failure: dict[str, Any] | None = None
    newest_failure: dict[str, Any] | None = None
    for msg in reversed(messages):
        captured = extract_captured_body(
            msg,
            require_sentinels=require_sentinels,
            min_chars=min_chars,
            allow_trailing_begin=True,
        )
        captured["path"] = str(path)
        if not captured["complete"]:
            if newest_failure is None:
                newest_failure = captured
            if newest_marker_failure is None and (BEGIN_SENTINEL in msg or END_SENTINEL in msg):
                newest_marker_failure = captured
            continue
        if expect_trailer:
            trailer = parse_stage2_trailer(captured["body"])
            captured["trailer"] = trailer
            if not trailer["valid"]:
                captured["complete"] = False
                captured["reason"] = trailer["error"]
                if newest_failure is None:
                    newest_failure = captured
                if newest_marker_failure is None:
                    newest_marker_failure = captured
                continue
        return captured

    return newest_marker_failure or newest_failure or {
        "complete": False,
        "body": "",
        "reason": "no_matching_message",
        "path": str(path),
    }


def _normalize_top_pick(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", value.lower())
    return " ".join(cleaned.split())


def parse_stage2_trailer(text: str) -> dict[str, Any]:
    """Strictly parse the required 4-line Stage 2/3 trailer from the end of a response.

    A missing or malformed trailer marks the response as partial (non-voting).
    """
    lines = text.replace("\r\n", "\n").strip().splitlines()
    while lines and lines[-1].strip() in {"```", "```text", "```markdown", "---"}:
        lines.pop()

    tail = lines[-14:] if len(lines) > 14 else lines
    parsed: dict[str, str] = {}
    current_key: str | None = None

    for line in tail:
        stripped = line.strip()
        if not stripped or stripped.startswith("```"):
            continue
        match = _TRAILER_KEY_RE.match(stripped)
        if match:
            raw_key = match.group(1).lower()
            if raw_key == "status":
                current_key = "status"
            elif raw_key == "top pick":
                current_key = "top_pick"
            elif raw_key == "new blocking evidence":
                current_key = "new_blocking_evidence"
            else:
                current_key = "formal_dissent"
            parsed[current_key] = match.group(2).strip()
        elif current_key in {"new_blocking_evidence", "formal_dissent"}:
            parsed[current_key] = f"{parsed[current_key]} {stripped}".strip()

    missing = [
        k for k in ("status", "top_pick", "new_blocking_evidence", "formal_dissent") if k not in parsed
    ]
    if missing:
        return {
            "valid": False,
            "error": f"missing_trailer_fields:{','.join(missing)}",
            "status": None,
            "top_pick": None,
            "top_pick_normalized": None,
            "new_blocking_evidence": None,
            "formal_dissent": None,
        }

    status_raw = parsed["status"].strip().rstrip(".")
    status_norm = status_raw.lower()
    if status_norm == "converged":
        status = "Converged"
    elif status_norm == "open disagreement":
        status = "Open disagreement"
    else:
        return {
            "valid": False,
            "error": f"invalid_status:{status_raw}",
            "status": None,
            "top_pick": None,
            "top_pick_normalized": None,
            "new_blocking_evidence": None,
            "formal_dissent": None,
        }

    top_pick_raw = parsed["top_pick"].strip()
    top_pick_norm = _normalize_top_pick(top_pick_raw)
    if not top_pick_norm or top_pick_raw.lower().rstrip(".") in _NONE_VALUES:
        return {
            "valid": False,
            "error": "missing_trailer_fields:top_pick",
            "status": None,
            "top_pick": None,
            "top_pick_normalized": None,
            "new_blocking_evidence": None,
            "formal_dissent": None,
        }

    nbe_raw = parsed["new_blocking_evidence"].strip()
    dissent_raw = parsed["formal_dissent"].strip()

    nbe = None if nbe_raw.lower().rstrip(".") in _NONE_VALUES else nbe_raw
    dissent = None if dissent_raw.lower().rstrip(".") in _NONE_VALUES else dissent_raw

    return {
        "valid": True,
        "error": None,
        "status": status,
        "top_pick": top_pick_raw,
        "top_pick_normalized": top_pick_norm,
        "new_blocking_evidence": nbe,
        "formal_dissent": dissent,
    }


def assign_labels_and_rotations(
    responses: dict[str, str],
    *,
    stage: int,
    seed: int | None = None,
    operator_name: str | None = None,
) -> dict[str, Any]:
    """Randomly assign neutral labels once per round and generate rotated display orders."""
    seats = list(responses.keys())
    rng = random.Random(seed) if seed is not None else random.SystemRandom()
    shuffled = seats[:]
    rng.shuffle(shuffled)

    if stage == 2:
        prefix = "Response"
        tokens = [chr(ord("A") + i) for i in range(len(shuffled))]
    elif stage == 3:
        prefix = "Critique"
        tokens = [str(i + 1) for i in range(len(shuffled))]
    else:
        raise ValueError(f"Unsupported anonymization stage: {stage} (expected 2 or 3)")

    labels = [f"{prefix} {tok}" for tok in tokens]
    label_to_seat = dict(zip(labels, shuffled))
    seat_to_label = {seat: lbl for lbl, seat in label_to_seat.items()}

    sanitized = {
        lbl: sanitize_response(responses[seat], operator_name=operator_name)
        for lbl, seat in label_to_seat.items()
    }

    display_orders: dict[str, list[str]] = {}
    n = len(labels)
    for idx, seat in enumerate(seats):
        shift = idx % n if n else 0
        display_orders[seat] = labels[shift:] + labels[:shift]

    return {
        "stage": stage,
        "label_to_seat": label_to_seat,
        "seat_to_label": seat_to_label,
        "sanitized_by_label": sanitized,
        "display_orders": display_orders,
    }


def check_packet_budget(
    prompt_text: str,
    *,
    limit: int = T3_TASK_UTF16_LIMIT,
    safe_budget: int = T3_SAFE_UTF16_BUDGET,
) -> dict[str, Any]:
    """Measure assembled prompt against T3's UTF-16 code unit cap."""
    units = utf16_length(prompt_text)
    return {
        "utf16_units": units,
        "utf8_bytes": len(prompt_text.encode("utf-8")),
        "limit": limit,
        "safe_budget": safe_budget,
        "fits_inline": units <= safe_budget,
        "exceeds_hard_limit": units > limit,
    }


def evaluate_stage2(
    stage2_responses: dict[str, str],
    *,
    deep: bool = False,
    seat_labels: dict[str, str] | None = None,
    prior_dissents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Parse all Stage 2 trailers using anonymous labels only, compute quorum, and decide Stage 3."""
    per_label: dict[str, dict[str, Any]] = {}
    voting_labels: list[str] = []
    partial_labels: list[str] = []
    converged_labels: list[str] = []
    open_disagreement_labels: list[str] = []
    top_picks: dict[str, str] = {}
    distinct_norm_picks: set[str] = set()
    new_blocking_evidence: list[dict[str, str]] = []
    dissents: list[dict[str, Any]] = list(prior_dissents or [])

    for seat, text in stage2_responses.items():
        label = (seat_labels or {}).get(seat, seat)
        parsed = parse_stage2_trailer(text)
        per_label[label] = parsed
        if not parsed["valid"]:
            partial_labels.append(label)
            continue

        voting_labels.append(label)
        top_picks[label] = parsed["top_pick"]
        distinct_norm_picks.add(parsed["top_pick_normalized"])

        if parsed["status"] == "Converged":
            converged_labels.append(label)
        else:
            open_disagreement_labels.append(label)

        if parsed["new_blocking_evidence"]:
            new_blocking_evidence.append(
                {"label": label, "text": parsed["new_blocking_evidence"]}
            )
        if parsed["formal_dissent"]:
            dissents.append(
                {
                    "label": label,
                    "round": 2,
                    "text": parsed["formal_dissent"],
                }
            )

    valid_count = len(voting_labels)
    if valid_count == 0:
        quorum = "failed"
    elif valid_count == 1:
        quorum = "single_review"
    elif valid_count == 2:
        quorum = "degraded"
    else:
        quorum = "healthy"

    reasons: list[str] = []
    if valid_count >= 2:
        if deep:
            reasons.append("deep_flag")
        if len(distinct_norm_picks) > 1:
            reasons.append("top_pick_split")
        if new_blocking_evidence:
            reasons.append("new_blocking_evidence")
        if any(d.get("round") == 2 for d in dissents):
            reasons.append("formal_dissent")
        if len(open_disagreement_labels) >= 2:
            reasons.append("open_disagreement_quorum")

    return {
        "quorum": quorum,
        "voting_denominator": valid_count,
        "voting_labels": voting_labels,
        "partial_labels": partial_labels,
        "converged_count": len(converged_labels),
        "open_disagreement_count": len(open_disagreement_labels),
        "top_picks": top_picks,
        "distinct_top_picks": len(distinct_norm_picks),
        "run_stage3": bool(reasons),
        "stage3_reasons": reasons,
        "new_blocking_evidence": new_blocking_evidence,
        "dissents": dissents,
        "per_label": per_label,
    }


def _run_git(cwd: Path, args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def capture_git_snapshot(cwd: Path) -> dict[str, Any]:
    """Capture a working-tree fingerprint that detects mutations even on dirty repos."""
    code, inside = _run_git(cwd, ["rev-parse", "--is-inside-work-tree"])
    if code != 0 or inside.strip() != "true":
        return {"is_git_repo": False}

    _, head = _run_git(cwd, ["rev-parse", "HEAD"])
    _, status = _run_git(cwd, ["status", "--porcelain"])
    _, diff_wt = _run_git(cwd, ["diff"])
    _, diff_cached = _run_git(cwd, ["diff", "--cached"])
    _, untracked_out = _run_git(cwd, ["ls-files", "--others", "--exclude-standard"])

    untracked_hashes: dict[str, str] = {}
    for rel in sorted(line for line in untracked_out.splitlines() if line):
        path = cwd / rel
        if path.is_file():
            untracked_hashes[rel] = hashlib.sha256(path.read_bytes()).hexdigest()

    return {
        "is_git_repo": True,
        "head": head.strip(),
        "status_porcelain": status,
        "diff_sha256": _sha256_text(diff_wt),
        "cached_diff_sha256": _sha256_text(diff_cached),
        "untracked_hashes": untracked_hashes,
    }


def compare_git_snapshots(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare two snapshots from capture_git_snapshot and report any mutations."""
    if not before.get("is_git_repo") or not after.get("is_git_repo"):
        return {"is_git_repo": False, "unchanged": True, "changes": []}

    changes: list[str] = []
    if before.get("head") != after.get("head"):
        changes.append(f"head_changed:{before.get('head')}->{after.get('head')}")
    if before.get("status_porcelain") != after.get("status_porcelain"):
        changes.append("status_porcelain_changed")
    if before.get("diff_sha256") != after.get("diff_sha256"):
        changes.append("working_tree_diff_changed")
    if before.get("cached_diff_sha256") != after.get("cached_diff_sha256"):
        changes.append("staged_diff_changed")

    before_untracked = before.get("untracked_hashes", {})
    after_untracked = after.get("untracked_hashes", {})
    if before_untracked != after_untracked:
        added = sorted(set(after_untracked) - set(before_untracked))
        removed = sorted(set(before_untracked) - set(after_untracked))
        modified = sorted(
            k for k in set(before_untracked) & set(after_untracked)
            if before_untracked[k] != after_untracked[k]
        )
        if added:
            changes.append(f"untracked_added:{','.join(added)}")
        if removed:
            changes.append(f"untracked_removed:{','.join(removed)}")
        if modified:
            changes.append(f"untracked_modified:{','.join(modified)}")

    return {
        "is_git_repo": True,
        "unchanged": not changes,
        "changes": changes,
    }


def _is_git_ignored(cwd: Path, target: Path) -> bool:
    rel = str(target.relative_to(cwd))
    code, _ = _run_git(cwd, ["check-ignore", "-q", rel])
    return code == 0


def _prune_stale_subfolders(parent: Path, *, max_age_seconds: int = STALE_SEAT_DIR_SECONDS) -> None:
    now = time.time()
    for child in parent.iterdir():
        if not child.is_dir():
            continue
        try:
            age = now - child.stat().st_mtime
            if age > max_age_seconds:
                shutil.rmtree(child, ignore_errors=True)
        except OSError:
            continue


def init_run(
    cwd: Path,
    *,
    host_dir: Path | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Create separate host-only (secret) and project-local git-ignored seat folders."""
    cwd = cwd.resolve()
    rid = run_id or secrets.token_hex(4)

    if host_dir is None:
        hdir = Path(tempfile.mkdtemp(prefix=f"council-host-{rid}-")).resolve()
    else:
        hdir = host_dir.resolve()
        hdir.mkdir(parents=True, exist_ok=True)

    code, inside = _run_git(cwd, ["rev-parse", "--is-inside-work-tree"])
    is_git_repo = code == 0 and inside.strip() == "true"

    seat_dir: Path | None = None
    parent_dir: Path | None = None
    created_parent = False

    if is_git_repo:
        for candidate_name in ("temp", "tmp", ".tmp"):
            candidate = cwd / candidate_name
            if candidate.is_dir() and _is_git_ignored(cwd, candidate):
                parent_dir = candidate
                seat_dir = candidate / f"ai-council-{rid}"
                seat_dir.mkdir(parents=True, exist_ok=False)
                break

    if seat_dir is None:
        parent_dir = cwd / ".ai-council-tmp"
        created_parent = not parent_dir.exists()
        parent_dir.mkdir(parents=True, exist_ok=True)
        if is_git_repo:
            gi = parent_dir / ".gitignore"
            if not gi.exists():
                gi.write_text("*\n", encoding="utf-8")
        _prune_stale_subfolders(parent_dir)
        seat_dir = parent_dir / rid
        seat_dir.mkdir(parents=True, exist_ok=False)

    if is_git_repo and not _is_git_ignored(cwd, seat_dir):
        shutil.rmtree(seat_dir, ignore_errors=True)
        raise RuntimeError(f"Refusing to use non-ignored seat folder inside git repo: {seat_dir}")

    meta = {
        "run_id": rid,
        "cwd": str(cwd),
        "is_git_repo": is_git_repo,
        "host_dir": str(hdir),
        "seat_dir": str(seat_dir),
        "parent_dir": str(parent_dir),
        "created_parent": created_parent,
    }
    (hdir / "run-meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


def cleanup_run(meta: dict[str, Any]) -> dict[str, Any]:
    """Delete only run-owned seat and host folders, preserving any pre-existing temp directory."""
    seat_dir = Path(meta["seat_dir"])
    parent_dir = Path(meta["parent_dir"])
    host_dir = Path(meta["host_dir"])
    created_parent = bool(meta.get("created_parent", False))

    if seat_dir.exists():
        shutil.rmtree(seat_dir, ignore_errors=True)

    removed_parent = False
    if created_parent and parent_dir.is_dir():
        remaining = [p for p in parent_dir.iterdir() if p.name != ".gitignore"]
        if not remaining:
            shutil.rmtree(parent_dir, ignore_errors=True)
            removed_parent = True

    if host_dir.exists():
        shutil.rmtree(host_dir, ignore_errors=True)

    return {
        "cleaned_seat_dir": not seat_dir.exists(),
        "removed_parent_dir": removed_parent,
        "cleaned_host_dir": not host_dir.exists(),
    }


def _cmd_init_run(args: argparse.Namespace) -> int:
    host_dir = Path(args.host_dir) if args.host_dir else None
    meta = init_run(Path(args.cwd), host_dir=host_dir, run_id=args.run_id)
    print(json.dumps(meta, indent=2))
    return 0


def _cmd_cleanup_run(args: argparse.Namespace) -> int:
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    result = cleanup_run(meta)
    print(json.dumps(result, indent=2))
    return 0


def _cmd_git_snapshot(args: argparse.Namespace) -> int:
    snap = capture_git_snapshot(Path(args.cwd))
    out = json.dumps(snap, indent=2)
    if args.out:
        Path(args.out).write_text(out + "\n", encoding="utf-8")
    else:
        print(out)
    return 0


def _cmd_git_compare(args: argparse.Namespace) -> int:
    before = json.loads(Path(args.before).read_text(encoding="utf-8"))
    after = capture_git_snapshot(Path(args.cwd))
    result = compare_git_snapshots(before, after)
    print(json.dumps(result, indent=2))
    return 0 if result["unchanged"] else 1


def format_blind_markdown(prep: dict[str, Any]) -> str:
    """Format anonymized responses by label only (zero seat names) for blind host review."""
    sanitized_by_label: dict[str, str] = prep["sanitized_by_label"]
    blocks = [
        f"### {label}\n\n{body.strip()}"
        for label, body in sanitized_by_label.items()
    ]
    return "\n\n---\n\n".join(blocks) + "\n"


def _cmd_prepare_stage(args: argparse.Namespace) -> int:
    responses = json.loads(Path(args.responses).read_text(encoding="utf-8"))
    result = assign_labels_and_rotations(
        responses,
        stage=args.stage,
        seed=args.seed,
        operator_name=args.operator_name,
    )
    if args.blind_out:
        Path(args.blind_out).write_text(format_blind_markdown(result), encoding="utf-8")
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        # Print only non-secret summary so the host never sees label_to_seat when using --out.
        summary = {
            "stage": result["stage"],
            "labels": list(result["label_to_seat"].keys()),
            "prep_path": args.out,
            "blind_path": args.blind_out,
        }
        print(json.dumps(summary, indent=2))
    else:
        print(json.dumps(result, indent=2))
    return 0


def _cmd_unblind(args: argparse.Namespace) -> int:
    prep2 = json.loads(Path(args.prep).read_text(encoding="utf-8"))
    out: dict[str, Any] = {"stage2_legend": prep2.get("label_to_seat", {})}
    if args.prep3:
        prep3 = json.loads(Path(args.prep3).read_text(encoding="utf-8"))
        out["stage3_legend"] = prep3.get("label_to_seat", {})
    print(json.dumps(out, indent=2))
    return 0


def render_stage(
    prep: dict[str, Any],
    context_text: str,
    out_dir: Path,
    *,
    items_text: str | None = None,
    allow: list[str] | None = None,
) -> dict[str, Any]:
    """Render rotated Stage 2 or Stage 3 prompt files into out_dir without revealing label_to_seat."""
    stage = int(prep["stage"])
    if stage not in {2, 3}:
        raise ValueError(f"Unsupported render stage: {stage} (expected 2 or 3)")

    sanitized_by_label: dict[str, str] = prep["sanitized_by_label"]
    display_orders: dict[str, list[str]] = prep["display_orders"]
    out_dir.mkdir(parents=True, exist_ok=True)

    prompts_summary: list[dict[str, Any]] = []
    for idx, (seat, order) in enumerate(display_orders.items(), start=1):
        blocks = [
            f"### {label}\n\n{sanitized_by_label[label].strip()}"
            for label in order
        ]
        responses_section = "\n\n---\n\n".join(blocks)

        if stage == 2:
            role_line = (
                "You are an independent peer reviewer in Stage 2 (totally blind cross-critique) "
                "of a multi-model AI council. All responses below are anonymized; you are not told "
                "which (if any) came from your own model family."
            )
            heading = "## Anonymized Stage 1 Responses"
            items_block = ""
            instructions = f"""## Stage 2 Instructions

1. Read every response completely before judging.
2. For each lettered response, state its strongest supported claim and its weakest assumption or flaw (or explicitly state "no material objection").
3. Verify any disputed repository or tool citation directly in read-only mode before accepting or rejecting it. Note any `Bundle errors` if the shared context bundle itself contains a mistake.
4. Test minority views on their merits rather than deferring to vote count.
5. Propose one clear **Best Joint Answer** (you may adopt one response wholesale; do not average contradictory options).
6. End with this exact 4-line trailer on the final lines:

{STAGE_TRAILER_TEMPLATE}

Definitions: `Converged` means the evidence supports one top recommendation; `Open disagreement` means two or more options remain that evidence cannot rank; `Top Pick` is the short canonical name of your #1 choice so splits across seats are detected mechanically; `Formal Dissent` is a blocking objection not adopted by the leading/joint recommendation."""
        else:
            role_line = (
                "You are an independent peer reviewer in Stage 3 (final blind runoff) "
                "of a multi-model AI council. All critiques below are anonymized under fresh labels; "
                "you are not told which (if any) came from your own model family."
            )
            heading = "## Anonymized Stage 2 Critiques"
            items_block = (
                f"\n\n## Contested Items To Resolve\n\n{items_text.strip()}"
                if items_text and items_text.strip()
                else ""
            )
            instructions = f"""## Stage 3 Instructions

1. Scope your review strictly to resolving the contested items, top-pick splits, new blocking evidence, and formal dissents surfaced in Stage 2.
2. Verify any disputed factual claims directly in read-only mode before ruling on them.
3. State clearly whether each contested item holds up, what changes in the final recommendation, and produce one clear final recommendation.
4. End with this exact 4-line trailer on the final lines:

{STAGE_TRAILER_TEMPLATE}"""

        prompt_text = (
            f"{role_line}\n\n"
            f"{SEAT_SAFETY_BANS}\n\n"
            f"## Context & Question\n\n{context_text.strip()}"
            f"{items_block}\n\n---\n\n"
            f"{heading}\n\n{responses_section}\n\n---\n\n"
            f"{instructions}\n"
        )
        prompt_path = out_dir / f"prompt-s{stage}-{idx}.md"
        prompt_path.write_text(prompt_text, encoding="utf-8")

        prompts_summary.append(
            {
                "seat_index": idx,
                "seat": seat,
                "prompt_path": str(prompt_path),
                "budget": check_packet_budget(prompt_text),
                "leaks": scan_for_leaks(prompt_text, allow=allow),
            }
        )

    return {
        "stage": stage,
        "prompts": prompts_summary,
    }


def _cmd_leak_scan(args: argparse.Namespace) -> int:
    text = Path(args.file).read_text(encoding="utf-8")
    result = scan_for_leaks(text, allow=args.allow)
    print(json.dumps(result, indent=2))
    return 0


def _cmd_render_stage(args: argparse.Namespace) -> int:
    prep = json.loads(Path(args.prep).read_text(encoding="utf-8"))
    context_text = Path(args.context).read_text(encoding="utf-8")
    items_text = Path(args.items).read_text(encoding="utf-8") if args.items else None
    result = render_stage(prep, context_text, Path(args.out_dir), items_text=items_text, allow=args.allow)
    print(json.dumps(result, indent=2))
    return 0


def _cmd_check_budget(args: argparse.Namespace) -> int:
    text = Path(args.file).read_text(encoding="utf-8")
    result = check_packet_budget(text)
    print(json.dumps(result, indent=2))
    return 0 if result["fits_inline"] else 1


def _cmd_evaluate_stage2(args: argparse.Namespace) -> int:
    responses = json.loads(Path(args.responses).read_text(encoding="utf-8"))
    seat_labels = None
    if args.labels:
        loaded = json.loads(Path(args.labels).read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("seat_to_label"), dict):
            seat_labels = loaded["seat_to_label"]
        elif isinstance(loaded, dict):
            seat_labels = loaded
    result = evaluate_stage2(responses, deep=args.deep, seat_labels=seat_labels)
    print(json.dumps(result, indent=2))
    return 0


def _cmd_check_capture(args: argparse.Namespace) -> int:
    raw = Path(args.file).read_text(encoding="utf-8")
    captured = extract_captured_body(
        raw,
        require_sentinels=not args.no_sentinels,
        min_chars=args.min_chars,
    )
    if args.expect_trailer and captured["complete"]:
        trailer = parse_stage2_trailer(captured["body"])
        captured["trailer"] = trailer
        if not trailer["valid"]:
            captured["complete"] = False
            captured["reason"] = trailer["error"]
    print(json.dumps(captured, indent=2))
    return 0 if captured["complete"] else 1


def _cmd_read_transcript(args: argparse.Namespace) -> int:
    result = read_transcript(
        args.kind,
        args.session,
        Path(args.cwd),
        require_sentinels=not args.no_sentinels,
        expect_trailer=args.expect_trailer,
        min_chars=args.min_chars,
    )
    print(json.dumps(result, indent=2))
    return 0 if result["complete"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic helpers for /ai-council.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-run", help="Create separate host-only and git-ignored seat folders.")
    p_init.add_argument("--cwd", default=".")
    p_init.add_argument("--host-dir")
    p_init.add_argument("--run-id")
    p_init.set_defaults(func=_cmd_init_run)

    p_clean = sub.add_parser("cleanup-run", help="Delete run-owned seat and host folders.")
    p_clean.add_argument("--meta", required=True, help="Path to <HOST_DIR>/run-meta.json.")
    p_clean.set_defaults(func=_cmd_cleanup_run)

    p_snap = sub.add_parser("git-snapshot", help="Capture working-tree fingerprint.")
    p_snap.add_argument("--cwd", default=".")
    p_snap.add_argument("--out")
    p_snap.set_defaults(func=_cmd_git_snapshot)

    p_cmp = sub.add_parser("git-compare", help="Compare working tree against a saved snapshot.")
    p_cmp.add_argument("--cwd", default=".")
    p_cmp.add_argument("--before", required=True)
    p_cmp.set_defaults(func=_cmd_git_compare)

    p_prep = sub.add_parser("prepare-stage", help="Anonymize responses and compute rotated orders.")
    p_prep.add_argument("--responses", required=True, help="JSON map of {seat: text}.")
    p_prep.add_argument("--stage", type=int, choices=[2, 3], required=True)
    p_prep.add_argument("--seed", type=int)
    p_prep.add_argument("--operator-name", help="Optional operator name to strip from leading greetings.")
    p_prep.add_argument("--out")
    p_prep.add_argument("--blind-out", help="Write seat-name-free Markdown of anonymized responses for blind host review.")
    p_prep.set_defaults(func=_cmd_prepare_stage)

    p_unblind = sub.add_parser("unblind", help="Print the unblinding legend after drafting the blind synthesis.")
    p_unblind.add_argument("--prep", required=True, help="Path to <HOST_DIR>/stage2-prep.json.")
    p_unblind.add_argument("--prep3", help="Optional path to <HOST_DIR>/stage3-prep.json.")
    p_unblind.set_defaults(func=_cmd_unblind)

    p_leak = sub.add_parser("leak-scan", help="Warn on seat, provider, product, or redirect-host mentions.")
    p_leak.add_argument("--file", required=True)
    p_leak.add_argument("--allow", action="append", default=[], help="Allowlist a subject term (repeatable, case-insensitive).")
    p_leak.set_defaults(func=_cmd_leak_scan)

    p_render = sub.add_parser("render-stage", help="Render rotated Stage 2/3 prompts with leak-scan and budget check.")
    p_render.add_argument("--prep", required=True, help="Path to <HOST_DIR>/stage<N>-prep.json.")
    p_render.add_argument("--context", required=True, help="Path to shared context+question markdown file.")
    p_render.add_argument("--out-dir", required=True, help="Target <SEAT_DIR> for rendered prompt files.")
    p_render.add_argument("--items", help="Optional contested-items markdown file for Stage 3.")
    p_render.add_argument("--allow", action="append", default=[], help="Allowlist a subject term in leak-scan (repeatable).")
    p_render.set_defaults(func=_cmd_render_stage)

    p_budget = sub.add_parser("check-budget", help="Check assembled prompt against T3 UTF-16 limit.")
    p_budget.add_argument("--file", required=True)
    p_budget.set_defaults(func=_cmd_check_budget)

    p_eval = sub.add_parser("evaluate-stage2", help="Parse Stage 2 trailers and decide Stage 3.")
    p_eval.add_argument("--responses", required=True, help="JSON map of {seat: text}.")
    p_eval.add_argument("--labels", help="JSON map of {seat: label} or stage2-prep.json directly.")
    p_eval.add_argument("--deep", action="store_true")
    p_eval.set_defaults(func=_cmd_evaluate_stage2)

    p_cap = sub.add_parser("check-capture", help="Verify sentinel capture and optional trailer.")
    p_cap.add_argument("--file", required=True)
    p_cap.add_argument("--no-sentinels", action="store_true")
    p_cap.add_argument("--expect-trailer", action="store_true")
    p_cap.add_argument("--min-chars", type=int, default=DEFAULT_MIN_CAPTURE_CHARS)
    p_cap.set_defaults(func=_cmd_check_capture)

    p_tr = sub.add_parser("read-transcript", help="Read complete seat answer from CLI session transcript.")
    p_tr.add_argument("--kind", choices=["claude", "grok", "codex", "agy"], required=True)
    p_tr.add_argument("--session", required=True)
    p_tr.add_argument("--cwd", default=".")
    p_tr.add_argument("--no-sentinels", action="store_true")
    p_tr.add_argument("--expect-trailer", action="store_true")
    p_tr.add_argument("--min-chars", type=int, default=DEFAULT_MIN_CAPTURE_CHARS)
    p_tr.set_defaults(func=_cmd_read_transcript)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
