"""Video types, regions and story math: the one registry every script imports (user 2026-11-12).

Folder name = type + region + day + n: `f_` footage (no AI), `fa_` footage+AI (AI <= 20 % of the footage time, only
in story 1, every region), `a_` full-AI; e.g. `fa_africa_121126_1`. Names without a prefix (before 2026-11-12: `africa_121126_2`,
`himalaya_101126_3`) are legacy: profile.detect reads their files. Runtime >= 25 min for every type, no upper limit; the story count
follows the runtime (`stories`). `python -m dvr_cowork profile stories --minutes 60` prints the options.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

TYPES = {"f": "footage", "fa": "footage_ai", "a": "full_ai"}  # folder prefix -> type id (= profile id)
PREFIX = {v: k for k, v in TYPES.items()}
LABEL = {"footage": "footage", "footage_ai": "footage+AI", "full_ai": "full-AI"}
TYPE_ALIASES = {"footage+ai": "footage_ai", "footage-ai": "footage_ai", "fa": "footage_ai", "f": "footage",
                "real": "footage", "full-ai": "full_ai", "fullai": "full_ai", "ai": "full_ai", "a": "full_ai"}
REGIONS = ("amazon", "africa", "frozen")  # amazon = jungle (Amazon, Congo); africa = savanna, desert;
# frozen = snow, ice, high mountains, polar (user 2026-11-12: was himalaya)
REGION_ALIASES = {"himalaya": "frozen", "congo": "amazon", "jungle": "amazon", "savanna": "africa",
                  "savannah": "africa", "desert": "africa", "snow": "frozen", "ice": "frozen", "polar": "frozen"}
AI_MAX = {"footage": 0.0, "footage_ai": 0.20, "full_ai": 1.0}  # share of the footage time (plan.py)
MIN_MINUTES = 25  # user 2026-12-11: shortest film; no upper limit
# user 2026-12-13: fa_ films get exactly 66 s of Seedance clips (sum of --duration) on the earliest strong-action
# shots of story 1; a Seedance slot is 3-8 s, its clip slot + 1 s (4-9 s). doc-edit scripts/seedance.py
SEEDANCE_S, SEEDANCE_SLOT = 66, (3.0, 8.0)
# Story math (user 2026-11-12): stories 5-12 min each, aim 8.5 (6-10 typical); Story 1 the longest (x1.3, <= 15).
# Intro 30-75 s (user 2026-12-14) from frame 0 to the black before story 1 (user 2026-12-13: the beats, narrator and music decide;
# INTRO_AIM is only the story-math default); the last line ends ~0:28 before the end.
INTRO_MIN_S, INTRO_MAX_S, INTRO_AIM, END_S = 30, 75, 50, 28
INTRO_SEEDANCE = 0.8  # user 2026-12-14: <= 80 % of the intro's picture shots are Story 1 Seedance clips; the rest footage + landscape
INTRO_STORY1 = 0.9  # user 2026-12-13: >= 90 % of the intro's picture shots (black / GFX not counted) come from Story 1
STORY_MIN, STORY_MAX, STORY_AIM, STORY1_GAIN, STORY1_MAX = 5.0, 12.0, 8.5, 1.3, 15.0
LANGS = ("en", "es")  # narrator language in the folder name (user 2026-11-17): a_es_frozen_151126_2; older films: none
NAME = re.compile(r"^(?:(fa|f|a)_(?:(en|es)_)?)?([a-z]+)_(\d{6})(?:_(\d+))?$", re.I)


def type_id(x) -> str | None:
    k = str(x or "").strip().lower()
    k = TYPE_ALIASES.get(k, k)
    return k if k in PREFIX else None


def region_id(x) -> str | None:
    k = str(x or "").strip().lower()
    k = REGION_ALIASES.get(k, k)
    return k if k in REGIONS else None


def parse(name) -> dict | None:
    """'fa_africa_121126_1' / a path / a key '<name>__Chann_N' -> {type, region, day, n, legacy}; legacy names (no
    prefix) -> type None. Not a film name (vid_*, ocean_*) -> None."""
    base = Path(str(name)).name.split("__")[0]
    m = NAME.fullmatch(base)
    if not m or not (region := region_id(m[3])):
        return None
    return {"name": base, "type": TYPES[m[1].lower()] if m[1] else None, "region": region, "day": m[4],
            "n": int(m[5] or 1), "legacy": not m[1], "lang": m[2].lower() if m[2] else None}


def folder(vtype, region, day, n, lang) -> str:
    t, r, lg = type_id(vtype), region_id(region), str(lang or "").lower()
    if not t or not r or lg not in LANGS:
        raise ValueError(f"type {vtype!r} must be one of {list(PREFIX)}, region {region!r} one of {REGIONS}, "
                         f"lang {lang!r} one of {LANGS}")
    return f"{PREFIX[t]}_{lg}_{r}_{day}_{n}"


def ai_max(video) -> float:
    """AI cap of a video from its folder name; legacy names are footage+AI films."""
    p = parse(video)
    return AI_MAX[(p and p["type"]) or "footage_ai"]


def check_dir(region):
    """Where the user saves generated clips of a region (jobs check, missing prompts)."""
    from .config import load_config
    ai = Path(load_config()["paths"]["ai_video"])
    return {"amazon": ai / "_check", "africa": ai / "_africa" / "_check"}.get(region_id(region), ai / "_frozen" / "_check")


SHOT_EXTS = (".mp4", ".mov", ".mkv", ".m4v", ".webm")


def shot_media(video) -> list[Path]:
    """Generated clips in <video>\\shots (one-time clips of that film, named by shot_id), sorted; no folder -> []."""
    d = Path(video) / "shots"
    return sorted(f for f in d.iterdir() if f.is_file() and f.suffix.lower() in SHOT_EXTS) if d.is_dir() else []


def intro_ok(seconds) -> bool:
    """Intro length (s, frame 0 -> end of the black into story 1) inside INTRO_MIN_S..INTRO_MAX_S."""
    return INTRO_MIN_S <= float(seconds) <= INTRO_MAX_S


def intro_mix(story_ids) -> dict:
    """Intro picture shots by source story (1 = Story 1; black / GFX left out by the caller): PASS when
    Story 1 >= ceil(INTRO_STORY1 x N). A label count only: same individual / same event still needs a look."""
    ids = [int(x) for x in story_ids]
    n, s1 = len(ids), sum(x == 1 for x in ids)
    need = math.ceil(INTRO_STORY1 * n - 1e-9)
    return {"n": n, "story1": s1, "other": n - s1, "need": need, "ok": s1 >= need,
            "line": f"Story 1: {s1}/{n}, Other: {n - s1}/{n} (need >= {need})" + ("" if s1 >= need else " FAIL")}


def split_minutes(body, n) -> list[float]:
    """Story lengths (min, 0.5 steps) for n stories in `body` minutes: Story 1 the longest, the rest even."""
    if n == 1:
        return [round(body * 2) / 2]
    avg = body / n  # the others keep >= 85 % of the average (15 min: 8 + 6, not 9 + 5)
    s1 = round(max(avg, min(avg * STORY1_GAIN, STORY1_MAX, body - max(STORY_MIN, avg * .85) * (n - 1))) * 2) / 2
    rest = (body - s1) / (n - 1)
    return [s1] + [round(rest * 2) / 2] * (n - 1)


def stories(minutes, n=None, exact=False) -> dict:
    """Story options for a runtime: up to 3 counts closest to STORY_AIM, the best marked; n = only that count.
    The budget aims at minutes x duration.aim (1h -> 66 min, inside 60-90); exact = the user's own number."""
    from .config import load_config
    m = float(minutes)
    if m < MIN_MINUTES:
        raise ValueError(f"runtime {m:g} min under {MIN_MINUTES}")
    aim = round(m * (1.0 if exact else load_config()["duration"]["aim"]), 1)
    body = aim - (INTRO_AIM + END_S) / 60
    ok = [k for k in range(2, int(body // STORY_MIN) + 1) if STORY_MIN <= body / k <= STORY_MAX]
    ok = ok or [max(1, round(body / STORY_AIM))]
    best = sorted(ok, key=lambda k: (abs(body / k - STORY_AIM), k))
    pick = [n] if n else sorted(best[:3])
    from .duration import parse, ranges  # natural policy (input/plan.md): N is nominal, the story decides
    r = ranges(parse(f"{m:g}m"), floor_s=MIN_MINUTES * 60)
    return {"minutes": m, "aim_min": aim, "range": [round(x / 60, 2) for x in r["range"]], "intro_s": INTRO_AIM,
            "intro_range": (INTRO_MIN_S, INTRO_MAX_S), "end_s": END_S,
            "body_min": round(body, 1),
            "recommended": best[0],
            "options": [{"stories": k, "story_min": split_minutes(body, k)} for k in pick]}


def selftest():
    assert parse("fa_africa_121126_1")["type"] == "footage_ai" and parse(r"D:\Chann_3_x\a_frozen_121126_2")["n"] == 2
    assert parse("f_amazon_121126_1__Chann_2")["type"] == "footage"
    h = parse("himalaya_101126_3")
    assert h["region"] == "frozen" and h["legacy"] and h["type"] is None
    assert parse("congo_1") is None and parse("vid_051126_1") is None and parse("amazon_311026")["n"] == 1
    assert folder("footage+AI", "himalaya", "121126", 1, "es") == "fa_es_frozen_121126_1" and type_id("8p") is None
    p = parse("a_es_frozen_151126_2__Chann_1")
    assert (p["lang"], p["region"], p["n"], p["type"]) == ("es", "frozen", 2, "full_ai") and parse("fa_africa_161126_1")["lang"] is None
    try:
        folder("fa", "africa", "151126", 1, None)
        raise AssertionError("lang is required")
    except ValueError:
        pass
    assert ai_max("fa_amazon_121126_1") == 0.20 and ai_max("f_africa_121126_1") == 0 and ai_max("africa_121126_2") == 0.20
    got = {m: [o["stories"] for o in stories(m)["options"]] for m in (30, 60, 90)}
    assert got == {30: [3, 4, 5], 60: [7, 8, 9], 90: [11, 12, 13]}, got  # aim 1.1: 1h budgets 66 min
    assert stories(60)["aim_min"] == 66 and stories(60, exact=True)["aim_min"] == 60
    s = stories(60, 7)["options"][0]["story_min"]
    assert s[0] > s[1] and abs(sum(s) - stories(60)["body_min"]) < 1.5, s
    assert stories(60)["intro_range"] == (30, 75) and stories(240)["range"] == [240, 360]
    assert intro_ok(30) and intro_ok(50) and intro_ok(75) and not intro_ok(76) and not intro_ok(29.9)
    assert intro_mix([1] * 18 + [2] * 2)["ok"] and not intro_mix([1] * 17 + [3] * 3)["ok"]
    assert intro_mix([1] * 9 + [2])["ok"] and not intro_mix([1] * 8 + [2] * 3)["ok"]  # 11 shots: ceil(9.9) = 10
    assert stories(60)["range"] == [60, 90] and stories(120)["range"] == [120, 180] and stories(25)["range"][0] == 25
    print("vtypes selftest ok")


if __name__ == "__main__":  # python -m dvr_cowork.vtypes
    selftest()
