"""Video types, regions and story math: the one registry every script imports (user 2026-11-12).

Folder name = type + region + day + n: `f_` footage (no AI), `fa_` footage+AI (AI <= 20 % of the footage time, only
in the intro and story 1; every region); e.g. `fa_africa_121126_1`. Full-AI (`a_`) was removed (user 2026-12-15): such names are no film. Names without a prefix (before 2026-11-12: `africa_121126_2`,
`himalaya_101126_3`) are legacy: profile.detect reads their files. Runtime >= 25 min for every type, no upper limit; the story count
is free. `python -m dvr_cowork profile stories --minutes 60` prints the budget.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

# A film = source (type: f / fa, what the pictures come from) x style (1 / 2, how it is told and cut), user 2026-12-16:
#   1 (default) = story: conflict, trailer intro, tense music   2 = docs: calm, explained, varied subjects
# f1, f2, fa1, fa2. Style never decides the source and the source never decides the style. No digit (f_, fa_, older) = 1.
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
# Shot length (s), every style (user 2026-12-20): (error below, warn below, warn above, error above). Body 3-12 s, intro
# 1.5-6 s. The style decides how they are cut (style 1 tense, intro on the music; style 2 observational, Cross
# Dissolves), never the range.
SHOT, INTRO_SHOT = (2.0, 3.0, 12.0, 15.0), (1.0, 1.5, 6.0, 8.0)
# Generators of a footage+AI film, both styles (user 2026-12-20): Seedance = the intro only, at most SEEDANCE_S s of clip
# (sum of --duration, seconds not needed are saved), a clip = its slot + 1 s; a Seedance clip that fits a story 1 THIẾU
# slot is used there too (plan.py GEN_REUSE). Muse = at most MUSE["clips"] story 1 slots of MUSE["slot"] s under the
# narrator that the library lacks, one clip a slot (plan.py muse_story1); intro shots the 66 s cannot cover get a Muse
# clip out of the same 42 (plan.py intro_ai: story 1 gives back its last-ranked). doc-edit scripts/seedance.py
SEEDANCE_S, SEEDANCE_SLOT = 66, (3.0, 8.0)
GENS = ("seedance", "muse")
MUSE = {"clips": 42, "slot": SEEDANCE_SLOT}
INTRO_AI = 0.9  # fa_: >= 90 % of the intro's picture shots are AI clips of Story 1's highlights (Seedance, then Muse)
# Stories / chapters: count and minutes free in every style (user 2026-12-20), the outline decides.
# The last line ends ~0:28 before the end.
END_S = 28
# Intro per STYLE, frame 0 -> story 1 (the beats, narrator and music decide; aim = only the budget default), shots
# INTRO_SHOT, the question then a short CTA last. 1 (user 2026-12-13/14): a trailer, 30-75 s, >= 90 % of its picture
# shots (black / GFX not counted) from Story 1, cut on tense music from 0:00. 2 (user 2026-12-16): a docs intro,
# 80-100 s, sets up the problem + the film's question, shots from any story in f2 (no outcome shown), on the narrator,
# mystery music under the voice. fa_ (both): INTRO_AI. music = the intro track's D:\Audio_lib folders (intro.py);
# impact = black + riser -> impact opener (A9); black = s of black at 0:00 before the opener when there is no impact
INTRO = {1: {"range": (30, 75), "aim": 50, "story1": 0.9, "style": "trailer",
             "music": ("intro",), "impact": True, "black": 0.0},
         2: {"range": (80, 100), "aim": 90, "story1": 0.0, "style": "docs",
             "music": ("music/BiAn_KhamPha", "music/HoangDa_ThoDan"), "impact": False, "black": 1.0}}
# Body per STYLE (after the intro). 1: stories with conflict, tense and gripping (storycraft.md). 2 (user 2026-12-16):
# a documentary of discovery and learning whose chapters differ in subject and length (docs-craft.md). Scene ids k.x.
BODY = {1: {"arc": "story"}, 2: {"arc": "docs"}}
# What a docs film (META `subject:`) or a chapter (`topic: <kind> -- ...`) can be about
SUBJECTS = ("place", "animal", "issue", "behaviour", "process", "relationship", "event", "discovery", "comparison")
LANGS = ("en", "es")  # narrator language in the folder name (user 2026-11-17): fa_es_frozen_151126_2; older films: none
NAME = re.compile(r"^(?:(fa|f)([12])?_(?:(en|es)_)?)?([a-z]+)_(\d{6})(?:_(\d+))?$", re.I)


CODE = re.compile(r"^(.*?)\s*([12])$")  # 'fa2', 'footage+AI 2' -> the type word + its style digit


def type_id(x) -> str | None:
    k = str(x or "").strip().lower()
    k = m[1] if (m := CODE.match(k)) and (m[1] in TYPE_ALIASES or m[1] in PREFIX) else k
    k = TYPE_ALIASES.get(k, k)
    return k if k in PREFIX else None


def region_id(x) -> str | None:
    k = str(x or "").strip().lower()
    k = REGION_ALIASES.get(k, k)
    return k if k in REGIONS else None


def parse(name) -> dict | None:
    """'fa_africa_121126_1' / a path / a key '<name>__Chann_N' -> {type, style, code, region, day, n, legacy}; code = 'fa2'
    (what the other functions take); legacy names (no prefix) -> type and code None, style 1. Not a film name (vid_*, ocean_*) -> None."""
    base = Path(str(name)).name.split("__")[0]
    m = NAME.fullmatch(base)
    if not m or not (region := region_id(m[4])):
        return None
    return {"name": base, "type": TYPES[m[1].lower()] if m[1] else None, "style": int(m[2] or 1),
            "code": f"{m[1].lower()}{m[2] or 1}" if m[1] else None, "region": region, "day": m[5],
            "n": int(m[6] or 1), "legacy": not m[1], "lang": m[3].lower() if m[3] else None}


def folder(vtype, region, day, n, lang) -> str:
    t, r, lg = type_id(vtype), region_id(region), str(lang or "").lower()
    if not t or not r or lg not in LANGS:
        raise ValueError(f"type {vtype!r} must be one of {list(PREFIX)}, region {region!r} one of {REGIONS}, "
                         f"lang {lang!r} one of {LANGS}")
    return f"{PREFIX[t]}{style_of(vtype)}_{lg}_{r}_{day}_{n}"  # the digit is always written


def ai_max(video) -> float:
    """AI cap of a video from its folder name; legacy names are footage+AI films."""
    p = parse(video)
    return AI_MAX[(p and p["type"]) or "footage_ai"]


def gens_of(x) -> tuple:
    """Generators of a film / type word: GENS for footage+AI (fa1 / fa2), none for a footage film (f1 / f2)."""
    return GENS if AI_MAX[kind(x)] else ()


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


def style_of(x) -> int:
    """Style (1 story / 2 docs) of a type word ('f2', 'fa', 'footage+AI 2'), a film name / path / key or None. No digit =
    1; a word or folder that is no film raises ValueError, as kind()."""
    if x is None:
        return 1
    if type_id(x):
        return int(m[2]) if (m := CODE.match(str(x).strip())) else 1
    kind(x)  # raises on a typo
    return parse(x)["style"]


# A7 mood words per STYLE (plan.py, before the music match). 2 (user 2026-12-16): gentle music (calm / wonder /
# observe / mystery) + light tribal drums (audio_lib music/HoangDa_ThoDan) where a style 1 film goes epic or dark.
MUSIC = {2: dict.fromkeys("tense chase action epic intense danger stalk suspense dark drums".split(), "tribal")}


def music_kw(kw, x) -> list:
    """A7 cue keywords of a type / film (style_of()) after its MUSIC remap, order kept, no repeats."""
    m = MUSIC.get(style_of(x), {})
    return list(dict.fromkeys(m.get(k, k) for k in kw))


def intro_of(x) -> dict:
    """INTRO row of a type id, a video name / path / key or None (legacy / unknown = footage_ai)."""
    return INTRO[style_of(x)]


def body_of(x) -> dict:
    """BODY row of a type id, a video name / path / key or None (legacy / unknown = footage_ai)."""
    return BODY[style_of(x)]


def shot_lim(intro=False) -> tuple:
    """Shot bounds (every film): INTRO_SHOT in the intro, else SHOT."""
    return INTRO_SHOT if intro else SHOT


def screen_shot(intro=False) -> tuple:
    """Screenplay shot (min, max, max marked `long`) for create-doc-mov: shot_lim's range + its hard max."""
    _, lo, hi, top = shot_lim(intro)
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


def intro_share(vtype=None) -> float:
    """Story 1 share of the intro's picture shots: INTRO_AI for footage+AI (its AI highlights), else the INTRO row's
    story1 (f1 0.9, f2 0 = any story)."""
    return INTRO_AI if gens_of(vtype) else intro_of(vtype)["story1"]


def intro_mix(story_ids, vtype=None) -> dict:
    """Intro picture shots by source story (1 = Story 1; black / GFX left out by the caller): PASS when
    Story 1 >= ceil(intro_share x N). A label count only: same individual / same event still needs a look."""
    ids = [int(x) for x in story_ids]
    n, s1 = len(ids), sum(x == 1 for x in ids)
    need = math.ceil(intro_share(vtype) * n - 1e-9)
    return {"n": n, "story1": s1, "other": n - s1, "need": need, "ok": s1 >= need,
            "line": f"Story 1: {s1}/{n}, Other: {n - s1}/{n} (need >= {need})" + ("" if s1 >= need else " FAIL")}


def stories(minutes, exact=False, vtype=None) -> dict:
    """Runtime budget of a film: aim at minutes x duration.aim (1h -> 66 min, inside 60-90; exact = the user's own
    number), its intro (the type's INTRO aim / range; None = footage_ai) and the body minutes. Story / chapter count
    and minutes are free in every style (user 2026-12-20): the outline sets the count, each one's material its minutes."""
    from .config import load_config
    m = float(minutes)
    if m < MIN_MINUTES:
        raise ValueError(f"runtime {m:g} min under {MIN_MINUTES}")
    aim = round(m * (1.0 if exact else load_config()["duration"]["aim"]), 1)
    intro = intro_of(vtype)
    from .duration import parse, ranges  # natural policy (input/plan.md): N is nominal, the story decides
    r = ranges(parse(f"{m:g}m"), floor_s=MIN_MINUTES * 60)
    return {"minutes": m, "aim_min": aim, "range": [round(x / 60, 2) for x in r["range"]], "intro_s": intro["aim"],
            "intro_range": intro["range"], "end_s": END_S, "body_min": round(aim - (intro["aim"] + END_S) / 60, 1),
            "stories": "free: the outline sets the count, each story's material its minutes"}


def selftest():
    assert parse("fa_africa_121126_1")["type"] == "footage_ai" and parse(r"D:\Chann_3_x\fa_frozen_121126_2")["n"] == 2
    assert parse("f_amazon_121126_1__Chann_2")["type"] == "footage"
    h = parse("himalaya_101126_3")
    assert h["region"] == "frozen" and h["legacy"] and h["type"] is None
    assert parse("congo_1") is None and parse("vid_051126_1") is None and parse("amazon_311026")["n"] == 1
    assert folder("footage+AI", "himalaya", "121126", 1, "es") == "fa1_es_frozen_121126_1" and type_id("8p") is None
    p = parse("f_es_frozen_151126_2__Chann_1")
    assert (p["lang"], p["region"], p["n"], p["type"]) == ("es", "frozen", 2, "footage") and parse("fa_africa_161126_1")["lang"] is None
    assert parse("a_es_frozen_151126_2") is None and type_id("full-AI") is None  # user 2026-12-15: no full-AI type
    try:
        folder("fa", "africa", "151126", 1, None)
        raise AssertionError("lang is required")
    except ValueError:
        pass
    assert ai_max("fa_amazon_121126_1") == 0.20 and ai_max("f_africa_121126_1") == 0 and ai_max("africa_121126_2") == 0.20
    assert stories(60)["aim_min"] == 66 and stories(60, exact=True)["aim_min"] == 60  # aim 1.1: 1h budgets 66 min
    assert "options" not in stories(60) and stories(60)["stories"].startswith("free")  # user 2026-12-20: count free
    assert stories(60)["intro_range"] == (30, 75) and stories(240)["range"] == [240, 360]
    assert intro_ok(30) and intro_ok(50) and intro_ok(75) and not intro_ok(76) and not intro_ok(29.9)
    assert intro_mix([1] * 18 + [2] * 2)["ok"] and not intro_mix([1] * 17 + [3] * 3)["ok"]
    assert intro_mix([1] * 9 + [2])["ok"] and not intro_mix([1] * 8 + [2] * 3)["ok"]  # 11 shots: ceil(9.9) = 10
    assert stories(60)["range"] == [60, 90] and stories(120)["range"] == [120, 180] and stories(25)["range"][0] == 25
    # user 2026-12-16: f2 docs intro 80-100 s (aim 90) from any story; fa_ style 1 / legacy keep the trailer
    f = "f2_en_africa_151226_1"
    assert intro_of(f)["range"] == (80, 100) and intro_of(None) is intro_of("africa_121126_2") is INTRO[1]
    assert intro_of("f2") is intro_of(r"D:\Chann_1_x\f2_africa_161226_1") and intro_of(f)["style"] == "docs"
    assert intro_ok(90, f) and intro_ok(80, "fa2") and not intro_ok(79, "f2") and not intro_ok(101, f)
    assert intro_ok(75) and not intro_ok(76, "fa_africa_121126_1") and not intro_ok(90)
    assert intro_mix([2, 3], f)["ok"] and not intro_mix([2, 3])["ok"]
    # user 2026-12-20: fa2's intro = Story 1's AI highlights (>= 90 %), f2 any story; shots 1.5-6 s intro, 3-12 s body
    assert not intro_mix([2, 3], "fa2")["ok"] and intro_share("fa2") == intro_share("f1") == 0.9 and intro_share("f2") == 0
    assert shot_lim(True) == INTRO_SHOT and shot_lim() == SHOT and SHOT[1:3] == (3.0, 12.0) and INTRO_SHOT[1:3] == (1.5, 6.0)
    assert screen_shot() == (3.0, 12.0, 15.0) and screen_shot(True) == (1.5, 6.0, 8.0)
    assert stories(30, exact=True, vtype="f2")["intro_s"] == 90 and stories(30, exact=True)["intro_s"] == 50
    assert stories(60, vtype="f2")["intro_range"] == (80, 100) and stories(60, vtype="fa2")["body_min"] > 0
    assert body_of(f)["arc"] == "docs" and body_of(None) is body_of("africa_121126_2") is BODY[1]
    # user 2026-12-16: a typo is an error, never a silent fa_ (profile stories --type prints STOP)
    assert kind("f") == kind(" F ") == kind("real") == "footage" and kind(None) == kind("africa_121126_2") == "footage_ai"
    for bad in ("fx", "f_", "", r"D:\tmp\test", "vid_051126_1"):
        try:
            stories(60, vtype=bad)
            raise AssertionError(f"{bad!r} must raise")
        except ValueError:
            pass
    # user 2026-12-16: f_ music = gentle + light tribal drums; its tense / chase cues never reach the epic / dark pools
    assert music_kw(["tense"], f) == ["tribal"] and music_kw(["chase", "epic"], "fa2") == ["tribal"]
    assert music_kw(["calm"], "f2") == ["calm"] and music_kw(["tense"], "fa_es_africa_141226_1") == ["tense"]
    # source x style (user 2026-12-16): the digit is the style, none = 1; the source is never read from it
    for name, t, st in (("f1_en_africa_161226_1", "footage", 1), ("f2_en_africa_161226_1", "footage", 2),
                        ("fa1_es_frozen_161226_1", "footage_ai", 1), ("fa2_en_amazon_161226_2__Chann_3", "footage_ai", 2),
                        ("f_en_africa_151226_1", "footage", 1), ("fa_africa_121126_1", "footage_ai", 1),
                        ("f2", "footage", 2), ("footage+AI 2", "footage_ai", 2), ("fa", "footage_ai", 1)):
        assert (kind(name), style_of(name)) == (t, st), name
        assert ai_max(name) == AI_MAX[t] if parse(name) else True, name
    assert folder("f2", "africa", "161226", 1, "en") == "f2_en_africa_161226_1" and parse("fa2_en_africa_161226_1")["code"] == "fa2"
    assert gens_of("fa1") == gens_of(None) == gens_of("fa2") == ("seedance", "muse") and gens_of("f1") == gens_of("f2") == ()
    assert parse("f3_en_africa_161226_1") is None and type_id("f3") is None and MUSE["clips"] == 42
    assert intro_of("fa2") is intro_of("f2")
    print("vtypes selftest ok")


if __name__ == "__main__":  # python -m dvr_cowork.vtypes
    selftest()
