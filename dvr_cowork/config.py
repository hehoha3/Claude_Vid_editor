"""Configuration loading. stdlib-only (also imported by the in-app Resolve script)."""
from __future__ import annotations

import copy
from pathlib import Path

try:  # Python 3.11+
    import tomllib as _toml
except ImportError:  # pragma: no cover - Resolve's embedded Python may be older
    try:
        import tomli as _toml  # type: ignore
    except ImportError:
        _toml = None

ROOT = Path(__file__).resolve().parent.parent
POINTER = Path.home() / ".dvr_cowork" / "last_plan.json"

DEFAULTS: dict = {
    "resolve": {
        "audio_track": 2,
        "backup_timeline": True,
        "save_project": True,
        "script_api": "",
        "script_lib": "",
    },
    "whisper": {
        "model": "small.en",
        "language": "en",
        "device": "cpu",
        "compute_type": "int8",
        "beam_size": 5,
        "cpu_threads": 0,
    },
    "align": {
        "head_pad": 0.10,
        "tail_pad": 0.25,
        "min_silence": 0.06,
        "silence_db_below_speech": 32.0,
        "min_confidence": 0.60,
        "on_overlap": "push",
        "guard_frames": 1,
        "timestamp_clock": "timecode",
        "timestamp_offset": 0.0,
        "markers": False,
        "color_low_confidence": "Orange",
        "color_pushed": "Pink",
    },
    # Natural duration policy (dvr_cowork.duration): an asked runtime is nominal; [duration] in config.toml overrides.
    # wpm_* = planning narrator rate until the film's own / earlier films' measured MP3s replace it.
    "duration": {
        "min": 1.0, "max": 1.5,  # natural range = nominal x [min, max]: "1h" = 60-90 min
        # the story budget aims at nominal x aim (1h -> 66 min) and a planned script under nominal x plan_min (63:00)
        # fails: the measured narrator + the cut shrink a film 20-50 s (films at 60:02 planned ended 59:15-59:59)
        "aim": 1.1, "plan_min": 1.05,
        "exact_tolerance_s": 1.0,
        "wpm_en": 150.0, "wpm_es": 150.0,
    },
    # Narration pacing (dvr_cowork.pacing, input/plan_2.md): diagnostic targets, never quotas. gaps = [preferred max,
    # review threshold] s from the end of real speech to the next; coverage = [low, high, window s, step s].
    "pacing": {
        "enabled": True,  # rollback: false = build_four_files spreads rests evenly again (the report still runs)
        "intro_s": 90.0, "opening_end_s": 300.0,  # fallback only: build / video_report use the film's real intro end
        # user 2026-12-20: the narrator a little denser (gaps ~1-3 s shorter, coverage +5-10 %), still with breaths
        "gaps": {"cold_open": [6, 10], "intro": [4, 7], "opening": [5, 8], "body": [6, 10],  # body = observation
                 "action": [8, 12], "transition": [7, 12], "aftermath": [8, 12], "outro": [8, 12]},
        "coverage": {"intro": [0.50, 0.75, 30, 5], "opening": [0.50, 0.75, 60, 10], "body": [0.40, 0.80, 120, 15]},
        "dense_gap_s": 1.5, "dense_run_s": 35.0,
    },
    "paths": {
        "work_dir": ".work",
        "models_dir": ".models",
        "ai_video": r"D:\AI_video",  # AI-generated clips root, differs per machine (config.toml)
        "audio_lib": r"D:\Audio_lib",  # Suno downloads (audio-expert fetch.py), per machine
    },
}


def _merge(base: dict, over: dict) -> dict:
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load_config(path: str | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    p = Path(path) if path else ROOT / "config.toml"
    if p.exists() and _toml is not None:
        with open(p, "rb") as f:
            _merge(cfg, _toml.load(f))
    return cfg


def _resolve_dir(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else ROOT / p


def work_root(cfg: dict) -> Path:
    d = _resolve_dir(cfg["paths"]["work_dir"])
    d.mkdir(parents=True, exist_ok=True)
    return d


def models_dir(cfg: dict) -> Path:
    d = _resolve_dir(cfg["paths"]["models_dir"])
    d.mkdir(parents=True, exist_ok=True)
    return d
