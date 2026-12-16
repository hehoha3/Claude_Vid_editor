"""Video types, regions and story math: the one registry every script imports (user 2026-11-12).

Folder name = type + region + day + n: `f_` footage (no AI), `fa_` footage+AI (AI <= 20 % of the footage time, only
in story 1, every region); e.g. `fa_africa_121126_1`. Full-AI (`a_`) was removed (user 2026-12-15): such names are no film. Names without a prefix (before 2026-11-12: `africa_121126_2`,
`himalaya_101126_3`) are legacy: profile.detect reads their files. Runtime >= 25 min for every type, no upper limit; the story count
follows the runtime (`stories`). `python -m dvr_cowork profile stories --minutes 60` prints the options.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

TYPES = {"f": "footage", "fa": "footage_ai"}  # folder prefix -> type id (= profile id)
PREFIX = {v: k for k, v in TYPES.items()}
TYPE_ALIASES = {"footage+ai": "footage_ai", "footage-ai": "footage_ai", "fa": "footage_ai", "f": "footage",
                "real": "footage"}
REGIONS = ("amazon", "africa", "frozen")  # amazon = jungle (Amazon, Congo); africa = savanna, desert;
# frozen = snow, ice, high mountains, polar (user 2026-11-12: was himalaya)
REGION_ALIASES = {"himalaya": "frozen", "congo": "amazon", "jungle": "amazon", "savanna": "africa",
                  "savannah": "africa", "desert": "africa", "snow": "frozen", "ice": "frozen", "polar": "frozen"}
AI_MAX = {"footage": 0.0, "footage_ai": 0.20}  # share of the footage time (plan.py)
MIN_MINUTES = 25  # user 2026-12-11: shortest film; no upper limit
# Shot length (s) per type (user 2026-12-15): (error below, warn below, warn above, error above). f_ = slow,
# observational 4-12 s from chapter 1 on; its docs intro has its own bounds (INTRO).
SHOT = {"footage": (3.0, 4.0, 12.0, 15.0), "footage_ai": (0.8, 1.2, 6.0, 10.0)}
# user 2026-12-13: fa_ films get exactly 66 s of Seedance clips (sum of --duration) on the earliest strong-action
# shots of story 1; a Seedance slot is 3-8 s, its clip slot + 1 s (4-9 s). doc-edit scripts/seedance.py
SEEDANCE_S, SEEDANCE_SLOT = 66, (3.0, 8.0)
# Story math (user 2026-11-12): stories 5-12 min each, aim 8.5 (6-10 typical); Story 1 the longest (x1.3, <= 15).
# The last line ends ~0:28 before the end.
END_S = 28
# Intro per type, frame 0 -> story 1 (the beats, narrator and music decide; aim = only the story-math default).
# footage_ai (user 2026-12-13/14): a trailer, 30-75 s, >= 90 % of its picture shots (black / GFX not counted) from
# Story 1, cut on the music. footage (user 2026-12-16): a docs intro, 80-100 s, sets up the problem + the film's
# question + a short CTA, shots from any story (no outcome shown), 3-8 s on the narrator, mystery music under the voice.
# music = the intro track's D:\Audio_lib folders (intro.py); impact = black + riser -> impact opener (A9)
INTRO = {"footage_ai": {"range": (30, 75), "aim": 50, "story1": 0.9, "style": "trailer", "shot": SHOT["footage_ai"],
                        "music": ("intro",), "impact": True},
         "footage": {"range": (80, 100), "aim": 90, "story1": 0.0, "style": "docs", "shot": (2.0, 3.0, 8.0, 12.0),
                     "music": ("music/BiAn_KhamPha", "music/HoangDa_ThoDan"), "impact": False}}
INTRO_SEEDANCE = 0.8  # user 2026-12-14: <= 80 % of the intro's picture shots are Story 1 Seedance clips; the rest footage + landscape
STORY_MIN, STORY_MAX, STORY_AIM, STORY1_GAIN, STORY1_MAX = 5.0, 12.0, 8.5, 1.3, 15.0
# Body per type (after the intro). footage_ai: stories, count + minutes from the runtime, Story 1 the longest.
# footage (user 2026-12-16): a documentary whose chapters differ in subject and length; the material of each chapter
# decides its minutes and the outline decides the count, only the film's total runtime is budgeted. Scene ids stay k.x.
BODY = {"footage_ai": {"arc": "story"}, "footage": {"arc": "docs"}}
# What a docs film (META `subject:`) or a chapter (`topic: <kind> -- ...`) can be about
SUBJECTS = ("place", "animal", "issue", "behaviour", "process", "relationship", "event", "discovery", "comparison")
LANGS = ("en", "es")  # narrator language in the folder name (user 2026-11-17): fa_es_frozen_151126_2; older films: none
NAME = re.compile(r"^(?:(fa|f)_(?:(en|es)_)?)?([a-z]+)_(\d{6})(?:_(\d+))?$", re.I)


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


def kind(x) -> str:
    """Type of a type id / alias ('f', 'footage_ai'), a film name / path / key, or None; None and legacy names
    (no prefix) = footage_ai. Anything else (a typo, a non-film folder) raises ValueError: never a silent fa_."""
    if x is None:
        return "footage_ai"
    if t := type_id(x):
        return t
    if (p := parse(x)) is None:
        raise ValueError(f"type {x!r}: use one of {sorted(set(TYPE_ALIASES) | set(PREFIX))} or a film folder name")
    return p["type"] or "footage_ai"


# A7 mood words per type (plan.py, before the music match). footage (user 2026-12-16): gentle music (calm / wonder /
# observe / mystery) + light tribal drums (audio_lib music/HoangDa_ThoDan) where a fa_ film goes epic or dark.
MUSIC = {"footage": dict.fromkeys("tense chase action epic intense danger stalk suspense dark drums".split(), "tribal")}


def music_kw(kw, x) -> list:
    """A7 cue keywords of a type / film (kind()) after its MUSIC remap, order kept, no repeats."""
    m = MUSIC.get(kind(x), {})
    return list(dict.fromkeys(m.get(k, k) for k in kw))


def intro_of(x) -> dict:
    """INTRO row of a type id, a video name / path / key or None (legacy / unknown = footage_ai)."""
    return INTRO[kind(x)]


def body_of(x) -> dict:
    """BODY row of a type id, a video name / path / key or None (legacy / unknown = footage_ai)."""
    return BODY[kind(x)]


def shot_lim(video, intro=False) -> tuple:
    """Shot bounds of a video from its folder name (legacy / unknown names = footage_ai): SHOT, or its INTRO row's."""
    return intro_of(video)["shot"] if intro else SHOT[kind(video)]


def screen_shot(x, intro=False) -> tuple:
    """Screenplay shot (min, max, max marked `long`) of a type / film (create-doc-mov): f_ = shot_lim's (hard min,
    max, hard max); fa_ 0.8 / 8 / 12 s, wider than its plan picks (a shot over 10 s = 2-3 clips in plan.py)."""
    lo, _, hi, top = shot_lim(x, intro) if kind(x) == "footage" else (0.8, 0, 8.0, 12.0)
    return lo, hi, top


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


def intro_ok(seconds, vtype=None) -> bool:
    """Intro length (s, frame 0 -> story 1) inside the type's INTRO range."""
    a, b = intro_of(vtype)["range"]
    return a <= float(seconds) <= b


def intro_mix(story_ids, vtype=None) -> dict:
    """Intro picture shots by source story (1 = Story 1; black / GFX left out by the caller): PASS when
    Story 1 >= ceil(share x N), share = the type's INTRO story1 (f_ 0: any story). A label count only: same
    individual / same event still needs a look."""
    ids = [int(x) for x in story_ids]
    n, s1 = len(ids), sum(x == 1 for x in ids)
    need = math.ceil(intro_of(vtype)["story1"] * n - 1e-9)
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


def stories(minutes, n=None, exact=False, vtype=None) -> dict:
    """Story options for a runtime: up to 3 counts closest to STORY_AIM, the best marked; n = only that count.
    The budget aims at minutes x duration.aim (1h -> 66 min, inside 60-90); exact = the user's own number.
    vtype: the film's type (its INTRO aim / range); None = footage_ai. A docs film (f_) gets the runtime budget only:
    no chapter count, no chapter minutes."""
    from .config import load_config
    m = float(minutes)
    if m < MIN_MINUTES:
        raise ValueError(f"runtime {m:g} min under {MIN_MINUTES}")
    aim = round(m * (1.0 if exact else load_config()["duration"]["aim"]), 1)
    intro = intro_of(vtype)
    body = aim - (intro["aim"] + END_S) / 60
    docs = body_of(vtype)["arc"] == "docs"
    ok = [k for k in range(2, int(body // STORY_MIN) + 1) if STORY_MIN <= body / k <= STORY_MAX]
    ok = ok or [max(1, round(body / STORY_AIM))]
    best = sorted(ok, key=lambda k: (abs(body / k - STORY_AIM), k))
    pick = [n] if n else sorted(best[:3])
    from .duration import parse, ranges  # natural policy (input/plan.md): N is nominal, the story decides
    r = ranges(parse(f"{m:g}m"), floor_s=MIN_MINUTES * 60)
    return {"minutes": m, "aim_min": aim, "range": [round(x / 60, 2) for x in r["range"]], "intro_s": intro["aim"],
            "intro_range": intro["range"], "end_s": END_S,
            "body_min": round(body, 1),
            **({"chapters": "free: the outline sets the count, each chapter's material its minutes"} if docs else {}),
            "recommended": None if docs else best[0],
            "options": [] if docs else [{"stories": k, "story_min": split_minutes(body, k)} for k in pick]}


def selftest():
    assert parse("fa_africa_121126_1")["type"] == "footage_ai" and parse(r"D:\Chann_3_x\fa_frozen_121126_2")["n"] == 2
    assert parse("f_amazon_121126_1__Chann_2")["type"] == "footage"
    h = parse("himalaya_101126_3")
    assert h["region"] == "frozen" and h["legacy"] and h["type"] is None
    assert parse("congo_1") is None and parse("vid_051126_1") is None and parse("amazon_311026")["n"] == 1
    assert folder("footage+AI", "himalaya", "121126", 1, "es") == "fa_es_frozen_121126_1" and type_id("8p") is None
    p = parse("f_es_frozen_151126_2__Chann_1")
    assert (p["lang"], p["region"], p["n"], p["type"]) == ("es", "frozen", 2, "footage") and parse("fa_africa_161126_1")["lang"] is None
    assert parse("a_es_frozen_151126_2") is None and type_id("full-AI") is None  # user 2026-12-15: no full-AI type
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
    # user 2026-12-16: f_ docs intro 80-100 s (aim 90) from any story, shots 3-8 s; fa_ / legacy keep the trailer
    f = "f_en_africa_151226_1"
    assert intro_of(f)["range"] == (80, 100) and intro_of(None) is intro_of("africa_121126_2") is INTRO["footage_ai"]
    assert intro_of("footage") is intro_of(r"D:\Chann_1_x\f_africa_161226_1") and intro_of(f)["style"] == "docs"
    assert intro_ok(90, f) and intro_ok(80, "footage") and not intro_ok(79, "footage") and not intro_ok(101, f)
    assert intro_ok(75) and not intro_ok(76, "fa_africa_121126_1") and not intro_ok(90)
    assert intro_mix([2, 3], f)["ok"] and not intro_mix([2, 3])["ok"]
    assert shot_lim(f, True) == (2.0, 3.0, 8.0, 12.0) and shot_lim(f) == SHOT["footage"]
    assert shot_lim("fa_africa_121126_1", True) == shot_lim(None, True) == SHOT["footage_ai"]
    assert screen_shot(f) == (3.0, 12.0, 15.0) and screen_shot(f, True) == (2.0, 8.0, 12.0)
    assert screen_shot("footage_ai") == screen_shot(None, True) == (0.8, 8.0, 12.0)
    assert stories(30, exact=True, vtype="footage")["intro_s"] == 90 and stories(30, exact=True)["intro_s"] == 50
    assert stories(60, vtype="f")["intro_range"] == (80, 100)
    # f_ = docs: a runtime budget without chapter count / minutes; fa_ / legacy keep Story 1 the longest
    assert body_of(f)["arc"] == "docs" and body_of(None) is body_of("africa_121126_2") is BODY["footage_ai"]
    for m in (30, 60, 120):
        d = stories(m, vtype="footage")
        assert d["options"] == [] and d["recommended"] is None and d["chapters"] and d["body_min"] > 0, d
        assert all(o["story_min"][0] > o["story_min"][1] for o in stories(m)["options"])
    # user 2026-12-16: a typo is an error, never a silent fa_ (profile stories --type prints STOP)
    assert kind("f") == kind(" F ") == kind("real") == "footage" and kind(None) == kind("africa_121126_2") == "footage_ai"
    for bad in ("fx", "f_", "", r"D:\tmp\test", "vid_051126_1"):
        try:
            stories(60, vtype=bad)
            raise AssertionError(f"{bad!r} must raise")
        except ValueError:
            pass
    # user 2026-12-16: f_ music = gentle + light tribal drums; its tense / chase cues never reach the epic / dark pools
    assert music_kw(["tense"], "f_en_africa_151226_1") == ["tribal"] and music_kw(["chase", "epic"], "footage") == ["tribal"]
    assert music_kw(["calm"], "footage") == ["calm"] and music_kw(["tense"], "fa_es_africa_141226_1") == ["tense"]
    print("vtypes selftest ok")


if __name__ == "__main__":  # python -m dvr_cowork.vtypes
    selftest()
