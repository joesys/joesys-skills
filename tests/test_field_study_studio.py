"""Unit and end-to-end integration tests for skills/field-study/helpers/field_study_studio.py."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
HELPER_DIR = REPO_ROOT / "skills" / "field-study" / "helpers"
sys.path.insert(0, str(HELPER_DIR))

import field_study_studio as studio


def _has_media_stack() -> bool:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    for mod in ("numpy", "soundfile", "PIL"):
        try:
            __import__(mod)
        except Exception:
            return False
    return True


def test_apply_pronunciations_preserves_boundaries_and_prefers_longest_keys() -> None:
    mapping = {
        "C2": "See two",
        "Pick A ": "Pick Ay ",
        "3D": "three D",
    }
    text = "Pick A or C2 for our 3D scene. C20 stays intact."
    spoken = studio.apply_pronunciations(text, mapping)
    assert spoken == "Pick Ay or See two for our three D scene. C20 stays intact."


def test_validate_storyboard_catches_invalid_layouts_and_missing_files(tmp_path: Path) -> None:
    manifest = tmp_path / "storyboard.json"
    manifest.write_text(
        json.dumps(
            {
                "project": "Demo",
                "title": "Broken Demo",
                "intent": "invalid-intent",
                "shots": [
                    {"id": "s0", "layout": "split", "panels": [{"src": "missing.png"}]},
                    {
                        "id": "s1",
                        "layout": "callout",
                        "media": {"src": "missing.png"},
                        "callouts": [{"x": 1.5, "y": 0.5, "label": "Out of bounds"}],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    errors = studio.validate_storyboard(manifest, check_files=True)
    joined = "\n".join(errors)
    assert "intent must be one of" in joined
    assert "layout 'split' requires exactly 2 panels" in joined
    assert "must be normalized in [0, 1]" in joined
    assert "file not found: missing.png" in joined


@pytest.mark.skipif(not _has_media_stack(), reason="Requires ffmpeg + numpy + soundfile + pillow")
def test_end_to_end_build_all_eight_layouts_and_verify(tmp_path: Path) -> None:
    from PIL import Image, ImageDraw

    assets = tmp_path / "assets"
    assets.mkdir()

    def make_img(name: str, color: tuple[int, int, int], label: str) -> str:
        im = Image.new("RGB", (640, 360), color)
        d = ImageDraw.Draw(im)
        d.rectangle((40, 40, 600, 320), outline=(240, 210, 150), width=4)
        d.text((80, 160), label, fill=(255, 255, 255))
        path = assets / name
        im.save(path)
        return f"assets/{name}"

    img_a = make_img("a.png", (70, 95, 120), "Option A")
    img_b = make_img("b.png", (120, 75, 65), "Option B")
    img_c = make_img("c.png", (65, 115, 90), "Option C")

    manifest_path = tmp_path / "storyboard.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "project": "TestGame",
                "slug": "mini-study",
                "title": "Mini Field Study",
                "subtitle": "Testing all eight layouts",
                "intent": "review",
                "fps": 30,
                "output": {"master": "720p", "share": "none"},
                "voice": {
                    "speaker": "af_heart",
                    "pronunciations": {"C2": "See two"},
                },
                "audio": {"music": "procedural", "fade_out_seconds": 1.0},
                "production_notes": "Automated test render.",
                "shots": [
                    {
                        "id": "opening",
                        "chapter": "Opening",
                        "layout": "title",
                        "eyebrow": "TESTGAME  /  FIELD STUDY",
                        "heading": "Mini Field Study",
                        "subtitle": "All eight layouts",
                        "media": {"src": img_a},
                        "duration": "auto",
                        "narration": "Three styles, one quick test.",
                    },
                    {
                        "id": "full",
                        "chapter": "Walkthrough",
                        "layout": "full",
                        "eyebrow": "01  FULL STAGE",
                        "heading": "Full frame check",
                        "meta": "C2",
                        "media": {"src": img_a, "fit": "contain"},
                        "duration": 3,
                        "narration": "Check option C2 full screen.",
                    },
                    {
                        "id": "callout",
                        "layout": "callout",
                        "eyebrow": "02  FOCUS",
                        "heading": "Find the target",
                        "media": {"src": img_b},
                        "callouts": [{"x": 0.5, "y": 0.5, "radius": 0.08, "label": "Target"}],
                        "duration": 3,
                        "narration": "Spot the ring in the center.",
                    },
                    {
                        "id": "split-badge",
                        "chapter": "Comparisons",
                        "layout": "split",
                        "header_style": "badge",
                        "eyebrow": "03  HEAD TO HEAD",
                        "heading": "Which reads faster?",
                        "meta": "A  /  B",
                        "panels": [
                            {"src": img_a, "badge": "A"},
                            {"src": img_b, "badge": "B"},
                        ],
                        "duration": 3,
                        "narration": "Compare left and right.",
                    },
                    {
                        "id": "split-bar",
                        "layout": "split",
                        "header_style": "bar",
                        "eyebrow": "04  BAR HEADER",
                        "heading": "Dual accent headers",
                        "panels": [
                            {"src": img_a, "tag": "C2", "title": "Previous", "caption": "Warm light"},
                            {"src": img_c, "tag": "C3", "title": "Updated", "caption": "Cool wash"},
                        ],
                        "duration": 3,
                        "narration": "Both headers and captions sit cleanly.",
                    },
                    {
                        "id": "trio",
                        "layout": "trio",
                        "eyebrow": "05  THREE UP",
                        "heading": "Three variants together",
                        "panels": [
                            {"src": img_a, "fit": "contain", "caption": "First"},
                            {"src": img_b, "fit": "contain", "caption": "Second"},
                            {"src": img_c, "fit": "contain", "caption": "Third"},
                        ],
                        "duration": 3,
                        "narration": "Line up three models side by side.",
                    },
                    {
                        "id": "aside",
                        "layout": "aside",
                        "eyebrow": "06  TRADE OFFS",
                        "heading": "Notes beside media",
                        "media": {"src": img_c},
                        "aside": {
                            "mode": "cards",
                            "sections": [
                                {"eyebrow": "What works", "body": "Clear silhouette."},
                                {"eyebrow": "Trade-off", "body": "Softer shadows."},
                            ],
                        },
                        "duration": 3,
                        "narration": "Pair motion with crisp notes.",
                    },
                    {
                        "id": "metrics",
                        "chapter": "Results",
                        "layout": "metrics",
                        "eyebrow": "07  METRICS",
                        "heading": "Measured improvement",
                        "cards": [
                            {"eyebrow": "BEFORE", "value": "58.4%", "detail": "Baseline pass"},
                            {"eyebrow": "AFTER", "value": "66.3%", "delta": "+7.9 pts", "detail": "Refined rig"},
                        ],
                        "panels": [{"src": img_b, "fit": "contain", "caption": "Overlap map"}],
                        "duration": 3,
                        "narration": "Overlap jumped nearly eight points.",
                    },
                    {
                        "id": "closing",
                        "chapter": "Summary",
                        "layout": "closing",
                        "eyebrow": "TESTGAME  /  NEXT",
                        "heading": "Which one would you keep?",
                        "takeaways": [
                            {"eyebrow": "OPTION A", "heading": "Clarity", "body": "Crisp edges."},
                            {"eyebrow": "OPTION C", "heading": "Mood", "body": "Rich color."},
                        ],
                        "prompt": "Pick the world you want to return to.",
                        "duration": 3,
                        "narration": "Now make the call.",
                    },
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    rc = studio.main(
        [
            "build",
            str(manifest_path),
            "--out-dir",
            str(tmp_path / "out"),
            "--mock-tts",
            "--workers",
            "2",
        ]
    )
    assert rc == 0

    out_dir = tmp_path / "out"
    assert (out_dir / "mini-study-720p.mp4").is_file()
    assert (out_dir / "mini-study.srt").is_file()
    assert (out_dir / "mini-study-viewing-notes.md").is_file()
    assert (out_dir / "mini-study-QC.jpg").is_file()

    qc = json.loads((tmp_path / ".build" / "qc.json").read_text(encoding="utf-8"))
    assert qc["failures"] == []
    assert qc["width"] == 1280
    assert qc["height"] == 720
    assert qc["nb_frames"] == 9 * 3 * 30
    assert qc["chapters"] == 5
    assert qc["srt_cues"] == 9

    srt = (out_dir / "mini-study.srt").read_text(encoding="utf-8")
    assert "Check option C2 full screen." in srt
    notes = (out_dir / "mini-study-viewing-notes.md").read_text(encoding="utf-8")
    assert "## 0:00 · Opening" in notes
    assert "## 0:09 · Comparisons" in notes
