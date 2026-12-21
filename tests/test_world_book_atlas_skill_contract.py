"""Prompt-as-code contracts and offline build round-trip tests for world-book-atlas."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
CANONICAL_DIR = REPO_ROOT / "skills" / "world-book-atlas"
CODEX_DIR = REPO_ROOT / "codex-skills" / "world-book-atlas"
README = REPO_ROOT / "README.md"
INTERFACES = REPO_ROOT / "shared" / "skill-interfaces.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def compact(value: str) -> str:
    return " ".join(value.replace("\n>", "\n").split())


def world_book_skills() -> tuple[str, str]:
    canonical = CANONICAL_DIR / "SKILL.md"
    codex = CODEX_DIR / "SKILL.md"
    missing = [
        str(path.relative_to(REPO_ROOT))
        for path in (canonical, codex)
        if not path.is_file()
    ]
    assert not missing, f"Missing world-book-atlas skill files: {', '.join(missing)}"
    return read(canonical), read(codex)


def test_world_book_atlas_is_discoverable_and_project_agnostic_on_both_hosts() -> None:
    canonical, codex = world_book_skills()

    for skill in (canonical, codex):
        frontmatter = skill.split("---", 2)[1]
        assert "name: world-book-atlas" in frontmatter
        assert "offline" in frontmatter.lower()
        assert "IP Engine" not in skill
        assert "cradle.md" not in skill
        assert "../scripts/build.py" not in skill
        assert "../scripts/proof.cjs" not in skill
        assert "helpers/build.py" in skill
        assert "helpers/proof.cjs" in skill
        assert "report-style.md" in skill

    assert "/world-book-atlas <topic, setting, or path>" in canonical
    assert "$world-book-atlas <topic, setting, or path>" in codex
    assert "/world-book-atlas " not in codex


def test_world_book_atlas_ships_all_assets_helpers_references_and_docs() -> None:
    for folder in (CANONICAL_DIR, CODEX_DIR):
        assert (folder / "assets" / "example.json").is_file()
        assert (folder / "assets" / "reader.html").is_file()
        assert (folder / "helpers" / "build.py").is_file()
        assert (folder / "helpers" / "proof.cjs").is_file()
        assert (folder / "references" / "reader.md").is_file()
        assert (folder / "references" / "atlas.md").is_file()
        assert (folder / "references" / "delivery.md").is_file()
        assert not (folder / "references" / "cradle.md").exists()
        assert not (folder / "agents").exists()

        delivery = read(folder / "references" / "delivery.md")
        assert "../scripts/build.py" not in delivery
        assert "helpers/build.py" in delivery
        assert "helpers/proof.cjs" in delivery

    readme = compact(read(README))
    interfaces = read(INTERFACES)
    assert "A collection of 29 agent skills" in readme
    assert "| Preserve and publish | [`world-book-atlas`](#world-book-atlas) |" in readme
    assert "### world-book-atlas" in readme
    assert "/world-book-atlas" in readme
    assert "## World Book Atlas Interface" in interfaces


def test_world_book_atlas_builds_packages_and_rebuilds_offline_example(tmp_path: Path) -> None:
    builder = CANONICAL_DIR / "helpers" / "build.py"
    example = CANONICAL_DIR / "assets" / "example.json"
    out_dir = tmp_path / "demo"

    res = subprocess.run(
        [sys.executable, str(builder), str(example), str(out_dir)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "3 pages, 1 plates, 0 images:" in res.stdout

    archive = tmp_path / "demo.zip"
    assert (out_dir / "index.html").is_file()
    assert (out_dir / "narrows.svg").is_file()
    assert (out_dir / "world.json").is_file()
    assert (out_dir / "helpers" / "build.py").is_file()
    assert (out_dir / "assets" / "reader.html").is_file()
    assert archive.is_file()

    # Extract into an isolated folder and rebuild using the bundled compiler.
    extracted = tmp_path / "extracted"
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(extracted)

    rebuilt = tmp_path / "rebuilt"
    subprocess.run(
        [
            sys.executable,
            str(extracted / "helpers" / "build.py"),
            str(extracted / "world.json"),
            str(rebuilt),
        ],
        check=True,
        capture_output=True,
        text=True,
    )

    assert (rebuilt / "index.html").read_text(encoding="utf-8") == (
        out_dir / "index.html"
    ).read_text(encoding="utf-8")
    assert (rebuilt / "narrows.svg").read_text(encoding="utf-8") == (
        out_dir / "narrows.svg"
    ).read_text(encoding="utf-8")
