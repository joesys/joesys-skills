#!/usr/bin/env python3
"""Reusable documentary / field-study narrated video production toolkit.

Drives the full local pipeline for `/field-study`:
  1. `doctor` / `bootstrap`: verify or set up local Kokoro ONNX TTS, fonts, and FFmpeg
  2. `validate`: check a declarative `storyboard.json` before spending render time
  3. `voice`: synthesize per-shot narration WAVs locally via `kokoro-onnx` (with caching
     and pronunciation overrides)
  4. `audio`: assemble synced `captions.srt` + ducked `mix.wav` (voice + procedural or
     file music bed + optional clip/ambience audio)
  5. `render`: render slate-and-gold editorial plates (Pillow), compile shots (FFmpeg),
     mux chaptered 4K master + 720p share MP4s, and write `viewing-notes.md`
  6. `verify`: check stream/duration/chapter/SRT integrity and render `QC.jpg`
  7. `build`: run validate -> voice -> audio -> render -> verify end-to-end

Zero third-party imports happen at module load so `validate`, `doctor`, and `bootstrap`
run cleanly with bare `python3`. Media commands automatically use the active interpreter
if packages are installed, or seamlessly re-exec via `~/.cache/field-study/venv`.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
VALID_INTENTS = ("teach", "explain", "review")
VALID_LAYOUTS = (
    "title",
    "full",
    "callout",
    "split",
    "trio",
    "aside",
    "metrics",
    "closing",
)
VALID_RESOLUTIONS = {
    "4k": (3840, 2160),
    "1080p": (1920, 1080),
    "720p": (1280, 720),
}
DEFAULT_THEME = {
    "bg": "#12191f",
    "panel": "#1b262d",
    "ivory": "#fff6e5",
    "ink": "#f0f4f4",
    "muted": "#c6d1d2",
    "gold": "#eabe7b",
    "bronze": "#a78353",
    "mint": "#9ccdc3",
    "track": "#324048",
    "progress_style": "bar",
}
DEFAULT_VOICE = {
    "engine": "kokoro",
    "speaker": "af_heart",
    "lang": "en-us",
    "speed": 1.02,
    "sentence_pause": 0.23,
    "max_fit_speed": 1.16,
    "pronunciations": {},
}
DEFAULT_AUDIO = {
    "music": "procedural",
    "music_file": None,
    "music_level": 0.019,
    "music_seed": 183,
    "duck_ratio": 0.68,
    "fade_out_seconds": 3.5,
}

KOKORO_RELEASE_BASE = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
)
KOKORO_MODEL_FILE = "kokoro-v1.0.onnx"
KOKORO_VOICES_FILE = "voices-v1.0.bin"

FONT_URLS = {
    "SourceSerif4-Regular.ttf": (
        "https://raw.githubusercontent.com/adobe-fonts/source-serif/release/TTF/"
        "SourceSerif4-Regular.ttf"
    ),
    "SourceSerif4-Bold.ttf": (
        "https://raw.githubusercontent.com/adobe-fonts/source-serif/release/TTF/"
        "SourceSerif4-Bold.ttf"
    ),
    "SourceSerif4-It.ttf": (
        "https://raw.githubusercontent.com/adobe-fonts/source-serif/release/TTF/"
        "SourceSerif4-It.ttf"
    ),
    "SourceSans3-Regular.ttf": (
        "https://raw.githubusercontent.com/adobe-fonts/source-sans/release/TTF/"
        "SourceSans3-Regular.ttf"
    ),
    "SourceSans3-Semibold.ttf": (
        "https://raw.githubusercontent.com/adobe-fonts/source-sans/release/TTF/"
        "SourceSans3-Semibold.ttf"
    ),
    "SourceSans3-Bold.ttf": (
        "https://raw.githubusercontent.com/adobe-fonts/source-sans/release/TTF/"
        "SourceSans3-Bold.ttf"
    ),
}

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


# ---------------------------------------------------------------------------
# Environment & cache paths
# ---------------------------------------------------------------------------


def cache_root() -> Path:
    env = os.environ.get("FIELD_STUDY_CACHE_DIR")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".cache" / "field-study"


def default_venv_python() -> Path:
    env = os.environ.get("FIELD_STUDY_VENV")
    venv = Path(env).expanduser() if env else cache_root() / "venv"
    if os.name == "nt":
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def find_kokoro_models(explicit_dir: str | Path | None = None) -> tuple[Path, Path] | None:
    """Locate kokoro-v1.0.onnx and voices-v1.0.bin across configured and standard paths."""
    candidates: list[Path] = []
    if explicit_dir:
        candidates.append(Path(explicit_dir).expanduser())
    for var in ("FIELD_STUDY_KOKORO_DIR", "KOKORO_MODEL_DIR"):
        if os.environ.get(var):
            candidates.append(Path(os.environ[var]).expanduser())
    candidates.extend(
        [
            cache_root() / "kokoro",
            Path.home() / ".cache" / "kokoro-onnx",
            Path.home() / ".local" / "share" / "kokoro-onnx",
        ]
    )
    for folder in candidates:
        model = folder / KOKORO_MODEL_FILE
        voices = folder / KOKORO_VOICES_FILE
        if model.is_file() and voices.is_file():
            return model, voices
    return None


def _media_deps_available(need_tts: bool = False) -> bool:
    required = ["numpy", "soundfile", "PIL"]
    if need_tts:
        required.extend(["onnxruntime", "kokoro_onnx"])
    for mod in required:
        try:
            __import__(mod)
        except Exception:
            return False
    return True


def ensure_media_runtime(need_tts: bool = False) -> None:
    """Re-exec inside the cached field-study venv if dependencies are missing here."""
    if _media_deps_available(need_tts=need_tts):
        return
    if os.environ.get("FIELD_STUDY_REEXEC") == "1":
        missing = "kokoro-onnx, onnxruntime, numpy, soundfile, pillow"
        raise SystemExit(
            f"Missing Python media dependencies ({missing}). "
            f"Run: python3 {Path(__file__).name} bootstrap"
        )
    venv_py = default_venv_python()
    if venv_py.is_file() and Path(sys.executable).resolve() != venv_py.resolve():
        env = dict(os.environ)
        env["FIELD_STUDY_REEXEC"] = "1"
        result = subprocess.run([str(venv_py), *sys.argv], env=env)
        raise SystemExit(result.returncode)
    raise SystemExit(
        "Python media dependencies (numpy, soundfile, pillow, kokoro-onnx) are not "
        f"installed in this interpreter. Run:\n  python3 {Path(__file__)} bootstrap"
    )


def _download_file(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(destination.suffix + ".part")
    print(f"Downloading {destination.name} ...", flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": "field-study-studio/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as handle:
        shutil.copyfileobj(resp, handle)
    tmp.replace(destination)


def _detect_fonts(font_dir: Path | None = None) -> dict[str, Path]:
    """Find best available Serif and Sans TTF/OTF fonts (Source Serif/Sans -> system fallbacks)."""
    search_dirs: list[Path] = []
    if font_dir and font_dir.is_dir():
        search_dirs.append(font_dir)
    search_dirs.extend(
        [
            cache_root() / "fonts",
            Path("/usr/share/fonts/adobe-source-serif"),
            Path("/usr/share/fonts/adobe-source-sans"),
            Path("/usr/share/fonts/noto"),
            Path("/usr/share/fonts/liberation"),
            Path("/usr/share/fonts/TTF"),
            Path("/usr/share/fonts/truetype/dejavu"),
            Path("/usr/share/fonts/truetype/liberation"),
            Path("/Library/Fonts"),
            Path("/System/Library/Fonts/Supplemental"),
        ]
    )

    patterns = {
        "serif": [
            "SourceSerif4-Regular.ttf",
            "NotoSerif-Regular.ttf",
            "LiberationSerif-Regular.ttf",
            "DejaVuSerif.ttf",
            "Georgia.ttf",
        ],
        "serif_bold": [
            "SourceSerif4-Bold.ttf",
            "NotoSerif-Bold.ttf",
            "LiberationSerif-Bold.ttf",
            "DejaVuSerif-Bold.ttf",
            "Georgia Bold.ttf",
        ],
        "serif_italic": [
            "SourceSerif4-It.ttf",
            "NotoSerif-Italic.ttf",
            "NotoSerif-MediumItalic.ttf",
            "LiberationSerif-Italic.ttf",
            "DejaVuSerif-Italic.ttf",
            "Georgia Italic.ttf",
        ],
        "sans": [
            "SourceSans3-Regular.ttf",
            "NotoSans-Regular.ttf",
            "LiberationSans-Regular.ttf",
            "DejaVuSans.ttf",
            "Arial.ttf",
        ],
        "sans_semibold": [
            "SourceSans3-Semibold.ttf",
            "SourceSans3-Bold.ttf",
            "NotoSans-SemiBold.ttf",
            "NotoSans-Bold.ttf",
            "LiberationSans-Bold.ttf",
            "DejaVuSans-Bold.ttf",
            "Arial Bold.ttf",
        ],
        "sans_bold": [
            "SourceSans3-Bold.ttf",
            "NotoSans-Bold.ttf",
            "LiberationSans-Bold.ttf",
            "DejaVuSans-Bold.ttf",
            "Arial Bold.ttf",
        ],
    }

    found: dict[str, Path] = {}
    for role, names in patterns.items():
        for name in names:
            hit = None
            for directory in search_dirs:
                candidate = directory / name
                if candidate.is_file():
                    hit = candidate
                    break
            if hit:
                found[role] = hit
                break

    # Cross-fill missing bold/italic from regular so rendering never crashes.
    if "serif" not in found and "sans" in found:
        found["serif"] = found["sans"]
    if "sans" not in found and "serif" in found:
        found["sans"] = found["serif"]
    for fallback_pair in (
        ("serif_bold", "serif"),
        ("serif_italic", "serif"),
        ("sans_semibold", "sans"),
        ("sans_bold", "sans_semibold"),
    ):
        if fallback_pair[0] not in found and fallback_pair[1] in found:
            found[fallback_pair[0]] = found[fallback_pair[1]]
    return found


# ---------------------------------------------------------------------------
# Storyboard loading, normalization, and validation
# ---------------------------------------------------------------------------


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "field-study"


def resolve_asset_path(base_dir: Path, raw_path: str) -> Path:
    path = Path(raw_path).expanduser()
    if path.is_absolute():
        return path
    return (base_dir / path).resolve()


def apply_pronunciations(text: str, mapping: dict[str, str]) -> str:
    """Apply pronunciation overrides longest-key-first using safe word boundaries."""
    result = text
    for src in sorted(mapping, key=len, reverse=True):
        dst = mapping[src]
        if not src:
            continue
        if re.fullmatch(r"[A-Za-z0-9_+-]+", src):
            pattern = rf"(?<![A-Za-z0-9_]){re.escape(src)}(?![A-Za-z0-9_])"
            result = re.sub(pattern, dst, result)
        else:
            result = result.replace(src, dst)
    return result


def load_storyboard(manifest_path: Path) -> tuple[dict[str, Any], Path]:
    manifest_path = manifest_path.resolve()
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Storyboard manifest must be a JSON object.")

    merged = dict(data)
    merged.setdefault("schema_version", SCHEMA_VERSION)
    merged.setdefault("project", "Field Study")
    merged.setdefault("title", merged["project"])
    merged.setdefault("subtitle", "")
    merged.setdefault("slug", slugify(merged["title"]))
    merged.setdefault("intent", "explain")
    merged.setdefault("fps", 30)

    out_cfg = dict(merged.get("output") or {})
    out_cfg.setdefault("master", "4k")
    out_cfg.setdefault("share", "720p")
    merged["output"] = out_cfg

    theme = dict(DEFAULT_THEME)
    theme.update(merged.get("theme") or {})
    merged["theme"] = theme

    voice = dict(DEFAULT_VOICE)
    voice.update(merged.get("voice") or {})
    voice["pronunciations"] = dict(voice.get("pronunciations") or {})
    merged["voice"] = voice

    audio = dict(DEFAULT_AUDIO)
    audio.update(merged.get("audio") or {})
    merged["audio"] = audio

    return merged, manifest_path.parent


def _iter_media_refs(shot: dict[str, Any]) -> list[tuple[str, str]]:
    refs: list[tuple[str, str]] = []
    media = shot.get("media")
    if isinstance(media, dict) and media.get("src"):
        refs.append(("media.src", str(media["src"])))
    for field in ("panels", "strip"):
        items = shot.get(field)
        if isinstance(items, list):
            for idx, item in enumerate(items):
                if isinstance(item, dict) and item.get("src"):
                    refs.append((f"{field}[{idx}].src", str(item["src"])))
    aside = shot.get("aside")
    if isinstance(aside, dict):
        inset = aside.get("inset")
        if isinstance(inset, dict) and inset.get("src"):
            refs.append(("aside.inset.src", str(inset["src"])))
    if shot.get("audio_src"):
        refs.append(("audio_src", str(shot["audio_src"])))
    return refs


def validate_storyboard(
    manifest_path: Path,
    *,
    check_files: bool = True,
) -> list[str]:
    """Validate storyboard structure, layouts, assets, and callouts. Returns error list."""
    errors: list[str] = []
    try:
        sb, base_dir = load_storyboard(manifest_path)
    except Exception as exc:
        return [f"Failed to parse {manifest_path}: {exc}"]

    if sb["intent"] not in VALID_INTENTS:
        errors.append(
            f"intent must be one of {', '.join(VALID_INTENTS)} (got {sb['intent']!r})"
        )

    fps = sb.get("fps")
    if not isinstance(fps, int) or fps not in (24, 25, 30, 60):
        errors.append(f"fps must be an integer in (24, 25, 30, 60), got {fps!r}")

    out_cfg = sb["output"]
    if out_cfg.get("master") not in VALID_RESOLUTIONS:
        errors.append(
            f"output.master must be one of {', '.join(VALID_RESOLUTIONS)} "
            f"(got {out_cfg.get('master')!r})"
        )
    share = out_cfg.get("share")
    if share not in (None, "", "none") and share not in VALID_RESOLUTIONS:
        errors.append(
            f"output.share must be null/'none' or one of {', '.join(VALID_RESOLUTIONS)} "
            f"(got {share!r})"
        )

    audio_cfg = sb["audio"]
    if audio_cfg.get("music") not in ("procedural", "file", "none"):
        errors.append(
            f"audio.music must be 'procedural', 'file', or 'none' "
            f"(got {audio_cfg.get('music')!r})"
        )
    if audio_cfg.get("music") == "file":
        music_file = audio_cfg.get("music_file")
        if not music_file:
            errors.append("audio.music='file' requires audio.music_file")
        elif check_files and not resolve_asset_path(base_dir, str(music_file)).is_file():
            errors.append(f"audio.music_file not found: {music_file}")

    shots = sb.get("shots")
    if not isinstance(shots, list) or not shots:
        errors.append("shots must be a non-empty list")
        return errors

    seen_ids: set[str] = set()
    for idx, shot in enumerate(shots):
        prefix = f"shots[{idx}]"
        if not isinstance(shot, dict):
            errors.append(f"{prefix}: must be an object")
            continue

        sid = str(shot.get("id") or f"{idx:02d}")
        if sid in seen_ids:
            errors.append(f"{prefix}: duplicate shot id {sid!r}")
        seen_ids.add(sid)

        layout = shot.get("layout")
        if layout not in VALID_LAYOUTS:
            errors.append(
                f"{prefix} ({sid}): invalid layout {layout!r}; expected one of "
                f"{', '.join(VALID_LAYOUTS)}"
            )

        dur = shot.get("duration", "auto")
        if dur != "auto":
            if not isinstance(dur, (int, float)) or dur <= 0:
                errors.append(
                    f"{prefix} ({sid}): duration must be 'auto' or a positive number "
                    f"(got {dur!r})"
                )

        if layout in ("full", "callout", "aside"):
            if not isinstance(shot.get("media"), dict) or not shot["media"].get("src"):
                errors.append(f"{prefix} ({sid}): layout '{layout}' requires media.src")

        if layout == "callout":
            callouts = shot.get("callouts")
            if not isinstance(callouts, list) or not callouts:
                errors.append(f"{prefix} ({sid}): layout 'callout' requires callouts[]")
            else:
                for c_idx, c in enumerate(callouts):
                    for key in ("x", "y"):
                        val = c.get(key)
                        if not isinstance(val, (int, float)) or not (0.0 <= float(val) <= 1.0):
                            errors.append(
                                f"{prefix}.callouts[{c_idx}].{key} must be normalized in [0, 1]"
                            )

        if layout == "split":
            panels = shot.get("panels")
            if not isinstance(panels, list) or len(panels) != 2:
                errors.append(f"{prefix} ({sid}): layout 'split' requires exactly 2 panels")

        if layout == "trio":
            panels = shot.get("panels")
            if not isinstance(panels, list) or len(panels) != 3:
                errors.append(f"{prefix} ({sid}): layout 'trio' requires exactly 3 panels")

        if layout == "aside":
            aside = shot.get("aside")
            if not isinstance(aside, dict):
                errors.append(f"{prefix} ({sid}): layout 'aside' requires an aside object")

        if layout == "metrics":
            if not shot.get("cards") and not shot.get("headline_stat"):
                errors.append(
                    f"{prefix} ({sid}): layout 'metrics' requires cards[] or headline_stat"
                )

        if check_files:
            for ref_name, raw_src in _iter_media_refs(shot):
                resolved = resolve_asset_path(base_dir, raw_src)
                if not resolved.is_file():
                    errors.append(f"{prefix} ({sid}) {ref_name}: file not found: {raw_src}")

    return errors


# ---------------------------------------------------------------------------
# Work directory & timeline resolution
# ---------------------------------------------------------------------------


def resolve_work_dir(manifest_path: Path, explicit: str | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    return (manifest_path.resolve().parent / ".build").resolve()


def _is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTENSIONS


def _snap_duration(seconds: float, fps: int) -> float:
    frames = max(fps, int(round(seconds * fps)))
    return round(frames / fps, 6)


def load_timeline(work_dir: Path) -> list[dict[str, Any]]:
    path = work_dir / "timeline.json"
    if not path.is_file():
        raise SystemExit(
            f"Missing {path}. Run `voice` first so shot durations are locked."
        )
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Stage 1: Voice generation (Kokoro ONNX + caching + mock mode)
# ---------------------------------------------------------------------------


def _kokoro_create(
    kokoro: Any,
    text: str,
    speaker: str,
    speed: float,
    lang: str,
    sentence_pause: float,
) -> tuple[Any, int]:
    kwargs: dict[str, Any] = {"speed": speed, "lang": lang}
    try:
        params = inspect.signature(kokoro.create).parameters
        if "sentence_pause" in params:
            kwargs["sentence_pause"] = sentence_pause
    except Exception:
        pass
    return kokoro.create(text, speaker, **kwargs)


def _synthesize_mock_wav(text: str, sr: int = 24000) -> Any:
    import numpy as np

    words = max(1, len(text.split()))
    dur = max(1.1, min(8.0, words / 2.7))
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float32) / sr
    # Gentle low-amplitude pulse so RMS/audio-presence checks pass cleanly in tests.
    env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 0.5
    signal = 0.08 * np.sin(2.0 * np.pi * 220.0 * t) * env
    return signal.astype(np.float32), sr


def cmd_voice(args: argparse.Namespace) -> int:
    ensure_media_runtime(need_tts=not args.mock_tts)
    import numpy as np
    import soundfile as sf

    manifest_path = Path(args.manifest).resolve()
    errors = validate_storyboard(manifest_path, check_files=not args.skip_asset_check)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    sb, _ = load_storyboard(manifest_path)
    work_dir = resolve_work_dir(manifest_path, args.work_dir)
    vo_dir = work_dir / "vo"
    vo_dir.mkdir(parents=True, exist_ok=True)

    voice_cfg = sb["voice"]
    speaker = args.speaker or voice_cfg["speaker"]
    lang = voice_cfg["lang"]
    base_speed = float(voice_cfg["speed"])
    sentence_pause = float(voice_cfg["sentence_pause"])
    max_fit_speed = float(voice_cfg["max_fit_speed"])
    pronunciations = voice_cfg["pronunciations"]
    fps = int(sb["fps"])

    kokoro = None
    if not args.mock_tts:
        import onnxruntime as ort
        from kokoro_onnx import Kokoro

        located = find_kokoro_models(args.model_dir)
        if not located:
            print(
                "ERROR: Kokoro model files (kokoro-v1.0.onnx, voices-v1.0.bin) not found.\n"
                f"Run: python3 {Path(__file__)} bootstrap",
                file=sys.stderr,
            )
            return 1
        model_path, voices_path = located
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = min(5, max(1, (os.cpu_count() or 4) // 2))
        opts.inter_op_num_threads = 1
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        session = ort.InferenceSession(
            str(model_path), opts, providers=["CPUExecutionProvider"]
        )
        kokoro = Kokoro.from_session(session, str(voices_path))

    timeline: list[dict[str, Any]] = []
    overflows: list[str] = []
    cursor_frames = 0

    for idx, shot in enumerate(sb["shots"]):
        sid = str(shot.get("id") or f"{idx:02d}")
        caption = str(shot.get("narration") or "").strip()
        raw_spoken = str(shot.get("spoken") or caption).strip()
        spoken = apply_pronunciations(raw_spoken, pronunciations)
        requested_dur = shot.get("duration", "auto")
        shot_speaker = str(shot.get("speaker") or speaker)
        shot_speed = float(shot.get("speed") or base_speed)
        min_dur = float(shot.get("min_duration") or (3.0 if shot["layout"] in ("title", "closing") else 2.5))
        pad = float(shot.get("breathing_pad") or 1.1)

        wav_path = vo_dir / f"{idx:02d}_{sid}.wav"
        meta_path = vo_dir / f"{idx:02d}_{sid}.meta.json"

        vo_dur = 0.0
        used_speed = shot_speed
        sr = 24000

        if spoken:
            cache_key = hashlib.sha256(
                json.dumps(
                    {
                        "spoken": spoken,
                        "speaker": shot_speaker,
                        "lang": lang,
                        "speed": shot_speed,
                        "pause": sentence_pause,
                        "requested_dur": requested_dur,
                        "mock": bool(args.mock_tts),
                    },
                    sort_keys=True,
                ).encode("utf-8")
            ).hexdigest()

            cached_ok = False
            if wav_path.is_file() and meta_path.is_file() and not args.force:
                try:
                    prev = json.loads(meta_path.read_text(encoding="utf-8"))
                    if prev.get("cache_key") == cache_key:
                        vo_dur = float(sf.info(str(wav_path)).duration)
                        used_speed = float(prev.get("used_speed", shot_speed))
                        cached_ok = True
                except Exception:
                    cached_ok = False

            if not cached_ok:
                if args.mock_tts:
                    samples, sr = _synthesize_mock_wav(spoken, sr=24000)
                else:
                    assert kokoro is not None
                    samples, sr = _kokoro_create(
                        kokoro,
                        spoken,
                        shot_speaker,
                        speed=shot_speed,
                        lang=lang,
                        sentence_pause=sentence_pause,
                    )
                    samples = np.asarray(samples, dtype=np.float32)

                vo_dur = len(samples) / sr
                if requested_dur != "auto":
                    target_sec = float(requested_dur)
                    if vo_dur > target_sec - 0.32 and not args.mock_tts:
                        assert kokoro is not None
                        target_inner = max(0.6, target_sec - 0.42)
                        fit_speed = min(max_fit_speed, shot_speed * vo_dur / target_inner)
                        samples, sr = _kokoro_create(
                            kokoro,
                            spoken,
                            shot_speaker,
                            speed=fit_speed,
                            lang=lang,
                            sentence_pause=min(sentence_pause, 0.17),
                        )
                        samples = np.asarray(samples, dtype=np.float32)
                        vo_dur = len(samples) / sr
                        used_speed = round(fit_speed, 3)

                sf.write(str(wav_path), samples, sr)
                meta_path.write_text(
                    json.dumps(
                        {
                            "cache_key": cache_key,
                            "spoken": spoken,
                            "caption": caption,
                            "speaker": shot_speaker,
                            "used_speed": used_speed,
                            "vo_duration": round(vo_dur, 4),
                        },
                        indent=2,
                    )
                    + "\n",
                    encoding="utf-8",
                )
        else:
            # Silent shot: ensure stale wav is removed if caption became empty.
            if wav_path.is_file():
                wav_path.unlink()
            if meta_path.is_file():
                meta_path.unlink()

        if requested_dur == "auto":
            raw_sec = max(min_dur, math.ceil((vo_dur + pad) * 2.0) / 2.0) if spoken else max(min_dur, 3.0)
            frames = max(fps, int(round(raw_sec * fps)))
        else:
            frames = max(fps, int(round(float(requested_dur) * fps)))
        dur_sec = frames / fps

        status = "OK"
        if spoken and vo_dur > dur_sec - 0.24:
            status = "LONG"
            overflows.append(
                f"shot {idx:02d} ({sid}): voice {vo_dur:.2f}s exceeds slot {dur_sec:.2f}s"
            )

        print(
            f"[{idx:02d}] {sid:<18} slot={dur_sec:5.2f}s  vo={vo_dur:5.2f}s  "
            f"speed={used_speed:.2f}  {status}  {caption[:64]}",
            flush=True,
        )

        timeline.append(
            {
                "index": idx,
                "id": sid,
                "start_frame": cursor_frames,
                "frames": frames,
                "start_sec": round(cursor_frames / fps, 6),
                "duration_sec": round(dur_sec, 6),
                "vo_wav": str(wav_path) if spoken else None,
                "vo_duration": round(vo_dur, 4),
                "caption": caption,
                "spoken": spoken,
                "used_speed": used_speed,
                "overflow": status == "LONG",
            }
        )
        cursor_frames += frames

    (work_dir / "timeline.json").write_text(
        json.dumps(timeline, indent=2) + "\n", encoding="utf-8"
    )
    total_sec = cursor_frames / fps
    print(
        f"Voice pass complete: {len(timeline)} shots, total {total_sec:.2f}s ({cursor_frames} frames).",
        flush=True,
    )

    if overflows and not args.allow_overflow:
        print("\nERROR: Voice overflow detected (shorten copy or raise shot duration):", file=sys.stderr)
        for item in overflows:
            print(f"  - {item}", file=sys.stderr)
        return 1
    return 0


# ---------------------------------------------------------------------------
# Stage 2: Audio mix (captions.srt + voice + ducked music bed + clip audio)
# ---------------------------------------------------------------------------


def _srt_timestamp(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    h = ms // 3600000
    m = (ms // 60000) % 60
    s = (ms // 1000) % 60
    rem = ms % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"


def _build_procedural_bed(total_samples: int, sr: int, seed: int, target_rms: float) -> Any:
    """Warm ambient piano + bowed string bed with stereo delay tail (any duration)."""
    import numpy as np

    rng = np.random.default_rng(seed)
    bed = np.zeros((total_samples, 2), dtype=np.float32)
    pi = math.pi

    def mix_into(sec: float, mono: Any, vol: float, pan: float = 0.0) -> None:
        start = int(sec * sr)
        if start >= total_samples:
            return
        take = min(len(mono), total_samples - start)
        if take <= 0:
            return
        left = vol * math.sqrt(max(0.0, 1.0 - pan))
        right = vol * math.sqrt(max(0.0, 1.0 + pan))
        bed[start : start + take, 0] += mono[:take] * left
        bed[start : start + take, 1] += mono[:take] * right

    @lru_cache(None)
    def key_note(midi: int) -> Any:
        freq = 440.0 * (2.0 ** ((midi - 69) / 12.0))
        t = np.arange(4 * sr, dtype=np.float32) / sr
        acc = np.zeros_like(t)
        for m, gain in enumerate([1.0, 0.48, 0.18, 0.095, 0.043, 0.019, 0.011], 1):
            z = 2.0 * pi * t * freq * m * (1.0 + 0.00009 * m * m)
            acc += gain * (np.sin(z) + 0.39 * np.sin(1.0014 * z)) * np.exp(
                -(1.13 + 0.6 * (m - 1)) * t
            )
        env = (1.0 - np.exp(-155.0 * t)) * np.minimum(1.0, (4.0 - t) * 9.0)
        return (acc * env).astype(np.float32)

    @lru_cache(None)
    def string_note(midi: int) -> Any:
        freq = 440.0 * (2.0 ** ((midi - 69) / 12.0))
        dur = 6.25
        t = np.arange(int(dur * sr), dtype=np.float32) / sr
        acc = np.zeros_like(t)
        for m, coeff in enumerate([1.0, 0.32, 0.18, 0.095, 0.043], 1):
            phase = 2.0 * pi * t * freq * m + 0.08 * m * np.sin(2.0 * pi * 4.15 * t)
            acc += coeff * (
                0.66 * np.sin(phase)
                + 0.38 * np.sin(0.997 * phase + 1.0)
                + 0.32 * np.sin(1.004 * phase + 2.0)
            )
        env = np.sin(t * pi / dur) ** 1.85
        return (acc * env).astype(np.float32)

    chords = {
        "d": (38, 50, 57, 62, 65, 69, 76),
        "f": (41, 48, 57, 60, 65, 69, 72),
        "g": (43, 50, 58, 62, 65, 69, 74),
        "a": (45, 52, 57, 60, 64, 67, 72),
        "b": (34, 46, 53, 60, 62, 65, 69),
        "c": (36, 48, 55, 60, 64, 67, 74),
        "e": (40, 48, 55, 60, 64, 67, 72),
    }
    cycle = (
        "dbfcgadc"
        "dbgfbdca"
        "gdfcbfca"
        "dbfcgdba"
        "bfcedbgc"
        "dgbaefgc"
        "bfcadgca"
        "dbgfcbga"
    )
    patterns = [
        [(0.0, 1), (0.52, 2), (1.0, 4), (1.5, 5), (2.5, 3), (3.0, 2)],
        [(0.0, 2), (0.52, 3), (1.0, 4), (2.0, 6), (2.5, 5), (3.5, 4)],
        [(0.0, 1), (0.49, 3), (1.0, 5), (1.5, 4), (2.5, 2)],
        [(0.0, 2), (1.0, 4), (2.0, 3), (2.52, 2)],
        [(0.0, 1), (0.04, 3), (0.11, 5), (1.5, 6), (2.5, 5), (3.0, 3)],
    ]

    bar_count = max(1, math.ceil((total_samples / sr) / 4.0))
    for bar in range(bar_count):
        if bar == bar_count - 1 and bar_count > 1:
            code = "d"
        else:
            code = cycle[bar % len(cycle)]
        chord = chords[code]
        t0 = bar * 4.0
        for idx_note, vol, pan in (
            (0, 0.55, -0.12),
            (2, 0.28, 0.55),
            (3, 0.30, -0.40),
            (4, 0.23, 0.35),
        ):
            mix_into(max(0.0, t0 - 0.9), string_note(chord[idx_note]), vol, pan)

        if bar == bar_count - 1 and bar_count > 2:
            pat: list[tuple[float, int]] = []
        elif bar % 16 in (1, 9):
            pat = [(0.0, 2), (0.05, 4), (0.10, 5)]
        else:
            pat = patterns[(bar + bar // 8) % len(patterns)]

        for off, note_idx in pat:
            jitter = float(rng.uniform(0.0, 0.025))
            vel = (0.52 if off else 0.72) * float(rng.uniform(0.78, 1.07))
            mix_into(t0 + off + jitter, key_note(chord[note_idx]), vel, -0.28 + note_idx * 0.078)

    dry = bed.copy()
    for ch in (0, 1):
        for delay in (0.18, 0.30, 0.41, 0.56, 0.74, 0.92, 1.15, 1.36, 1.74, 2.10):
            shift = int(sr * (delay + float(rng.uniform(-0.027, 0.027))))
            if 0 < shift < total_samples:
                bed[shift:, ch] += dry[:-shift, 1 - ch] * (0.22 * math.exp(-1.35 * delay))

    current_rms = float(np.sqrt(np.mean(bed ** 2)))
    if current_rms > 1e-8:
        bed *= target_rms / current_rms
    return bed


def _decode_audio_stereo_f32(path: Path, sr: int, start: float = 0.0, dur: float | None = None) -> Any:
    import numpy as np

    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if start > 0:
        cmd.extend(["-ss", f"{start:.3f}"])
    cmd.extend(["-i", str(path)])
    if dur is not None:
        cmd.extend(["-t", f"{dur:.3f}"])
    cmd.extend(["-vn", "-ar", str(sr), "-ac", "2", "-f", "f32le", "-"])
    raw = subprocess.check_output(cmd)
    if not raw:
        return np.zeros((0, 2), dtype=np.float32)
    return np.frombuffer(raw, dtype=np.float32).reshape((-1, 2)).copy()


def _loop_with_crossfade(clip: Any, total_samples: int, sr: int, fade_sec: float = 2.0) -> Any:
    import numpy as np

    if len(clip) == 0:
        return np.zeros((total_samples, 2), dtype=np.float32)
    if len(clip) >= total_samples:
        return clip[:total_samples].copy()
    out = np.zeros((total_samples, 2), dtype=np.float32)
    fade = min(int(fade_sec * sr), max(1, len(clip) // 4))
    step = max(1, len(clip) - fade)
    pos = 0
    while pos < total_samples:
        seg = clip.copy()
        if pos > 0 and fade > 1:
            ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)[:, None]
            seg[:fade] *= ramp
        take = min(len(seg), total_samples - pos)
        if pos + take < total_samples and fade > 1 and take == len(seg):
            ramp_out = np.linspace(1.0, 0.0, fade, dtype=np.float32)[:, None]
            seg[-fade:] *= ramp_out
        out[pos : pos + take] += seg[:take]
        pos += step
    return out


def cmd_audio(args: argparse.Namespace) -> int:
    ensure_media_runtime(need_tts=False)
    import numpy as np
    import soundfile as sf

    manifest_path = Path(args.manifest).resolve()
    sb, base_dir = load_storyboard(manifest_path)
    work_dir = resolve_work_dir(manifest_path, args.work_dir)
    timeline = load_timeline(work_dir)

    fps = int(sb["fps"])
    sr = 24000
    total_frames = sum(int(item["frames"]) for item in timeline)
    total_sec = total_frames / fps
    total_samples = int(round(total_sec * sr))

    words = np.zeros(total_samples, dtype=np.float32)
    fx = np.zeros((total_samples, 2), dtype=np.float32)
    duck = np.ones(total_samples, dtype=np.float32)

    audio_cfg = sb["audio"]
    duck_ratio = float(audio_cfg.get("duck_ratio", 0.68))
    srt_entries: list[str] = []
    cue_num = 1

    for idx, entry in enumerate(timeline):
        shot = sb["shots"][idx]
        start_sec = float(entry["start_sec"])
        dur_sec = float(entry["duration_sec"])
        wav_str = entry.get("vo_wav")
        caption = str(entry.get("caption") or "").strip()

        if wav_str and Path(wav_str).is_file():
            samples, file_sr = sf.read(wav_str, dtype="float32")
            if samples.ndim > 1:
                samples = samples.mean(axis=1)
            if file_sr != sr:
                # Resample linearly via numpy if an external wav had another rate.
                x_old = np.linspace(0.0, 1.0, len(samples), endpoint=False)
                n_new = int(round(len(samples) * sr / file_sr))
                x_new = np.linspace(0.0, 1.0, n_new, endpoint=False)
                samples = np.interp(x_new, x_old, samples).astype(np.float32)

            rms_val = float(np.sqrt(np.mean(samples ** 2)))
            if rms_val > 1e-7:
                samples = samples * (0.105 / rms_val)

            vo_sec = len(samples) / sr
            lead_cap = 0.72 if shot["layout"] in ("title", "closing") else 0.44
            slack = max(0.0, dur_sec - vo_sec)
            lead = min(slack * 0.45, lead_cap)
            ts = start_sec + lead
            n0 = int(round(ts * sr))
            take = min(len(samples), total_samples - n0)
            if take > 0:
                words[n0 : n0 + take] += samples[:take]
                attack = int(0.20 * sr)
                release = int(0.60 * sr)
                d_start = max(0, n0 - attack)
                d_end = min(total_samples, n0 + take + release)
                xs = np.arange(d_start, d_end, dtype=np.float32) - n0
                curve = np.interp(
                    xs,
                    [-attack, 0, take, take + release],
                    [1.0, duck_ratio, duck_ratio, 1.0],
                ).astype(np.float32)
                duck[d_start:d_end] = np.minimum(duck[d_start:d_end], curve)

            if caption:
                srt_entries.append(
                    f"{cue_num}\n"
                    f"{_srt_timestamp(ts)} --> {_srt_timestamp(ts + vo_sec)}\n"
                    f"{caption}\n"
                )
                cue_num += 1

        # Optional per-shot ambience / clip audio
        audio_src = shot.get("audio_src")
        clip_level = float(shot.get("audio_level", 0.0))
        if not audio_src and clip_level > 0:
            media = shot.get("media")
            if isinstance(media, dict) and media.get("src"):
                cand = resolve_asset_path(base_dir, str(media["src"]))
                if _is_video(cand):
                    audio_src = str(cand)
        if audio_src:
            src_path = resolve_asset_path(base_dir, str(audio_src))
            audio_start = float(shot.get("audio_start", 0.0))
            level = clip_level if clip_level > 0 else 0.35
            try:
                clip = _decode_audio_stereo_f32(src_path, sr, start=audio_start, dur=dur_sec)
            except subprocess.CalledProcessError:
                clip = np.zeros((0, 2), dtype=np.float32)
            if len(clip) > 0:
                n0 = int(round(start_sec * sr))
                take = min(len(clip), int(round(dur_sec * sr)), total_samples - n0)
                if take > 0:
                    seg = clip[:take].copy()
                    fade = min(int(0.35 * sr), take // 3)
                    if fade > 1:
                        seg[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)[:, None]
                        seg[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)[:, None]
                    fx[n0 : n0 + take] += seg * level

    music_mode = args.music if args.music is not None else str(audio_cfg.get("music", "procedural"))
    music_level = float(audio_cfg.get("music_level", 0.019))
    if args.no_music:
        music_mode = "none"

    if music_mode == "procedural":
        bed = _build_procedural_bed(
            total_samples, sr, int(audio_cfg.get("music_seed", 183)), music_level
        )
    elif music_mode == "file":
        music_raw = args.music_file or audio_cfg.get("music_file")
        if not music_raw:
            raise SystemExit("music='file' requires audio.music_file or --music-file")
        raw_bed = _decode_audio_stereo_f32(resolve_asset_path(base_dir, str(music_raw)), sr)
        bed = _loop_with_crossfade(raw_bed, total_samples, sr)
        cur_rms = float(np.sqrt(np.mean(bed ** 2)))
        if cur_rms > 1e-8:
            bed *= music_level / cur_rms
    else:
        bed = np.zeros((total_samples, 2), dtype=np.float32)

    bed *= duck[:, None]
    fx *= duck[:, None]

    out = bed + words[:, None] + fx
    fade_out_samples = min(total_samples, int(float(audio_cfg.get("fade_out_seconds", 3.5)) * sr))
    if fade_out_samples > 1:
        out[-fade_out_samples:] *= (
            np.linspace(1.0, 0.0, fade_out_samples, dtype=np.float32)[:, None] ** 1.25
        )
    out = np.tanh(out * 1.24) * 0.92

    mix_path = work_dir / "mix.wav"
    srt_path = work_dir / "captions.srt"
    sf.write(str(mix_path), out, sr, subtype="PCM_24")
    srt_path.write_text("\n".join(srt_entries), encoding="utf-8")

    rms = lambda arr: float(np.sqrt(np.mean(arr ** 2))) if len(arr) else 0.0
    print(
        f"Audio mix written: {mix_path} ({total_sec:.2f}s) | "
        f"rms bed={rms(bed):.4f} voice={rms(words):.4f} fx={rms(fx):.4f} "
        f"peak={float(np.max(np.abs(out))):.3f} | cues={len(srt_entries)}",
        flush=True,
    )
    return 0


# ---------------------------------------------------------------------------
# Stage 3: Editorial Pillow plate renderer + FFmpeg shot compiler & muxer
# ---------------------------------------------------------------------------


class PlateStudio:
    """Resolution-independent slate-and-gold editorial compositor (4K / 1080p / 720p)."""

    def __init__(self, width: int, height: int, theme: dict[str, Any], fonts: dict[str, Path]):
        from PIL import ImageFont

        self.W = width
        self.H = height
        self.S = width / 3840.0  # Scale factor relative to 4K reference geometry
        self.theme = theme
        self.fonts = fonts
        self._ImageFont = ImageFont

    def px(self, value_4k: float) -> int:
        return max(1, int(round(value_4k * self.S)))

    @lru_cache(None)
    def font(self, size_4k: float, role: str) -> Any:
        pt = max(10, int(round(size_4k * self.S)))
        path = self.fonts.get(role) or self.fonts.get("sans")
        if path and path.is_file():
            return self._ImageFont.truetype(str(path), pt)
        return self._ImageFont.load_default()

    def plate(self, w: int, h: int, color: str | None = None) -> tuple[Any, Any]:
        from PIL import Image, ImageDraw

        im = Image.new("RGB", (w, h), color or self.theme["bg"])
        return im, ImageDraw.Draw(im)

    def text_width(self, draw: Any, text: str, fnt: Any, tracking_4k: float = 0.0) -> float:
        tr = tracking_4k * self.S
        base = float(draw.textlength(text, font=fnt))
        return base + max(0, len(text) - 1) * tr

    def draw_text(
        self,
        draw: Any,
        x: float,
        y: float,
        text: str,
        size_4k: float,
        role: str = "sans",
        color: str | None = None,
        anchor: str = "lm",
        tracking_4k: float = 0.0,
        max_width: float | None = None,
    ) -> float:
        if not text:
            return 0.0
        col = color or self.theme["ink"]
        sz = float(size_4k)
        fnt = self.font(sz, role)
        w = self.text_width(draw, text, fnt, tracking_4k)
        if max_width is not None:
            while w > max_width and sz > 24.0:
                sz -= 2.0
                fnt = self.font(sz, role)
                w = self.text_width(draw, text, fnt, tracking_4k)

        x_draw = float(x)
        if anchor.startswith("m"):
            x_draw -= w / 2.0
        elif anchor.startswith("r"):
            x_draw -= w
        x_draw = max(4.0, min(x_draw, self.W - w - 4.0))

        if tracking_4k > 0:
            tr = tracking_4k * self.S
            cur = x_draw
            for ch in text:
                draw.text((cur, y), ch, font=fnt, fill=col, anchor="lm")
                cur += float(draw.textlength(ch, font=fnt)) + tr
        else:
            draw.text((x_draw, y), text, font=fnt, fill=col, anchor="lm")
        return w

    def draw_eyebrow(
        self,
        draw: Any,
        x: float,
        y: float,
        text: str,
        size_4k: float = 42,
        anchor: str = "lm",
        max_width: float | None = None,
    ) -> float:
        return self.draw_text(
            draw,
            x,
            y,
            text.upper(),
            size_4k,
            role="sans_semibold",
            color=self.theme["gold"],
            anchor=anchor,
            tracking_4k=5.5,
            max_width=max_width,
        )

    def wrap_lines(
        self,
        draw: Any,
        text: str,
        size_4k: float,
        role: str,
        max_width: float,
        max_lines: int = 4,
    ) -> list[str]:
        fnt = self.font(size_4k, role)
        paragraphs = text.split("\n")
        lines: list[str] = []
        for para in paragraphs:
            words = para.split()
            if not words:
                lines.append("")
                continue
            cur = words[0]
            for word in words[1:]:
                cand = f"{cur} {word}"
                if float(draw.textlength(cand, font=fnt)) <= max_width:
                    cur = cand
                else:
                    lines.append(cur)
                    cur = word
            lines.append(cur)
        return lines[:max_lines]

    def balance_caption(self, draw: Any, text: str, size_4k: float, max_width: float) -> list[str]:
        """Single line when it fits; otherwise two balanced lines favoring punctuation splits."""
        fnt = self.font(size_4k, "sans")
        if float(draw.textlength(text, font=fnt)) <= max_width:
            return [text]
        words = text.split()
        if len(words) < 2:
            return [text]

        def score(cut: int) -> float:
            left = " ".join(words[:cut])
            right = " ".join(words[cut:])
            lw = float(draw.textlength(left, font=fnt))
            rw = float(draw.textlength(right, font=fnt))
            overflow = max(0.0, lw - max_width) * 4.0 + max(0.0, rw - max_width) * 4.0
            punct_bonus = 460.0 * self.S if left[-1] in ".?!,;:" else 0.0
            return abs(lw - rw) + overflow - punct_bonus

        best = min(range(1, len(words)), key=score)
        return [" ".join(words[:best]), " ".join(words[best:])]

    def header_height(self, shot: dict[str, Any]) -> int:
        if shot["layout"] in ("title", "closing"):
            return 0
        if shot["layout"] == "split" and shot.get("header_style", "badge") == "bar":
            return self.px(440)
        return self.px(260)

    def footer_height(self) -> int:
        return self.px(280)

    def stage_height(self, shot: dict[str, Any]) -> int:
        return self.H - self.header_height(shot) - self.footer_height()

    def render_header(self, sb: dict[str, Any], shot: dict[str, Any]) -> Any:
        h = self.header_height(shot)
        im, d = self.plate(self.W, h)
        project = str(sb.get("project") or "FIELD STUDY")
        eyebrow = str(shot.get("eyebrow") or "").strip()
        crumb = f"{project}   /   {eyebrow}" if eyebrow else project
        meta = str(shot.get("meta") or "").strip()
        heading = str(shot.get("heading") or "").strip()

        pad_x = self.px(124)
        self.draw_eyebrow(d, pad_x, self.px(68), crumb, size_4k=41, anchor="lm", max_width=self.W - 2 * pad_x)
        meta_w = 0.0
        if meta:
            meta_w = self.draw_text(
                d,
                self.W - pad_x,
                self.px(166),
                meta,
                size_4k=54,
                role="sans",
                color=self.theme["muted"],
                anchor="rm",
                max_width=self.W * 0.38,
            )
        if heading:
            avail = self.W - 2 * pad_x - (meta_w + self.px(80) if meta_w else 0)
            self.draw_text(
                d,
                pad_x,
                self.px(166),
                heading,
                size_4k=96,
                role="serif",
                color=self.theme["ivory"],
                anchor="lm",
                max_width=avail,
            )

        rule_y = self.px(256)
        d.rectangle((0, rule_y, self.W - 1, rule_y + self.px(4) - 1), fill=self.theme["gold"])

        if shot["layout"] == "split" and shot.get("header_style", "badge") == "bar":
            panels = shot["panels"]
            div_w = self.px(12)
            half = (self.W - div_w) // 2
            top_y = self.px(260)
            bot_y = h - 1
            accents = [self.theme["gold"], self.theme["mint"]]
            for j, panel in enumerate(panels):
                x0 = j * (half + div_w)
                x1 = x0 + half - 1
                accent = panel.get("accent") or accents[j]
                d.rectangle((x0, top_y, x1, bot_y), fill=self.theme["panel"])
                tag = str(panel.get("tag") or panel.get("badge") or ("A" if j == 0 else "B"))
                title = str(panel.get("title") or panel.get("label") or "")
                self.draw_text(
                    d,
                    x0 + self.px(88),
                    top_y + self.px(58),
                    tag.upper(),
                    size_4k=40,
                    role="sans_bold",
                    color=accent,
                    anchor="lm",
                    tracking_4k=4.5,
                )
                if title:
                    self.draw_text(
                        d,
                        x0 + self.px(88),
                        top_y + self.px(128),
                        title,
                        size_4k=72,
                        role="serif",
                        color=self.theme["ivory"],
                        anchor="lm",
                        max_width=half - self.px(140),
                    )
                d.rectangle((x0, bot_y - self.px(6), x1, bot_y), fill=accent)
            d.rectangle((half, top_y, half + div_w - 1, bot_y), fill=self.theme["bronze"])

        return im

    def render_footer(
        self,
        caption: str,
        shot_idx: int,
        total_shots: int,
        progress: float,
    ) -> Any:
        h = self.footer_height()
        im, d = self.plate(self.W, h)
        d.rectangle((0, 0, self.W - 1, self.px(3)), fill=self.theme["bronze"])

        if caption:
            max_w = self.W * 0.84
            lines = self.balance_caption(d, caption, 70, max_w)
            if len(lines) == 1:
                self.draw_text(
                    d,
                    self.W / 2.0,
                    self.px(134),
                    lines[0],
                    size_4k=70,
                    role="sans",
                    color=self.theme["ink"],
                    anchor="mm",
                    max_width=max_w,
                )
            else:
                self.draw_text(
                    d,
                    self.W / 2.0,
                    self.px(92),
                    lines[0],
                    size_4k=66,
                    role="sans",
                    color=self.theme["ink"],
                    anchor="mm",
                    max_width=max_w,
                )
                self.draw_text(
                    d,
                    self.W / 2.0,
                    self.px(174),
                    lines[1],
                    size_4k=66,
                    role="sans",
                    color=self.theme["ink"],
                    anchor="mm",
                    max_width=max_w,
                )

        style = self.theme.get("progress_style", "bar")
        bar_h = self.px(12)
        bar_y = h - bar_h
        if style == "pills" and 2 <= total_shots <= 16:
            gap = self.px(24)
            total_w = self.W * 0.44
            pill_w = (total_w - gap * (total_shots - 1)) / total_shots
            start_x = (self.W - total_w) / 2.0
            py = h - self.px(32)
            for k in range(total_shots):
                x0 = start_x + k * (pill_w + gap)
                fill = (
                    self.theme["gold"]
                    if k == shot_idx
                    else (self.theme["mint"] if k < shot_idx else self.theme["track"])
                )
                d.rounded_rectangle(
                    (x0, py, x0 + pill_w, py + self.px(12)),
                    radius=self.px(6),
                    fill=fill,
                )
        else:
            d.rectangle((0, bar_y, self.W - 1, h - 1), fill=self.theme["track"])
            fill_w = max(self.px(4), int(round(self.W * max(0.0, min(1.0, progress)))))
            d.rectangle((0, bar_y, fill_w - 1, h - 1), fill=self.theme["gold"])
        return im

    def extract_still(
        self,
        src: Path,
        time_sec: float = 0.0,
        crop: list[float] | None = None,
    ) -> Any:
        from PIL import Image

        if _is_video(src):
            probe = json.loads(
                subprocess.check_output(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-select_streams",
                        "v:0",
                        "-show_entries",
                        "stream=width,height",
                        "-of",
                        "json",
                        str(src),
                    ]
                )
            )
            sw = int(probe["streams"][0]["width"])
            sh = int(probe["streams"][0]["height"])
            raw = subprocess.check_output(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-ss",
                    f"{time_sec:.3f}",
                    "-i",
                    str(src),
                    "-frames:v",
                    "1",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-",
                ]
            )
            im = Image.frombytes("RGB", (sw, sh), raw)
        else:
            im = Image.open(src).convert("RGB")

        if crop and len(crop) == 4:
            cx, cy, cw, ch = _resolve_crop_pixels(im.width, im.height, crop)
            im = im.crop((cx, cy, cx + cw, cy + ch))
        return im

    def fit_image(self, im: Any, w: int, h: int, mode: str = "cover", bg: str | None = None) -> Any:
        from PIL import Image

        if mode == "contain":
            canvas = Image.new("RGB", (w, h), bg or self.theme["bg"])
            scale = min(w / im.width, h / im.height)
            nw = max(1, int(round(im.width * scale)))
            nh = max(1, int(round(im.height * scale)))
            resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
            canvas.paste(resized, ((w - nw) // 2, (h - nh) // 2))
            return canvas

        # Cover crop
        scale = max(w / im.width, h / im.height)
        nw = max(w, int(round(im.width * scale)))
        nh = max(h, int(round(im.height * scale)))
        resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
        left = (nw - w) // 2
        top = (nh - h) // 2
        return resized.crop((left, top, left + w, top + h))

    def draw_callouts(self, im: Any, callouts: list[dict[str, Any]]) -> Any:
        from PIL import ImageDraw

        out = im.copy()
        d = ImageDraw.Draw(out)
        w, h = out.size
        for item in callouts:
            cx = int(round(float(item["x"]) * w))
            cy = int(round(float(item["y"]) * h))
            r = int(round(float(item.get("radius", 0.055)) * min(w, h)))
            label = str(item.get("label") or "").strip()

            # High-contrast double ring (navy shadow + warm gold)
            for col, width_4k in ((self.theme["bg"], 18), (self.theme["gold"], 9)):
                wd = self.px(width_4k)
                d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=wd)

            if label:
                default_lx = min(0.84, max(0.16, float(item["x"]) + (0.18 if float(item["x"]) < 0.65 else -0.18)))
                default_ly = max(0.12, float(item["y"]) - 0.16)
                lx = int(round(float(item.get("label_x", default_lx)) * w))
                ly = int(round(float(item.get("label_y", default_ly)) * h))
                angle = math.atan2(ly - cy, lx - cx)
                sx = int(round(cx + math.cos(angle) * r))
                sy = int(round(cy + math.sin(angle) * r))
                for col, width_4k in ((self.theme["bg"], 16), (self.theme["gold"], 8)):
                    d.line([(sx, sy), (lx, ly)], fill=col, width=self.px(width_4k))

                fnt = self.font(68, "serif")
                tw = float(d.textlength(label, font=fnt))
                pad_x = self.px(52)
                box_h = self.px(126)
                bx0 = max(self.px(24), min(w - int(tw + 2 * pad_x) - self.px(24), int(lx - tw / 2 - pad_x)))
                by0 = max(self.px(24), min(h - box_h - self.px(24), int(ly - box_h / 2)))
                bx1 = bx0 + int(tw + 2 * pad_x)
                by1 = by0 + box_h
                d.rounded_rectangle(
                    (bx0, by0, bx1, by1),
                    radius=self.px(18),
                    fill=self.theme["bg"],
                    outline=self.theme["gold"],
                    width=self.px(4),
                )
                self.draw_text(
                    d,
                    (bx0 + bx1) / 2.0,
                    (by0 + by1) / 2.0,
                    label,
                    size_4k=68,
                    role="serif",
                    color=self.theme["ivory"],
                    anchor="mm",
                )
        return out

    def render_title_stage(self, sb: dict[str, Any], shot: dict[str, Any], base_dir: Path) -> Any:
        from PIL import Image, ImageDraw, ImageEnhance

        stage_h = self.H - self.footer_height()
        im, d = self.plate(self.W, stage_h)
        eyebrow = str(shot.get("eyebrow") or sb.get("project") or "FIELD STUDY")
        heading = str(shot.get("heading") or sb.get("title") or "")
        subtitle = str(shot.get("subtitle") or sb.get("subtitle") or "")

        strip = shot.get("strip")
        media = shot.get("media")

        if isinstance(strip, list) and strip:
            # Multi-panel preview strip (Waystage opening/closing style)
            self.draw_eyebrow(d, self.W / 2.0, self.px(108), eyebrow, size_4k=46, anchor="mm")
            self.draw_text(
                d,
                self.W / 2.0,
                self.px(278),
                heading,
                size_4k=144,
                role="serif",
                color=self.theme["ivory"],
                anchor="mm",
                max_width=self.W * 0.9,
            )
            rule_y = self.px(420)
            d.rectangle((0, rule_y, self.W - 1, rule_y + self.px(4) - 1), fill=self.theme["gold"])

            n = len(strip)
            gap = self.px(12)
            col_w = (self.W - gap * (n - 1)) // n
            img_y = rule_y + self.px(10)
            img_h = stage_h - img_y - self.px(270)
            for j, item in enumerate(strip):
                x0 = j * (col_w + gap)
                src = resolve_asset_path(base_dir, str(item["src"]))
                still = self.extract_still(src, float(item.get("time", 0.0)), item.get("crop"))
                fitted = self.fit_image(still, col_w, img_h, mode=str(item.get("fit", "cover")))
                im.paste(fitted, (x0, img_y))
                cx = x0 + col_w / 2.0
                if item.get("label"):
                    self.draw_eyebrow(
                        d, cx, img_y + img_h + self.px(78), str(item["label"]), size_4k=40, anchor="mm", max_width=col_w - self.px(32)
                    )
                if item.get("caption"):
                    self.draw_text(
                        d,
                        cx,
                        img_y + img_h + self.px(164),
                        str(item["caption"]),
                        size_4k=58,
                        role="serif",
                        color=self.theme["ivory"],
                        anchor="mm",
                        max_width=col_w - self.px(36),
                    )
            return im

        if isinstance(media, dict) and media.get("src"):
            # Moody desaturated hero background (Armyswarm cover card style)
            src = resolve_asset_path(base_dir, str(media["src"]))
            bg_img = self.extract_still(src, float(media.get("time", 0.0)), media.get("crop"))
            bg_img = self.fit_image(bg_img, self.W, stage_h, mode="cover")
            bg_img = ImageEnhance.Color(bg_img).enhance(0.18)
            bg_img = ImageEnhance.Brightness(bg_img).enhance(0.42)
            # Soft charcoal tint overlay for guaranteed serif contrast
            tint = Image.new("RGB", (self.W, stage_h), self.theme["bg"])
            im = Image.blend(bg_img, tint, 0.40)
            d = ImageDraw.Draw(im)

        center_y = stage_h * 0.48
        self.draw_eyebrow(
            d, self.W / 2.0, center_y - self.px(180), eyebrow, size_4k=48, anchor="mm", max_width=self.W * 0.85
        )
        self.draw_text(
            d,
            self.W / 2.0,
            center_y,
            heading,
            size_4k=210,
            role="serif",
            color=self.theme["ivory"],
            anchor="mm",
            max_width=self.W * 0.86,
        )
        if subtitle:
            self.draw_text(
                d,
                self.W / 2.0,
                center_y + self.px(178),
                subtitle,
                size_4k=78,
                role="serif",
                color=self.theme["ink"],
                anchor="mm",
                max_width=self.W * 0.82,
            )
        return im

    def render_closing_stage(self, sb: dict[str, Any], shot: dict[str, Any], base_dir: Path) -> Any:
        if isinstance(shot.get("strip"), list) and shot["strip"]:
            return self.render_title_stage(sb, shot, base_dir)

        stage_h = self.H - self.footer_height()
        im, d = self.plate(self.W, stage_h)
        eyebrow = str(shot.get("eyebrow") or f"{sb.get('project', 'FIELD STUDY')}   /   SUMMARY")
        heading = str(shot.get("heading") or "Next steps")
        prompt = str(shot.get("prompt") or shot.get("subtitle") or "")
        takeaways = shot.get("takeaways") or []

        self.draw_eyebrow(d, self.W / 2.0, self.px(130), eyebrow, size_4k=46, anchor="mm")
        self.draw_text(
            d,
            self.W / 2.0,
            self.px(290),
            heading,
            size_4k=142,
            role="serif",
            color=self.theme["ivory"],
            anchor="mm",
            max_width=self.W * 0.88,
        )
        rule_y = self.px(420)
        d.rectangle((self.px(180), rule_y, self.W - self.px(180), rule_y + self.px(4)), fill=self.theme["gold"])

        if takeaways:
            n = len(takeaways)
            margin = self.px(140)
            gap = self.px(56)
            card_w = (self.W - 2 * margin - gap * (n - 1)) // n
            card_y = self.px(520)
            card_h = self.px(880)
            for j, card in enumerate(takeaways):
                x0 = margin + j * (card_w + gap)
                d.rounded_rectangle(
                    (x0, card_y, x0 + card_w, card_y + card_h),
                    radius=self.px(16),
                    fill=self.theme["panel"],
                    outline=self.theme["bronze"],
                    width=self.px(3),
                )
                d.rectangle((x0, card_y, x0 + card_w, card_y + self.px(8)), fill=self.theme["gold"])
                inner_x = x0 + self.px(56)
                inner_w = card_w - self.px(112)
                if card.get("eyebrow"):
                    self.draw_eyebrow(d, inner_x, card_y + self.px(92), str(card["eyebrow"]), size_4k=38, anchor="lm", max_width=inner_w)
                if card.get("heading"):
                    self.draw_text(
                        d,
                        inner_x,
                        card_y + self.px(195),
                        str(card["heading"]),
                        size_4k=72,
                        role="serif",
                        color=self.theme["ivory"],
                        anchor="lm",
                        max_width=inner_w,
                    )
                if card.get("body"):
                    lines = self.wrap_lines(d, str(card["body"]), 56, "sans", inner_w, max_lines=6)
                    for ln_idx, ln in enumerate(lines):
                        self.draw_text(
                            d,
                            inner_x,
                            card_y + self.px(340) + ln_idx * self.px(78),
                            ln,
                            size_4k=56,
                            role="sans",
                            color=self.theme["muted"],
                            anchor="lm",
                            max_width=inner_w,
                        )
        if prompt:
            self.draw_text(
                d,
                self.W / 2.0,
                stage_h - self.px(210),
                prompt,
                size_4k=78,
                role="serif_italic",
                color=self.theme["ivory"],
                anchor="mm",
                max_width=self.W * 0.84,
            )
        return im

    def render_aside_panel(self, shot: dict[str, Any], base_dir: Path, panel_w: int, stage_h: int) -> Any:
        im, d = self.plate(panel_w, stage_h, self.theme["panel"])
        aside = shot["aside"]
        d.rectangle((0, 0, self.px(5) - 1, stage_h - 1), fill=self.theme["gold"])

        if aside.get("mode") == "detail" and isinstance(aside.get("inset"), dict):
            inset = aside["inset"]
            inset_h = int(round(stage_h * 0.45))
            if inset.get("src"):
                src = resolve_asset_path(base_dir, str(inset["src"]))
                still = self.extract_still(src, float(inset.get("time", 0.0)), inset.get("crop"))
                fitted = self.fit_image(still, panel_w - self.px(5), inset_h, mode="cover")
                im.paste(fitted, (self.px(5), 0))
            d.rectangle((0, inset_h, panel_w - 1, inset_h + self.px(4)), fill=self.theme["gold"])
            pad = self.px(88)
            inner_w = panel_w - 2 * pad
            y = inset_h + self.px(110)
            if inset.get("eyebrow"):
                self.draw_eyebrow(d, pad, y, str(inset["eyebrow"]), size_4k=38, anchor="lm", max_width=inner_w)
                y += self.px(130)
            if inset.get("heading"):
                self.draw_text(
                    d, pad, y, str(inset["heading"]), size_4k=84, role="serif", color=self.theme["ivory"], anchor="lm", max_width=inner_w
                )
                y += self.px(150)
            if inset.get("body"):
                for ln in self.wrap_lines(d, str(inset["body"]), 62, "sans", inner_w, max_lines=5):
                    self.draw_text(d, pad, y, ln, size_4k=62, role="sans", color=self.theme["muted"], anchor="lm", max_width=inner_w)
                    y += self.px(84)
            return im

        sections = aside.get("sections") or []
        pad = self.px(88)
        inner_w = panel_w - 2 * pad
        if not sections:
            return im
        slot_h = stage_h // max(1, len(sections))
        for idx, sec in enumerate(sections):
            top = idx * slot_h
            if idx > 0:
                d.rectangle((pad, top, panel_w - pad, top + self.px(3)), fill=self.theme["bronze"])
            y = top + self.px(130)
            if sec.get("eyebrow"):
                self.draw_eyebrow(d, pad, y, str(sec["eyebrow"]), size_4k=40, anchor="lm", max_width=inner_w)
                y += self.px(135)
            body = str(sec.get("body") or "")
            for ln in self.wrap_lines(d, body, 64, "serif", inner_w, max_lines=5):
                self.draw_text(d, pad, y, ln, size_4k=64, role="serif", color=self.theme["ivory"], anchor="lm", max_width=inner_w)
                y += self.px(88)
        return im

    def render_metrics_stage(self, shot: dict[str, Any], base_dir: Path) -> Any:
        stage_h = self.stage_height(shot)
        im, d = self.plate(self.W, stage_h)
        cards = shot.get("cards") or []
        panels = shot.get("panels") or []

        y_cursor = self.px(90)
        headline = shot.get("headline_stat")
        if headline:
            self.draw_text(
                d,
                self.W / 2.0,
                y_cursor + self.px(65),
                str(headline),
                size_4k=132,
                role="serif_bold",
                color=self.theme["gold"],
                anchor="mm",
                max_width=self.W * 0.88,
            )
            y_cursor += self.px(195)

        if cards:
            n = len(cards)
            margin = self.px(124)
            gap = self.px(48)
            card_w = (self.W - 2 * margin - gap * (n - 1)) // n
            card_h = self.px(520) if panels else (stage_h - y_cursor - self.px(110))
            for j, card in enumerate(cards):
                x0 = margin + j * (card_w + gap)
                accent = card.get("accent") or (self.theme["gold"] if j % 2 == 0 else self.theme["mint"])
                d.rounded_rectangle(
                    (x0, y_cursor, x0 + card_w, y_cursor + card_h),
                    radius=self.px(14),
                    fill=self.theme["panel"],
                    outline=self.theme["bronze"],
                    width=self.px(3),
                )
                d.rectangle((x0, y_cursor, x0 + card_w, y_cursor + self.px(8)), fill=accent)
                ix = x0 + self.px(52)
                iw = card_w - self.px(104)
                if card.get("eyebrow"):
                    self.draw_eyebrow(d, ix, y_cursor + self.px(78), str(card["eyebrow"]), size_4k=38, anchor="lm", max_width=iw)
                if card.get("value"):
                    self.draw_text(
                        d, ix, y_cursor + self.px(210), str(card["value"]), size_4k=116, role="serif_bold", color=self.theme["ivory"], anchor="lm", max_width=iw
                    )
                if card.get("delta"):
                    self.draw_text(
                        d, ix, y_cursor + self.px(320), str(card["delta"]), size_4k=56, role="sans_semibold", color=accent, anchor="lm", max_width=iw
                    )
                if card.get("detail"):
                    det_y = y_cursor + (self.px(395) if card.get("delta") else self.px(320))
                    for ln in self.wrap_lines(d, str(card["detail"]), 50, "sans", iw, max_lines=4):
                        self.draw_text(d, ix, det_y, ln, size_4k=50, role="sans", color=self.theme["muted"], anchor="lm", max_width=iw)
                        det_y += self.px(66)
            y_cursor += card_h + self.px(54)

        if panels:
            n = len(panels)
            margin = self.px(124)
            gap = self.px(44)
            pw = (self.W - 2 * margin - gap * (n - 1)) // n
            ph = max(self.px(220), stage_h - y_cursor - self.px(130))
            for j, panel in enumerate(panels):
                x0 = margin + j * (pw + gap)
                src = resolve_asset_path(base_dir, str(panel["src"]))
                still = self.extract_still(src, float(panel.get("time", 0.0)), panel.get("crop"))
                fitted = self.fit_image(still, pw, ph, mode=str(panel.get("fit", "contain")))
                im.paste(fitted, (x0, y_cursor))
                if panel.get("caption"):
                    self.draw_text(
                        d,
                        x0 + pw / 2.0,
                        y_cursor + ph + self.px(56),
                        str(panel["caption"]),
                        size_4k=48,
                        role="sans",
                        color=self.theme["muted"],
                        anchor="mm",
                        max_width=pw - self.px(24),
                    )
        return im

    def render_floating_badge(self, text: str) -> Any:
        """Dark charcoal floating A/B badge like Armyswarm."""
        from PIL import Image, ImageDraw

        w, h = self.px(210), self.px(164)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, w - 1, h - 1), fill=(18, 25, 31, 228), outline=self.theme["bronze"], width=self.px(3))
        fnt = self.font(92, "serif")
        tw = float(d.textlength(text, font=fnt))
        d.text(((w - tw) / 2.0, h / 2.0), text, font=fnt, fill=self.theme["ivory"], anchor="lm")
        return im

    def render_caption_strip(self, panels: list[dict[str, Any]], gap_px: int) -> Any:
        h = self.px(110)
        im, d = self.plate(self.W, h)
        n = len(panels)
        col_w = (self.W - gap_px * (n - 1)) // n
        for j, panel in enumerate(panels):
            cap = str(panel.get("caption") or panel.get("label") or "").strip()
            if cap:
                cx = j * (col_w + gap_px) + col_w / 2.0
                self.draw_text(
                    d,
                    cx,
                    h / 2.0,
                    cap,
                    size_4k=52,
                    role="sans",
                    color=self.theme["muted"],
                    anchor="mm",
                    max_width=col_w - self.px(48),
                )
        return im


def _resolve_crop_pixels(sw: int, sh: int, crop: list[float]) -> tuple[int, int, int, int]:
    cx, cy, cw, ch = [float(v) for v in crop]
    if 0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0 and 0.0 < cw <= 1.0 and 0.0 < ch <= 1.0:
        x = int(round(cx * sw))
        y = int(round(cy * sh))
        w = max(2, int(round(cw * sw)))
        h = max(2, int(round(ch * sh)))
    else:
        x, y, w, h = int(round(cx)), int(round(cy)), int(round(cw)), int(round(ch))
    x = max(0, min(x, sw - 2))
    y = max(0, min(y, sh - 2))
    w = max(2, min(w, sw - x))
    h = max(2, min(h, sh - y))
    return x, y, w, h


def _ffmpeg_media_filter(
    src: Path,
    target_w: int,
    target_h: int,
    fps: int,
    frames: int,
    media_cfg: dict[str, Any],
    bg_hex: str,
) -> tuple[list[str], str]:
    """Build FFmpeg input args + filter chain for a video or still panel."""
    fit = str(media_cfg.get("fit", "cover"))
    crop = media_cfg.get("crop")
    bg_ff = "0x" + bg_hex.lstrip("#")
    chain: list[str] = []

    if _is_video(src):
        in_args = ["-threads", "3"]
        start = float(media_cfg.get("start", 0.0))
        if start > 0:
            in_args.extend(["-ss", f"{start:.3f}"])
        if media_cfg.get("loop"):
            in_args.extend(["-stream_loop", "-1"])
        in_args.extend(["-i", str(src)])

        speed = float(media_cfg.get("speed", 1.0))
        if speed > 0 and abs(speed - 1.0) > 1e-4:
            chain.append(f"setpts=PTS*{1.0 / speed:.5f}")
        if crop and len(crop) == 4:
            probe = json.loads(
                subprocess.check_output(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-select_streams",
                        "v:0",
                        "-show_entries",
                        "stream=width,height",
                        "-of",
                        "json",
                        str(src),
                    ]
                )
            )
            sw = int(probe["streams"][0]["width"])
            sh = int(probe["streams"][0]["height"])
            cx, cy, cw, ch = _resolve_crop_pixels(sw, sh, crop)
            chain.append(f"crop={cw}:{ch}:{cx}:{cy}")
        if fit == "contain":
            chain.append(
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=bicubic"
            )
            chain.append(
                f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color={bg_ff}"
            )
        else:
            chain.append(
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase:flags=bicubic"
            )
            chain.append(f"crop={target_w}:{target_h}")
        chain.append(f"fps={fps}")
        # Clone last frame so slightly shorter clips freeze cleanly instead of truncating.
        dur_pad = max(1.0, frames / fps)
        chain.append(f"tpad=stop_mode=clone:stop_duration={dur_pad:.2f}")
        chain.append("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1")
        return in_args, ",".join(chain)

    # Still image input (optional subtle ken_burns zoom)
    in_args = ["-framerate", str(fps), "-i", str(src)]
    kb = media_cfg.get("ken_burns")
    if kb:
        z0 = float(kb.get("zoom_from", 1.0)) if isinstance(kb, dict) else 1.0
        z1 = float(kb.get("zoom_to", 1.05)) if isinstance(kb, dict) else 1.05
        # Scale up first so zoompan stays sharp without jitter.
        if fit == "contain":
            chain.append(
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=lanczos"
            )
            chain.append(
                f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color={bg_ff}"
            )
        else:
            chain.append(
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase:flags=lanczos"
            )
            chain.append(f"crop={target_w}:{target_h}")
        dz = (z1 - z0) / max(1, frames - 1)
        chain.append(
            f"zoompan=z='{z0:.4f}+{dz:.6f}*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={frames}:s={target_w}x{target_h}:fps={fps}"
        )
        chain.append("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1")
        return in_args, ",".join(chain)

    if crop and len(crop) == 4:
        from PIL import Image

        with Image.open(src) as im:
            cx, cy, cw, ch = _resolve_crop_pixels(im.width, im.height, crop)
        chain.append(f"crop={cw}:{ch}:{cx}:{cy}")
    if fit == "contain":
        chain.append(
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=lanczos"
        )
        chain.append(
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color={bg_ff}"
        )
    else:
        chain.append(
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase:flags=lanczos"
        )
        chain.append(f"crop={target_w}:{target_h}")
    chain.append(
        f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,loop=loop=-1:size=1:start=0,"
        f"setpts=N/({fps}*TB),setsar=1"
    )
    return in_args, ",".join(chain)


def _render_single_shot(
    studio: PlateStudio,
    sb: dict[str, Any],
    base_dir: Path,
    work_dir: Path,
    entry: dict[str, Any],
    total_frames: int,
    total_shots: int,
    force: bool,
) -> None:
    idx = int(entry["index"])
    shot = sb["shots"][idx]
    fps = int(sb["fps"])
    frames = int(entry["frames"])
    layout = shot["layout"]

    art_dir = work_dir / "art"
    parts_dir = work_dir / "parts"
    art_dir.mkdir(parents=True, exist_ok=True)
    parts_dir.mkdir(parents=True, exist_ok=True)

    out_mp4 = parts_dir / f"{idx:02d}.mp4"
    if out_mp4.is_file() and not force:
        return

    t0 = time.time()
    progress = (int(entry["start_frame"]) + 0.5 * frames) / max(1, total_frames)
    if idx == total_shots - 1:
        progress = 1.0

    cmd: list[str] = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-filter_complex_threads", "4"]
    graph: list[str] = []
    stream_idx = 0

    def add_input(in_args: list[str], filt: str) -> str:
        nonlocal stream_idx
        cmd.extend(in_args)
        label = f"[v{stream_idx}]"
        graph.append(f"[{stream_idx}:v]{filt}{label}")
        stream_idx += 1
        return label

    def add_plate(im: Any, name: str) -> str:
        p = art_dir / f"{idx:02d}_{name}.png"
        im.save(p, compress_level=1)
        return add_input(
            ["-framerate", str(fps), "-i", str(p)],
            f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
            f"loop=loop=-1:size=1:start=0,setpts=N/({fps}*TB),setsar=1",
        )

    def add_overlay_png(im: Any, name: str) -> str:
        nonlocal stream_idx
        p = art_dir / f"{idx:02d}_{name}.png"
        im.save(p, compress_level=1)
        cmd.extend(["-framerate", str(fps), "-i", str(p)])
        label = f"[ov{stream_idx}]"
        graph.append(f"[{stream_idx}:v]format=rgba,loop=loop=-1:size=1:start=0,setpts=N/({fps}*TB){label}")
        stream_idx += 1
        return label

    foot_lbl = add_plate(
        studio.render_footer(str(entry.get("caption") or ""), idx, total_shots, progress),
        "foot",
    )

    if layout in ("title", "closing"):
        top_im = (
            studio.render_title_stage(sb, shot, base_dir)
            if layout == "title"
            else studio.render_closing_stage(sb, shot, base_dir)
        )
        top_lbl = add_plate(top_im, layout)
        graph.append(f"{top_lbl}{foot_lbl}vstack=inputs=2:shortest=1,setsar=1[result]")
    else:
        head_lbl = add_plate(studio.render_header(sb, shot), "head")
        stage_h = studio.stage_height(shot)

        if layout == "full":
            media = shot["media"]
            src = resolve_asset_path(base_dir, str(media["src"]))
            in_args, filt = _ffmpeg_media_filter(
                src, studio.W, stage_h, fps, frames, media, studio.theme["bg"]
            )
            mid_lbl = add_input(in_args, filt)
            graph.append(f"{head_lbl}{mid_lbl}{foot_lbl}vstack=inputs=3:shortest=1,setsar=1[result]")

        elif layout == "callout":
            media = shot["media"]
            src = resolve_asset_path(base_dir, str(media["src"]))
            still = studio.extract_still(src, float(media.get("time", media.get("start", 0.0))), media.get("crop"))
            fitted = studio.fit_image(still, studio.W, stage_h, mode=str(media.get("fit", "cover")))
            annotated = studio.draw_callouts(fitted, shot["callouts"])
            mid_lbl = add_plate(annotated, "callout")
            graph.append(f"{head_lbl}{mid_lbl}{foot_lbl}vstack=inputs=3:shortest=1,setsar=1[result]")

        elif layout == "metrics":
            mid_lbl = add_plate(studio.render_metrics_stage(shot, base_dir), "metrics")
            graph.append(f"{head_lbl}{mid_lbl}{foot_lbl}vstack=inputs=3:shortest=1,setsar=1[result]")

        elif layout == "aside":
            aside_cfg = shot["aside"]
            panel_w = studio.px(1360 if aside_cfg.get("mode") == "detail" else 1040)
            media_w = studio.W - panel_w
            media = shot["media"]
            src = resolve_asset_path(base_dir, str(media["src"]))
            in_args, filt = _ffmpeg_media_filter(
                src, media_w, stage_h, fps, frames, media, studio.theme["bg"]
            )
            left_lbl = add_input(in_args, filt)
            right_lbl = add_plate(studio.render_aside_panel(shot, base_dir, panel_w, stage_h), "aside")
            graph.append(f"{left_lbl}{right_lbl}hstack=inputs=2:shortest=1[mid]")
            graph.append(f"{head_lbl}[mid]{foot_lbl}vstack=inputs=3:shortest=1,setsar=1[result]")

        elif layout in ("split", "trio"):
            panels = shot["panels"]
            n = len(panels)
            has_captions = any(p.get("caption") for p in panels) or (
                any(p.get("label") for p in panels)
                and not (layout == "split" and shot.get("header_style", "badge") == "bar")
            )
            cap_h = studio.px(110) if has_captions else 0
            media_h = stage_h - cap_h
            div_w = studio.px(8 if layout == "split" else 20)
            col_w = (studio.W - div_w * (n - 1)) // n
            rem_w = studio.W - (col_w * n + div_w * (n - 1))

            hstack_inputs: list[str] = []
            div_color = studio.theme["bronze"] if layout == "split" else studio.theme["bg"]
            for j, panel in enumerate(panels):
                pw = col_w + (rem_w if j == n - 1 else 0)
                src = resolve_asset_path(base_dir, str(panel["src"]))
                in_args, filt = _ffmpeg_media_filter(
                    src, pw, media_h, fps, frames, panel, studio.theme["bg"]
                )
                p_lbl = add_input(in_args, filt)
                if layout == "split" and shot.get("header_style", "badge") == "badge":
                    badge_txt = str(panel.get("badge") or ("A" if j == 0 else "B"))
                    ov_lbl = add_overlay_png(studio.render_floating_badge(badge_txt), f"badge{j}")
                    out_lbl = f"[pb{j}]"
                    bx = int(round((pw - studio.px(210)) / 2.0))
                    by = studio.px(88)
                    graph.append(f"{p_lbl}{ov_lbl}overlay={bx}:{by}:shortest=1,format=yuv420p{out_lbl}")
                    p_lbl = out_lbl
                hstack_inputs.append(p_lbl)
                if j < n - 1:
                    div_lbl = add_plate(studio.plate(div_w, media_h, div_color)[0], f"div{j}")
                    hstack_inputs.append(div_lbl)

            graph.append(f"{''.join(hstack_inputs)}hstack=inputs={len(hstack_inputs)}:shortest=1[row]")
            if has_captions:
                cap_lbl = add_plate(studio.render_caption_strip(panels, div_w), "caps")
                graph.append(f"{head_lbl}[row]{cap_lbl}{foot_lbl}vstack=inputs=4:shortest=1,setsar=1[result]")
            else:
                graph.append(f"{head_lbl}[row]{foot_lbl}vstack=inputs=3:shortest=1,setsar=1[result]")

    tmp_mp4 = out_mp4.with_suffix(".tmp.mp4")
    cmd.extend(
        [
            "-filter_complex",
            ";".join(graph),
            "-map",
            "[result]",
            "-frames:v",
            str(frames),
            "-an",
            "-r",
            str(fps),
            "-color_primaries",
            "bt709",
            "-colorspace",
            "bt709",
            "-color_trc",
            "bt709",
            "-color_range",
            "tv",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "6",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-g",
            str(fps * 2),
            "-video_track_timescale",
            "90000",
            "-f",
            "mp4",
            str(tmp_mp4),
        ]
    )
    subprocess.run(cmd, check=True)
    actual_frames = int(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=nb_frames",
                "-of",
                "csv=p=0",
                str(tmp_mp4),
            ]
        ).strip()
    )
    if actual_frames != frames:
        raise RuntimeError(f"Shot {idx:02d} frame count mismatch: got {actual_frames}, expected {frames}")
    tmp_mp4.replace(out_mp4)
    print(f"Rendered shot {idx:02d} ({layout}, {frames}f) in {time.time() - t0:.1f}s", flush=True)


def _build_chapters(sb: dict[str, Any], timeline: list[dict[str, Any]]) -> list[dict[str, Any]]:
    chapters: list[dict[str, Any]] = []
    last_title: str | None = None
    for idx, entry in enumerate(timeline):
        shot = sb["shots"][idx]
        chap = shot.get("chapter")
        if chap and chap != last_title:
            chapters.append({"title": str(chap), "start_sec": float(entry["start_sec"]), "shot_idx": idx})
            last_title = str(chap)
        elif idx == 0 and not chap:
            title = str(shot.get("heading") or sb.get("title") or "Opening")
            chapters.append({"title": title, "start_sec": 0.0, "shot_idx": 0})
            last_title = title

    total_sec = sum(float(e["duration_sec"]) for e in timeline)
    for k, chap in enumerate(chapters):
        chap["end_sec"] = chapters[k + 1]["start_sec"] if k + 1 < len(chapters) else total_sec
    return chapters


def _fmt_mmss(sec: float) -> str:
    total = max(0, int(round(sec)))
    return f"{total // 60}:{total % 60:02d}"


def _write_viewing_notes(
    sb: dict[str, Any],
    timeline: list[dict[str, Any]],
    chapters: list[dict[str, Any]],
    out_path: Path,
) -> None:
    lines_md: list[str] = [
        f"# {sb['title']}",
        "",
        f"{sb['project']} · Intent: `{sb['intent']}` · {len(timeline)} shots · "
        f"{_fmt_mmss(sum(e['duration_sec'] for e in timeline))}",
        "",
    ]
    if sb.get("subtitle"):
        lines_md.extend([sb["subtitle"], ""])

    chap_starts = {c["shot_idx"]: c for c in chapters}
    for idx, entry in enumerate(timeline):
        shot = sb["shots"][idx]
        if idx in chap_starts:
            c = chap_starts[idx]
            lines_md.append(f"## {_fmt_mmss(c['start_sec'])} · {c['title']}")
            lines_md.append("")
        heading = shot.get("heading") or shot.get("eyebrow") or entry["id"]
        caption = entry.get("caption") or "(visual beat)"
        lines_md.append(f"- **{_fmt_mmss(entry['start_sec'])} · {heading}** — {caption}")
    lines_md.append("")
    if sb.get("production_notes"):
        lines_md.extend(["## Production notes", "", str(sb["production_notes"]), ""])
    out_path.write_text("\n".join(lines_md), encoding="utf-8")


def cmd_render(args: argparse.Namespace) -> int:
    ensure_media_runtime(need_tts=False)

    manifest_path = Path(args.manifest).resolve()
    sb, base_dir = load_storyboard(manifest_path)
    work_dir = resolve_work_dir(manifest_path, args.work_dir)
    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else manifest_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    timeline = load_timeline(work_dir)

    master_key = args.resolution or sb["output"].get("master", "4k")
    share_key = None if args.no_share else (args.share if args.share is not None else sb["output"].get("share", "720p"))
    if share_key in ("none", "", master_key):
        share_key = None

    width, height = VALID_RESOLUTIONS[master_key]
    font_dir = resolve_asset_path(base_dir, sb["theme"]["font_dir"]) if sb["theme"].get("font_dir") else None
    fonts = _detect_fonts(font_dir)
    studio = PlateStudio(width, height, sb["theme"], fonts)

    total_frames = sum(int(e["frames"]) for e in timeline)
    total_shots = len(timeline)

    workers = max(1, min(args.workers, total_shots))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(
                _render_single_shot,
                studio,
                sb,
                base_dir,
                work_dir,
                entry,
                total_frames,
                total_shots,
                bool(args.force),
            )
            for entry in timeline
        ]
        for fut in futures:
            fut.result()

    # Build FFmetadata chapters + concat list
    chapters = _build_chapters(sb, timeline)
    meta_lines = [
        ";FFMETADATA1",
        f"title={sb['project']} - {sb['title']}",
        f"artist={sb['project']}",
    ]
    if sb.get("production_notes"):
        meta_lines.append(f"comment={str(sb['production_notes']).splitlines()[0]}")
    for chap in chapters:
        meta_lines.extend(
            [
                "[CHAPTER]",
                "TIMEBASE=1/1000",
                f"START={int(round(chap['start_sec'] * 1000))}",
                f"END={int(round(chap['end_sec'] * 1000))}",
                f"title={chap['title']}",
            ]
        )
    chapters_path = work_dir / "chapters.ffmeta"
    chapters_path.write_text("\n".join(meta_lines) + "\n", encoding="utf-8")

    clips_path = work_dir / "clips.txt"
    clips_path.write_text(
        "".join(
            f"file 'parts/{e['index']:02d}.mp4'\nduration {e['duration_sec']:.6f}\n"
            for e in timeline
        ),
        encoding="utf-8",
    )

    mix_wav = work_dir / "mix.wav"
    if not mix_wav.is_file():
        raise SystemExit(f"Missing {mix_wav}. Run `audio` before `render`.")

    slug = sb["slug"]
    master_label = master_key.upper() if master_key == "4k" else master_key
    master_mp4 = out_dir / f"{slug}-{master_label}.mp4"
    tmp_master = work_dir / f"exporting-{master_label}.mp4"

    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "warning",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(clips_path),
            "-i",
            str(mix_wav),
            "-i",
            str(chapters_path),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-map_chapters",
            "2",
            "-map_metadata",
            "2",
            "-metadata:s:a:0",
            "language=eng",
            "-c:v",
            "copy",
            "-af",
            "volume=-1dB,aresample=48000",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-movflags",
            "+faststart",
            str(tmp_master),
        ],
        check=True,
    )
    tmp_master.replace(master_mp4)
    print(f"Master rendered: {master_mp4} ({master_mp4.stat().st_size / 1_048_576:.2f} MiB)", flush=True)

    outputs: dict[str, str] = {"master": str(master_mp4)}
    if share_key:
        sw, sh = VALID_RESOLUTIONS[share_key]
        share_mp4 = out_dir / f"{slug}-{share_key}.mp4"
        tmp_share = work_dir / f"exporting-{share_key}.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "warning",
                "-y",
                "-i",
                str(master_mp4),
                "-map",
                "0:v",
                "-map",
                "0:a",
                "-map_chapters",
                "0",
                "-map_metadata",
                "0",
                "-vf",
                f"scale={sw}:{sh}:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt709",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-colorspace",
                "bt709",
                "-color_primaries",
                "bt709",
                "-color_trc",
                "bt709",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(tmp_share),
            ],
            check=True,
        )
        tmp_share.replace(share_mp4)
        outputs["share"] = str(share_mp4)
        print(f"Share copy rendered: {share_mp4} ({share_mp4.stat().st_size / 1_048_576:.2f} MiB)", flush=True)

    # Copy SRT + write Viewing Notes beside the output video
    srt_dst = out_dir / f"{slug}.srt"
    shutil.copy2(work_dir / "captions.srt", srt_dst)
    notes_dst = out_dir / f"{slug}-viewing-notes.md"
    _write_viewing_notes(sb, timeline, chapters, notes_dst)
    outputs["srt"] = str(srt_dst)
    outputs["notes"] = str(notes_dst)
    outputs["master_resolution"] = master_key
    outputs["share_resolution"] = share_key or ""
    (work_dir / "outputs.json").write_text(json.dumps(outputs, indent=2) + "\n", encoding="utf-8")
    return 0


# ---------------------------------------------------------------------------
# Stage 4: Verification & QC contact sheet
# ---------------------------------------------------------------------------


def cmd_verify(args: argparse.Namespace) -> int:
    ensure_media_runtime(need_tts=False)
    from PIL import Image, ImageDraw

    manifest_path = Path(args.manifest).resolve()
    sb, _ = load_storyboard(manifest_path)
    work_dir = resolve_work_dir(manifest_path, args.work_dir)
    timeline = load_timeline(work_dir)
    outputs_file = work_dir / "outputs.json"
    if not outputs_file.is_file():
        raise SystemExit(f"Missing {outputs_file}. Run `render` before `verify`.")
    outputs = json.loads(outputs_file.read_text(encoding="utf-8"))

    fps = int(sb["fps"])
    expected_frames = sum(int(e["frames"]) for e in timeline)
    expected_dur = expected_frames / fps
    chapters = _build_chapters(sb, timeline)

    master_path = Path(outputs["master"])
    master_key = outputs.get("master_resolution", sb["output"].get("master", "4k"))
    exp_w, exp_h = VALID_RESOLUTIONS[master_key]

    info = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_chapters",
                "-show_format",
                "-of",
                "json",
                str(master_path),
            ]
        )
    )
    v_streams = [s for s in info["streams"] if s["codec_type"] == "video"]
    a_streams = [s for s in info["streams"] if s["codec_type"] == "audio"]
    if not v_streams or not a_streams:
        raise SystemExit("Master MP4 is missing a video or audio stream.")

    vs, as_ = v_streams[0], a_streams[0]
    checks = {
        "master": str(master_path),
        "width": int(vs["width"]),
        "height": int(vs["height"]),
        "nb_frames": int(vs["nb_frames"]),
        "video_duration": float(vs["duration"]),
        "audio_duration": float(as_["duration"]),
        "chapters": len(info.get("chapters", [])),
    }

    failures: list[str] = []
    if (checks["width"], checks["height"]) != (exp_w, exp_h):
        failures.append(f"Resolution mismatch: got {checks['width']}x{checks['height']}, expected {exp_w}x{exp_h}")
    if checks["nb_frames"] != expected_frames:
        failures.append(f"Frame count mismatch: got {checks['nb_frames']}, expected {expected_frames}")
    if abs(checks["video_duration"] - expected_dur) > 0.08:
        failures.append(f"Video duration drift: {checks['video_duration']:.3f}s vs {expected_dur:.3f}s")
    if abs(checks["audio_duration"] - expected_dur) > 0.12:
        failures.append(f"Audio duration drift: {checks['audio_duration']:.3f}s vs {expected_dur:.3f}s")
    if checks["chapters"] != len(chapters):
        failures.append(f"Chapter count mismatch: got {checks['chapters']}, expected {len(chapters)}")

    srt_path = Path(outputs["srt"])
    expected_cues = sum(1 for e in timeline if e.get("caption") and e.get("vo_wav"))
    actual_cues = len([blk for blk in srt_path.read_text(encoding="utf-8").strip().split("\n\n") if blk.strip()])
    if actual_cues != expected_cues:
        failures.append(f"SRT cue mismatch: got {actual_cues}, expected {expected_cues}")

    # Sample the midpoint of every shot from the final MP4 and stitch into QC.jpg
    sample_source = Path(outputs["share"]) if outputs.get("share") and Path(outputs["share"]).is_file() else master_path
    cols = min(4, max(1, len(timeline)))
    rows = math.ceil(len(timeline) / cols)
    tile_w, tile_h, label_h = 480, 270, 22
    cell_h = tile_h + label_h
    sheet = Image.new("RGB", (cols * tile_w, rows * cell_h), sb["theme"]["bg"])
    sheet_draw = ImageDraw.Draw(sheet)

    for idx, entry in enumerate(timeline):
        mid_t = float(entry["start_sec"]) + float(entry["duration_sec"]) * 0.5
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-ss",
                f"{mid_t:.3f}",
                "-i",
                str(sample_source),
                "-frames:v",
                "1",
                "-vf",
                f"scale={tile_w}:{tile_h}:flags=bicubic",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-",
            ]
        )
        tile = Image.frombytes("RGB", (tile_w, tile_h), raw)
        col_x = (idx % cols) * tile_w
        row_y = (idx // cols) * cell_h
        sheet_draw.rectangle((col_x, row_y, col_x + tile_w - 1, row_y + label_h - 1), fill="#0d1318")
        tag = f"#{idx:02d}  {_fmt_mmss(entry['start_sec'])}  {entry['id']}"
        sheet_draw.text((col_x + 8, row_y + 5), tag, fill="#eabe7b")
        sheet.paste(tile, (col_x, row_y + label_h))

    qc_path = Path(outputs["master"]).parent / f"{sb['slug']}-QC.jpg"
    sheet.save(qc_path, quality=92)
    checks["qc_sheet"] = str(qc_path)
    checks["srt_cues"] = actual_cues
    checks["failures"] = failures
    (work_dir / "qc.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")

    if failures:
        for item in failures:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1

    print(
        f"QC PASSED: {checks['width']}x{checks['height']} {checks['nb_frames']}f "
        f"({checks['video_duration']:.2f}s), {checks['chapters']} chapters, "
        f"{actual_cues} captions | sheet: {qc_path}",
        flush=True,
    )
    return 0


# ---------------------------------------------------------------------------
# Environment doctor, bootstrap, validate, and end-to-end build
# ---------------------------------------------------------------------------


def cmd_doctor(args: argparse.Namespace) -> int:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    uv = shutil.which("uv")
    venv_py = default_venv_python()
    models = find_kokoro_models(args.model_dir)
    fonts = _detect_fonts()

    report = {
        "ffmpeg": ffmpeg or "MISSING",
        "ffprobe": ffprobe or "MISSING",
        "uv": uv or "MISSING",
        "current_python_media_ready": _media_deps_available(need_tts=True),
        "cached_venv_python": str(venv_py) if venv_py.is_file() else "MISSING",
        "kokoro_models": [str(p) for p in models] if models else "MISSING",
        "fonts": {k: str(v) for k, v in fonts.items()},
    }
    print(json.dumps(report, indent=2))
    ok = bool(ffmpeg and ffprobe and models and (report["current_python_media_ready"] or venv_py.is_file()))
    return 0 if ok else 1


def cmd_bootstrap(args: argparse.Namespace) -> int:
    root = cache_root()
    root.mkdir(parents=True, exist_ok=True)

    # 1. Cached Python 3.12 venv with kokoro-onnx + media deps
    venv_dir = Path(os.environ.get("FIELD_STUDY_VENV") or (root / "venv")).expanduser()
    venv_py = default_venv_python()
    if not venv_py.is_file() or args.force:
        uv = shutil.which("uv")
        if uv:
            print(f"Creating cached Python 3.12 environment at {venv_dir} ...", flush=True)
            subprocess.run([uv, "venv", "--python", "3.12", str(venv_dir)], check=True)
            subprocess.run(
                [
                    uv,
                    "pip",
                    "install",
                    "--python",
                    str(venv_py),
                    "kokoro-onnx",
                    "onnxruntime",
                    "soundfile",
                    "numpy",
                    "pillow",
                ],
                check=True,
            )
        else:
            print(f"uv not found; creating venv with {sys.executable} ...", flush=True)
            subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
            subprocess.run(
                [
                    str(venv_py),
                    "-m",
                    "pip",
                    "install",
                    "kokoro-onnx",
                    "onnxruntime",
                    "soundfile",
                    "numpy",
                    "pillow",
                ],
                check=True,
            )

    # 2. Kokoro ONNX models (reuse local copy if supplied via --reuse-models-from)
    kokoro_dir = root / "kokoro"
    kokoro_dir.mkdir(parents=True, exist_ok=True)
    if args.reuse_models_from:
        src_dir = Path(args.reuse_models_from).expanduser().resolve()
        for fname in (KOKORO_MODEL_FILE, KOKORO_VOICES_FILE):
            src = src_dir / fname
            dst = kokoro_dir / fname
            if src.is_file() and not dst.exists():
                dst.symlink_to(src)
                print(f"Linked {dst} -> {src}", flush=True)

    for fname in (KOKORO_MODEL_FILE, KOKORO_VOICES_FILE):
        dst = kokoro_dir / fname
        if not dst.is_file() or args.force:
            _download_file(f"{KOKORO_RELEASE_BASE}/{fname}", dst)

    # 3. Optional Source Serif 4 & Source Sans 3 fonts
    if args.with_fonts:
        fonts_dir = root / "fonts"
        fonts_dir.mkdir(parents=True, exist_ok=True)
        for fname, url in FONT_URLS.items():
            dst = fonts_dir / fname
            if not dst.is_file() or args.force:
                try:
                    _download_file(url, dst)
                except Exception as exc:
                    print(f"Warning: could not fetch {fname}: {exc}", file=sys.stderr)

    print("Bootstrap complete.", flush=True)
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    errors = validate_storyboard(Path(args.manifest).resolve(), check_files=not args.skip_asset_check)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    sb, _ = load_storyboard(Path(args.manifest).resolve())
    print(
        f"VALID: {sb['title']!r} (intent={sb['intent']}, {len(sb['shots'])} shots, "
        f"master={sb['output']['master']}, share={sb['output']['share']})"
    )
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    ensure_media_runtime(need_tts=not args.mock_tts)
    for fn in (cmd_voice, cmd_audio, cmd_render, cmd_verify):
        rc = fn(args)
        if rc != 0:
            return rc
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="field_study_studio.py",
        description="Local narrated documentary / field-study video production toolkit.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Check FFmpeg, Kokoro models, Python venv, and fonts.")
    p_doc.add_argument("--model-dir", default=None)
    p_doc.set_defaults(func=cmd_doctor)

    p_boot = sub.add_parser("bootstrap", help="Set up cached Python venv and local Kokoro ONNX models.")
    p_boot.add_argument("--reuse-models-from", default=None, help="Symlink existing kokoro-v1.0.onnx & voices-v1.0.bin from a local folder.")
    p_boot.add_argument("--with-fonts", action="store_true", help="Also download Source Serif 4 & Source Sans 3 (SIL OFL).")
    p_boot.add_argument("--force", action="store_true")
    p_boot.set_defaults(func=cmd_bootstrap)

    p_val = sub.add_parser("validate", help="Validate a storyboard.json manifest.")
    p_val.add_argument("manifest")
    p_val.add_argument("--skip-asset-check", action="store_true")
    p_val.set_defaults(func=cmd_validate)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("manifest")
        p.add_argument("--work-dir", default=None)
        p.add_argument("--force", action="store_true")

    p_vo = sub.add_parser("voice", help="Generate cached local Kokoro narration WAVs.")
    add_common(p_vo)
    p_vo.add_argument("--model-dir", default=None)
    p_vo.add_argument("--speaker", default=None)
    p_vo.add_argument("--mock-tts", action="store_true")
    p_vo.add_argument("--allow-overflow", action="store_true")
    p_vo.add_argument("--skip-asset-check", action="store_true")
    p_vo.set_defaults(func=cmd_voice)

    p_aud = sub.add_parser("audio", help="Mix narration, ducked music bed, ambience, and captions.srt.")
    add_common(p_aud)
    p_aud.add_argument("--music", choices=("procedural", "file", "none"), default=None)
    p_aud.add_argument("--music-file", default=None)
    p_aud.add_argument("--no-music", action="store_true")
    p_aud.set_defaults(func=cmd_audio)

    p_ren = sub.add_parser("render", help="Render editorial plates, compile shots, and export MP4s.")
    add_common(p_ren)
    p_ren.add_argument("--out-dir", default=None)
    p_ren.add_argument("--resolution", choices=tuple(VALID_RESOLUTIONS), default=None)
    p_ren.add_argument("--share", choices=(*VALID_RESOLUTIONS, "none"), default=None)
    p_ren.add_argument("--no-share", action="store_true")
    p_ren.add_argument("--workers", type=int, default=2)
    p_ren.set_defaults(func=cmd_render)

    p_ver = sub.add_parser("verify", help="Verify final MP4 streams/chapters/SRT and build QC.jpg.")
    add_common(p_ver)
    p_ver.set_defaults(func=cmd_verify)

    p_build = sub.add_parser("build", help="Run validate -> voice -> audio -> render -> verify end-to-end.")
    add_common(p_build)
    p_build.add_argument("--out-dir", default=None)
    p_build.add_argument("--model-dir", default=None)
    p_build.add_argument("--speaker", default=None)
    p_build.add_argument("--resolution", choices=tuple(VALID_RESOLUTIONS), default=None)
    p_build.add_argument("--share", choices=(*VALID_RESOLUTIONS, "none"), default=None)
    p_build.add_argument("--no-share", action="store_true")
    p_build.add_argument("--music", choices=("procedural", "file", "none"), default=None)
    p_build.add_argument("--music-file", default=None)
    p_build.add_argument("--no-music", action="store_true")
    p_build.add_argument("--workers", type=int, default=2)
    p_build.add_argument("--mock-tts", action="store_true")
    p_build.add_argument("--allow-overflow", action="store_true")
    p_build.add_argument("--skip-asset-check", action="store_true")
    p_build.set_defaults(func=cmd_build)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
