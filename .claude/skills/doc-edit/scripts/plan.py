"""doc-edit plan (new-video run B3, or /doc-edit plan): spec.txt -> footage + audio match (no tokens) -> plan.json + <video>/plan.md.

    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/plan.py <audios-folder>
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/plan.py --selftest

Clips on the video timeline (older ledgers: + Open) of the last N videos of the same workspace (ledger.py, recorded at /doc-edit done) are never
matched on slots starting before BAN_UNTIL (15:00); later slots may use any clip (in-video REUSE_* limits still hold).
One timeline per video: channN_vidK in bin Chann_N/7. Timeline of the day project vid_DDMMYY (user 2026-11-06; "Edit"
and "Open" are gone, old ledgers keep their open_clips bans).

spec.txt lives in .work/doc_edit/<video>/ (video = parent of the audios folder). Format:
    # END 29:50                optional timeline end; default = end of last sentence + 2 s, max + TAIL_MAX (film_end)
    # INTRO 1:08               intro end = story 1 start, fa_ 0:30-1:15 / f_ 1:20-1:40 for new films (vtypes.INTRO; old specs
                               0:15-2:00 still parse, flagged); side-shot rules start after it; default 0:15
    # REGION africa            footage of this region only (scan_source.REGION); /doc-edit <audios> <region> writes it.
                               no line = amazon (every video before 2026-10-20)
    ## <sentence number>
    <dur|*> | <shot needed, Vietnamese> | <real|ai|any|GFX> | <filter> | <audio>
filter: k=v1,v2 tokens, '_' = space. sp (species, hard; sp=none = no animal) act size light set mood cam dir
        count kw (caption words) no (species or caption word that must NOT be in the clip, hard) pin (path fragment, or pin=none = force THIẾU)
        look=green|dry (ground look of this line; '# LOOK dry' = the film's first look, see match())
        story truth, hard (hard()): sex=female|male age=young|adult (other one rejected, not visible -> WEAK
        'kiểm tra'), xact=rest,sleep (clip actions never allowed), out=kill (only then a caught / killed prey);
        a stalk / hunt / run / fight line never takes a clip that only rests / sleeps
    # STORY 2 06:30 no=river,crocodile   that story's slots never show these; # HOOK ... = cold-open blueprint
audio:  A3=forest,day A6=bird A8=branch,snap A7=off   (keywords matched against file paths; A2 forbidden)
'*' = rest of the sentence slot (sentence start -> next sentence start, pause included); exactly one per sentence.
'NxK' / '*xK' = N s (or the rest) as K shots of the same need + filter, uneven lengths, audio on the first part.
--yolo-cached: use the YOLO cache only (unmeasured clips rank by tags); yolo.py --warm measures the rest.
"""
import functools, json, math, os, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / ".claude/skills/scan-source/scripts")]
from dvr_cowork.timestamps import parse_timestamp_file, to_vo_start  # noqa: E402
from dvr_cowork.timecode import parse_clock  # noqa: E402
from dvr_cowork.videokey import split as split_key, video_key  # noqa: E402  same name in two channels -> <video>__Chann_N
from scan_source import REGIONS, ROOTS, audio_blocked, index_of, video_roots  # noqa: E402
from dvr_cowork.vtypes import (AI_MAX as VT_AI_MAX, MUSE, SEEDANCE_S, body_of, gens_of, style_of, INTRO_AI, INTRO_SHOT, ai_max as type_ai_max,  # noqa: E402
                               intro_mix, intro_of, intro_ok, music_kw, parse as parse_name, region_id, shot_lim, shot_media, SHOT)
from dvr_cowork.core import probe as probe_media  # noqa: E402  ffprobe; stops on a file still copying
import beats  # noqa: E402
import ledger  # noqa: E402
import seedance  # noqa: E402  fa_: <= 66 s of Seedance slots in the intro (user 2026-12-20)

SRC = {"real", "ai", "any", "GFX"}
KEYS = {"sp", "act", "size", "light", "set", "mood", "cam", "ang", "dir", "count", "kw", "no", "pin", "look",
        "sex", "age", "xact", "out"}
TAG = {"act": "action", "xact": "action", "size": "shot_size", "set": "setting", "cam": "camera", "ang": "angle",
       "dir": "direction"}
# Story truth (input/plan.md, user 2026-10-23): checked before any score, a high fit never rescues a clip that breaks
# them. sex= / age= of the slot's own animal: the tag (tag-source, when it has the field) else caption words; the
# other sex / age = rejected, not visible (or both sexes in frame) = at most WEAK with a 'kiểm tra' marker note.
SEX_CAP = {"female": r"\b(lioness(es)?|females?|mothers?|her|she|cows?|doe|ewes?|hens?)\b",
           "male": r"\b(males?|maned|manes?|his|he|bulls?|rams?|stallions?)\b"}
AGE_CAP = {"young": r"\b(cubs?|calf|calves|foals?|juveniles?|young|youngsters?|bab(y|ies)|infants?|newborns?|pups?|"
                    r"chicks?|fawns?|kittens?|yearlings?)\b",
           "adult": r"\b(adults?|mothers?|bulls?|lioness(es)?|maned|matriarch)\b"}
# a caught / killed / eaten prey shows an outcome: only where the screenplay confirms it (out=kill) or the line is a
# meal (act=eat); a near miss or an unknown end never gets it (plan.md 8.1: no kill from another hunt)
KILL = re.compile(r"\b(kill(s|ed|ing)?|carcass(es)?|corpse|lifeless|catch(es|ing)?(?!\s+(?:the\s+|its\s+|her\s+|his\s+)?(?:light|sun\w*|glints?|glow|eyes?|breeze|wind|rays?|fur|mane|dust))|caught|takes? down|brings? down|"
                  r"devour\w*|suffocat\w*|prey in (its|her|his) (jaws|mouth)|drags? (the |its )?(prey|kill))\b", re.I)
STILL = {"rest", "sleep"}  # a clip doing only these never stands in for a stalk / hide / hunt / chase / fight line
OPP = {"left": "right", "right": "left", "toward": "away", "away": "toward"}
MOVING = {"attack", "hunt", "chase", "fight", "run", "stalk", "jump", "walk", "swim", "fly"}
# tag-source 2026-10-23 split 'hunt' into chase / catch and added hide; clips tagged before keep 'hunt'
ACT_SYN = {"hunt": ("chase", "catch"), "chase": ("hunt",), "catch": ("hunt",), "hide": ("stalk",), "stalk": ("hide",)}
TAG_POS = (0.15, 0.40, 0.65, 0.90)  # = tag_source.POS: clip time of contact-sheet frames 1-4 ('phase' = action per frame)


def acts_of(want):
    return set(want) | {y for x in want for y in ACT_SYN.get(x, ())}
TRUTH_WHY = {"sex", "age", "kill", "resting", "xact"}  # hard() reasons the reports count (no= / biome / night: filters)
DIR_PEN = 0.15  # same sentence, moving subject, screen direction reversed against the previous shot
SIZES = ["extreme_close", "close_up", "medium", "wide", "aerial"]
OK_FIT, WEAK_FIT = 0.6, 0.35
FALLBACK_T = 300.0  # first 5 min: strict matches only; later THIẾU shots may use related/neutral clips
FALLBACK_FIT = 0.2
LATE_SUB = "--late-sub" in sys.argv or "--sub-all" in sys.argv  # best substitute for THIẾU slots from LATE_SUB_T s on (user 2026-10-16, demo_3)
LATE_SUB_T = 0.0 if "--sub-all" in sys.argv else next((float(a[13:]) for a in sys.argv if a.startswith("--late-sub-t=")), 600.0)  # --sub-all: every THIẾU slot; --late-sub-t=490: from 8:10; default after 10:00
LATE_COMPANION = {"chimpanzee": ("gorilla",), "gorilla": ("chimpanzee",), "spotted hyena": ("forest buffalo",),
                  "forest buffalo": ("spotted hyena",), "macaw": ("scarlet macaw",), "scarlet macaw": ("macaw",),
                  "red lechwe": ("impala", "kob")}  # africa_1: no wetland antelope in the library
SUB_BROAD = "--sub-broad" in sys.argv  # tier 4 after --sub-all, never on its own (user 2026-10-26)
NO_SEEDANCE = "--no-seedance" in sys.argv  # user 2026-12-15: no Seedance -> the intro takes any clip generated for this film
SUB_BROAD_MAX = 10


def fill_mode():
    """fill-THIEU tiers on every slot from 0:00 (--sub-broad; every footage film, user 2026-12-16: no prompts, no V1
    gap, the weak picks reported): late substitute + broad + last resort, intro WEAK picks kept."""
    global SUB_BROAD, LATE_SUB, LATE_SUB_T
    SUB_BROAD, LATE_SUB, LATE_SUB_T = True, True, 0.0


if SUB_BROAD:
    fill_mode()
# Story 1 only (ai_ok blocks AI in the intro; open_ok spans 0:00 -> story 2) = AI clips + prompts (footage+AI). Every THIẾU slot
# after it is filled at once by the --sub-all + --sub-broad tiers (FALLBACK markers), on every plan run. --no-body-sub: off.
BODY_SUB = "--no-body-sub" not in sys.argv


def subbed(s, broad=False):
    """Does the late-substitute (broad=False) / broad tier fill this THIẾU slot? Body slots (after story 1: main()
    sets open_ok False) and slots no generator of the film covers (wait False) always; the rest on --late-sub / --sub-all / --sub-broad as before."""
    if BODY_SUB and (s.get("open_ok") is False or s.get("wait") is False):
        return True
    return SUB_BROAD if broad else LATE_SUB and s["start"] >= LATE_SUB_T
SUB_GAP, SUB_MAX = 60.0, 8  # late substitutes only (user 2026-10-17, amazon_2): another part of a clip already on the
# timeline beats unrelated scenery, so the reuse limits loosen from 120 s / 3 uses to 60 s / 4 uses
# action shots (user rule 2026-10-12): a strike/chase shot prefers a clip that shows action; a same-species clip
# without it is capped at WEAK (yellow, below OK_FIT) instead of looking like a match; none at all -> THIẾU
STRIKE = {"attack", "hunt", "chase", "catch", "fight", "run", "stalk", "jump"}
NEUTRAL = {"landscape", "bird", "birds", "insects", "butterfly", "frog", "hummingbird", "toucan-bird", "spider",
           "supplementary_shots", "others"}  # folders of side shots: scenery, insects, birds, frogs
INTRO_MIN, INTRO_MAX = 15.0, 120.0  # '# INTRO m:ss': default INTRO_MIN; longer than INTRO_LEGACY = a cold-open hook
INTRO_LEGACY, INTRO_CHAR = 30.0, 0.5  # intro > 30 s: >= 50% of its footage time on [tag] character shots
BIOMES, OPENINGS = {"savanna", "rainforest", "mountain", "polar"}, {"landscape", "action"}
REGION_BIOMES = {"frozen": ("mountain", "polar")}  # the only biomes of a frozen film; tropical ones: savanna|rainforest
# ground look from the caption (user 2026-10-22, africa_1: the opening jumped green grass -> dry grass -> desert sand).
# '# LOOK green' = the film's terrain, put on every slot; a line overrides it with look=dry. Desert never passes
# unless asked; the other look costs LOOK_PEN; mixed / unknown stays neutral. The look is measured from the tag sheet
# colours (ground_looks; captions say 'savanna' for golden and green grass alike), caption words only without a sheet.
LOOKS = {"green": r"\b(green|lush|flooded|floodwater|floodplain|wetland|marsh|swamp|reeds?|papyrus|delta|okavango)\b",
         "dry": r"\b(dry|dried|golden grass|golden savanna|dusty|dust|parched|brown grass|bare ground|bare earth|sandy|sand|straw|withered)\b",
         "desert": r"\b(desert|semi-desert|dunes?|kalahari|namib|arid)\b"}
LOOK_PEN = 0.3
OPEN_ACT = seedance.ACTS - {"charge"}  # '# OPENING action': the first shot shows one of these
OPEN_WIDE_T = 20.0  # '# OPENING action': a wide/medium/aerial shot that places who is where starts within 20 s
SIDE_MAX = 0.3   # after the intro, side shots (anything without a [tag] main character) <= 30% of footage time
SIDE_RUN = 3     # max side shots in a row; a run of 3 is rare: at most one per RUN3_EVERY seconds
RUN3_EVERY = 300.0
# shot bounds (s), vtypes.SHOT / INTRO_SHOT (user 2026-12-20: body 3-12 s, intro 1.5-6 s, every film): outside the
# hard ends an error, outside the range a warning. main() puts each slot's own bounds in s['lim']; the shortest shot anywhere:
SHOT_MIN = INTRO_SHOT[1]
FLAT = 4         # this many shots in a row whose lengths differ by < FLAT_SPAN s = flat, metronome rhythm
FLAT_SPAN = 0.4
SHORT_T, LONG_T = 2.0, 3.5  # rhythm needs both: >= 25% shots <= 2.0 s and >= 10% shots >= 3.5 s
OPEN_MIN, OPEN_MAX = 3.0, 4.0  # user rule 2026-10-13: the first shot of the timeline is a landscape (sp=none, wide/aerial)
# of 3-4 s, longer than every other intro shot
# user 2026-10-25: the narrator starts at 0:03.6 (VO_START); the shot before is epic and cinematic: landscape, sun, sky
# (default) or, rarely, an animal's face / eye / mouth close-up ('# OPENER Cận mắt báo | real | sp=jaguar size=extreme_close')
OPENER = ("Shot mở đầu hoành tráng, điện ảnh: toàn cảnh rộng, mặt trời, bầu trời", "any",
          {"sp": ["none"], "size": ["wide", "aerial"]})
OPENER_FACE = {"close_up", "extreme_close"}
HIT_WIN, BEAT_WIN = 0.45, 0.25  # intro cuts move onto a hit B3+ / bar line within HIT_WIN s, else a beat within BEAT_WIN
OUT = next((a[6:] for a in sys.argv if a.startswith("--out=")), None)  # benchmark: plan written there, not the video's
SPEC = next((a[7:] for a in sys.argv if a.startswith("--spec=")), None)  # benchmark: another spec than <work>/spec.txt
AI_TRIM = 0.3  # AI clips often morph in the first/last frames
YOLO_SEEN = 0.3  # YOLO saw the subject in >= 30% of samples: its window and size are trusted
# Reuse inside one video (user 2026-10-22, africa_1: save source, not too often, not too rarely): one clip serves up
# to REUSE_MAX slots, REUSE_GAP s apart on the timeline; another part of the clip first (SRC_MARGIN between parts),
# else the same frames again, but no frame on screen more than SAME_MAX times and those repeats SAME_GAP s apart.
# A fresh clip still wins over a reused one of similar fit (REUSE_PEN per use, SAME_PEN per frame repeat).
REUSE_MAX, REUSE_GAP, REUSE_PEN, SRC_MARGIN = 6, 90.0, 0.06, 1.0
SAME_MAX, SAME_GAP, SAME_PEN = 3, 300.0, 0.05
BAN_UNTIL = 900.0  # user 2026-10-25: ledger clips (last N videos) banned only on slots starting before 15:00, fixed
OLD_PEN = 0.03  # after it a ledger clip loses to an unused one of similar fit (user 2026-10-25)
# user 2026-11-06: a clip on 0:00-15:00 of one of the last 9 videos of the channel (ledger.opening, c["open15"]) never
# fills a slot starting before 30:00 and loses OPEN15_PEN after it (twice OLD_PEN: used less, not never)
OPEN15_UNTIL, OPEN15_PEN = 1800.0, 0.06
# user 2026-11-09, always: intro + story 1 (0:00 -> STORY 2) keep the full ledger; after it a real ledger clip
# (c["soft"], from c["soft_from"]) is allowed again, at most SOFT_MAX slots, OLD/OPEN15_PEN kept; AI keeps every ban
SOFT_MAX = 2
AI_MAX = VT_AI_MAX["footage_ai"]  # AI <= 20 % of the footage time, every region, story 1 only (not the intro); once spent, real
# footage only (match()). The film's own cap = its type (vtypes.ai_max: f_ 0, fa_ 0.20).
AI_VIDEOS_MAX = ledger.AI_VIDEOS_MAX  # an AI clip on this many videos (every channel) is never planned again
# bin "4. AI_roll" (user 2026-10-26): clips the user made for the opening -> any src in 0:00 -> story 2, first pick
# (its AI clips reach story 1 only: ai_ok blocks AI in the intro)
# (2026-11-05: not the ones place.py filed there itself, open_placed.txt),
# repeated OPEN_GAP s apart (other frames first, window()); stand-in passes add OPEN_BONUS
OPEN_GAP, OPEN_BONUS = 20.0, 0.3  # AI_BIN: resolve_ops (per video: ai_bin_path)
BIOME_NO = ("autumn", "snow", "conifer", "pine forest", "town", "city", "garden", "airport", "building", "boat",
            "zoo", "enclosure", "captive", "wildlife park", "bloody", "blood", "pronghorn", "everglades", "florida",
            "eucalyptus", "gum tree", "koala", "kangaroo")
# file-name words refused too (user 2026-12-17, fa2_es_africa_171226_3: zoo cheetahs, Middle-East mountain gazelles
# tagged plain "cheetah" / "gazelle"); not all of BIOME_NO: "weaver-bird-building-nest", "garden-lizard" are wild
NAME_NO = ("zoo", "enclosure", "captive", "wildlife park", "mountain gazelle", "israel", "israeli", "florida", "everglades")
# caption words excluded for every slot: amazon_2 "dull autumn woodland" for a jungle trail; africa_1 a hippo "in a
# pond at a wildlife park" and a "bloody leg bone" (screenplays: no blood); 2026-11-05 a eucalyptus timelapse as the
# Okavango opener. A non-tropical channel would make this per workspace.
# user 2026-11-14 (chann3_vid1 01:30: an iceberg at sea in a snow-mountain story): a frozen film keeps its snow
# (BIOME_NO's "snow" is for the tropical regions: it refused 621 of 886 frozen clips); '# BIOME mountain' shows only
# mountain landscape + mountain animals: no sea / coast / sea ice / tundra caption, no polar or domestic species
BIOME_NO_REGION = {"frozen": tuple(w for w in BIOME_NO if w != "snow")}
MOUNTAIN_NO = ("ocean", "sea", "sea ice", "pack ice", "ice floe", "floe", "iceberg", "glacier lagoon", "lagoon", "coast",
               "coastline", "coastal", "beach", "fjord", "harbor", "harbour", "wave", "surf",
               "underwater", "whale", "orca", "seal", "walrus", "penguin", "polar bear", "sea lion", "puffin", "arctic",
               "antarctic", "antarctica", "sled", "husky", "snowmobile", "ski", "skier", "ski lift", "chairlift",
               "cable car", "hiker", "climber", "tent")  # people's things on a mountain: never in the wild story
MOUNTAIN_LAND_NO = ("tundra",)  # flat tundra scenery; a mountain goat on "rocky tundra" (alpine) still passes
MOUNTAIN_SP_NO = frozenset({"penguin", "gentoo penguin", "adelie penguin", "chinstrap penguin", "emperor penguin",
                            "king penguin", "polar bear", "leopard seal", "seal", "sea lion", "walrus", "orca", "whale",
                            "muskox", "arctic fox", "seabird", "gull", "puffin", "woolly mammoth", "elephant", "dog",
                            "horse", "highland cattle"})
SEA_OF = re.compile(r"\bsea of (?:[a-z-]+ ){0,3}?(?:clouds?|mist|fog)\b")  # "a sea of clouds" above the peaks is mountain scenery
BIOME_WORDS = {"mountain": r"\b(mountains?|cliffs?|ledges?|scree|ridges?|peaks?|summits?|gully|gullies|crags?|ibex|"
                           r"snow leopards?|markhor|tahr|himalaya\w*|alpine|alps)\b",
               "polar": r"\b(floes?|pack ice|sea ice|icebergs?|walrus\w*|polar bears?|penguins?|seals?|ocean|sea|"
                        r"arctic|antarctic\w*|tundra|whales?|orcas?)\b"}
FILM = {"no": BIOME_NO, "cap_no": (), "sp_no": frozenset()}  # this film's biome gate (set_biome, main)
SCENERY_NO = ("road", "dirt road", "vehicle", "safari vehicle", "jeep", "truck", "car", "tourist", "fence", "power line",
              "pylon", "telegraph pole")  # landscape slots (sp=none: opener, intro outro, side shots) never show people's things


@functools.lru_cache(maxsize=None)
def words_re(words):
    """Whole words (+ -s / -es / -y / -ed / -ing): 'male lion' never matches 'female lion', 'zoo' never 'zoom',
    'snow' still matches 'snowy', 'cub' 'cubs' (2026-11-05: no=male_lion refused every lioness)."""
    return re.compile(r"\b(?:" + "|".join(re.escape(w.lower()) for w in words) + r")(?:s|es|y|ed|ing)?\b") if words else None


PIN_WARNED = set()  # (slot, pin) already warned: a pin with 0 usable clips is planned without it
# 2026-11-07: clips tagged species lion whose caption says another cat (sibling films: cougars on lioness lines)
LION_NOT = ("cougar", "mountain lion", "puma", "sea lion")


def has_word(cap, words):
    rx = words_re(tuple(words))
    return bool(rx and rx.search(cap))
BED_MIN = 20.0  # s: shortest file used as an A3-A5 bed / layer (africa_1: 1-6 s calls were picked and skipped by place)
WPS = 2.5  # narrator speed (words/s) for VO spans before the audio exists; tune if VO ● looks off after vo-sync
AUDIO_POOL = {3: ("ambience_sound", "Nature_sound"), 4: ("ambience_sound", "Nature_sound"),
              5: ("ambience_sound", "Nature_sound"), 6: ("Nature_sound", "SXF"),
              7: ("tense_music", "music"), 8: ("SXF", "Nature_sound"), 9: ("SXF", "Nature_sound")}


def tc(s):
    return f"{int(s // 60):02d}:{s % 60:04.1f}"


# ------------------------------------------------------------------ spec
def parse_filter(s, n):
    f = {}
    for tok in s.split():
        k, _, v = tok.partition("=")
        assert k in KEYS and v, f"spec line {n}: bad filter token {tok!r} (keys: {sorted(KEYS)})"
        f[k] = [x.replace("_", " ") if k in ("sp", "kw", "no") else x for x in v.split(",")]  # no=male_lion
        assert k != "look" or set(f[k]) <= set(LOOKS), f"spec line {n}: look={v} not in {sorted(LOOKS)}"
        assert k != "sex" or set(f[k]) <= set(SEX_CAP), f"spec line {n}: sex={v} not in {sorted(SEX_CAP)}"
        assert k != "age" or set(f[k]) <= set(AGE_CAP), f"spec line {n}: age={v} not in {sorted(AGE_CAP)}"
        assert k != "out" or f[k] == ["kill"], f"spec line {n}: out={v}: only out=kill (default = no kill on screen)"
    return f


def parse_audio(s, n):
    out = []
    for tok in s.split():
        if tok == "·":
            continue
        m = re.fullmatch(r"A(\d+)=(\S+)", tok)
        assert m, f"spec line {n}: bad audio token {tok!r} (use A6=bird,call)"
        assert 3 <= int(m[1]) <= 9, f"spec line {n}: audio only on A3-A9 (A2 = narration), got A{m[1]}"
        out.append({"track": int(m[1]), "kw": [k.replace("_", " ").lower() for k in m[2].split(",")]})
    return out


def parse_spec(text):
    end, intro, blocks, cur, errs = None, INTRO_MIN, {}, None, []
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        try:  # collect every bad line: one fix pass instead of one re-run per error
            if m := re.match(r"#\s*END\s+([\d:.]+)", s):
                end = parse_clock(m[1])
            elif m := re.match(r"#\s*INTRO\s+([\d:.]+)", s):
                intro = parse_clock(m[1])
                assert INTRO_MIN <= intro <= INTRO_MAX, f"spec line {n}: INTRO {m[1]} not in 0:15-2:00"
            elif m := re.match(r"#\s*OPENER\s+(.+)", s):  # the shot before the narrator (build(), OPENER)
                p = [x.strip() for x in m[1].split("|")]
                assert len(p) == 3 and p[1] in SRC, f"spec line {n}: need '# OPENER shot | src | filter'"
                blocks[0] = (p[0], p[1], parse_filter(p[2], n))
            elif s.startswith("## "):
                cur = int(s[3:]); blocks[cur] = []
            elif s and not s.startswith("#"):
                p = [x.strip() for x in s.split("|")]
                assert cur is not None and len(p) == 5, f"spec line {n}: need 'dur | shot | src | filter | audio' under '## N'"
                assert p[2] in SRC, f"spec line {n}: src {p[2]!r} not in {sorted(SRC)}"
                blocks[cur].append((p[0], p[1], p[2], parse_filter(p[3], n), parse_audio(p[4], n)))
        except AssertionError as e:
            errs.append(str(e))
    assert not errs, "\n".join(errs)
    return end, intro, blocks


def spec_meta(text, end=None, intro=INTRO_MIN):
    """Optional headers: '# OPENING landscape|action', '# BIOME savanna|rainforest', '# FAST_UNTIL m:ss',
    '# STORY n m:ss' (start of story n), '# TURN' under a '## N' (a change of advantage the author marked).
    Missing = old behaviour (landscape opening, one HOOK/BODY report)."""
    meta, errs, cur = {"opening": "landscape", "biome": None, "look": None, "fast": None, "stories": [], "turns": set(),
                       "story_no": {}, "action": None, "hook": bool(re.search(r"^\s*#\s*HOOK\b", text, re.M))}, [], None
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        try:
            if m := re.match(r"#\s*OPENING\s+(\S+)", s):
                meta["opening"] = m[1].lower()
                assert meta["opening"] in OPENINGS, f"spec line {n}: OPENING {m[1]!r} not in {sorted(OPENINGS)}"
            elif m := re.match(r"#\s*BIOME\s+(\S+)", s):
                meta["biome"] = m[1].lower()
                assert meta["biome"] in BIOMES, f"spec line {n}: BIOME {m[1]!r} not in {sorted(BIOMES)}"
            elif m := re.match(r"#\s*LOOK\s+(\S+)", s):
                meta["look"] = m[1].lower()
                assert meta["look"] in LOOKS, f"spec line {n}: LOOK {m[1]!r} not in {sorted(LOOKS)}"
            elif m := re.match(r"#\s*FAST_UNTIL\s+([\d:.]+)", s):
                meta["fast"] = parse_clock(m[1])
            elif m := re.match(r"#\s*ACTION\s+([\d:.]+)\s*-\s*([\d:.]+)", s):  # intro action window (user 2026-10-28)
                meta["action"] = (parse_clock(m[1]), parse_clock(m[2]))
                assert meta["action"][0] < meta["action"][1], f"spec line {n}: ACTION needs start < end"
            elif m := re.match(r"#\s*STORY\s+(\d+)\s+([\d:.]+)(.*)", s):
                meta["stories"].append((int(m[1]), parse_clock(m[2])))
                if m[3].strip():  # '# STORY 2 06:30 no=river,crocodile': what this story's place / time never shows
                    f = parse_filter(m[3], n)
                    assert set(f) == {"no"}, f"spec line {n}: a STORY line takes only no=..."
                    meta["story_no"][int(m[1])] = f["no"]
            elif s.startswith("## "):
                cur = int(s[3:])
            elif re.match(r"#\s*TURN\b", s):
                assert cur is not None, f"spec line {n}: '# TURN' belongs under a '## N'"
                meta["turns"].add(cur)
        except (AssertionError, ValueError) as e:
            errs.append(str(e))
    st = meta["stories"]
    if st:
        if [k for k, _ in st] != list(range(1, len(st) + 1)) or any(b[1] <= a[1] for a, b in zip(st, st[1:])):
            errs.append("spec: '# STORY n m:ss' must number 1, 2, 3... with rising times")
        elif st[0][1] < intro or (end and st[-1][1] >= end):
            errs.append(f"spec: STORY times must lie between INTRO ({tc(intro)}) and END")
    assert not errs, "\n".join(errs)
    return meta


def story_rules(slots, meta):
    """A story's no= (its '# STORY' line) joins the no= of every slot from that story's start to the next one."""
    for s in slots:
        k = max((k for k, t in meta["stories"] if t <= s["start"]), default=None)
        if extra := meta["story_no"].get(k):  # new dict: the parts of one line share their filter
            s["filter"] = {**s["filter"], "no": s["filter"].get("no", []) + [x for x in extra if x not in s["filter"].get("no", [])]}


def story_report(slots, meta, intro, end, docs=False):
    """Per chapter (HOOK 0..STORY 1, STORY n..) numbers from the plan; what a machine cannot see says 'chưa xác minh'."""
    cuts = [0.0] + [t for _, t in meta["stories"]] + [end]
    names = ["INTRO" if docs else "HOOK"] + [f"{'CHAPTER' if docs else 'STORY'} {k}" for k, _ in meta["stories"]]
    if not meta["stories"]:
        cuts, names = [0.0, intro, end], ["HOOK", "BODY"]
    out = []
    for name, a, b in zip(names, cuts, cuts[1:]):
        sh = [s for s in slots if a <= s["start"] < b and s["src"] != "GFX"]
        if not sh:
            continue
        foot = sum(s["dur"] for s in sh)
        turns = len({s["line"] for s in sh} & meta["turns"])
        out.append(f"{name} {tc(a)}-{tc(b)}: {len(sh)} shots / {foot:.0f}s footage, "
                   f"<=2s {sum(s['dur'] <= SHORT_T for s in sh) / len(sh):.0%}, >=3.5s {sum(s['dur'] >= LONG_T for s in sh) / len(sh):.0%}; "
                   f"side {sum(s['dur'] for s in sh if is_side(s)):.0f}s; no size/space filter {sum(not s['filter'].get('size') for s in sh)}; "
                   f"THIẾU {sum(s.get('status') == 'THIEU' for s in sh)}, audio THIẾU "
                   f"{sum(e.get('status') == 'THIEU' for s in sh for e in s['audio'])}; "
                   f"VO-free {sum(not s.get('vo') for s in sh)} shots"
                   + ("" if docs else "; marked turns " + str(turns) if turns else "; marked turns 0 (chưa xác minh: add '# TURN' under the ## where advantage changes)"))
    return out


def set_biome(region, meta, text):
    """The film's biome gate (FILM) -> its biome. A frozen film is 'mountain' or 'polar': its '# BIOME' header, else
    (old specs say savanna) the FILM / BIBLE / CAST header words decide (user 2026-11-14)."""
    b, own = meta["biome"], REGION_BIOMES.get(region)
    FILM.update(no=BIOME_NO_REGION.get(region, BIOME_NO), cap_no=(), sp_no=frozenset())
    if not own:
        assert b not in ("mountain", "polar"), f"spec: BIOME {b} belongs to a frozen film, REGION is {region}"
        return b
    if b not in own:
        head = "\n".join(ln for ln in text.splitlines() if re.match(r"\s*#\s*(FILM|BIBLE|CAST)\b", ln))
        n = {k: len(re.findall(rx, head, re.I)) for k, rx in BIOME_WORDS.items()}
        b = meta["biome"] = "mountain" if n["mountain"] >= n["polar"] else "polar"
        print(f"biome: {b} (from the spec's FILM / BIBLE words {n}; write '# BIOME {b}' in the beats)")
    if b == "mountain":
        FILM.update(cap_no=MOUNTAIN_NO, sp_no=MOUNTAIN_SP_NO)
    return b


def spec_region(text):
    """'# REGION africa' in the spec -> 'africa'; no line -> 'amazon' (videos before 2026-10-20)."""
    m = re.search(r"^\s*#\s*REGION\s+(\S+)", text, re.M | re.I)
    region = (region_id(m[1]) or m[1].lower()) if m else "amazon"  # himalaya = frozen (user 2026-11-12)
    assert region in REGIONS, f"spec: REGION {region!r} not in {REGIONS}"
    return region


SEQ_W = (1.25, 0.8, 1.05, 0.9, 1.2, 0.85, 1.1, 0.75)  # 'NxK' sequence: uneven part lengths, never a metronome


def seq(d):
    """'3.5' -> ('3.5', 1); '12x4' / '*x5' -> 12 s (or the rest) as 4 / 5 shots of the same need and filter,
    each its own slot (different clips), audio on the first (africa_1, 2026-10-21: 45 s slots, half without voice).
    '12x4 same' (2026-10-23): the K shots are consecutive parts of ONE clip (one action that really continues:
    stalk -> lunge -> miss), cut where the parts meet; no clip long enough -> K separate picks as without 'same'."""
    m = re.fullmatch(r"(\*|[\d.]+)x(\d+)(\s+same)?", d)
    return (m[1], int(m[2]), bool(m[3])) if m else (d, 1, False)


TAIL_MAX = 8.0  # after the last narrator word only 1-2 V1 shots, then the film ends (user 2026-12-11)


def film_end(end, vo):
    """Timeline end: '# END' (None = last sentence end + 2 s), never more than TAIL_MAX past the last sentence."""
    return min(end or vo[-1][1] + 2.0, vo[-1][1] + TAIL_MAX)


def build(starts, end, blocks, intro=INTRO_MIN):
    """starts = sentence start times; returns slots filling [0 .. end] exactly. Narration from >= OPEN_MIN s (VO_START,
    user 2026-10-25): one opener shot holds 0:00 until sentence 1 (OPENER or the spec's '# OPENER'), and the beds /
    music of ## 1's first line start under it."""
    opener = blocks.get(0)
    blocks = {k: v for k, v in blocks.items() if k}
    assert sorted(blocks) == list(range(1, len(starts) + 1)), \
        f"spec must cover sentences 1..{len(starts)}, missing {sorted(set(range(1, len(starts) + 1)) - set(blocks))}"
    lead = starts[0] >= OPEN_MIN
    bounds = [starts[0] if lead else 0.0] + starts[1:] + [end]
    slots, errs = [], []
    if lead:
        need, src, flt = opener or OPENER
        slots.append({"slot": 1, "line": 1, "start": 0.0, "dur": round(starts[0], 2), "need": need, "src": src,
                      "filter": flt, "audio": [], "intro": True, "opener": True})
    for i in range(1, len(starts) + 1):
        t0, t1 = bounds[i - 1], bounds[i]
        rest = (t1 - t0) - sum(float(seq(b[0])[0]) for b in blocks[i] if seq(b[0])[0] != "*")
        stars = [seq(b[0])[1] for b in blocks[i] if seq(b[0])[0] == "*"]
        if len(stars) != 1:
            errs.append(f"## {i}: exactly one '*' shot")
        elif rest < SHOT_MIN * stars[0]:
            errs.append(f"## {i}: '*' shot only {rest:.1f}s for {stars[0]} shot(s) (slot {t1 - t0:.1f}s)")
        if errs:
            continue
        t = t0
        for d, need, src, flt, audio in blocks[i]:
            base, k, same = seq(d)
            total = rest if base == "*" else float(base)
            w = SEQ_W[:k] if k <= len(SEQ_W) else (SEQ_W * (k // len(SEQ_W) + 1))[:k]
            chain = f"{i}:{len(slots) + 1}" if same and k > 1 else None
            for j, x in enumerate(w if k > 1 else (1.0,)):
                dur = total * x / sum(w) if k > 1 else total
                slots.append({"slot": len(slots) + 1, "line": i, "start": round(t, 2), "dur": round(dur, 2),
                              "need": need, "src": src, "filter": flt, "audio": audio if j == 0 else [],
                              "intro": t < intro - 0.005, **({"chain": chain} if chain else {})})  # INTRO is to 0.01 s
                t += dur
        assert abs(t - t1) < 1e-6
    assert not errs, "\n".join(errs)
    if lead and len(slots) > 1:  # beds / music start with the film, under the opener
        o, f = slots[0], slots[1]
        o["audio"] = [e for e in f["audio"] if e["track"] in (3, 4, 5, 7)]
        f["audio"] = [e for e in f["audio"] if e["track"] not in (3, 4, 5, 7)]
    return slots


def is_side(s):
    """Side shot = footage without a [tag] main character: scenery, birds, insects, a friendly other species..."""
    return s["src"] != "GFX" and not s.get("need", "").startswith("[")


def check_side(slots):
    """Spec check after the intro: side shots stay a seasoning, the main characters carry the film."""
    ih = [s for s in slots if s.get("intro") and s["src"] != "GFX"]
    if sum(s["dur"] for s in ih) > INTRO_LEGACY:  # long cold open: scenery must not take it over
        tot, side = sum(s["dur"] for s in ih), sum(s["dur"] for s in ih if is_side(s))
        assert side <= (1 - INTRO_CHAR) * tot, (
            f"intro: {side:.0f}s of {tot:.0f}s are side shots; a long INTRO needs >= {INTRO_CHAR:.0%} on [tag] character "
            "shots (who, the threat, where, the open question)")
    body = [s for s in slots if not s.get("intro")]
    if not body:
        return 0.0
    total = sum(s["dur"] for s in body if s["src"] != "GFX")
    st = sum(s["dur"] for s in body if is_side(s))
    per = Counter()
    for s in body:
        per[s["line"]] += s["dur"] if is_side(s) else 0
    assert st <= SIDE_MAX * total, (f"side shots after the intro {st:.0f}s = {st / total:.0%} of footage "
                                    f"(max {SIDE_MAX:.0%}); turn some into character shots, most side time in ## "
                                    + ", ".join(f"{k} ({v:.0f}s)" for k, v in per.most_common(8)))
    run, run3, long_runs = [], [], []
    for s in body + [{"src": "GFX"}]:  # sentinel closes the last run
        if is_side(s):
            run.append(s); continue
        if len(run) > SIDE_RUN:  # every run at once (2026-11-05: one per plan run cost 3 extra runs)
            long_runs.append(f"## {run[0]['line']}-{run[-1]['line']} ({len(run)})")
        if len(run) == 3:
            run3.append(run[0])
        run = []
    assert not long_runs, (f"side shots in a row (max {SIDE_RUN}; put a character shot between them, or tag the "
                           f"animal with a '# CAST' line): {', '.join(long_runs)}")
    span = body[-1]["start"] + body[-1]["dur"] - body[0]["start"]
    assert len(run3) <= max(1, span // RUN3_EVERY), (
        f"{len(run3)} runs of 3 side shots (## {', '.join(str(r['line']) for r in run3)}); "
        f"max one per {RUN3_EVERY / 60:.0f} min, make the others 1-2")
    return st / total


def check_rhythm(slots):
    """Spec check: shot lengths follow the story (hold, flash, burst), not a metronome. Only absurd lengths are errors;
    the rest (outside the type's range: fa_ 1.2-6 s, f_ body 4-12 s; flat runs, short/long mix) is returned as
    warnings -> (short, long_, warnings). Bounds: s['lim'] (main(), vtypes.shot_lim), else fa_."""
    sh = [s for s in slots if s["src"] != "GFX"]
    lim = lambda s: s.get("lim", SHOT)  # noqa: E731
    bad = lambda s, lo, hi: not lim(s)[lo] <= s["dur"] <= lim(s)[hi]  # noqa: E731
    rng = lambda xs, lo, hi: "/".join(sorted({f"{lim(s)[lo]:.1f}-{lim(s)[hi]:.1f}" for s in xs}))  # noqa: E731
    if out := [s for s in sh if bad(s, 0, 3)]:
        raise AssertionError(f"shots outside {rng(out, 0, 3)}s (split a long '*' into a sequence) in ## "
                             + ", ".join(f"{s['line']} ({s['dur']:.1f}s)" for s in out))
    warn = []
    if out := [s for s in sh if bad(s, 1, 2) and not s.get("seedance")]:
        warn.append(f"shots outside {rng(out, 1, 2)}s (fine for a hold or a flash when the footage reads) in ## "
                    + ", ".join(f"{s['line']} ({s['dur']:.1f}s)" for s in out))
    flat = [f"{sh[k]['line']}-{sh[k + FLAT - 1]['line']}" for k in range(len(sh) - FLAT + 1)
            if max(d := [s["dur"] for s in sh[k:k + FLAT]]) - min(d) < FLAT_SPAN]
    if flat:
        warn.append(f"{FLAT} shots of the same length in a row (metronome?) in ## " + ", ".join(flat))
    return (sum(s["dur"] <= SHORT_T for s in sh) / len(sh), sum(s["dur"] >= LONG_T for s in sh) / len(sh), warn)


def check_opening(slots, mode="landscape"):
    """Spec check. landscape (legacy default): the film opens on a landscape held a little longer than the shots after it.
    action ('# OPENING action'): the first footage shot is a real event (an animal doing run/fight/attack/hunt/stalk/jump)
    and a wide/medium/aerial shot with an animal that places who is where starts within OPEN_WIDE_T s."""
    sh = [s for s in slots if s["src"] != "GFX"]
    if sh and sh[0].get("opener"):  # build()'s opener: the epic shot; the form rules start after it
        f, size = sh[0]["filter"], set(sh[0]["filter"].get("size", []))
        assert size and (size <= {"wide", "aerial"} if f.get("sp") == ["none"] else size <= OPENER_FACE), (
            f"# OPENER: landscape / sun / sky (sp=none size=wide/aerial) or an animal's face close-up "
            f"(sp=<animal> size={'/'.join(sorted(OPENER_FACE))}); now filter {f}")
        if mode != "action":
            return
        sh = sh[1:]
    if not sh:
        return
    o, f = sh[0], sh[0]["filter"]
    if mode == "action":
        assert f.get("sp", ["none"]) != ["none"] and set(f.get("act", [])) & OPEN_ACT, (
            f"## {o['line']}: OPENING action: the first shot needs sp=<animal> and act in {sorted(OPEN_ACT)}; now filter {f}")
        assert any(s["start"] <= OPEN_WIDE_T and s["filter"].get("sp", ["none"]) != ["none"]
                   and set(s["filter"].get("size", [])) & {"wide", "medium", "aerial"} for s in sh[1:]), (
            f"OPENING action: no wide/medium/aerial shot with an animal before {OPEN_WIDE_T:.0f}s that shows where "
            "predator, prey and the way out are")
        return
    longest = max((s["dur"] for s in sh[1:] if s.get("intro")), default=0.0)
    assert f.get("sp") == ["none"] and set(f.get("size", [])) & {"wide", "aerial"} and not set(f.get("size", [])) - {"wide", "aerial"} \
        and OPEN_MIN <= o["dur"] <= OPEN_MAX and o["dur"] > longest, (
        f"## {o['line']}: first shot must be a landscape (sp=none size=wide/aerial) of {OPEN_MIN:.0f}-{OPEN_MAX:.0f}s, "
        f"longer than every other intro shot ({longest:.1f}s); now {o['dur']:.1f}s, filter {f}")


def snap_intro(slots, intro, m, t_m, opening="landscape"):
    """Beat cuts in the intro (user 2026-10-17): every cut from the music entry t_m to the first story shot moves onto
    the intro music - nearest hit B3+ (stronger wins a near tie), else bar line, else beat. The A7 entry, cuts before
    it and the slot end never move; every shot keeps >= SHOT_MIN; the opening-shot rule still holds. -> summary."""
    ok = m["conf"] >= 0.15  # below: free tempo, the grid is noise, trust the hits only
    # ponytail: 0.15 checked on 2 trailers only (100 / 170 BPM right at conf 0.16 / 0.25); raise it if bars land off
    hits = [(e["t"] + t_m, e["level"]) for e in m["events"] if e["level"] >= 3]
    bars, bts = ([x + t_m for x in m["bars"]], [x + t_m for x in m["beats"]]) if ok else ([], [])
    last = next((k for k, s in enumerate(slots) if not s.get("intro")), len(slots) - 1)
    a7 = {s["start"] for s in slots if any(e["track"] == 7 for e in s["audio"])}
    kinds, shifts, left = Counter(), [], []
    for k in range(1, last + 1):
        p, s, b = slots[k - 1], slots[k], slots[k]["start"]
        if b <= t_m + 0.5 or b in a7:
            continue
        lo, hi = p["start"] + SHOT_MIN, b + s["dur"] - SHOT_MIN
        opts = ([(abs(t - b) - 0.05 * lv, f"hit B{lv}", t) for t, lv in hits if abs(t - b) <= HIT_WIN]
                or [(abs(t - b), "bar", t) for t in bars if abs(t - b) <= HIT_WIN]
                or [(abs(t - b), "beat", t) for t in bts if abs(t - b) <= BEAT_WIN])
        for _, kind, t in sorted(o for o in opts if lo <= o[2] <= hi):
            old = (p["dur"], s["start"], s["dur"])
            p["dur"], s["start"], s["dur"] = round(t - p["start"], 2), round(t, 2), round(b + s["dur"] - t, 2)
            try:
                check_opening(slots, opening)
            except AssertionError:
                p["dur"], s["start"], s["dur"] = old
                continue
            kinds[kind.split()[0]] += 1; shifts.append(abs(t - b))
            break
        else:
            left.append(f"##{s['line']} {tc(b)}")
    n = sum(kinds.values())
    return (f"{n}/{n + len(left)} intro cuts on the music (" + ", ".join(f"{k} {v}" for k, v in kinds.items())
            + f"), max shift {max(shifts, default=0):.2f}s" + (f"; not on a beat: {', '.join(left)}" if left else ""))


CUT_MIN, CUT_MAX, CUT_AIM = INTRO_SHOT[1], INTRO_SHOT[2], 3.0  # intro animal shots over 6 s: pieces of 1.5-6 s on the music (user 2026-12-20)


def split_intro(slots, m, t_m):
    """Epic intro (user 2026-10-22, africa_1): every intro shot with an animal longer than CUT_MAX after the music
    entry is cut into pieces of CUT_MIN-CUT_MAX s, each cut on the music: a hit B3+ (bonus), a bar line, a beat
    (bonus smaller), else the plain CUT_AIM point. Pieces keep need + filter (highlights() fills each with another
    later chase / fight); the audio cues stay on the first piece. -> number of new cuts."""
    pts = [(e["t"] + t_m, 0.35) for e in m["events"] if e["level"] >= 3]
    if m["conf"] >= 0.15:
        pts += [(x + t_m, 0.2) for x in m["bars"]] + [(x + t_m, 0.1) for x in m["beats"]]
    out, n = [], 0
    for s in slots:
        out.append(s)
        if not s.get("intro") or s.get("opener") or s["filter"].get("sp", ["none"]) == ["none"] or s["src"] == "GFX" or s["start"] < t_m:
            continue
        while out[-1]["dur"] > CUT_MAX:
            p = out[-1]
            lo, hi = p["start"] + CUT_MIN, min(p["start"] + CUT_MAX, p["start"] + p["dur"] - CUT_MIN)
            c = [(abs(t - p["start"] - CUT_AIM) - w, t) for t, w in pts if lo <= t <= hi]
            t = round(min(c)[1] if c else p["start"] + min(CUT_AIM, p["dur"] / 2), 2)
            end = p["start"] + p["dur"]
            p["dur"] = round(t - p["start"], 2)
            out.append(dict(p, start=t, dur=round(end - t, 2), audio=[]))
            n += 1
    slots[:] = out
    for k, s in enumerate(slots, 1):
        s["slot"] = k
    return n


LAND_OUT, FADE_OUT, FADE_IN = 4.0, 1.5, 2.5  # s: last intro landscape, its fade to black, story 1's fade from black
GAP_BLACK = 0.6  # s of black between them, ambience only (user 2026-10-26; place.py --intro pre-laps story 1's bed)


def intro_outro(slots, music_end):
    """Intro ends with its music (user 2026-10-22, africa_1): the intro's last LAND_OUT s become one landscape that
    fades to black at the music end; story 1's first shot (a landscape) starts GAP_BLACK later and fades in from black, held
    until its own end. Intro shots after the landscape start are dropped, their audio cues move onto it. -> summary."""
    first = next((k for k, s in enumerate(slots) if not s.get("intro")), None)
    if first is None or first == 0:
        return "intro outro: no story after the intro"
    F = slots[first]
    story_land = F["filter"].get("sp") == ["none"]
    # only story 1's landscape can move up under an early music end; else the intro runs to story 1 (africa_4: a 32 s
    # first cue cut the intro at 0:32 and left 0:32-1:30 black under the narrator)
    end = min(music_end, F["start"]) if story_land else F["start"]
    cut = end - LAND_OUT
    keep = [s for s in slots[:first] if s["start"] + CUT_MIN <= cut]
    if not keep:
        return "intro outro: intro shorter than the landscape, left as is"
    keep[-1]["dur"] = round(cut - keep[-1]["start"], 2)
    gone = slots[len(keep):first]
    land = {"line": gone[0]["line"] if gone else keep[-1]["line"], "start": round(cut, 2), "dur": LAND_OUT,
            "need": "Landscape kết intro, tối dần khi nhạc intro hết", "src": "real", "intro": True,
            "filter": {"sp": ["none"], "size": ["aerial", "wide"]},
            "audio": [e for s in gone for e in s["audio"] if e["track"] != 7],  # an A7 'off' there would cut the music
            "fade_out": FADE_OUT}
    if story_land:
        F["dur"], F["start"] = round(F["start"] + F["dur"] - end, 2), round(end, 2)
        F["fade_in"] = FADE_IN
    gap = GAP_BLACK if F["dur"] > 2 * GAP_BLACK else 0.0  # V1 left empty: black after the fade-out
    F["start"], F["dur"] = round(F["start"] + gap, 2), round(F["dur"] - gap, 2)
    slots[:] = keep + [land] + slots[first:]
    for k, s in enumerate(slots, 1):
        s["slot"] = k
    return (f"intro outro: intro music ends {tc(music_end)}; landscape {tc(cut)}-{tc(end)} fades out {FADE_OUT}s, "
            f"{gap}s black; "
            + (f"story 1 opens on its landscape from {tc(F['start'])} ({F['dur']}s, fade in {FADE_IN}s)" if story_land else
               f"story 1's first shot is not a landscape (spec ## {F['line']}): no fade-in, write one first"))


def intro_music(slots, work, intro):
    """Intro music (user 2026-10-25; part of the new-video run since 2026-10-31): <work>/intro_music.json = one track fitted to 0:00 -> story 1 (intro.py fit).
    It replaces every A7 cue of the intro and ends where story 1 starts: intro end = music end."""
    p = work / "intro_music.json"
    if not p.exists():
        return "intro music: library pick (intro.py not run yet)"
    j = json.loads(p.read_text("utf-8"))
    for s in slots:
        if s.get("intro"):
            s["audio"] = [e for e in s["audio"] if e["track"] != 7]
    at, i = float(j.get("start", 0.0)), j.get("impact")  # intro.py: the music starts on the impact's hit / after the black
    if at and slots[0].get("opener"):  # user 2026-11-06 / 2026-12-17: black 0:00 -> the opener (+ riser -> impact when i)
        o = slots[0]
        slots.insert(0, {"slot": 1, "line": o["line"], "start": 0.0, "dur": at, "src": "GFX", "filter": {}, "audio": [],
                         "need": "Đen: riser -> impact (A9), shot mở đầu vào đúng cú hit" if i else "Đen, shot mở đầu fade in",
                         "intro": True, "black": True})
        o["start"], o["dur"] = at, round(o["dur"] - at, 2)
        for k, s in enumerate(slots, 1):
            s["slot"] = k
    slots[0]["audio"].append({"track": 7, "kw": ["intro"], "status": "OK", "path": j["source"], "dur": j["len"],
                              "fixed": True, "pieces": j["pieces"], "xf": j["xf"], "fade": j["fade"], "at": at})
    if i and slots[0].get("black"):  # A9: the riser into the impact, the hit on `at`
        slots[0]["audio"].append({"track": 9, "kw": ["impact"], "status": "OK", "path": i["path"], "dur": i["dur"],
                                  "src_in": i["src_in"], "fixed": True, "fades": [0.08, 0.5]})
    f = next((s for s in slots if not s.get("intro")), None)  # body start, as intro.py story1()
    story1 = j["len"] + at if not f else intro if f["filter"].get("sp") == ["none"] else f["start"]
    return (f"intro music: {Path(j['source']).name} fitted to {tc(j['len'])} from {tc(at)} ({j['how']})"
            + (f"; impact {Path(i['path']).name[:40]} (black 0:00 -> hit {tc(at)})" if i and slots[0].get("black") else
               f"; black 0:00 -> {tc(at)}" if slots[0].get("black") else "")
            + ("; impact but no 0:00 opener (narration before 0:03.6): music from 0:00 -> run intro.py again" if i and not slots[0].get("black") else "")
            + (f"; STALE: story 1 now starts {tc(story1)} -> run intro.py again" if abs(story1 - j["len"] - at) > 0.1 else ""))


def intro_beats(slots, intro, opening="landscape", style="trailer"):
    """Snap the intro cuts to the A7 music plan.py picked for the intro (its own track, placed from the file start).
    style 'docs' (vtypes.INTRO, style 2): the cuts stay on the narrator; the intro ends like style 1 (landscape outro,
    black gap, story 1 from black; user 2026-12-17), its music fitted to story 1."""
    if style == "docs":
        return "intro beat: - (docs intro: cuts on the narrator)\n" + intro_outro(slots, intro)
    cue = next(((s["start"], e) for s in slots if s["start"] < intro for e in s["audio"]
                if e["track"] == 7 and e.get("status") == "OK"), None)
    if not cue:
        return "intro beat: no A7 music under the intro (spec: A7 cue on the first intro shot); cuts as written"
    t_m, e = cue
    t_m += e.get("at", 0.0)  # the music starts on the impact's hit
    try:  # whole track (<= 4 min): a slow 15 s opening alone gives no tempo
        if e.get("pieces"):  # intro.py: the source's bar pieces as A7 plays them (no fitted file)
            import numpy as np
            a = beats.decode(e["path"])
            a = np.concatenate([a[int(x * beats.SR):int(y * beats.SR)] for x, y in e["pieces"]])[:int(e["dur"] * beats.SR)]
        else:
            a = beats.decode(e["path"], 0, 240.0)
        m = beats.analyse(a)
    except Exception as x:  # noqa: BLE001  ffmpeg / file trouble: the plan still works, cuts stay as written
        return f"intro beat: {Path(e['path']).name} not readable ({x}); cuts as written"
    msg = snap_intro(slots, intro, m, t_m, opening)
    msg = (f"intro beat: {Path(e['path']).name} {m['bpm']} BPM (conf {m['conf']}) from {tc(t_m)}; {msg}; "
           f"{split_intro(slots, m, t_m)} extra cuts on the music in animal shots (pieces {CUT_MIN}-{CUT_MAX}s)")
    # the intro's last A7 cue ends the intro music (one intro may hold several: africa_4 tense > chase > calm);
    # place.py plays A7 from the file start, e['dur'] long
    m_end = max(s["start"] + x.get("at", 0.0) + x["dur"] for s in slots if s["start"] < intro for x in s["audio"]
                if x["track"] == 7 and x.get("status") == "OK")
    return msg + "\n" + intro_outro(slots, m_end)


# ------------------------------------------------------------------ footage match
SHOWN = {"logo", "watermark", "text"}  # on screen in every frame: a _check clip with these is never planned (delogo first)
ALTS = 4  # alternative clips per slot imported into the bins next to the chosen one (user 2026-10-21: options to swap)


def load_clips(region=None):
    """Tagged clips of the region's video roots only (user 2026-10-20: an Africa film never gets Amazon footage);
    None = every region (grade / match / yolo read the whole library)."""
    clips = []
    nl = ROOT / ".work" / "hide_logo" / "nologo.json"  # user 2026-10-30: a logo-free copy of a Z: original is used instead of it
    tail = lambda x: x.replace("/", "\\").lower().partition("\\unseen\\")[2] or x.lower()  # Z:\Unseen\.. = \\nas\share\Unseen\..  # noqa: E731
    swap = {tail(o): c for c, o in (json.loads(nl.read_text("utf-8")).items() if nl.exists() else [])
            if not o.upper().startswith("D:") and os.path.exists(c)}
    for name, (root, kind, source) in video_roots(region).items():
        if not index_of(root).exists():  # root never scanned yet (e.g. D:\AI_video\_africa before its first clip)
            continue
        for cid, c in json.loads(index_of(root).read_text("utf-8"))["clips"].items():
            t = c.get("tags") or {}
            # _check = holding folder (clips organize kept back: morph/blur/dark/unsure). User 2026-10-21: planned too,
            # by their tags, but never above WEAK (yellow marker = look first) and never with a logo/text on screen
            held = c["path"].replace("\\", "/").startswith("_check/")
            if held and SHOWN & set(t.get("issues") or []):
                continue
            if "bản quyền" in c["path"].lower():  # user 2026-10-28: AI_copyright\bản quyền films are never planned
                continue
            if c.get("vertical"):  # user 2026-11-14: clips shot vertical (phone) are never planned (scan_source flag)
                continue
            if t.get("caption"):
                c["hold"] = held
                c["abs"] = str(root / c["path"]); c["source"] = source; c["id"] = cid  # id = content hash, survives moves
                c["abs"] = swap.get(tail(c["abs"]), c["abs"])
                c["tags"]["species"] = [x.replace("_", " ") for x in c["tags"].get("species", [])]  # folder names
                clips.append(c)
    return clips


def usable(c):
    if "gen" in c:  # generated for a slot, already cut to its length: whole clip (no AI_TRIM / best / YOLO window)
        return 0.0, c["duration"]
    a, b = c["tags"].get("best") or [0, c["duration"]]
    if c["source"] == "ai":
        a, b = max(a, AI_TRIM), min(b, c["duration"] - AI_TRIM)
    y = c.get("yolo")
    if y and y["seen"] >= YOLO_SEEN:  # cut only where the subject is in frame (YOLO); low 'seen' = unreliable, ignored
        a, b = max(a, y["in"][0]), min(b, y["in"][1])
    return a, b


def yolo_pass(clips, cached=False):
    """Measure the candidate clips with YOLO (cached, local GPU), then trust its shot size over the tag.
    cached = cache only: --yolo-cached, and always for africa (4K ProRes on the NAS, africa_1: 6 h unfinished)."""
    try:
        import yolo
        new, sec = yolo.measure(clips, not cached)
    except ImportError as e:
        return f"yolo: skipped ({e}); tags only"
    n = 0
    for c in clips:
        y, t = c.get("yolo"), c["tags"]
        if not y or y["seen"] < YOLO_SEEN:
            continue
        n += 1
        if t.get("shot_size") != "aerial":
            t["shot_size"] = y["size"]
    return (f"yolo: {len(clips)} candidate clips, {new} measured now ({sec}s), {n} with subject window + measured size"
            + (" (cache only: unmeasured clips use tags only; yolo.py --warm measures them)" if cached else ""))


# Meaning of the shot text (Vietnamese) vs the clip caption (English): multilingual-e5-small of the memory gateway
# captions embedded once (cache keyed by clip id + caption). Ranking only (+-SEM_W/2 inside a band, rank_key);
# fit, the status and the hard filters are the tags' alone.
SEM_W = 0.04
SEM_LO, SEM_HI = 0.731, 0.805  # e5 cosine sim -> 0..1: demo_5 candidates p10 / p90 (2026-10-14)
SEM_CACHE = ROOT / ".work" / "doc_edit" / "caption_emb_e5small.npz"
SEM = {"need": {}, "clip": {}}  # need text -> unit vector, clip id -> unit vector; empty = semantic off


def need_text(need):
    return re.sub(r"\[[^\]]+\]\s*", "", need).strip()


def semantic(slots, clips):
    """Fill SEM for the slots' shot texts and the clips' captions. Any failure -> off (tags only)."""
    try:
        import numpy as np
        sys.path.insert(0, str(ROOT / ".work" / "tools"))
        from memory_gateway import embed
        old = dict(np.load(SEM_CACHE, allow_pickle=False)) if SEM_CACHE.exists() else {}
        keys = {c["id"]: f"{c['id']}|{c['tags']['caption']}" for c in clips}
        hit = {k: old[k] for k in keys.values() if k in old}
        todo = [c for c in clips if keys[c["id"]] not in hit]
        for i in range(0, len(todo), 256):
            part = todo[i:i + 256]
            for c, v in zip(part, embed([c["tags"]["caption"] for c in part], "passage")):
                hit[keys[c["id"]]] = np.asarray(v, dtype=np.float32)
        if todo:
            SEM_CACHE.parent.mkdir(parents=True, exist_ok=True)
            np.savez(SEM_CACHE, **hit)
        unit = lambda v: v / (np.linalg.norm(v) or 1.0)  # noqa: E731
        SEM["clip"] = {cid: unit(hit[k]) for cid, k in keys.items()}
        needs = sorted({need_text(s["need"]) for s in slots if s["src"] != "GFX"} - {""})
        SEM["need"] = {n: unit(np.asarray(v, dtype=np.float32)) for n, v in zip(needs, embed(needs, "query"))}
        return f"semantic: {len(needs)} shot texts vs {len(clips)} captions ({len(todo)} embedded now), +-{SEM_W / 2}"
    except Exception as e:  # noqa: BLE001
        SEM["need"], SEM["clip"] = {}, {}
        return f"semantic: off ({type(e).__name__}: {e}); tags only"


def sem_bonus(c, need):
    q, e = SEM["need"].get(need_text(need)), SEM["clip"].get(c.get("id"))
    if q is None or e is None:
        return 0.0
    x = min(1.0, max(0.0, (float(q @ e) - SEM_LO) / (SEM_HI - SEM_LO)))
    return SEM_W * (x - 0.5)


def clip_look(caption, green=None):
    """'desert' / 'green' / 'dry', None = mixed / unknown. desert from the caption; else the measured green share of
    the ground (ground_looks) when there is one; else the caption words (None = no look words or both)."""
    t = caption.lower()
    if re.search(LOOKS["desert"], t):
        return "desert"
    if green is not None:
        return "green" if green >= GREEN_MIN else "dry" if green <= DRY_MAX else None
    g, d = (bool(re.search(LOOKS[k], t)) for k in ("green", "dry"))
    return None if g == d else "green" if g else "dry"


LOOK_CACHE = ROOT / ".work" / "library" / "look.json"  # clip id -> green share of the ground in its tag sheet
SHEETS = ROOT / ".work" / "tag_source" / "sheets"
GREEN_MIN, DRY_MAX = 0.3, 0.1  # africa library 2026-10-22: captions 'dry' median 0.01 (p90 0.08), 'green' median 0.45


def green_share(p):
    """Green / (green + yellow-brown) of the vegetation pixels in the lower half of the 4 frames of a 2x2 tag sheet;
    None = too few vegetation pixels (water, sky, night)."""
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(p).convert("HSV").resize((240, 136)), dtype=np.float32)
    h, s, v = a[..., 0] * (360 / 255), a[..., 1] / 255, a[..., 2] / 255
    rows = np.zeros(h.shape, bool)
    rows[34:68] = rows[102:136] = True
    veg = rows & (s > 0.18) & (v > 0.15) & (v < 0.97)
    g, y = (veg & (h >= 65) & (h <= 165)).sum(), (veg & (h >= 18) & (h < 65)).sum()
    return round(float(g / (g + y)), 3) if g + y > 200 else None


def ground_looks(clips):
    """c['green'] for every clip with a tag sheet; new sheets are measured once (~90 clips/s) and cached."""
    cache = json.loads(LOOK_CACHE.read_text("utf-8")) if LOOK_CACHE.exists() else {}
    new = 0
    for c in clips:
        if c.get("id") not in cache and (SHEETS / f"{c.get('id')}.jpg").exists():
            cache[c["id"]] = green_share(SHEETS / f"{c['id']}.jpg"); new += 1
        c["green"] = cache.get(c.get("id"))
    if new:
        LOOK_CACHE.write_text(json.dumps(cache, sort_keys=True), "utf-8")
    n = Counter(clip_look(c["tags"]["caption"], c["green"]) for c in clips)
    return (f"ground look: {sum(c['green'] is not None for c in clips)} clips measured ({new} new); "
            f"green {n['green']}, dry {n['dry']}, desert {n['desert']}, mixed/unknown {n[None]}")


def trait(c, key, pats):
    """'female' / 'male' / 'young' / 'adult', 'mixed' (both in frame) or None (not visible): the tag when there."""
    v = c["tags"].get(key)
    if v and v != "unknown":
        return v
    hit = [k for k, p in pats.items() if re.search(p, c["tags"]["caption"], re.I)]
    return hit[0] if len(hit) == 1 else "mixed" if hit else None


def hard(c, f, own=True):
    """Story truth, before any score -> (reject reason or None, unsure traits ''/'sex'/'age'/'sex,age').
    own=False: the caller picked the species itself (fallback tiers); species not checked."""
    t = c["tags"]
    sp, cap = set(t.get("species", [])), t["caption"].lower()
    if own and "sp" in f:
        if f["sp"] == ["none"]:
            if sp and t.get("count") != "none":
                return "species", ""
        elif not set(f["sp"]) & sp:
            return "species", ""
        elif "lion" in f["sp"] and has_word(cap, LION_NOT):
            return "species", ""
    # caption + file name words: stock names say what the tags miss ("graceful-cheetah-at-the-zoo", "mountain-gazelle-...")
    capn = c.get("capn") or c.setdefault("capn", cap + " | " + re.sub(r"[-_]+", " ", Path(c.get("abs", "")).stem.lower()))
    if any(x in sp for x in f.get("no", [])) or has_word(capn, f.get("no", ())):
        return "no", ""
    if has_word(cap, FILM["no"]) or has_word(capn, NAME_NO) or (f.get("sp") == ["none"] and has_word(cap, SCENERY_NO)):  # temperate scenery never passes for a tropical film
        return "biome", ""
    if FILM["sp_no"]:  # mountain film: no sea / polar / people
        if sp & FILM["sp_no"] or has_word(SEA_OF.sub("", capn), FILM["cap_no"]) \
                or (not sp and has_word(cap, MOUNTAIN_LAND_NO)):
            return "biome", ""
    if "light" in f and ("night" in f["light"]) != (t.get("light") == "night"):
        return "night", ""
    if "look" in f and clip_look(t["caption"], c.get("green")) == "desert" and "desert" not in f["look"]:
        return "desert", ""
    acts = set(t.get("action") or [])
    if acts & set(f.get("xact", [])):
        return "xact", ""
    if not (set(f.get("sp", [])) - {"none"}) & sp:  # the slot's own animal is not in frame (scenery, companion)
        return None, ""
    out = t.get("outcome")  # tag-source vision field when there; older clips: caption words
    killed = out in ("catch", "kill") if out and out != "unknown" else bool(KILL.search(cap))
    if killed and "kill" not in f.get("out", []) and "eat" not in f.get("act", []):
        return "kill", ""
    if acts and acts <= STILL and acts_of(f.get("act", [])) & (STRIKE | {"hide"}):
        return "resting", ""
    unsure = []
    for k, pats in (("sex", SEX_CAP), ("age", AGE_CAP)):
        if k in f:
            v = trait(c, k, pats)
            if k == "age" and v is None:  # captions name calves / cubs when they are in frame (africa 2026-10-23:
                v = "adult"               # 375 of 445 wildebeest captions name no age = adult herds)
            if v in pats and v not in f[k]:
                return k, ""
            if v is None or (v == "mixed" and k == "sex"):  # age 'mixed' = mother + calf: the young is in frame
                unsure.append(k)
    return None, ",".join(unsure)


def fit(c, f, prev_size):
    why, unsure = hard(c, f)
    if why:
        return None
    t = c["tags"]
    lk = clip_look(t["caption"], c.get("green")) if "look" in f else None
    pts = mx = 0
    for k, w in (("act", 3), ("set", 2), ("size", 2), ("light", 1), ("mood", 1), ("cam", 1), ("ang", 1), ("dir", 1), ("count", 1)):
        if k not in f:
            continue
        mx += w
        v = t.get(TAG.get(k, k))
        have = set(v) if isinstance(v, list) else {v}
        if k == "set":
            pts += min(w, len(have & set(f[k])))
        elif have & (acts_of(f[k]) if k == "act" else set(f[k])):
            pts += w
        elif k == "act" and set(f[k]) & STRIKE and have & STRIKE:  # lunge / chase for an attack: close enough
            pts += w - 1
        elif k == "size" and v in SIZES and any(abs(SIZES.index(v) - SIZES.index(x)) == 1 for x in f[k] if x in SIZES):
            pts += 1
    if "kw" in f:
        mx += len(f["kw"])
        pts += sum(k.lower() in t["caption"].lower() for k in f["kw"])
    s = pts / mx if mx else 1.0
    s -= 0.15 * len(t.get("issues", [])) + (0.1 if not t.get("sure", True) else 0)
    if c.get("hold") or unsure:
        s = min(s, OK_FIT - 0.05)   # _check clip / sex or age not visible: never OK, the user looks at it first
    if set(f.get("act", [])) & STRIKE and not acts_of(t.get("action") or []) & STRIKE:
        s = min(s, OK_FIT - 0.05)   # no action in the clip: never OK
    s -= 0.1 if prev_size and t.get("shot_size") == prev_size else 0
    s -= LOOK_PEN if lk and lk not in f["look"] else 0
    return s


def overlaps(uses, x, d):
    """Earlier uses that showed any frame of the source range [x, x + d)."""
    return [u for u in uses if u[1] < x + d and u[2] > x]


def focus(c, s):
    """Clip time where the slot's action happens: mean time of the tag-sheet frames whose 'phase' (tag-source, action per
    frame 1-4) is one the slot asks for; None = no phase, no act, or no frame shows it (centre of the free part)."""
    ph, want = c["tags"].get("phase"), acts_of(s["filter"].get("act", []))
    t = [p * c["duration"] for p, x in zip(TAG_POS, ph or ()) if x in want]
    return sum(t) / len(t) if t and want else None


def window(c, s, uses, gap=None, mx=None):
    """In-point for slot s from clip c, or None (REUSE_* / SAME_* above). Uses from timeline Open (start -1e9) are
    never shown again; frames already on the timeline may come back, up to SAME_MAX times in all, SAME_GAP s apart.
    A ledger clip (c["recent"]) never fills a slot starting before BAN_UNTIL, an opening one (c["open15"]) none before
    OPEN15_UNTIL (a "4. AI_roll" clip is made for this video). An intro clip of another video of the channel this week
    (c["intro_week"]) never fills an intro slot, whatever bin it is in."""
    if c.get("intro_week") and s.get("intro"):
        return None
    if c.get("soft") and not c.get("open") and s["start"] >= c["soft_from"]:  # real footage after story 1
        mx = min(mx or REUSE_MAX, SOFT_MAX)
    elif not c.get("open") and (c.get("recent") and s["start"] < BAN_UNTIL or c.get("open15") and s["start"] < OPEN15_UNTIL):
        return None
    if len(uses) >= (mx or REUSE_MAX) or any(abs(s["start"] - t) < (gap or REUSE_GAP) for t, _, _ in uses):
        return None
    a, b = usable(c)
    lo, gaps = a, []
    for _, i, o in sorted(uses, key=lambda u: u[1]):
        gaps.append((lo, i - SRC_MARGIN)); lo = max(lo, o + SRC_MARGIN)
    gaps.append((lo, b))
    if (x := focus(c, s)) is not None and (fits := [g for g in gaps if g[1] - g[0] >= s["dur"]]):
        lo, hi = min(fits, key=lambda g: max(g[0] - x, x - g[1], 0))  # the free part nearest the asked action
        return round(min(max(x - s["dur"] / 2, lo), hi - s["dur"]), 2)
    lo, hi = max(gaps, key=lambda g: g[1] - g[0])
    if hi - lo >= s["dur"]:
        return round(lo + (hi - lo - s["dur"]) / 2, 2)
    best = None  # no unseen part long enough: the same frames again, the least repeated in-point first
    for x in sorted({round(i, 2) for _, i, _ in uses} | {round(a, 2), round(b - s["dur"], 2)}):
        if x < a or x + s["dur"] > b:
            continue
        ov = overlaps(uses, x, s["dur"])
        if len(ov) < SAME_MAX and all(t > -1e8 and abs(s["start"] - t) >= SAME_GAP for t, _, _ in ov)                 and (best is None or len(ov) < best[0]):
            best = (len(ov), x)
    return best and best[1]


def ai_share(slots):
    """AI share of the footage time (GFX / pin=none slots left out); highlights() may add a little after match()."""
    t = [s for s in slots if s["src"] != "GFX" and s["filter"].get("pin") != ["none"]]
    return sum(s["dur"] for s in t if s.get("source") == "ai") / max(sum(s["dur"] for s in t), 1e-9)


def old_pen(c):
    """Ledger penalty: a clip of the last N videos (OLD_PEN), one of their openings (OPEN15_PEN)."""
    return OLD_PEN * bool(c.get("recent")) + OPEN15_PEN * bool(c.get("open15"))


def rank_key(x, need=None, open_ok=False):
    """Real footage first whenever it fits OK; AI where real footage cannot fill the shot. The semantic bonus only
    reorders clips inside the same band (OK / not OK): the status (OK, WEAK, THIẾU) stays the tags' verdict.
    open_ok (0:00 -> story 2): a "4. AI_roll" clip goes before any other clip of its band (user 2026-10-26)."""
    v, c = x[0], x[1]
    b = sem_bonus(c, need) if need else 0.0
    return v >= OK_FIT, bool(open_ok and c.get("open")), c["source"] == "real" and v >= OK_FIT, \
        v + (0.05 if c["source"] == "real" else 0) + b


def src_ok(s, c):
    """The line's src (real / ai / any), or a "4. AI_roll" clip in 0:00 -> story 2 (user-made for them, any src; ai_ok still blocks AI in the intro)."""
    return s["src"] in ("any", c["source"]) or bool(c.get("open") and s.get("open_ok"))


def open_bonus(s, c):
    """Stand-in passes: a "4. AI_roll" clip in 0:00 -> story 2 beats scenery / other clips of similar fit."""
    return OPEN_BONUS if c.get("open") and s.get("open_ok") else 0.0


def gap_of(s, c, gap=None):
    """Reuse gap: OPEN_GAP for a "4. AI_roll" clip in 0:00 -> story 2 (repeated where it fits), else the caller's."""
    return OPEN_GAP if c.get("open") and s.get("open_ok") else gap


GEN_BONUS = 0.25  # rank bonus of a clip generated for the slot (a fifth of it for any other slot)
GEN_SHORT = 0.042  # a generated clip may be up to 1 frame (24 fps) shorter than its slot
GEN_REUSE, GEN_APART, GEN_HANDLE = 6, 20.0, 0.5  # user 2026-12-14: a shots/ clip fills <= 6 more THIẾU slots of its group, >= 20 s apart


def group_key(s):
    """THIẾU group of a slot (missing.py groups, plan.py gen reuse): animals = character tag + species + main action
    (setting comes from the screenplay context); no animal = setting + light."""
    f = s["filter"]
    tag = re.match(r"\[([^\]]+)\]", s.get("need", ""))
    animal = f.get("sp", ["none"]) != ["none"]
    return (tag[1] if tag else "-", ",".join(f.get("sp", ["none"])), (f.get("act") or ["-"])[0],
            "" if animal else (f.get("set") or ["-"])[0], "" if animal else (f.get("light") or ["-"])[0])


def gen_piece(length, d, used):
    """src_in of a d s piece of a generated clip (length s) that overlaps its earlier uses [(start, in, out)] least,
    inside the 0.5 s handles when the clip has room (the earliest of equals); None = clip too short."""
    if length < d - GEN_SHORT:
        return None
    h = min(GEN_HANDLE, max(0.0, (length - d) / 2))
    lo, hi = h, max(h, length - h - d)
    cands = {lo, hi} | {w[2] for w in used} | {w[1] - d for w in used}
    ov = lambda x: sum(max(0.0, min(x + d, w[2]) - max(x, w[1])) for w in used)  # noqa: E731
    return round(min((x for x in cands if lo - 1e-6 <= x <= hi + 1e-6), key=lambda x: (round(ov(x), 3), x)), 2)


def mark_generated(clips, video):
    """User 2026-11-08: fill-THIEU uses every clip generated for this video (jobs check; filed by organize or still
    in _check). c["gen"] = timeline seconds of the missing-prompt.txt rows it was made for (name = shot_id); match()
    puts it there first, hold / issues ignored (WEAK + marker note when held). Logo / text clips stay out (delogo)."""
    from dvr_cowork.jobs import generated_names
    names = generated_names(video_key(video))
    sh = Path(video) / "shots"  # user 2026-11-13: after-gen-vid checks <video>\shots; those clips are shots_clips(), not pool
    names = {h: n for h, n in names.items() if not (sh / n).is_file()}
    at = prompt_times(video)
    n = 0
    for c in clips:
        if c["id"] in names:
            gen_of(c, at.get(Path(names[c["id"]]).stem) or [])
            n += 1
    return f"generated: {n}/{len(names)} usable"


def shots_clips(video):
    """<video>\\shots (user 2026-11-12): one-time clips generated for this film only, named by their missing-prompt.txt
    shot_id. Each goes onto its own slot (match() pre-pass, like a _check clip), then onto <= GEN_REUSE THIẾU slots of
    its group (user 2026-12-14, match()); never the library / organize. -> (clips, message)."""
    files = shot_media(video)
    if not files:
        return [], "shots/: none"
    at = prompt_times(video)
    out, stray, bad = [], [], []
    for f in files:
        if at.get(f.stem) is None:
            stray.append(f.name)
            continue
        try:
            dur = probe_media(f)["duration"]
        except Exception as e:  # still copying / broken: listed, the rest goes on
            bad.append(f"{f.name} ({str(e)[:60]})")
            continue
        out.append(gen_of({"abs": str(f), "id": f"shots/{f.name}", "source": "ai", "duration": dur, "once": True,
                           "fps": TL_FPS, "tags": {"caption": f"one-time generated clip {f.stem}"}}, at[f.stem]))
    return out, (f"shots/: {len(out)} one-time clips" + (f"; not a prompt of this video: {', '.join(stray[:6])}" if stray else "")
                 + (f"; unreadable: {', '.join(bad[:4])}" if bad else ""))


def prompt_times(video):
    """{shot_id: [(timeline s of a slot, src_in or None = centred)]} of <video>\\missing-prompt.txt (or an older
    video's .csv); None = no slot. One clip cut into several slots (user 2026-11-28, missing.py bundle): slot j starts
    0.5 s (the clip's handle) + the slots before it into the clip."""
    from dvr_cowork.prompt_rules import prompt_rows

    def sec(x):
        m, _, s = (x or "").rpartition(":")
        return int(m or 0) * 60 + float(s)
    at = {}
    for r in prompt_rows(video):  # Seedance file included
        rs = [(sec(a), sec(b)) for a, b in r.get("slots") or []] or ([(sec(r["tc_in"]), None)] if r.get("tc_in") else [])
        at[r["shot_id"]] = [(a, None if len(rs) == 1 else round(0.5 + sum(y - x for x, y in rs[:j]), 2))
                            for j, (a, _) in enumerate(rs)] or None
    return at


def gen_of(c, times):
    """Set the clip's gen (slot starts) and gen_in ({start: src_in} of a clip cut into several slots)."""
    c["gen"] = [t for t, _ in times]
    if any(i is not None for _, i in times):
        c["gen_in"] = dict(times)
    return c


def generated_used(slots, clips):
    gen = {c["abs"] for c in clips if "gen" in c}
    used = {s["path"] for s in slots if s.get("path") in gen}
    return f", {len(used)} on V1" + (f", unused {len(gen - used)}: " + ", ".join(sorted(Path(p).name for p in gen - used))[:300]
                                     if gen - used else "")


STATUS_ORDER = {"THIEU": 0, "WEAK": 1, "FALLBACK": 2}  # Muse / intro AI picks: what the library lacks most first


def muse_made(slots):
    """Story 1 slots already holding a generated Muse clip (a reused Seedance clip is no Muse)."""
    return [s for s in slots if s.get("gen") and s.get("open_ok") and not s.get("intro") and s["src"] != "GFX"
            and not seedance.is_id(Path(s.get("path") or "").stem)]


def muse_story1(slots, budget):
    """fa_ (user 2026-12-17, both styles 2026-12-20): after the strict match, mark (s["muse"]) the story 1 slots that get a Muse clip: THIẾU
    (no library clip fits; it waits empty), WEAK / FALLBACK or marked `ai` in the beats (s["key"], any status: its library
    pick stays until the clip replaces it; user 2026-12-18: the quota is a ceiling, fill it), vtypes.MUSE slot length,
    under the narrator. Order: the `ai` lines, THIẾU, WEAK, FALLBACK, then the first such shot of each sentence, then the second..., earliest first; at most MUSE clips
    and `budget` s (clips already on V1 count). Never story 1's first shot (the fade from black sits on it: an empty
    slot there puts the fade on the next shot). The other THIẾU slots keep wait False = footage at once. -> line."""
    n, (lo, hi) = MUSE["clips"], MUSE["slot"]
    s1 = [s for s in slots if s.get("open_ok") and not s.get("intro") and s["src"] != "GFX"]
    have = muse_made(slots)
    cand = [s for s in s1[1:] if (s.get("key") or s.get("status") in ("THIEU", "WEAK", "FALLBACK")) and s.get("vo")
            and lo - 0.005 <= s["dur"] <= hi + 0.005]
    nth, turn = Counter(), {}
    for s in cand:
        turn[s["slot"]] = nth[s["line"]]
        nth[s["line"]] += 1
    pick, sec = [], sum(s["dur"] for s in have)
    for s in sorted(cand, key=lambda s: (not s.get("key"), STATUS_ORDER.get(s["status"], 3), turn[s["slot"]], s["start"])):
        if len(have) + len(pick) < n and sec + s["dur"] <= budget + 0.01:
            pick.append(s); sec += s["dur"]
            s["muse"] = len(pick)  # rank: intro_ai() takes the last ones back for the intro
            s["wait"] = s["wait"] or s["status"] == "THIEU"
    total, left = len(have) + len(pick), len(cand) - len(pick)
    return (f"muse story 1: {total}/{n} clips, {sec:.0f} s ({len(have)} generated, {len(pick)} to prompt, "
            f"{sum(bool(s.get('key')) for s in pick)} marked `ai`): " + (", ".join(tc(s["start"]) for s in sorted(pick, key=lambda s: s["start"])) or "-")
            + (f"; {left} more such slots -> footage" if left else "")
            + ("" if total >= n else "; under the quota: " + (f"the AI cap leaves {max(0.0, budget):.0f} s" if left else
               f"story 1 has no more THIẾU / WEAK / FALLBACK / `ai` shot of {lo:g}-{hi:g} s under the narrator")))


def intro_ai(slots, video):
    """fa_ intro (user 2026-12-20): >= INTRO_AI of its picture shots are AI clips of Story 1's highlights. Seedance
    first (seedance.carve_intro, <= SEEDANCE_S s); the shots the 66 s cannot cover get a Muse clip (s["muse"]),
    THIẾU then WEAK then the rest, earliest first. They come out of story 1's MUSE["clips"] (user 2026-12-20): story 1
    gives back its last-ranked picks (muse_story1); a THIẾU one given back stays empty (fill-THIEU). -> summary lines."""
    pics = [s for s in slots if s.get("intro") and s["src"] != "GFX" and not s.get("black")]
    need = math.ceil(INTRO_AI * len(pics) - 1e-9)
    msg = seedance.carve_intro(slots, video, need)
    ai = lambda s: bool(s.get("seedance") or s.get("muse") or s.get("gen") and s.get("source") == "ai")  # noqa: E731
    rest = sorted((s for s in pics if not ai(s)), key=lambda s: (STATUS_ORDER.get(s.get("status"), 3), s["start"]))
    pick = rest[:max(0, need - sum(map(ai, pics)))]
    for s in pick:
        s["muse"] = True
    s1 = [s for s in slots if s.get("muse") and not s.get("intro")]
    made = len(muse_made(slots))
    back = sorted(s1, key=lambda s: s["muse"])[max(0, MUSE["clips"] - made - len(pick)):]
    for s in back:
        s["muse"] = s["wait"] = False
    gap = [tc(s["start"]) for s in back if s["status"] == "THIEU"]
    return (msg + f"\nmuse intro: {len(pick)} shots the Seedance seconds do not cover"
            + (f" ({', '.join(tc(s['start']) for s in sorted(pick, key=lambda s: s['start']))})" if pick else "")
            + f"; AI {sum(map(ai, pics))}/{len(pics)} intro picture shots (need >= {need})"
            + f"; Muse {made + len(s1) - len(back) + len(pick)}/{MUSE['clips']} (story 1 gave back {len(back)}"
            + (f", THIẾU left empty: {', '.join(gap)}" if gap else "") + ")")


def match(slots, clips, taken=None, look=None, ai_max=None, muse=False):
    """taken: {lower-case path: [(src_in, src_out)]} already on timeline Open: same budget, never the same part.
    look ('# LOOK'): ground look of the first shot; after it each shot wants the look of the last green/dry shot
    (neighbours never jump green -> dry -> desert), a line's own look= wins; the look changes only where no clip
    of it fits better than LOOK_PEN. muse = a fa_ film: muse_story1() picks the story 1 slots that wait for a Muse clip,
    a Muse clip stays on its own slot; a Seedance clip (the intro's) also fills story 1 THIẾU slots of its group."""
    once = [c for c in clips if c.get("once")]  # <video>\shots: the pre-pass below (own slot) + gen reuse (its group)
    clips = [c for c in clips if not c.get("once")]
    uses, prev_size, cur = {}, None, [look]  # clip path -> [(timeline start, src_in, src_out)]
    # AI budget (AI_MAX of the footage time), spent in timeline order, story 1 only (ai_ok blocks AI in the intro; open_ok spans 0:00 -> story 2; no key = tests)
    total = sum(s["dur"] for s in slots if s["src"] != "GFX" and s["filter"].get("pin") != ["none"])
    ai = [0.0]

    def ai_ok(c, s):  # the intro: no library AI (its own Seedance / Muse clips come by the generated pre-pass, user 2026-12-20)
        return c["source"] != "ai" or "pin" in s["filter"] or not s.get("intro") and s.get("open_ok", True) and \
            ai[0] + s["dur"] <= (AI_MAX if ai_max is None else ai_max) * total + 0.01
    last = {}  # line + screen direction of the shot just taken
    for c in clips:  # start -1e9: another timeline, so the REUSE_GAP check never applies to these
        if u := (taken or {}).get(c["abs"].lower()):
            uses[c["abs"]] = [(-1e9, a, b) for a, b in u]

    def take(s, c, cin, **kw):
        if "gen" in c:
            kw["gen"] = True  # gen_swap.py puts these on V1
        if (lk := clip_look(c["tags"]["caption"], c.get("green"))) in ("green", "dry"):
            cur[0] = lk
        uses.setdefault(c["abs"], []).append((s["start"], cin, cin + s["dur"]))
        ai[0] += s["dur"] * (c["source"] == "ai")
        if c.get("hold"):
            kw.setdefault("why", "_check: " + (",".join(c["tags"].get("issues") or []) or "sure=false"))
        if unsure := hard(c, s["filter"], own=False)[1]:
            note = f"kiểm tra {unsure}: " + "/".join(sorted({x for k in unsure.split(",") for x in s["filter"][k]}))
            kw["why"] = "; ".join(filter(None, (kw.get("why"), note)))  # shown in plan.md and the marker note
        last.update(line=s.get("line"), dir=c["tags"].get("direction"))
        s.update(path=c["abs"], id=c.get("id"), source=c["source"], src_in=cin, src_out=round(cin + s["dur"], 2),
                 caption=c["tags"]["caption"], reuse=len(uses[c["abs"]]),
                 same=len(overlaps(uses[c["abs"]][:-1], cin, s["dur"])), **kw)

    def rank(s, prev, skip=()):
        f = s["filter"]
        if want := f.get("look") or (cur[0] and [cur[0]]):
            f = {**f, "look": want}
            s["want_look"] = want
        cands = [c for c in clips if src_ok(s, c) and ai_ok(c, s) and c["abs"] not in skip]
        if "pin" in f:
            hits = [(c, w) for c in cands if f["pin"][0].lower() in c["abs"].lower()
                    and (w := window(c, s, uses.get(c["abs"], ()))) is not None]
            assert len(hits) <= 1, f"slot {s['slot']}: pin {f['pin'][0]!r} -> {len(hits)} usable clips (make it unique)"
            if hits:
                return [(1.0, *hits[0])]
            if (s["slot"], f["pin"][0]) not in PIN_WARNED:  # 2026-11-07: warn + normal pick, never a traceback
                PIN_WARNED.add((s["slot"], f["pin"][0]))
                print(f"WARNING slot {s['slot']} (## {s.get('line')}): pin {f['pin'][0]!r} -> 0 usable clips "
                      f"(ledger, truth tokens or reuse refuse it); planned without the pin")
            f = {k: v for k, v in f.items() if k != "pin"}
        # truth + fit first (cheap, rejects most clips on species), window only for the survivors: ~10x fewer calls
        # ponytail: greedy in timeline order; a later slot may lose a clip it fits better (plan.md 8.3 beam search)
        out, rej = [], Counter()
        flip = OPP.get(last.get("dir")) if last.get("line") == s.get("line") and set(f.get("act", [])) & MOVING else None
        for c in cands:
            if why := hard(c, f)[0]:
                rej[why] += why in TRUTH_WHY  # the slot's own animal, refused by a story rule: the THIẾU report says why
                continue
            if (v := fit(c, f, prev)) is not None and (w := window(c, s, uses.get(c["abs"], ()), gap_of(s, c))) is not None:
                u = uses.get(c["abs"], ())
                v -= DIR_PEN if flip and c["tags"].get("direction") == flip else 0
                if "gen" in c and not u:  # generated for this slot: strong bonus; generated for another: small
                    v += GEN_BONUS if any(s["start"] - 0.05 <= t < s["start"] + s["dur"] for t in c["gen"]) else GEN_BONUS / 5
                out.append((v - REUSE_PEN * len(u) - SAME_PEN * len(overlaps(u, w, s["dur"]))
                            - old_pen(c), c, w))
        s["rej"] = {k: n for k, n in rej.items() if n}
        return sorted(out, key=lambda x: rank_key(x, s.get("need"), s.get("open_ok")), reverse=True)

    def split(s, prev):
        """No single clip is long enough: 2, then 3 parts of >= the slot's shortest normal shot, each from a different clip."""
        for k in (2, 3):
            if s["dur"] / k < s.get("lim", SHOT)[1]:
                return None
            cuts = [round(s["start"] + s["dur"] * j / k, 2) for j in range(k)] + [round(s["start"] + s["dur"], 2)]
            parts, used, p = [], set(), prev
            for j in range(k):
                q = dict(s, start=cuts[j], dur=round(cuts[j + 1] - cuts[j], 2), part=f"{j + 1}/{k}",
                         audio=s.get("audio", []) if j == 0 else [])  # audio cues stay on the first part
                r = rank(q, p, used)
                if not r or r[0][0] < WEAK_FIT:
                    break
                used.add(r[0][1]["abs"]); p = r[0][1]["tags"].get("shot_size")
                parts.append((q, *r[0]))
            else:
                return parts
        return None

    # user 2026-11-08: generated clips are candidates with a bonus (rank), the best option per slot wins. Only a
    # pin=none slot (forced THIẾU for its prompt) takes the clip made for it, since it would stay empty otherwise.
    free = [s for s in slots if s["src"] != "GFX" and s["filter"].get("pin") == ["none"]]
    body = [s for s in slots if s["src"] != "GFX"]  # a one-time shots/ clip skips rank: it takes its slot, any slot
    for c in once + clips:  # shots/ clips first: made for this film only
        for t in c.get("gen", ()):
            s = min(body if c.get("once") else free, key=lambda x: abs(x["start"] - t), default=None)
            cin = c.get("gen_in", {}).get(t)  # its own part of a clip cut into several slots; None = centred
            if s and not s.get("gen") and abs(s["start"] - t) < 0.5 and \
                    (s.get("seedance") or {}).get("id", Path(c["abs"]).stem) == Path(c["abs"]).stem and c["duration"] >= (cin or 0) + s["dur"] - GEN_SHORT \
                    and (c["source"] != "ai" or s.get("open_ok", True) and (not s.get("intro") or c.get("once"))):
                take(s, c, max(0.0, round((c["duration"] - s["dur"]) / 2, 2)) if cin is None else cin,
                     status="WEAK" if c.get("hold") else "OK", fit=1.0, top3=[],  # take() sets gen
                     alts=[[c["abs"], c["source"]]])
    out, run = [], None  # run: (chain, clip, next src_in, status, fit) after a part of a '12x4 same' chain
    for s in slots:
        f = s["filter"]
        out.append(s)
        if s.get("gen"):  # taken by the generated pre-pass above (a pin=none slot too: the clip made for it)
            run, prev_size = None, None
            continue
        if s["src"] == "GFX" or f.get("pin") == ["none"]:
            s["status"] = "GFX" if s["src"] == "GFX" else "THIEU"
            prev_size = None
            continue
        ch = s.get("chain")
        if ch and run and run[0] == ch and run[2] + s["dur"] <= usable(run[1])[1] + 0.01:  # the action goes on
            take(s, run[1], run[2], status=run[3], fit=run[4])
            run = (ch, run[1], round(run[2] + s["dur"], 2), run[3], run[4])
            continue
        # first part of a chain: one clip with room for the whole remaining chain, else parts picked one by one
        # ponytail: each part counts as one use toward REUSE_MAX
        q = dict(s, dur=round(sum(x["dur"] for x in slots if x.get("chain") == ch and x["start"] >= s["start"]), 2)) if ch else s
        ranked = rank(q, prev_size)
        if q is not s:
            s["rej"] = q.get("rej", {})
            if not ranked or ranked[0][0] < WEAK_FIT:
                ranked, ch = rank(s, prev_size), None
        run = None
        s["top3"] = [f"{v:.2f} {Path(c['path']).name[:40]} — {c['tags']['caption']}" for v, c, _ in ranked[:3]]
        s["alts"] = [[c["abs"], c["source"]] for _, c, _ in ranked[:ALTS + 1]]  # place.py imports these (minus the chosen) too
        if not ranked or ranked[0][0] < WEAK_FIT:
            if "pin" not in f and (parts := split(s, prev_size)):
                out[-1:] = [q for q, *_ in parts]
                for q, v, c, cin in parts:
                    take(q, c, cin, status="OK" if v >= OK_FIT else "WEAK", fit=round(v, 2))
                prev_size = parts[-1][2]["tags"].get("shot_size")
                continue
            s["status"] = "THIEU"
            prev_size = None
            continue
        v, c, cin = ranked[0]
        prev_size = c["tags"].get("shot_size")
        take(s, c, cin, status="OK" if v >= OK_FIT else "WEAK", fit=round(v, 2))
        if ch:
            run = (ch, c, round(cin + s["dur"], 2), s["status"], s["fit"])
    if len(out) != len(slots):  # some slots became 2-3 shots
        slots[:] = out
        for n, s in enumerate(slots, 1):
            s["slot"] = n
    # user 2026-12-14 / 20: a Seedance clip (made for the intro) also fills up to GEN_REUSE story 1 THIẾU slots (ai_ok)
    # of the group of its own slot, each >= GEN_APART s from its other uses, the piece least used; a Muse clip = one slot
    own, extra = {}, Counter()
    for s in slots:
        if s.get("gen") and s.get("path") and seedance.is_id(Path(s["path"]).stem):
            own.setdefault(s["path"], set()).add(group_key(s))
    for s in slots:
        if s.get("status") != "THIEU" or s["src"] == "GFX":
            continue
        for c in sorted((c for c in once if group_key(s) in own.get(c["abs"], ())), key=lambda c: extra[c["abs"]]):
            u = uses.get(c["abs"], [])
            if extra[c["abs"]] >= GEN_REUSE or not ai_ok(c, s) or any(abs(w[0] - s["start"]) < GEN_APART for w in u) \
                    or (x := gen_piece(c["duration"], s["dur"], u)) is None:
                continue
            take(s, c, x, status="OK", fit=0.9, top3=[], why=f"gen reuse {Path(c['abs']).stem}")
            extra[c["abs"]] += 1
            break
    if muse and not SUB_BROAD:  # before the substitute tiers: they fill only what Muse does not make
        print(muse_story1(slots, (AI_MAX if ai_max is None else ai_max) * total - SEEDANCE_S))  # the intro's Seedance share
    # second pass, after every strict match has taken its clip: THIẾU shots after FALLBACK_T take a related clip
    # (same species, any action) or a neutral side shot (scenery, insects, birds...), same light/setting/size.
    # Side shots only in narration pauses, within the SIDE_MAX budget, in runs of at most 2; else it stays THIẾU.
    # ponytail: budget handed out in timeline order, late THIẾU slots get none once it is spent
    side = [is_side(s) for s in slots]
    body = [(s, f) for s, f in zip(slots, side) if not s.get("intro")]
    budget = SIDE_MAX * sum(s["dur"] for s, _ in body if s["src"] != "GFX") - sum(s["dur"] for s, f in body if f)

    def run_len(i):  # side run this slot would join
        n, j = 1, i - 1
        while j >= 0 and side[j]:
            n, j = n + 1, j - 1
        j = i + 1
        while j < len(side) and side[j]:
            n, j = n + 1, j + 1
        return n

    for i, s in enumerate(slots):
        f = s["filter"]
        if s["status"] != "THIEU" or s["start"] < FALLBACK_T or f.get("pin") == ["none"] or s.get("muse"):
            continue
        soft = {k: v for k, v in f.items() if k in ("size", "light", "set", "mood", "cam", "ang", "no", "look")}
        want = set(f.get("sp", [])) - {"none"}
        side_ok = not s.get("vo") and s["dur"] <= budget and run_len(i) <= 2  # never a cutaway over a narrated character line
        best = None
        for c in clips:
            if not src_ok(s, c) or not ai_ok(c, s) or hard(c, f, own=False)[0] \
                    or (w := window(c, s, uses.get(c["abs"], ()), gap_of(s, c))) is None:  # other action, never a contradicting one
                continue
            related =bool(want & set(c["tags"].get("species", [])))
            if not related and not (side_ok and ((c.get("subject") or "").lower() in NEUTRAL
                                                 or c["tags"].get("count") == "none")):
                continue
            v = fit(c, {**soft, "light": f["light"]} if "light" in f else soft, None)
            if v is None:
                continue
            v += (0.3 if related else 0) + (0.05 if c["source"] == "real" else 0) + open_bonus(s, c) \
                - REUSE_PEN * len(uses.get(c["abs"], ())) \
                - old_pen(c)
            if best is None or v > best[0]:
                best = (v, c, related, w)
        if best and best[0] >= FALLBACK_FIT:
            v, c, related, cin = best
            if not related:
                side[i] = True; budget -= s["dur"]
            take(s, c, cin, status="FALLBACK", fit=round(v, 2),
                 why="same species, other action" if related else "side shot")
    if LATE_SUB or BODY_SUB:  # --late-sub: still THIẾU after LATE_SUB_T -> best substitute, tiers: same species (any look) >
        # companion species of the same scene > neutral scenery; user-requested, marked FALLBACK "late substitute"
        for s in slots:
            f = s["filter"]
            if s["status"] != "THIEU" or not subbed(s) or s["src"] == "GFX" or f.get("pin") == ["none"]:
                continue
            want = set(f.get("sp", [])) - {"none"}
            tiers = [want, {x for w in want for x in LATE_COMPANION.get(w, ())}, None]
            light = {"light": f["light"]} if "light" in f else {}
            for k, tier in enumerate(tiers):
                best = None
                for c in clips:
                    if not src_ok(s, c) or not ai_ok(c, s) or hard(c, f, own=False)[0] or \
                            (w := window(c, s, uses.get(c["abs"], ()), gap_of(s, c, SUB_GAP), SUB_MAX)) is None:
                        continue
                    sp = set(c["tags"].get("species", []))
                    if tier is None:
                        if not ((c.get("subject") or "").lower() in NEUTRAL or c["tags"].get("count") == "none"):
                            continue
                    elif not tier or not tier & sp:
                        continue
                    if (v := fit(c, {**{k: x for k, x in f.items() if k in ("size", "set", "mood", "cam", "ang", "look", "no")},
                                     **light}, None)) is None:
                        continue
                    v += open_bonus(s, c) - REUSE_PEN * len(uses.get(c["abs"], ())) - old_pen(c)
                    if best is None or v > best[0]:
                        best = (v, c, w)
                if best:
                    v, c, cin = best
                    take(s, c, cin, status="FALLBACK", fit=round(v, 2), why="late substitute",
                         tier=("species", "companion", "scenery")[k])  # jobs.py fill-report tiers
                    break
    if SUB_BROAD or BODY_SUB:  # tier 4: the user's "Sử dụng các option thay thế các slot THIEU" (user 2026-10-26), and the
        # body after story 1 always (2026-11-05): every slot still THIẾU gets the nearest clip: the species itself (looser
        # reuse) > kin (same library folder) > birds / butterflies / insects / frogs > landscape; the slot's light first,
        # any light last; any source; 'no=' / biome still hold
        kin = lambda c: (c.get("subject") or "").lower()  # noqa: E731
        for s in slots:
            f = s["filter"]
            # user 2026-11-10: fill-THIEU / after-gen-vid (--sub-broad) = no THIẾU left: a pin=none slot (prompt only)
            # whose generated clip is missing or out (logo / text) is filled here like any other slot
            if s["status"] != "THIEU" or not subbed(s, True) or s["src"] == "GFX" \
                    or (f.get("pin") == ["none"] and not SUB_BROAD):
                continue
            want = set(f.get("sp", [])) - {"none"}
            folders = {kin(c) for c in clips if want & set(c["tags"].get("species", []))} - NEUTRAL - {"_check", ""}
            tiers = [lambda c: want & set(c["tags"].get("species", [])), lambda c: kin(c) in folders, lambda c: kin(c) in NEUTRAL - {"landscape"}, lambda c: kin(c) == "landscape"]
            done = False
            # user 2026-11-06: fill-THIEU (explicit --sub-broad) = 100 % of the slots: after the strict pass, a second pass
            # drops the soft story gates (sex / age / kill / resting / xact); no= / biome / night / species-tier stay
            for soft, keep_light in ((s_, kl) for s_ in ((False, True) if SUB_BROAD else (False,)) for kl in (True, False)):
                g = {k: x for k, x in f.items() if (keep_light or k != "light") and not (soft and k in ("sex", "age", "xact", "act", "out"))}
                g = {**g, "out": ["kill"]} if soft else g  # a kill/catch clip passes too
                for k, tier in enumerate(tiers):
                    best = None
                    for c in clips:
                        if not tier(c) or not ai_ok(c, s) or hard(c, g, own=False)[0] or \
                                (w := window(c, s, uses.get(c["abs"], ()), SUB_GAP, SUB_BROAD_MAX)) is None:
                            continue
                        v = fit(c, {k: x for k, x in g.items() if k in ("size", "set", "mood", "cam", "ang", "look", "no", "light")}, None)
                        if v is None:
                            continue
                        v -= REUSE_PEN * len(uses.get(c["abs"], ())) + old_pen(c)
                        if best is None or v > best[0]:
                            best = (v, c, w)
                    if best:
                        v, c, cin = best
                        take(s, c, cin, status="FALLBACK", fit=round(v, 2), why="late substitute (broad)",
                             tier=("species", "kin", "birds/insects", "landscape")[k] + ("" if keep_light else ", any light") + (", soft gates" if soft else ""))
                        done = True
                        break
                if done:
                    break
        # user 2026-11-29: after-gen-vid / fill-THIEU leave NO black slot: a slot still THIẾU takes the least-used clip
        # of the nearest tier; reuse caps and light dropped, only no= / biome (hard) and the AI cap hold. jobs: D last resort
        for s in slots if SUB_BROAD else ():
            if s["status"] != "THIEU" or s["src"] == "GFX":
                continue
            want = set(s["filter"].get("sp", [])) - {"none"}
            folders = {kin(c) for c in clips if want & set(c["tags"].get("species", []))} - NEUTRAL - {"_check", ""}
            tiers = [lambda c: want & set(c["tags"].get("species", [])), lambda c: kin(c) in folders, lambda c: kin(c) in NEUTRAL - {"landscape"}, lambda c: kin(c) == "landscape"]
            best = None
            for c in clips:
                k = next((i for i, t in enumerate(tiers) if t(c)), None)
                a, b = usable(c)
                if k is None or c.get("once") or b - a < s["dur"] or not ai_ok(c, s) \
                        or (c.get("intro_week") and s.get("intro")) \
                        or hard(c, {"no": s["filter"].get("no", [])}, own=False)[0]:  # intro week: intro_guard would clear it
                    continue
                u = uses.get(c["abs"], ())
                if best is None or (k, len(u)) < best[0]:
                    w = window(c, s, u, 0.0, 10 ** 6)
                    best = ((k, len(u)), c, a if w is None else w)
            if best:
                take(s, best[1], best[2], status="FALLBACK", fit=0.0, why="last resort", tier="last resort")
        # user 2026-12-10: after-gen-vid / fill-THIẾU end with NO THIẾU: a slot the last resort left (no= / length /
        # intro week ruled every clip out) takes a shot this film already shows, landscape first, else any clip long
        # enough; the slot's species / no= drop, biome, the AI cap and this week's other intros still hold.
        shown = {p for p, u in uses.items() if any(t > -1e9 for t, *_ in u)}
        for s in slots if SUB_BROAD else ():
            if s["status"] != "THIEU" or s["src"] == "GFX":
                continue
            pool = [c for c in clips if usable(c)[1] - usable(c)[0] >= s["dur"] and ai_ok(c, s)
                    and not (c.get("intro_week") and s.get("intro")) and hard(c, {}, own=False)[0] != "biome"]
            if c := min(pool, key=lambda c: (c["abs"] not in shown, kin(c) != "landscape", len(uses.get(c["abs"], ()))),
                        default=None):  # ponytail: nothing passes biome + AI cap + intro week -> stays THIẾU (none seen)
                w = window(c, s, uses.get(c["abs"], ()), 0.0, 10 ** 6)
                take(s, c, usable(c)[0] if w is None else w, status="FALLBACK", fit=0.0, why="reuse / landscape", tier="reuse")

# ------------------------------------------------------------------ intro highlights (user 2026-10-22, africa_1)
HL_ACT = seedance.ACTS - {"stalk"}  # what a teaser shows: chases, fights, pounces
HL_SPEEDS = (1.4, 1.5, 1.36, 1.45)  # intro highlights play at 136-150 %, varied shot to shot
HL_NO = ("carcass", "meat", "kill", "dead", "eats", "eating", "feeding")  # the teaser shows the chase, not the meal
# action zone (user 2026-10-28): every intro shot but the first HL_HEAD (the hook's set-up; user range 3-7) and the
# last HL_TAIL (the outro landscapes) shows a chase / fight / climax: chase / fight of the line's species first (later
# story shots, then the library), else tense / dramatic footage of it; the line's calm act and a "4. AI_roll" pick yield.
HL_HEAD, HL_TAIL = 5, 2
HL_MOOD = {"tense", "dramatic"}  # climax footage when the species has no chase / fight left
HL_REUSE, HL_APART = 3, 8.0  # in the zone one clip serves <= 3 intro shots, other frames, >= 8 s apart


def highlights(slots, clips, window=None, stories=()):
    """Intro shots with an animal show Story 1 (user 2026-12-13): other frames (never an overlapping range) of an OK
    story shot of the same species, chase / fight first, sped up to HL_SPEEDS; Story 1's shots at any distance (no
    SAME_GAP), a later story's only inside the intro's 10 % (vtypes.intro_mix over the picture shots, black / GFX
    out). Outside the action zone each story shot and each clip feeds the intro once and no fitting story shot -> the
    intro keeps its own pick. Inside the zone (HL_HEAD / HL_TAIL) library clips of the species count too and only
    strong footage is taken. stories = spec '# STORY n' (n, start); none -> everything after the intro is Story 1.
    A pick is real footage or a Story 1 Seedance clip (user 2026-12-14; --no-seedance: any clip generated for this film,
    missing-prompt or Seedance slot, user 2026-12-15); in the zone such a clip goes first, even over
    a strong real pick (HL_REUSE / HL_APART hold), on frames the intro has not shown yet, else the same ones (4-9 s)."""
    story = lambda t: max((k for k, t0 in stories if t0 <= t), default=1)  # noqa: E731
    by = {c["abs"]: c for c in clips}
    seed = lambda c: bool(c.get("once") or c.get("gen")) if NO_SEEDANCE else \
        bool(c.get("once")) and seedance.is_id(Path(c["abs"]).stem)  # noqa: E731
    for L in slots:  # an untagged generated clip shows what its slot asked (missing.py QC held the prompt to it)
        if (c := by.get(L.get("path"))) and seed(c) and not c["tags"].get("species"):
            f = L["filter"]
            c["tags"].update({k: v for k, v in (("species", f.get("sp")), ("action", f.get("act")),
                              ("sex", (f.get("sex") or [None])[0]), ("age", (f.get("age") or [None])[0])) if v}, mood="dramatic")
    uses = {}
    for s in slots:
        if s.get("path"):
            uses.setdefault(s["path"], []).append((s["start"], s["src_in"], s["src_out"], s["slot"]))
    cacts = lambda c: set(c["tags"].get("action") or [])  # noqa: E731  what the clip shows, not what was asked
    acts = lambda s: cacts(by[s["path"]])  # noqa: E731
    strong = lambda c, t: bool(cacts(c) & HL_ACT) if t == "act" else (  # noqa: E731
        c["tags"].get("mood") in HL_MOOD and not cacts(c) <= STILL)
    later = [s for s in slots if not s.get("intro") and s.get("status") == "OK" and s.get("path") in by]
    intro = sorted((s for s in slots if s.get("intro") and s["src"] != "GFX"), key=lambda s: s["start"])
    islots = {s["slot"] for s in intro}
    zone = {s["slot"] for s in intro[HL_HEAD:max(HL_HEAD, len(intro) - HL_TAIL)]} if not window else         {s["slot"] for s in intro if window[0] - 0.05 <= s["start"] < window[1]}  # '# ACTION a-b': only that window
    cast = {x for s in intro if s["slot"] in zone for x in s["filter"].get("sp", [])} - {"none"}  # zone: only these animals in frame
    lib = [c for c in clips if c["tags"].get("species")]  # a library clip counts when the line's animal is its main one (species[0])
    cast1 = {x for L in later if story(L["start"]) == 1 for x in by[L["path"]]["tags"].get("species", [])} | \
            {x for s in slots if not s.get("intro") and story(s["start"]) == 1 for x in s["filter"].get("sp", [])}
    # source story of a pick: the story shot it previews, else 1 when its animals are Story 1's (or scenery), else 0
    src_of = lambda c, L: 1 if not stories else story(L["start"]) if L else \
        1 if set(c["tags"].get("species") or []) - {"none"} <= cast1 else 0  # noqa: E731  no '# STORY': old spec, all 1
    pics = [s for s in intro if not s.get("black")]
    others = sum(src_of(by[s["path"]], None) != 1 for s in pics if s.get("path") in by)
    other_max = len(pics) - intro_mix([1] * len(pics))["need"]
    cap_seed, nseed = round(INTRO_AI * len(pics)), 0  # Seedance <= 90 % of the picture shots (vtypes.INTRO_AI), the rest footage
    took, n, iu = set(), 0, {}  # iu: zone uses per clip (start, in, out), every intro use of a Seedance clip
    for s in slots:
        want = set(s["filter"].get("sp", [])) - {"none"}
        z = s["slot"] in zone
        cur = by.get(s.get("path"), {})
        keep = z and cur and strong(cur, "act") and not any(w in Path(s["path"]).stem.lower() for w in HL_NO + ("attack",))
        if not s.get("intro") or s.get("opener") or not want or s["src"] == "GFX" or "pin" in s["filter"] or s.get("chain") or s.get("gen") \
                or (cur.get("open") and not z) or (keep and seed(cur)):
            continue  # a '... same' chain keeps its clip; a "4. AI_roll" pick stays outside the zone; a strong real zone pick yields only to Seedance
        v = HL_SPEEDS[n % len(HL_SPEEDS)]
        need = round(s["dur"] * v, 2)
        own = [u for u in uses.get(s.get("path"), ()) if u[3] != s["slot"]]
        best = None
        # tiers: the line's own species only (user 2026-10-23, input/plan.md: a teaser previews later threats, never
        # another animal standing in; the 2026-10-22 KIN / any-species tiers are gone): its chase / fight first, else
        # its calm footage; a line asking a calm act keeps calm footage. The intro line's sex / age / no= / kill hold.
        # A line asking chase / fight takes action highlights only, else keeps its own action pick (user 2026-10-25,
        # africa_4: calm story frames had replaced 48 of 58 action picks). In the zone: action, then tense / dramatic.
        ask = set(s["filter"].get("act") or [])
        tiers = ["act", "mood"] + ([] if s.get("path") else [None]) if z else ["act"] if ask & HL_ACT else ["act", None] if not ask else [None]
        for tier in tiers:
            cands = [(by[L["path"]], L) for L in later] + ([(c, None) for c in lib] if z and tier else [])  # calm fallback (empty slot): story shots only
            was_other = bool(cur) and src_of(cur, None) != 1
            for c, L in cands:
                path, cap, sp = c["abs"], c["tags"]["caption"].lower(), set(c["tags"].get("species", []))
                k1 = src_of(c, L) == 1
                if (L and (L["start"] <= s["start"] or L["slot"] in took)) or (path in took and not z) \
                        or (c["source"] != "real" and not seed(c)) or (keep and not seed(c)) or (seed(c) and nseed >= cap_seed) \
                        or (not k1 and others - was_other + 1 > other_max) \
                        or (c.get("recent") and not c.get("open") and s["start"] < BAN_UNTIL and not (c.get("soft") and s["start"] >= c["soft_from"])) or c.get("intro_week") \
                        or not want & sp or (z and not sp <= cast) or (tier and not strong(c, tier)) \
                        or (not L and c["tags"]["species"][0] not in want) \
                        or any(w in cap for w in HL_NO) or hard(c, s["filter"])[0]                         or (z and (c.get("hold") or any(w in Path(path).stem.lower() for w in HL_NO + ("attack",)))):
                    continue
                a, b = usable(c)
                zu = iu.get(path, [])
                if (z or seed(c)) and (len(zu) >= HL_REUSE or any(abs(w[0] - s["start"]) < HL_APART for w in zu)):
                    continue
                u = [w for w in uses.get(path, ()) if w[3] != s["slot"]]
                # other frames only: the free range nearest the story shot's in point (never the moment shown twice)
                near = L["src_in"] if L else a
                free = lambda fu: next((round(o, 2) for o in sorted([a] + [w[2] for w in fu] + [w[1] - need for w in fu],  # noqa: E731
                                                                     key=lambda o: abs(o - near))
                                        if a <= o and o + need <= b and not any(w[1] < o + need and w[2] > o for w in fu)), None)
                x = free(u) if not seed(c) else next((x for fu in ([w for w in u if w[3] in islots], []) if (x := free(fu)) is not None), None)
                if x is None or not seed(c) and any(abs(w[0] - s["start"]) < REUSE_GAP for w in u  # Seedance: HL_REUSE / HL_APART only
                                    if not (z and w[3] in zone) and not (L and w[3] == L["slot"])):
                    continue
                k = (z and seed(c), -len(zu), k1, bool(cacts(c) & HL_ACT), L is not None, bool(ask & cacts(c)),
                     L["fit"] if L else 0.5)
                if best is None or k > best[0]:
                    best = (k, c, L, x, 0, len(u))
            if best:
                break
        if not best:
            continue
        _, c, L, x, same, ru = best
        if s.get("path"):
            uses[s["path"]] = own
        uses.setdefault(c["abs"], []).append((s["start"], x, x + need, s["slot"]))
        if z or seed(c):
            iu.setdefault(c["abs"], []).append((s["start"], x, x + need))
        nseed += seed(c)
        took |= {c["abs"]} | ({L["slot"]} if L else set())
        n += 1
        unsure = hard(c, s["filter"])[1]
        k = src_of(c, L)
        others += (k != 1) - (bool(cur) and src_of(cur, None) != 1)
        s.update(path=c["abs"], id=c.get("id"), source=c["source"], src_in=x, src_out=round(x + need, 2),
                 caption=c["tags"]["caption"], status="WEAK" if unsure else "OK", fit=L["fit"] if L else 0.5,
                 reuse=ru + 1, same=same, speed=v, highlight=L["slot"] if L else "lib", story=k,
                 **({"gen": True} if seed(c) else {}))  # gen_swap.py swaps it onto V1 (place --fill keeps the intro)
        s.pop("part", None); s.pop("why", None); s.pop("zoom", None)
        if unsure:
            s["why"] = f"kiểm tra {unsure}"
    hl = [s for s in slots if s.get("highlight")]
    zs = [s for s in slots if s["slot"] in zone and set(s["filter"].get("sp", [])) - {"none"} and s.get("path") in by]
    zstrong = sum(strong(by[s["path"]], "act") for s in zs), sum(strong(by[s["path"]], "mood") and not strong(by[s["path"]], "act") for s in zs)
    empty = [tc(s["start"]) for s in slots if s.get("intro") and s["src"] != "GFX" and s.get("status") == "THIEU"]
    for s in pics:
        if s.get("path") in by and "story" not in s:
            s["story"] = src_of(by[s["path"]], None)
    filled = [s for s in pics if s.get("path") in by]
    mix = intro_mix([s["story"] for s in filled]) if filled and stories else None
    odd = [f"{tc(s['start'])}<-S{s['story']}" for s in filled if s["story"] != 1]
    return (f"intro highlights: {len(hl)} of {sum(1 for s in slots if s.get('intro') and set(s['filter'].get('sp', [])) - {'none'})} "
            f"animal intro shots show later story shots / library clips of their own species at {min(HL_SPEEDS):.0%}-{max(HL_SPEEDS):.0%} "
            f"({sum(bool(acts(s) & HL_ACT) for s in hl)} chase/fight); action zone ({'%s-%s s' % window if window else 'shots %d..-%d' % (HL_HEAD + 1, HL_TAIL + 1)}): "
            f"{zstrong[0]} chase/fight + {zstrong[1]} tense of {len(zs)} animal shots; intro THIẾU left: {', '.join(empty) or 'none'}"
            f"; intro sources {mix['line'] if mix else '- (no # STORY lines)'}"
            + (f" (duyệt: motif only, never the same animal / event: {', '.join(odd[:8])})" if odd else "")
            + ("" if not mix or mix["ok"] else " -> spec: Story 1 lines / fewer intro shots, THIẾU (fa_) for Story 1"))


PICK_KEYS = ("path", "id", "source", "src_in", "src_out", "caption", "reuse", "same", "speed", "highlight", "part",
             "zoom", "story", "gen")


def intro_guard(slots, banned):
    """Last check after every pass (generated pre-pass, highlights, fix_water...): an intro slot holding a clip of
    another channel video's intro this week (ledger.intro_week) -> THIẾU. -> summary line."""
    hit = [s for s in slots if s.get("intro") and s.get("id") in banned and not s["id"].startswith(ledger.ONCE)]
    for s in hit:
        for k in PICK_KEYS:
            s.pop(k, None)
        s.update(status="THIEU", why="intro clip of another channel video this week")
    return f"intro week guard: {len(hit)} intro slots cleared" + (f" ({', '.join(tc(s['start']) for s in hit[:8])})" if hit else "")


def intro_weak(slots):
    """user 2026-11-05: an intro WEAK pick counts as THIẾU (red marker; after-gen-vid / fill-THIEU fill it with real
    footage, user 2026-12-14: no prompt for the intro); the
    pick goes first in alts so place.py still puts it in the bins for a hand swap. The opener (0:00) keeps its pick."""
    n = 0
    if SUB_BROAD:  # user 2026-11-06: fill-THIEU keeps the best (WEAK) pick of every intro slot, no prompt for it
        return "intro WEAK kept (fill-THIEU)"
    for s in slots:
        if s.get("intro") and s.get("status") == "WEAK" and not s.get("opener"):
            if s.get("path"):
                s["alts"] = [[s["path"], s.get("source")]] + [a for a in s.get("alts", []) if a[0] != s["path"]]
            for k in PICK_KEYS:
                s.pop(k, None)
            s.update(status="THIEU", why="intro WEAK -> THIẾU (prompt)")
            n += 1
    return f"intro WEAK -> THIẾU: {n}"


# ------------------------------------------------------------------ zoom + speed (user 2026-10-22, africa_1)
TL_FPS = 24.0
SLOW_ACT = {"rest", "look", "walk", "eat", "drink", "swim", "perch", "sleep", "groom", "call", "fly", "none"}
SLOW_MIN, SLOW_EVERY = 0.4, 20.0  # true slow motion (<= 50 %): never slower than 40 %, one per 20 s at most
ZOOMS = (1.0, 1.2, 1.0, 1.12, 1.0, 1.25)  # n-th use of one clip: every other reuse gets a crop; same frames always
ZOOM_EVERY = 5                    # fresh clips: every 5th eligible shot gets ZOOM_FRESH
ZOOM_FRESH, FAST, FAST_EVERY = 1.15, 1.2, 2  # aerial scenery: every 2nd one 120 %


def vary(slots, clips):
    """Speed and zoom per placed shot, by rules (place.py applies them; plan.md marks ⏱ / 🔍):
    - speed: real clips shot above 25 fps play frame-exact at 24/fps (30 fps -> 80 %, 60 fps -> 40 %, floor 40 %) on
      shots without a strike action; below 50 % only on calm holds >= 3 s, one per SLOW_EVERY s, never in the hook.
      Aerial scenery of >= 4 s: every 2nd one at 120 % when the clip has the frames. AI clips and strikes stay 100 %.
    - zoom: 4K sources only, never on close-ups (the subject would be cut): every other reuse of a clip and every
      repeat of the same frames gets another crop (ZOOMS by use), fresh clips every ZOOM_EVERY-th eligible shot.
    Source used = dur * speed, so slow motion also saves footage."""
    by = {c["abs"]: c for c in clips}
    last_slow, n_zoom, n_fast, prev = -1e9, 0, 0, {}
    cnt = Counter()
    for s in slots:
        c = by.get(s.get("path"))
        if not c or s.get("status") not in ("OK", "WEAK", "FALLBACK"):
            continue
        f, t = s["filter"], c["tags"]
        acts = set(f.get("act") or []) | set(t.get("action") or [])
        size = (c.get("yolo") or {}).get("size") if (c.get("yolo") or {}).get("seen", 0) >= YOLO_SEEN else None
        size = size or t.get("shot_size")
        fps = float(c.get("fps") or TL_FPS)
        sp = s.get("speed", 1.0) if s.get("highlight") else 1.0  # highlights(): speed set already
        if s.get("highlight"):
            pass
        elif c["source"] == "real" and fps > 25.5 and not acts & STRIKE and s["dur"] >= 2.0 and not s.get("intro"):
            sp = max(SLOW_MIN, round(TL_FPS / fps, 4))
            if sp <= 0.5 and not (s["dur"] >= 3.0 and acts <= SLOW_ACT and s["start"] - last_slow >= SLOW_EVERY):
                sp = 1.0
        elif c["source"] == "real" and f.get("sp") == ["none"] and size == "aerial" and s["dur"] >= 4.0:
            n_fast += 1
            if n_fast % FAST_EVERY == 0 and s["src_in"] + s["dur"] * FAST <= usable(c)[1]:
                sp = FAST
        if s.get("chain") and prev.get("chain") == s["chain"] and prev.get("path") == s["path"]:
            sp = prev.get("speed", 1.0)  # '... same' chain: one speed, each part starts where the last one ended
            s["src_in"] = prev["src_out"]
            s["src_out"] = round(s["src_in"] + s["dur"] * sp, 2)
        prev = s
        if sp != 1.0:
            s["speed"] = sp
            s["src_out"] = round(s["src_in"] + s["dur"] * sp, 2)
            last_slow = s["start"] if sp <= 0.5 else last_slow
            cnt["intro highlight" if s.get("highlight") else "slow-mo <= 50%" if sp <= 0.5 else "fast" if sp > 1
                else "frame-exact 24/fps"] += 1
        if int(c.get("width") or 0) >= 3840 and size not in ("close_up", "extreme_close") and s["slot"] > 1:
            z = ZOOMS[(s.get("reuse", 1) - 1) % len(ZOOMS)] if s.get("reuse", 1) > 1 else None
            if s.get("same") and z == 1.0:  # the same frames again must not look like the same shot
                z = 1.18
            if z is None:
                n_zoom += 1
                z = ZOOM_FRESH if n_zoom % ZOOM_EVERY == 0 else 1.0
            if z != 1.0:
                s["zoom"] = z
                cnt["zoom"] += 1
    return "variety: " + ", ".join(f"{k} {v}" for k, v in sorted(cnt.items())) +         f" (of {sum('path' in s for s in slots)} shots; same frames again: {sum(bool(s.get('same')) for s in slots)})"


# ------------------------------------------------------------------ audio match
# English keywords for folders of the read-only roots (Vietnamese names, mood folders); matched on the lowercase path
EN_WORDS = {"mưa": "rain", "gió": "wind", "lửa": "fire", "nước chảy": "water stream river", "chim": "bird birds",
            "cỏ khô": "grass leaves rustle", "bước chân": "footsteps walk run", "thở": "breathing breath growl",
            "gầm": "growl", "uống nước": "drinking lapping", "dưới nước": "water swim splash crossing",
            "ăn thịt": "eating carnivore bite", "xé xác": "eating carnivore bite", "gặm cỏ": "eating herbivore",
            "gặm xương": "eating bone crunch", "báo săn": "cheetah big cat", "leopard": "leopard big cat attack",
            "cá sấu": "crocodile caiman", "hà mã": "hippo", "hươu cao cổ": "giraffe", "kền kền": "vulture",
            "linh cẩu": "hyena", "linh dương": "antelope", "ngựa vằn": "zebra", "rắn": "snake", "sư tử": "lion",
            "voi": "elephant", "đại bàng": "eagle", "cheetah": "big cat", "crocodile": "caiman", "dondap_kichtinh": "chase action epic intense",
            "rinhrap_nguyhiem": "tense danger stalk suspense", "emdiu_thugian": "calm gentle peaceful",
            "trungtinh_quansat": "neutral observe", "bian_khampha": "mystery explore wonder",
            "hoangda_thodan": "tribal wild percussion"}
def en_words(low):
    """EN_WORDS of a lowercase path, each key a whole word (letters / digits around it end the match, '_' does not)."""
    return [w for k, w in EN_WORDS.items() if re.search(rf"(?<![^\W_]){re.escape(k)}(?![^\W_])", low)]


CATEGORY = {"sfx": "Nature_sound"}  # flat roots -> AUDIO_POOL category; audio / audio_lib: <category>/ folder
# (Z:\Unseen\Sound "music" dropped 2026-11-04: music = audio_lib/music/<mood>/ from Epidemic / Suno)
# Foley / SFX (A6, A8, A9) never substitute (user rule 2026-10-11): every keyword must hit, and a file naming an
# animal is only used on a slot of that animal or a close relative (no house-fly wings on an eagle, no hoof
# footsteps on a jaguar). No such file -> audio THIẾU, reported in the plan reply; the user downloads one or drops it.
STRICT = {6, 8, 9}
VOICE = {"call", "growl", "roar", "herd"}  # these keywords need a file that names the slot's animal or a relative
ANIMALS = set("fly insect insects bee wasp mosquito cricket crickets cicada frog bird birds parrot macaw owl eagle "
              "hawk raptor vulture baboon monkey primate ape chimp gorilla antelope deer giraffe zebra cheetah leopard "
              "lion tiger cat hyena wolf dog elephant hippo horse hoof cow pig boar crocodile alligator caiman snake "
              "carnivore herbivore whale dolphin seal otter capybara peccary jaguar anaconda fish rodent "
              "wildebeest buffalo rhino ostrich jackal warthog "
              # 2026-12-15 (dense A6 'call'): species_crow_call matched a lion; library voices of these named no animal
              "crow raven caracal chimpanzee bonobo tamarin toucan howler "
              # 2026-12-16: Suno voices of the Africa library (Nature_sound/<species>)
              "mongoose meerkat impala oxpecker".split())
KIN = {"jaguar": "cat cheetah leopard lion tiger carnivore", "peccary": "pig boar hoof herbivore",
       "capybara": "herbivore rodent", "otter": "carnivore", "giant otter": "otter carnivore",
       "caiman": "crocodile alligator carnivore", "alligator": "crocodile caiman carnivore", "anaconda": "snake",
       "harpy eagle": "eagle bird birds raptor hawk carnivore", "capuchin monkey": "monkey primate",
       "capuchin": "monkey primate", "fish": "fish", "macaw": "parrot bird birds",
       "scarlet macaw": "macaw parrot bird birds", "tayra": "marten carnivore",
       # Africa (2026-10-20)
       "lion": "cat carnivore", "leopard": "cat carnivore", "cheetah": "cat carnivore",
       # 2026-12-16: a jackal is no 'dog' (wild-dog twitter), a zebra no 'horse' (neigh), an ostrich no songbird
       "hyena": "carnivore", "spotted hyena": "hyena carnivore", "wild dog": "dog carnivore", "jackal": "carnivore",
       "zebra": "hoof herbivore", "wildebeest": "antelope hoof herbivore", "impala": "antelope hoof herbivore",
       "gazelle": "antelope hoof herbivore", "springbok": "antelope hoof herbivore", "kudu": "antelope hoof herbivore",
       "cape buffalo": "buffalo cow hoof herbivore", "warthog": "pig boar hoof herbivore", "giraffe": "hoof herbivore",
       "elephant": "herbivore", "hippo": "herbivore", "rhino": "herbivore", "crocodile": "caiman alligator carnivore",
       "vulture": "bird birds raptor", "eagle": "bird birds raptor hawk", "ostrich": "",
       "baboon": "monkey primate herbivore",  # grazing warthog / baboon: herbivore chewing (2026-10-24)
       # africa_1 (2026-10-21): tag variants seen in the Africa library + its waterbirds
       "african wild dog": "wild dog dog carnivore", "lioness": "lion cat carnivore",
       "red lechwe": "antelope hoof herbivore", "lechwe": "antelope hoof herbivore",
       "heron": "bird birds", "egret": "bird birds", "oxpecker": "bird birds", "cattle egret": "bird birds", "stork": "bird birds",
       "marabou stork": "bird birds", "yellow-billed stork": "bird birds", "fish eagle": "eagle bird birds raptor",
       # 2026-10-24: tagged species with no kin had no sound at all although relatives' files exist
       "thomson's gazelle": "gazelle antelope hoof herbivore", "blesbok": "antelope hoof herbivore",
       "nyala": "antelope hoof herbivore", "eland": "antelope hoof herbivore", "topi": "antelope hoof herbivore",
       "gemsbok": "antelope hoof herbivore", "hartebeest": "antelope hoof herbivore", "tapir": "hoof herbivore",
       "red river hog": "pig boar hoof herbivore", "serval": "cat carnivore", "ocelot": "cat carnivore",
       "bush dog": "dog carnivore", "banded mongoose": "carnivore", "mongoose": "carnivore",
       "meerkat": "mongoose carnivore", "gorilla": "ape primate",
       "chimpanzee": "chimp ape primate bonobo", "spider monkey": "monkey primate", "howler monkey": "monkey primate",
       "toucan": "bird birds", "hummingbird": "bird birds", "songbird": "bird birds", "guineafowl": "bird birds",
       "python": "snake", "forest buffalo": "buffalo cow hoof herbivore", "buffalo": "cow hoof herbivore",
       "caracal": "cat carnivore"}


def kin(sp):
    """Animal words a sound file may name on a slot of these species."""
    return {w for x in sp if x != "none" for w in (x + " " + KIN.get(x, "")).split()}


def load_audio():
    out = []
    for name, (root, kind, _) in ROOTS.items():
        if kind != "audio" or not index_of(root).exists():  # audio_lib not scanned yet on this machine
            continue
        for a in json.loads(index_of(root).read_text("utf-8"))["clips"].values():
            if audio_blocked(a["path"]):
                continue
            low = a["path"].lower()
            a["abs"] = str(root / a["path"])
            a["category"] = CATEGORY.get(name, a.get("category"))
            a["words"] = " ".join(re.split(r"[^a-z0-9]+", low) + en_words(low))
            out.append(a)
    return out


def match_audio(slots, lib, end):
    a7 = [(s["start"], e) for s in slots for e in s["audio"] if e["track"] == 7]
    for (t0, e), (t1, _) in zip(a7, a7[1:] + [(end, None)]):
        e["span"] = round(t1 - t0, 2)  # music plays until the next A7 entry
    used, last_music = Counter(), None
    for s in slots:
        for e in s["audio"]:
            if e["kw"] == ["off"] or e.get("fixed"):  # fixed = intro.py's fitted music, never re-matched
                continue

            def key(a):  # most keyword hits, then least used (variety); music (user 2026-10-24: the best fit, never
                # by how often a track was used): mood words, covers its span, closest length
                k = (sum(w in a["words"] for w in e["kw"]),)
                return k + (a["duration"] >= e["span"], -abs(a["duration"] - e["span"])) if "span" in e \
                    else k + (-used[a["abs"]] + 0.5 * sum(w in a["words"].split() for w in e.get("prefer", ())),)
            pool = [a for a in lib if a["category"] in e.get("cats", AUDIO_POOL[e["track"]])]
            if e.get("pool_no"):  # frozen_a6: words its files never carry
                pool = [a for a in pool if not set(e["pool_no"]) & set(a["words"].split())]
            if e["track"] == 7 and len(pool) > 1:  # never the same track twice in a row (edit-grammar)
                pool = [a for a in pool if a["abs"] != last_music]
            if e["track"] in (3, 4, 5):  # a bed / layer loops with 4 s crossfades: a 2 s bird call is a SFX, not a bed
                pool = [a for a in pool if a["duration"] >= BED_MIN]
                if "water" not in e["kw"]:  # no water file under a bed that is not about water
                    pool = [a for a in pool if not {"water", "river", "stream", "waterfall", "creek", "brook", "rain"} & set(a["words"].split())]
                if "birds" not in e["kw"]:  # user 2026-10-22: no birdsong in a bed that did not ask for birds
                    pool = [a for a in pool if "bird" not in a["words"]]
                # shared_* = foley of one action (steps, entering water), under_water, rain: never a bed (africa_1 2026-10-22)
                pool = [a for a in pool if not {"shared", "underwater", "under", "rain"} & set(a["words"].split())]
            if e["track"] in STRICT:
                ok = kin(s.get("filter", {}).get("sp", []))
                ok = ok | ({"bird", "birds"} if e.get("any_sp") else set())  # frozen birdsong: any slot's animal
                pool = [a for a in pool if all(w in a["words"] for w in e["kw"]) and set(a["words"].split()) & ANIMALS <= ok
                        and (not VOICE & set(e["kw"]) or set(a["words"].split()) & ANIMALS & ok)]  # no anonymous voice
            a = max(pool, key=key, default=None)
            if not a or key(a)[0] <= 0:
                e["status"] = "THIEU"
                continue
            used[a["abs"]] += 1
            if e["track"] == 7:
                last_music = a["abs"]
            e.update(status="OK", path=a["abs"], dur=a["duration"])
            if e["track"] in (3, 4, 5) and "birds" in e["kw"] and "bird" in a["words"]:
                bird_rotation(e, pool, a, used)


# Frozen (himalaya) film's A6 (natural sound), user 2026-11-15 (was 2026-11-14): 100 % wind, strong or light by the
# scene and kept even across neighbouring shots; birdsong only at the start / end of a story (FROZEN_EDGE s) on a
# peaceful daylight shot, one per edge, never mid-story or in the intro. No footsteps / grass / eating.
FROZEN_EDGE = 40.0
FROZEN_A6_NO = {"water", "river", "stream", "creek", "brook", "waterfall", "rain", "forest", "trees", "jungle",
                "tropical", "riser", "whoosh", "parrot", "macaw", "dove", "owl", "night", "insects", "cricket", "frog",
                "toucan", "hornbill", "hummingbird", "kingfisher", "kookaburra", "cockatoo", "peacock", "guineafowl",
                "storm", "thunder", "city", "traffic", "people"}
FROZEN_WIND_NO = FROZEN_A6_NO - {"storm"} | {"bird", "birds", "grass", "savanna", "african", "bush", "bushes", "leaves",
                                             "reeds", "cicadas", "swamp", "crickets", "dry", "designed"}
FROZEN_CATS = ("Nature_sound", "ambience_sound")  # the snow / polar wind beds live in ambience_sound
FROZEN_NO_BIRD = re.compile(r"bão|đêm|tuyết cuốn|blizzard|whiteout|squall|storm|night|avalanche", re.I)
FROZEN_STRONG = re.compile(r"bão|tuyết cuốn|gió (mạnh|rít|giật|gào|quất)|đỉnh|sườn|vách|blizzard|whiteout|squall|storm|"
                           r"gale|summit|ridge|avalanche|lở", re.I)
WIND_PREFER = {"strong": ["blizzard", "howling", "heavy", "storm", "gusts", "gust", "polar", "snow"],
               "light": ["calm", "alpine", "silence", "light", "breeze", "mountain"]}


def frozen_a6(slots, stories=(), end=None):
    """Frozen region: every A6 cue -> wind (strong / light) or, at a story edge, birds. -> counts.
    stories: [(n, start s)] of '# STORY' lines; end: film end (last story runs to it)."""
    cues = [(s, e) for s in slots for e in s["audio"] if e["track"] == 6 and e["kw"] != ["off"] and not e.get("fixed")]
    raw = []
    for s, _ in cues:
        f = s.get("filter", {})
        raw.append(bool(FROZEN_STRONG.search(s.get("need", "")) or set(f.get("act", [])) & (STRIKE | {"fall", "slip"})))
    strong = [sum(raw[max(0, i - 2):i + 3]) * 2 > len(raw[max(0, i - 2):i + 3]) for i in range(len(raw))]  # even out
    starts = [t for _, t in stories]
    bounds = list(zip(starts, starts[1:] + [end if end is not None else float("inf")]))
    used, n = set(), Counter()
    for (s, e), hard, own in zip(cues, strong, raw):
        f, t = s.get("filter", {}), s["start"]
        calm = not set(f.get("act", [])) & (STRIKE | {"hide", "fall", "slip"}) and "night" not in f.get("light", [])
        edge = next(((i, "in") if t < a + FROZEN_EDGE else (i, "out") for i, (a, b) in enumerate(bounds)
                     if a <= t < b and (t < a + FROZEN_EDGE or t >= b - FROZEN_EDGE)), None)
        bird = edge is not None and edge not in used and calm and not own and not FROZEN_NO_BIRD.search(s.get("need", ""))
        if bird:
            used.add(edge)
            e.update(kw=["bird"], pool_no=sorted(FROZEN_A6_NO), any_sp=True, cats=FROZEN_CATS,
                     prefer=["mountain", "songbird", "singing", "alpine"])
        else:
            e.update(kw=["wind"], pool_no=sorted(FROZEN_WIND_NO), cats=FROZEN_CATS,
                     prefer=WIND_PREFER["strong" if hard else "light"])
        n["bird" if bird else "wind strong" if hard else "wind light"] += 1
    return n


BIRDS_MAX = 6  # bird files one birds bed rotates through
REST_NO = {"walk", "walking", "steps", "footsteps", "night", "howling", "storm", "thunder", "fire", "crowd"}


def bird_rotation(e, pool, a, used):
    """Birds bed (user 2026-10-27: never one bird file looped): e["birds"] = a + other bird files of the pool, one per
    recording name (forest-bird-singing-2 = forest-bird-singing), most keyword hits then least used first;
    e["rest"] = the best non-bird bed (the cue's other words) for the stretches between. place.bed_pieces plays them."""
    hits = lambda x, kw: sum(w in x["words"] for w in kw)  # noqa: E731
    stem = lambda x: re.sub(r"[^a-z]+|sba", "", Path(x["abs"]).stem.lower())  # noqa: E731
    seen, birds = {stem(a)}, [a]
    for x in sorted((x for x in pool if "bird" in x["words"]), key=lambda x: (-hits(x, e["kw"]), used[x["abs"]])):
        if len(birds) < BIRDS_MAX and stem(x) not in seen:
            seen.add(stem(x)); birds.append(x); used[x["abs"]] += 1
    e["birds"] = [[x["abs"], x["duration"]] for x in birds]
    kw = [w for w in e["kw"] if w not in ("bird", "birds")]
    no = REST_NO - set(e["kw"])  # a calm nature bed: no footsteps, night insects, storm under a day scene
    rest = max((x for x in pool if "bird" not in x["words"] and not no & set(x["words"].split())),
               key=lambda x: (hits(x, kw), -used[x["abs"]]), default=None)
    if rest:
        used[rest["abs"]] += 1
        e["rest"] = [rest["abs"], rest["duration"]]


WATER_SET = {"river", "riverbank", "lake", "swamp", "waterhole", "underwater"}
WATER_CAP = re.compile(r"\b(water|river|stream|lake|splash\w*|wade\w*|wading|flood\w*|marsh|swamp|waterfall|pond|waterhole|drinks?|drinking|puddle)\b", re.I)
WATER_MIN = 0.5  # share of the footage time under a water sound that must show water


def shows_water(c):
    return bool(WATER_SET & set(c["tags"].get("setting", [])) or WATER_CAP.search(c["tags"]["caption"]))


def fix_water(slots, clips, lib, end):
    """Water sound only over water pictures (user 2026-10-22: small-river on dry savanna). A3/A5 cue: its span (until
    the next cue of the track) must show water for >= WATER_MIN of the footage time; A6: its slot. Else 'water' ->
    'wind' (A3) / the cue is dropped (A5, A6) and the audio is matched again. -> summary."""
    by = {c["abs"]: c for c in clips}
    wet = lambda s: shows_water(by[s["path"]]) if s.get("path") in by else False  # noqa: E731
    fixed = dropped = 0
    for tr in (3, 5, 6):
        cues = [(s, e) for s in slots for e in s["audio"] if e["track"] in ((3, 4) if tr == 3 else (tr,)) and e["kw"] != ["off"]]
        for i, (s, e) in enumerate(cues):
            if "water" not in e["kw"] and not (e.get("path") and re.search(r"water|river|stream|brook|creek|waterfall", e["path"], re.I)):
                continue
            t1 = cues[i + 1][0]["start"] if tr != 6 and i + 1 < len(cues) else (s["start"] + s["dur"] if tr == 6 else end)
            sp = [x for x in slots if s["start"] <= x["start"] < t1 and x["src"] != "GFX"]
            if sum(x["dur"] for x in sp if wet(x)) >= WATER_MIN * max(sum(x["dur"] for x in sp), 1e-6):
                continue
            if tr == 3:
                e["kw"] = [("wind" if w == "water" else w) for w in e["kw"]] if "water" in e["kw"] else e["kw"] + ["wind"]
                e["kw"] = list(dict.fromkeys(e["kw"]))
                fixed += 1
            elif tr == 5:  # an 'off' entry ends the previous A5 layer here instead of letting it run on
                e.update(kw=["off"]); e.pop("path", None); e.pop("status", None); dropped += 1
            else:
                s["audio"].remove(e); dropped += 1
    if fixed:
        match_audio(slots, lib, end)  # again: same order and ranking, only the changed keywords pick another file
    return f"water sounds only over water: {fixed} beds -> wind, {dropped} A5/A6 layers dropped"


def audio_stats(slots, end):
    """One stdout line the agent can judge the sound design from without opening anything."""
    es = [e for s in slots for e in s["audio"] if e.get("status") == "OK"]
    mus = [e for e in es if e["track"] == 7]
    cover = sum(min(e["dur"], e.get("span", e["dur"])) for e in mus) / end
    short = sum(e.get("span", e["dur"]) - e["dur"] > 3 for e in mus)
    n = Counter(e["track"] for e in es)
    return (f"audio: music {cover:.0%} of the film ({len(mus)} cues, {short} end > 3 s before the next cue), "
            f"SXF {n[8] + n[9]}, natural {n[6]}, bed changes {n[3] + n[4]}, A5 layers {n[5]}")


# ------------------------------------------------------------------ output
def write_md(path, title, slots):
    cnt = Counter(s["status"] for s in slots)
    md = [f"# Plan — {title}\n",
          f"{len(slots)} shot · {tc(slots[-1]['start'] + slots[-1]['dur'])} · "
          + " · ".join(f"{k} {cnt[k]}" for k in ("OK", "WEAK", "FALLBACK", "THIEU", "GFX")) + "\n",
          "| # | câu | giờ | dài | VO | shot cần | clip | fit | audio |", "|---|---|---|---|---|---|---|---|---|"]
    for s in slots:
        talk = "●" if s.get("vo") else ""
        clip = {"OK": "", "WEAK": "⚠ ", "FALLBACK": "↪ ", "THIEU": "**THIẾU**", "GFX": "GFX"}[s["status"]]
        if "path" in s:
            clip += f"{s['caption']} `{Path(s['path']).name[:30]}`" + (f" ↻{s['reuse']}" if s.get("reuse", 1) > 1 else "") + (" =frame" if s.get("same") else "") + (f" ★#{s['highlight']}" if s.get("highlight") else "")                     + (f" ⏱{s['speed'] * 100:.0f}%" if s.get("speed", 1) != 1 else "") + (f" 🔍{s['zoom']}" if s.get("zoom", 1) != 1 else "")                     + (f" ⧉{s['part']}" if "part" in s else "") + (" ⛓" if s.get("chain") else "") \
                    + (f" ({s['why']})" if re.search(r"_check|kiểm tra", str(s.get("why", ""))) else "")
        elif s.get("rej"):  # THIẾU although the animal is in the library: what the story rules refused
            clip += " (loại: " + ", ".join(f"{k} {n}" for k, n in s["rej"].items()) + ")"
        aud = " · ".join(f"A{e['track']} " + (Path(e["path"]).stem[:25] if e.get("status") == "OK"
                         else "off" if e["kw"] == ["off"] else f"**THIẾU** {','.join(e['kw'])}") for e in s["audio"])
        md.append(f"| {s['slot']} | {s['line']} | {tc(s['start'])} | {s['dur']:.1f} | {talk} | {s['need']} | {clip} "
                  f"| {s.get('fit', '')} | {aud} |")
    path.write_text("\n".join(md) + "\n", "utf-8")


def same_project(name, video):
    """Resolve project of <video> (a name, a <name>__Chann_N key or the video folder): its name, the channel form
    'c2_africa1' for folder africa_1 (c2_amazon2 ...), or a day project holding one video per channel: vid_DDMMYY or
    vid_DDMMYY_N (user 2026-11-02: vid_021126 -> africa_021126_1, from 2026-11-03 vid_031126_1 -> africa_031126_1)
    whose date is in the video's name, or the project place.py wrote into project.txt."""
    v = split_key(video)[0].lower()
    norm = lambda x: re.sub(r"^c\d+_", "", x.lower()).replace("_", "")  # noqa: E731
    day = re.fullmatch(r"vid_(\d{6})(?:_\d+)?", name.lower())
    if name.lower() == v or norm(name) == v.replace("_", "") or (day and day[1] in v):
        return True
    pf = ROOT / ".work" / "doc_edit" / video_key(video) / "project.txt"  # <project>/Chann_N[/channN_vidK]
    return pf.exists() and pf.read_text("utf-8").strip().lower().split("/")[:2] == \
        [name.lower(), os.environ.get("DVR_CHANNEL", "").lower()]


def spec_of(project, timeline):
    """spec.txt of the video on timeline channN_vidK of Resolve project `project` (names; a day project holds several
    videos per channel since 2026-11-06), None when there is none."""
    from dvr_cowork.videokey import homes, timeline_name
    for d in sorted((ROOT / ".work" / "doc_edit").iterdir()):
        if (d / "spec.txt").exists() and same_project(project, d.name) and timeline.lower() == (
                timeline_name(d.name) or next((timeline_name(h) for h in homes(split_key(d.name)[0])), None)):
            return d / "spec.txt"
    return None


def open_bin(video):
    """Lower-case paths of the videos in the video's own bin "4. AI_roll/vidK" (user 2026-11-09: one sub-bin per video of
    the channel; clips straight in "4. AI_roll" or in another video's sub-bin are not read) of the open Resolve project
    of <video> (a Path, D:\\Chann_N_*\\<video>); empty set + why when Resolve is closed or another project is open."""
    try:
        from dvr_cowork.config import load_config
        from dvr_cowork.resolve_conn import connect
        from dvr_cowork.resolve_ops import file_path, find_bin, ai_bin_path, pool_root, use_channel
        from dvr_cowork.videokey import timeline_name
        use_channel(video)
        pr = connect(load_config(), lock=False).GetProjectManager().GetCurrentProject()
        if not pr or not same_project(pr.GetName(), video):
            return set(), f"4. AI_roll: not read (Resolve project {pr and pr.GetName()!r} is not {video.name!r})"
        name = ai_bin_path(timeline_name(video))
        b = find_bin(pool_root(pr.GetMediaPool()), name)
        stack, out = [b] if b else [], set()
        while stack:
            f = stack.pop()
            stack += f.GetSubFolderList() or []
            out |= {str(Path(file_path(c))).lower() for c in f.GetClipList() or []
                    if "Video" in str(c.GetClipProperty("Type"))}
    except Exception as e:  # noqa: BLE001  Resolve closed: plan still works, says so
        return set(), f"4. AI_roll: not read ({e})"
    # user 2026-11-05: only the user's own clips there get the priority; the ones place.py filed (its intro picks)
    # stay ordinary clips, so a re-plan after place keeps the placed plan (it changed 176 story-1 shots before)
    pf = ROOT / ".work" / "doc_edit" / video_key(video) / "open_placed.txt"
    placed = set(pf.read_text("utf-8").split("\n")) if pf.exists() else set()
    own = out - placed
    return own, f"{name}: {len(own)} videos of the user's for the intro + story 1 ({len(out & placed)} placed by place.py: no priority)"


def estimate_vo(cues):
    """(start, end) speech span per sentence from its word count, ending >= 0.3 s before the next sentence."""
    nxt = [c.t for c in cues[1:]] + [float("inf")]
    return [(c.t, max(c.t + 0.5, min(c.t + len(c.text.split()) / WPS, n - 0.3))) for c, n in zip(cues, nxt)]


def narration(folder, wait=True):
    """-> (cues, voice spans (start, end) per sentence, message): measured by vo-sync when the audio exists.
    wait=False (story.py): vo-sync not finished yet -> estimated spans instead of stopping."""
    ts = [p for p in folder.glob("*.md") if "timestamp" in p.name.lower()]
    assert len(ts) == 1, f"need exactly one *timestamp*.md in {folder}, found {[p.name for p in ts]}"
    cues = parse_timestamp_file(ts[0])
    audio = [p for p in folder.iterdir() if p.suffix.lower() in (".mp3", ".wav")]
    assert len(audio) <= 1, f"several narration audios in {folder}"
    if (folder / "mp3").is_dir():  # one file per sentence (user 2026-10-16): vo-sync job <video>_mp3
        audio = [folder / "mp3"]
        job = f"{video_key(folder.parent)}_mp3"
    else:
        job = audio and audio[0].stem
    vp = ROOT / ".work" / str(job) / "plan.json"
    if audio and not wait and not vp.exists():
        audio = []
    if audio:  # measured speech spans: vo-sync analyze/run output (narration job A)
        assert vp.exists(), f"{vp} not there yet: vo-sync (narration) has not finished Whisper; wait for it, re-run"
        vplan = json.loads(vp.read_text("utf-8"))
        vo = [(s["ts"], s["ts"] + s["src_out"] - s["src_in"]) for s in vplan["segments"]]
        assert len(vo) == len(cues), "vo-sync plan.json and timestamp file disagree; re-run vo-sync"
        for c, s in zip(cues, vplan["segments"]):  # where A2 really is (VO_START shift, or none for older videos)
            c.t = s["ts"]
        vmsg = "narration: measured (vo-sync)"
    else:  # no audio yet (user 2026-10-16: plan + prompts before the narration exists)
        to_vo_start(cues)
        vo = estimate_vo(cues)
        vmsg = f"narration: no audio yet, spans estimated at {WPS} words/s (VO ● approximate; /doc-edit plan after vo-sync = exact)"
    return cues, vo, vmsg


def main(folder, sem=True):
    folder = Path(folder)
    cues, vo, vmsg = narration(folder)
    video = folder.parent
    from dvr_cowork.videokey import channel_of as _chan
    os.environ["DVR_AUDIO_CHANNEL"] = _chan(video) or ""  # scan_source.audio_blocked: Epidemic audio only on Chann_2 / 4
    work = ROOT / ".work" / "doc_edit" / video_key(video)
    spec = Path(SPEC) if SPEC else work / "spec.txt"
    assert spec.exists(), f"write {spec} first"
    end, intro, blocks = parse_spec(text := spec.read_text("utf-8"))
    region = spec_region(text)
    end = film_end(end, vo)
    assert end > vo[-1][1], f"END {tc(end)} is before the last sentence ends ({tc(vo[-1][1])})"
    from dvr_cowork import duration  # off a :00 film end (user 2026-12-09, silent): the last slot grows 2-9 s
    if (dm := duration.path(video)).is_file():  # films built since the natural duration policy
        end += duration.nudge(json.loads(dm.read_text("utf-8")), end, video.name)
    meta = spec_meta(text, end, intro)
    set_biome(region, meta, text)
    cut = [f"STORY {k} at {tc(t)}" for k, t in meta["stories"] if any(a < t < b for a, b in vo)]
    assert not cut, f"{', '.join(cut)} falls inside a voice cue; move it to a pause or a cue start"

    slots = build([c.t for c in cues], end, blocks, intro)
    for s in slots:  # user 2026-12-20: every film, body 3-12 s, intro 1.5-6 s (vtypes.SHOT / INTRO_SHOT)
        s["lim"] = shot_lim(s.get("intro"))
    story_rules(slots, meta)
    docs, ai_max, gens = style_of(video) == 2, type_ai_max(video), gens_of(video)  # source f: 0 (real footage only), fa / legacy 0.20
    print(f"film: style {2 if docs else 1}; generators: {' + '.join(gens) or 'none (real footage only)'}")
    seed_intro = "seedance" in gens and not NO_SEEDANCE
    for s in slots:  # fa_ + Seedance (user 2026-12-16 / 20): an intro line with src `ai` = generate it, never match it
        if seed_intro and s.get("intro") and s["src"] == "ai" and "pin" not in s["filter"]:
            s["ask"], s["filter"] = True, {**s["filter"], "pin": ["none"]}
    if seed_intro:
        pj = work / "plan.json"
        old = json.loads(pj.read_text("utf-8"))["slots"] if pj.exists() else []
        if lost := seedance.keep_intro(slots, old, seedance.paid(work, video), SUB_BROAD):
            print(f"WARNING seedance: generated but their slot is gone: {', '.join(lost)} (put the line back, or leave them unused)")
    for s in slots:  # the intro = its Seedance / Muse clips (intro_ai) + real footage, never a library AI clip
        if s.get("intro") and s["src"] != "GFX" and not s.get("ask") and not s.get("seedance"):
            s["src"] = "real"
            if s["filter"].get("pin") == ["none"]:
                s["filter"] = {k: v for k, v in s["filter"].items() if k != "pin"}
    clips = load_clips(region)
    if (named := parse_name(video)) and named["region"] != region:
        raise SystemExit(f"spec # REGION {region} but the folder {video.name} says {named['region']}")
    if not ai_max:  # user 2026-12-16: no prompts, no generated clips, no V1 gap: every slot filled now, weak ones reported
        n = len(clips)
        clips = [c for c in clips if c["source"] != "ai"]
        fill_mode()
        print(f"footage film: {n - len(clips)} AI clips left out; every slot filled by the fill-THIEU tiers "
              "(weak picks: jobs fill-report)")
    else:  # fa1 / fa2 (user 2026-12-20): the only AI clips are the ones made for its own slots (<video>\\shots)
        clips = [c for c in clips if c["source"] != "ai"]
    from dvr_cowork.jobs import rejected  # user feedback (V2 spec PR 4): clips rejected for this video, never again
    if rej := rejected(video_key(video)):
        n = len(clips)
        clips = [c for c in clips if not any(x in c["abs"].lower() for x in rej)]
        print(f"rejected by the user for {video.name}: {n - len(clips)} clips out ({len(rej)} fragments)")
    looks = meta["look"] or any("look" in s["filter"] for s in slots)
    lmsg = ground_looks(clips) if looks else "ground look: off (no # LOOK / look=)"
    errs, side_share, short, long_, rwarn = [], 0, 0, 0, []
    try:
        side_share = check_side(slots)
    except AssertionError as e:
        errs.append(str(e))
    try:
        short, long_, rwarn = check_rhythm(slots)
    except AssertionError as e:
        errs.append(str(e))
    try:
        check_opening(slots, meta["opening"])
    except AssertionError as e:
        errs.append(str(e))
    species = Counter(x for c in clips for x in c["tags"].get("species", []))
    vocab = {k: {x for c in clips for x in (lambda v: v if isinstance(v, list) else [v])(c["tags"].get(TAG.get(k, k)))}
             for k in ("act", "xact", "size", "light", "set", "mood", "cam", "ang", "dir", "count")}
    for k in ("act", "xact"):  # hide / chase / catch are valid before the first clip carries them (ACT_SYN)
        vocab[k] |= set(ACT_SYN)
    for s in slots:
        for k, vals in s["filter"].items():
            if bad := [v for v in vals if k in vocab and v not in vocab[k]]:
                errs.append(f"slot {s['slot']} (## {s['line']}): {k}={bad} not in tag vocab {sorted(vocab[k])}")
    if errs:  # every problem at once: fix them all in one edit, then re-run
        raise SystemExit(f"{len(errs)} spec errors:\n" + "\n".join(errs))
    if region == "frozen":
        print(f"frozen A6: wind / birds at story edges only {dict(frozen_a6(slots, meta['stories'], end))}")
    for e in (e for s in slots for e in s["audio"] if e["track"] == 7):  # f_: tense / chase -> tribal (vtypes.MUSIC)
        e["kw"] = music_kw(e["kw"], video)
    alib = load_audio()  # one read for both passes
    match_audio(slots, alib, end)  # before the footage: the intro cuts follow the intro music
    imsg = intro_music(slots, work, intro)  # intro.py: the chosen track replaces the intro's A7 cues
    style = intro_of(video)["style"]  # trailer (fa_) / docs (f_, user 2026-12-16)
    bmsg = intro_beats(slots, intro, meta["opening"], style)
    for s in slots:
        s["vo"] = any(a < s["start"] + s["dur"] and s["start"] < b for a, b in vo)
    recent, rvids = ledger.banned(video.name, video)  # last N other videos
    old = [c for c in clips if c["id"] in recent]
    for c in old:
        c["recent"] = True  # window(): banned before BAN_UNTIL only
    o15, o15v = ledger.opening(video.name, video)  # 0:00-15:00, last 9 of channel
    soft_from = next((t for k, t in meta["stories"] if k == 2), end)  # intro + story 1 keep the ledger
    for c in clips:
        c["open15"] = c["id"] in o15
        c["soft"] = c["source"] != "ai" and (c.get("recent", False) or c["open15"])
        c["soft_from"] = soft_from
    print(f"ledger after story 1: {sum(c['soft'] for c in clips)} real ledger clips allowed from {tc(soft_from)}, "
          f"<= {SOFT_MAX} slots each, penalised; AI clips keep the ledger")
    wk, wkv = ledger.intro_week(video.name, video)  # hard (user 2026-11-09)
    for c in clips:
        c["intro_week"] = c["id"] in wk
    print(f"intro week: {sum(c['intro_week'] for c in clips)} clips of the intros of {', '.join(wkv) or 'no video'} "
          f"(channel, {ledger.INTRO_DAYS} days) never in this intro")
    used = ledger.usage((ledger.ws_of(video), video.name))  # every channel, this video not counted
    worn = [c for c in clips if c["source"] == "ai" and used[c["id"]] >= AI_VIDEOS_MAX]
    pool = [c for c in clips if c not in worn]
    print(f"opening ledger: {sum(c['open15'] for c in clips)} clips of {len(o15v)} videos not before "
          f"{tc(OPEN15_UNTIL)}; AI clips on >= {AI_VIDEOS_MAX} videos left out: {len(worn)}")
    want = {x for s in slots for x in s["filter"].get("sp", []) if x != "none"}
    ymsg = yolo_pass([c for c in pool if want & set(c["tags"].get("species", []))],
                     "--yolo-cached" in sys.argv or region == "africa")
    smsg = semantic(slots, pool) if sem else "semantic: off (--no-sem); tags only"
    obin, obmsg = open_bin(video)
    for c in pool:
        c["open"] = c["abs"].lower() in obin
    s2 = next((t for k, t in meta["stories"] if k == 2), end)  # intro + story 1 = 0:00 -> story 2
    for s in slots:
        s["open_ok"] = s["start"] < s2
        s["wait"] = bool(gens) and bool(s.get("intro"))  # fa_: the intro waits for its AI clips; story 1: muse_story1()
        if gens and s["src"] == "ai" and s["open_ok"] and not s.get("intro"):
            s["src"], s["key"] = "any", True  # a story 1 line marked `ai`: the library first, else first in line for Muse
    gmsg = mark_generated(pool, video) if SUB_BROAD else "generated: --sub-broad only"
    once, shmsg = shots_clips(video) if ai_max else ([], "shots/: - (footage film)")
    gmsg += f"; {shmsg}"
    pool += once  # match() keeps them to their own slot; highlights / vary see them as placed AI shots
    match(slots, pool, None, meta["look"], ai_max, "muse" in gens)
    gmsg += generated_used(slots, pool)
    hmsg = (highlights(slots, pool, meta.get("action"), meta["stories"]) if style == "trailer" else
            "intro highlights: - (docs intro: each line's own pick, any story, real speed)") + "; " + (intro_weak(slots) if not docs else "")
    if seed_intro and not SUB_BROAD:  # asked, THIẾU, WEAK, then the rest; a reserved slot drops its pick
        print(intro_ai(slots, video))
        for s in slots:
            if s.get("seedance") and s["status"] == "THIEU":
                for k in PICK_KEYS:
                    s.pop(k, None)
    if docs:
        hmsg += "intro WEAK kept (docs): " + (", ".join(tc(s["start"]) for s in slots if s.get("intro") and s.get("status") == "WEAK") or "none")
    varmsg = vary(slots, pool)
    wmsg = fix_water(slots, pool, alib, end)
    print(intro_guard(slots, wk))
    out = Path(OUT) if OUT else None  # --out=<dir>: plan.json + plan.md there (benchmark), the video's untouched
    if out:
        out.mkdir(parents=True, exist_ok=True)
    ((out or work) / "plan.json").write_text(json.dumps({"video": video.name, "video_dir": str(video), "region": region,
                                                "end": end, "intro": intro, "slots": slots},
                                               ensure_ascii=False, indent=1), "utf-8")
    write_md((out or video) / "plan.md", video.name, slots)

    tag = lambda s: re.match(r"\[([^\]]+)\]", s["need"])[1] if s["need"].startswith("[") else "-"  # noqa: E731
    cnt = Counter(s["status"] for s in slots)
    print(f"region: {region} ({', '.join(video_roots(region))}: {len(clips)} tagged clips)"
          + ("" if re.search(r"^\s*#\s*REGION", text, re.M | re.I) else " - no # REGION line, default"))
    print(vmsg)
    print(f"slots={len(slots)} end={tc(end)} " + " ".join(f"{k}={v}" for k, v in cnt.items())
          + " src=" + str(dict(Counter(s["src"] for s in slots))))
    fb = sum(s["dur"] for s in slots if s.get("why") == "side shot")
    print(f"side shots after intro: spec {side_share:.0%} + fallback {fb:.0f}s (max {SIDE_MAX:.0%}, {SIDE_RUN} in a row)")
    print(f"rhythm: {short:.0%} shots <= {SHORT_T}s, {long_:.0%} >= {LONG_T}s (whole film, for info; judge per chapter below)")
    for w in rwarn:
        print("  rhythm warning:", w)
    print(f"opening: {meta['opening']}; biome: {meta['biome'] or '-'}; intro {tc(intro)}"
          + ("" if intro_ok(intro, video) else " (outside %d-%d s: a new film fixes its four files first)" % intro_of(video)["range"])
          + "; fast until "
          f"{tc(meta['fast']) if meta['fast'] else '-'} (a story cue, not a cut-rate rule)")
    print("hook blueprint: " + ("ok (# HOOK lines)" if meta["hook"] else
                                "MISSING - write the # HOOK lines (edit-grammar 'Cold open') before judging the intro picks")
          if intro > INTRO_LEGACY else "hook blueprint: - (short intro)")
    print("\n".join(story_report(slots, meta, intro, end, body_of(video)["arc"] == "docs")))
    rej = Counter()
    for s in slots:
        rej.update(s.get("rej") or {})
    truth = [s for s in slots if s.get("status") == "THIEU" and s.get("rej")]
    capped = sum('kiểm tra' in str(s.get('why', '')) for s in slots)
    if rej or capped:  # empty summary lines are left out (token cost)
        print(f"truth: clips of the slot's animal refused {dict(rej)}; {capped} "
          f"picks capped WEAK (sex/age not visible: 'kiểm tra' marker); THIẾU because of them: "
          + (", ".join(f"#{s['slot']} {tc(s['start'])} {s['rej']}" for s in truth[:12]) or "none")
          + (f" (+{len(truth) - 12})" if len(truth) > 12 else ""))
    print(imsg)
    print(bmsg)
    print(ymsg)
    s1 = next((t for k, t in meta["stories"] if k == 1), intro)
    ob = {c["abs"]: c for c in pool if c.get("open")}
    land = [s for s in slots if s1 <= s["start"] < s2 and s.get("path") and s["src"] != "GFX"
            and not set(next((c for c in pool if c["abs"] == s["path"]), {"tags": {}})["tags"].get("species") or []) - {"none"}]
    print(f"{obmsg}; {len({s['path'] for s in slots if s.get('path') in ob})}/{len(ob)} on intro + story 1 "
          f"({sum(s.get('path') in ob for s in slots)} shots); story 1 landscapes: {len(land)} "
          f"{', '.join(tc(s['start']) for s in land[:12])}" + (" (user 2026-10-26: few, ~4)" if len(land) > 4 else ""))
    print(smsg)
    print(hmsg)
    print(gmsg)
    print(varmsg)
    print(wmsg)
    if looks:
        gp = {c["abs"]: c.get("green") for c in pool}
        lk = [clip_look(s["caption"], gp.get(s["path"])) if s.get("path") else None for s in slots]
        off = sum(1 for s, x in zip(slots, lk) if x and s.get("want_look") and x not in s["want_look"])
        flips = sum(1 for a, b in zip(lk, lk[1:]) if a and b and a != b)
        lmsg += (f"; plan: green {lk.count('green')}, dry {lk.count('dry')}, {off} shots off the look they wanted, "
                 f"{flips} green<->dry cuts between neighbours")
    print(lmsg)
    print(audio_stats(slots, end))
    print(f"clip reuse in this video: {sum(s.get('reuse', 1) > 1 for s in slots)} slots (other part of the clip, >= {REUSE_GAP:.0f} s apart); "
          f"real footage {sum(s.get('source') == 'real' for s in slots)}, AI {sum(s.get('source') == 'ai' for s in slots)} "
          f"({ai_share(slots):.0%} of the footage time, cap {ai_max:.0%}); "
          f"{sum(s.get('part', '').startswith('1/') for s in slots)} shots too long for one clip filled by 2-3 clips (⧉)")
    # slots a ledger clip would have filled OK: the characters that need fresh footage
    blocked = Counter(tag(s) for s in slots if s["status"] in ("THIEU", "WEAK", "FALLBACK") and "pin" not in s["filter"]
                      and s["start"] < BAN_UNTIL and any(s["src"] in ("any", c["source"]) and usable(c)[1] - usable(c)[0] >= s["dur"]
                              and (fit(c, s["filter"], None) or 0) >= OK_FIT for c in old))
    late = sum(s.get("id") in recent for s in slots if s["start"] >= BAN_UNTIL)
    print(f"recent ledger: {len(recent)} clips of {rvids} excluded before {tc(BAN_UNTIL)} ({late} later slots use them); "
          + (f"slots they would fill OK, by tag: {dict(blocked)}" if blocked else "none would fill a slot OK"))
    absent = Counter(x for s in slots for x in s["filter"].get("sp", []) if x != "none" and x not in species)
    for k, v in (("species not in library (slots)", absent),
                 ("thieu by tag", Counter(tag(s) for s in slots if s["status"] == "THIEU")),
                 ("audio thieu (track kw: slots)", Counter(f"A{e['track']} {','.join(e['kw'])}" for s in slots
                                                           for e in s["audio"] if e.get("status") == "THIEU"))):
        if v:
            print(f"{k}: {dict(v)}")
    # tag-by-species (user 2026-10-20): untagged footage of the cast = tag it (tag_source prepare --subject) before prompts
    unt = Counter(c.get("subject") or "?" for r, k, _ in video_roots(region).values() if index_of(r).exists()
                  for c in json.loads(index_of(r).read_text("utf-8"))["clips"].values()
                  if not c.get("tags", {}).get("caption") and c["duration"] <= 600)
    print(f"untagged clips skipped: {sum(unt.values())}; of the cast (folder species): "
          f"{ {x: unt[x] for x in sorted(want | ({'landscape'} if region == 'africa' else set())) if unt[x]} }")
    if sw := sum(s['status'] == 'WEAK' and is_side(s) for s in slots):
        print(f"side-shot WEAK kept as is: {sw}")
    cw = [s for s in slots if s["status"] == "WEAK" and not is_side(s)]  # scenery near-misses don't hurt the story
    print(f"character WEAK: {len(cw)} (judge: keep, pin=<file> or pin=none" + ("; chosen first, then alternatives):"
          if "--verbose" in sys.argv else "; candidates: --verbose, user 2026-11-08 token cost)"))
    for s in cw if "--verbose" in sys.argv else ():
        print(f"  {s['slot']} ##{s['line']} {s['dur']}s {s['need'][:70]}\n    " + "\n    ".join(x[:110] for x in s.get("top3", [])))
    print(f"-> {(out or work) / 'plan.json'}\n-> {(out or video) / 'plan.md'}")


def selftest():
    globals()["AI_MAX"] = 1.0  # logic tests with tiny films: the AI budget has its own test below
    end, intro, blocks = parse_spec("# END 00:20\n# INTRO 0:25\n## 1\n3 | a | real | sp=jaguar act=walk size=wide | A3=forest,day\n"
                             "* | b | any | sp=none | \n## 2\n2 | c | ai | pin=none | A8=branch\n* | d | GFX | | A7=off\n")
    s = build([0.0, 8.0], end, blocks)
    assert [x["dur"] for x in s] == [3, 5, 2, 10] and s[3]["start"] == 10
    assert film_end(None, [(0, 10)]) == 12 and film_end(99, [(0, 10)]) == 10 + TAIL_MAX and film_end(15, [(0, 10)]) == 15
    from types import SimpleNamespace as C
    assert estimate_vo([C(t=0.0, text="a b c d e"), C(t=1.0, text="x"), C(t=9.0, text="one two")]) == \
        [(0.0, 0.7), (1.0, 1.5), (9.0, 9.8)]  # 5 words capped before the next cue; 1 word -> 0.5 s min
    for bad in ("## 1\n* | a | real | | A2=voice\n", "## 1\n* | a | stock | | \n", "## 1\n* | a | real | foo=1 | \n"):
        try:
            parse_spec(bad); raise SystemExit(f"bad spec accepted: {bad!r}")
        except AssertionError:
            pass
    mk = lambda p, src, **t: {"abs": p, "path": p, "source": src, "duration": 10.0,
                              "tags": {"caption": p, "best": [0, 10], "sure": True, "issues": [], **t}}
    clips = [mk("j_wide", "real", species=["jaguar"], action=["walk"], shot_size="wide"),
             mk("j_close", "ai", species=["jaguar"], action=["walk"], shot_size="medium"),
             mk("forest", "real", species=[], count="none", shot_size="wide")]
    sl = [{"slot": 1, "dur": 3, "src": "any", "filter": {"sp": ["jaguar"], "act": ["walk"], "size": ["wide"]}},
          {"slot": 2, "dur": 3, "src": "any", "filter": {"sp": ["jaguar"], "size": ["wide"]}},
          {"slot": 3, "dur": 3, "src": "real", "filter": {"sp": ["jaguar"]}},
          {"slot": 4, "dur": 12, "src": "any", "filter": {"sp": ["none"]}}]
    for x in sl:
        x["start"] = 0.0
    match(sl, clips)
    assert sl[0]["path"] == "j_wide" and sl[0]["status"] == "OK"
    assert sl[1]["path"] == "j_close" and sl[1]["status"] == "WEAK"  # adjacent size, no reuse
    assert sl[2]["status"] == "THIEU" and sl[3]["status"] == "THIEU"  # used up / too short
    assert sl[1]["src_in"] == 3.5  # centred in the AI-trimmed range 0.3..9.7
    assert sl[0]["alts"][0] == ["j_wide", "real"] and ["j_close", "ai"] in sl[0]["alts"]  # options for the bins
    it = [dict(sl[1], intro=True, start=0.0)]  # user 2026-12-14: an intro slot never takes an AI clip
    for k in ("path", "status"):
        it[0].pop(k, None)
    match(it, [clips[1]])
    assert it[0]["status"] == "THIEU", it[0]
    # a _check clip that fits perfectly is still only WEAK, and says why
    h = [dict(mk("held", "ai", species=["jaguar"], action=["walk"], shot_size="wide", issues=["dark"]), hold=True)]
    hs = [{"slot": 1, "dur": 3, "src": "any", "filter": {"sp": ["jaguar"], "act": ["walk"]}, "start": 0.0}]
    match(hs, h)
    assert hs[0]["status"] == "WEAK" and hs[0]["why"] == "_check: dark", hs
    # a generated clip (gen = its prompt's tc_in) fills its own slot even when another species / blurred
    gs = [{"slot": 1, "dur": 3, "src": "any", "filter": {"sp": ["tapir"], "act": ["run"]}, "start": 10.0}]
    gs[0]["filter"]["pin"] = ["none"]  # a slot forced THIẾU for its prompt takes the clip made for it
    match(gs, [dict(h[0], gen=[10.2], issues=["blur"])])
    assert gs[0]["path"] == "held" and gs[0].get("gen") and gs[0]["status"] == "WEAK", gs
    # <video>\shots (user 2026-11-12): a one-time clip takes its own slot (no pin needed); a Seedance one (user 2026-12-14 / 20)
    # then <= 6 THIẾU slots of its group >= 20 s apart, the least-used piece; never another group, never closer
    one = {"abs": "shots/c1v1_seedance3.mp4", "id": "shots/c1v1_seedance3.mp4", "source": "ai", "duration": 4.0, "once": True,
           "gen": [20.0], "fps": 24, "tags": {"caption": "one-time generated clip c1v1_seedance3"}}
    os2 = [{"slot": k, "dur": d, "src": "any", "filter": f, "start": t} for k, d, t, f in (
        (1, 3, 20.0, {"sp": ["none"]}), (2, 1.5, 30.0, {"sp": ["none"]}), (3, 1.5, 45.0, {"sp": ["none"]}),
        (4, 2, 70.0, {"sp": ["tapir"]}))]
    match(os2, [one])
    assert os2[0]["path"] == one["abs"] and os2[0].get("gen") and os2[0]["src_in"] == 0.5, os2
    assert os2[1].get("path") != one["abs"] and os2[3].get("path") != one["abs"], os2  # 10 s away / other group
    assert os2[2]["path"] == one["abs"] and os2[2].get("gen") and os2[2]["why"].startswith("gen reuse"), os2
    many = [{"slot": k, "dur": 2, "src": "any", "filter": {"sp": ["none"]}, "start": 20.0 + 25 * (k - 1)} for k in range(1, 10)]
    match(many, [one])
    assert sum(s.get("path") == one["abs"] for s in many) == 1 + GEN_REUSE, many
    assert gen_piece(9, 2, []) == 0.5 and gen_piece(9, 2, [(0, 0.5, 2.5)]) == 2.5 and gen_piece(4, 4, []) == 0.0
    assert gen_piece(4, 3, [(0, 0.5, 3.5)]) == 0.5 and gen_piece(3, 4, []) is None  # 4 s clip: both pieces overlap
    # one clip cut into two slots (user 2026-11-28): each slot its own part, in order
    two = gen_of(dict(one, gen=None, duration=7.0), [(20.0, 0.5), (40.0, 3.5)])
    os3 = [{"slot": k, "dur": 3, "src": "any", "filter": {"sp": ["none"]}, "start": t} for k, t in ((1, 20.0), (2, 40.0))]
    match(os3, [two])
    assert [(s.get("path"), s.get("src_in")) for s in os3] == [(one["abs"], 0.5), (one["abs"], 3.5)], os3
    # --sub-broad (fill-THIEU, after-gen-vid; every footage film, user 2026-12-16): a pin=none slot without a usable
    # generated clip is filled too
    global SUB_BROAD, LATE_SUB, LATE_SUB_T
    keep = SUB_BROAD, LATE_SUB, LATE_SUB_T
    fill_mode()
    assert (SUB_BROAD, LATE_SUB, LATE_SUB_T) == (True, True, 0.0) and subbed({"start": 0.0, "open_ok": True}, True)
    try:
        pn = [{"slot": 1, "dur": 3, "src": "any", "filter": {"sp": ["tapir"], "pin": ["none"]}, "start": 10.0}]
        match(pn, [mk("t_walk", "real", species=["tapir"], action=["walk"])])
        assert pn[0]["status"] == "FALLBACK" and pn[0]["path"] == "t_walk", pn
        # no black slot (user 2026-11-29): reuse cap reached -> the clip comes back anyway as last resort
        lr = [{"slot": k, "dur": 3, "src": "any", "filter": {"sp": ["tapir"], "pin": ["none"]}, "start": 10.0 + k}
              for k in range(1, 13)]
        match(lr, [mk("t_walk", "real", species=["tapir"], action=["walk"])])
        assert all(s["status"] == "FALLBACK" for s in lr) and lr[-1]["why"] == "last resort", lr
        # 2026-12-10 (chann3_vid1): an intro slot's last resort skips the clips of this week's intros (intro_guard
        # would clear them again) and takes the next clip
        iw = [{"slot": 1, "dur": 3, "src": "any", "filter": {"sp": ["tapir"], "pin": ["none"]}, "start": 10.0, "intro": True}]
        match(iw, [dict(mk("t_old", "real", species=["tapir"], action=["walk"]), intro_week=True),
                   mk("t_new", "real", species=["tapir"], action=["run"])])
        assert iw[0]["status"] == "FALLBACK" and iw[0]["path"] == "t_new", iw
        # no THIẾU after after-gen-vid (user 2026-12-10): every clip is ruled out by the slot's no= -> the shot already
        # on the timeline comes back
        nt = [{"slot": 1, "dur": 3, "src": "any", "filter": {"sp": ["tapir"]}, "start": 10.0},
              {"slot": 2, "dur": 3, "src": "any", "filter": {"sp": ["tapir"], "no": ["tapir"]}, "start": 20.0}]
        match(nt, [mk("t_walk", "real", species=["tapir"], action=["walk"])])
        assert [(s["status"], s.get("path")) for s in nt] == [("OK", "t_walk"), ("FALLBACK", "t_walk")] \
            and nt[1]["tier"] == "reuse", nt
    finally:
        SUB_BROAD, LATE_SUB, LATE_SUB_T = keep
    pn = [{"slot": 1, "dur": 3, "src": "any", "filter": {"sp": ["tapir"], "pin": ["none"]}, "start": 10.0}]
    match(pn, [mk("t_walk", "real", species=["tapir"], action=["walk"])])
    assert pn[0]["status"] == "THIEU", pn  # without --sub-broad it waits for its prompt
    # a strike shot takes a walking animal only as WEAK (never OK); a lunging one is fine
    st = [{"slot": 1, "dur": 3, "src": "any", "need": "[J]", "filter": {"sp": ["jaguar"], "act": ["attack"]}, "start": 400.0}]
    match(st, clips[:2])
    assert st[0]["status"] in ("WEAK", "FALLBACK"), st
    st = [{"slot": 1, "dur": 3, "src": "any", "need": "[J]", "filter": {"sp": ["jaguar"], "act": ["attack"]}, "start": 400.0}]
    match(st, clips[:2] + [mk("j_lunge", "real", species=["jaguar"], action=["run"], shot_size="medium")])
    assert st[0]["path"] == "j_lunge", st
    # ground look: the first shot takes '# LOOK', the next ones follow it; desert never; a line's look= wins
    lc = [mk(p, "real", species=["impala"]) for p in ("i dry grass", "i green reeds", "i green plain", "i desert dune", "i dry plain")]
    ls = [{"slot": n, "dur": 3, "src": "any", "filter": {"sp": ["impala"]}, "start": 100.0 * n} for n in range(3)]
    ls[2]["filter"]["look"] = ["dry"]
    match(ls, lc, look="green")
    assert [x["path"] for x in ls] == ["i green reeds", "i green plain", "i dry grass"], [x["path"] for x in ls]
    # intro highlights (2026-12-13): an animal intro shot takes a later chase shot of its species at 140 %, Story 1's
    # at any distance (no 5 min gap), always other frames than every use of that clip
    hc = [mk(p, "real", species=["impala"], action=[a]) for p, a in (("h_own", "walk"), ("h_run", "run"), ("h_eat", "eat"))]
    sh = lambda n, t, p, a, fit=1.0: {"slot": n, "start": t, "dur": 2.0, "src": "any", "status": "OK", "fit": fit,  # noqa: E731
                                      "intro": t < 90, "filter": {"sp": ["impala"], "act": [a]}, "path": p,
                                      "src_in": 4.0, "src_out": 6.0}
    hs = [sh(1, 0.0, "h_own", "walk"), sh(2, 200.0, "h_run", "run"), sh(3, 400.0, "h_run", "run", 0.7), sh(4, 500.0, "h_eat", "eat")]
    hs[1].update(src_in=0.0, src_out=2.0)
    msg = highlights(hs, hc)
    assert hs[0]["path"] == "h_run" and hs[0]["highlight"] == 2 and hs[0]["speed"] == 1.4, (hs[0], msg)
    assert (hs[0]["src_in"], hs[0]["src_out"]) == (6.0, 8.8) and "speed" not in hs[3], hs[0]  # free of 0-2 and 4-6
    assert "no # STORY lines" in msg, msg
    # Story 1 before a later story, even with a lower fit; one intro picture shot -> no room for another story
    hs = [sh(1, 0.0, "h_own", "walk"), sh(2, 200.0, "h_run", "run", 0.5), sh(3, 400.0, "h_eat", "run")]
    hc[2]["tags"]["action"] = ["run"]
    highlights(hs, hc, stories=[(1, 90.0), (2, 300.0)])
    assert hs[0]["highlight"] == 2 and hs[0]["story"] == 1, hs[0]
    hs = [sh(1, 0.0, "h_own", "walk"), dict(sh(2, 200.0, None, "walk"), status="THIEU"), sh(3, 400.0, "h_eat", "run")]
    msg = highlights(hs, hc, stories=[(1, 90.0), (2, 300.0)])  # Story 1 = impala (its THIẾU line), no footage yet
    assert hs[0]["path"] == "h_own" and not hs[0].get("highlight") and "Story 1: 1/1" in msg, (hs[0], msg)
    # 10 intro picture shots: at most 1 from Story 2+ (ceil(0.9 x 10) = 9 from Story 1)
    bc = [mk(f"b{i}", "real", species=["impala"], action=["run"]) for i in range(4)]
    bs = [dict(sh(i + 1, 8.0 * i, "h_own", "run"), intro=True) for i in range(10)] + \
         [dict(sh(11, 200.0, None, "run"), status="THIEU")] + [sh(12 + i, 400.0 + 10 * i, f"b{i}", "run") for i in range(4)]
    msg = highlights(bs, hc + bc, stories=[(1, 90.0), (2, 300.0)])
    assert sum(s.get("story") not in (None, 1) for s in bs[:10]) == 1 and "Story 1: 9/10" in msg, msg
    # an intro line asking chase / fight never takes calm story frames: no action highlight -> its own pick stays
    ac = [mk("a_run", "real", species=["impala"], action=["run"]), mk("a_walk", "real", species=["impala"], action=["walk"])]
    hs = [sh(1, 0.0, "a_run", "run"), sh(2, 400.0, "a_walk", "walk")]
    highlights(hs, ac)
    assert hs[0]["path"] == "a_run" and not hs[0].get("highlight"), hs[0]
    # no footage of the species: no other animal stands in (2026-10-23), the intro slot stays THIẾU
    rc = [mk("l_imp", "real", species=["impala"], action=["run"]), mk("l_lion", "real", species=["lion"], action=["run"])]
    rs = [{"slot": 1, "start": 30.0, "dur": 2.0, "src": "any", "status": "THIEU", "intro": True, "filter": {"sp": ["red lechwe"]}},
          dict(sh(2, 400.0, "l_lion", "run"), fit=1.0), dict(sh(3, 500.0, "l_imp", "run"), fit=0.7)]
    highlights(rs, rc)
    assert rs[0]["status"] == "THIEU" and "path" not in rs[0], rs[0]
    # action zone (2026-10-28): intro shots HL_HEAD+1 .. -HL_TAIL-1 take library chase footage of the species (a clip
    # <= HL_REUSE times, other frames, >= HL_APART s apart), then tense footage; head / tail shots keep their pick
    zc = [mk("z_walk", "real", species=["impala"], action=["walk"]),
          dict(mk("z_run", "real", species=["impala"], action=["run"], best=[0, 7]), duration=7.0),  # room for 2 shots
          mk("z_tense", "real", species=["impala"], action=["walk"], mood="tense")]
    zsl = [dict(sh(i + 1, 10.0 * i, "z_walk", "walk"), intro=True) for i in range(10)]
    highlights(zsl, zc)
    got = [x["path"] for x in zsl]
    assert got[:HL_HEAD] == ["z_walk"] * HL_HEAD and got[-HL_TAIL:] == ["z_walk"] * HL_TAIL, got
    assert got[HL_HEAD:-HL_TAIL] == ["z_run", "z_run", "z_tense"], got
    assert zsl[HL_HEAD]["src_out"] <= zsl[HL_HEAD + 1]["src_in"], zsl[HL_HEAD:HL_HEAD + 2]  # other frames
    # user 2026-12-14: the intro shows real footage or Story 1's Seedance clip (its frames again), never other AI
    sd = {"abs": "c1v1_seedance1", "source": "ai", "duration": 5.0, "once": True, "gen": [200.0],
          "tags": {"caption": "one-time generated clip c1v1_seedance1"}}
    qc = [mk("q_walk", "real", species=["impala"], action=["walk"]), mk("q_ai", "ai", species=["impala"], action=["run"])]
    qs = [sh(1, 0.0, "q_walk", "run"), sh(3, 300.0, "q_ai", "run")]
    highlights(qs, qc)
    assert qs[0]["path"] == "q_walk" and not qs[0].get("highlight"), qs[0]  # an AI story shot: refused
    qs = [sh(1, 0.0, "q_walk", "run"), dict(sh(2, 200.0, "c1v1_seedance1", "run"), src_in=0.5, src_out=4.5), qs[1]]
    highlights(qs, qc + [sd])
    assert qs[0]["path"] == "c1v1_seedance1" and qs[0]["highlight"] == 2 and qs[0].get("gen"), qs[0]  # gen_swap places it
    global NO_SEEDANCE  # user 2026-12-15: --no-seedance -> a missing-prompt clip of this film serves the intro too
    mp = dict(sd, abs="c1v1_3", tags={"caption": "one-time generated clip c1v1_3"})
    for flag, want in ((False, "q_walk"), (True, "c1v1_3")):
        NO_SEEDANCE, qs = flag, [sh(1, 0.0, "q_walk", "run"), dict(sh(2, 200.0, "c1v1_3", "run"), src_in=0.5, src_out=4.5)]
        highlights(qs, qc + [mp])
        assert qs[0]["path"] == want, (flag, qs[0])
    NO_SEEDANCE = False
    # user 2026-12-14: in the zone Seedance goes first, even over strong real footage; its own story shot 30 s on
    # (REUSE_GAP) does not block it, HL_REUSE does (every intro use counted)
    zs2 = [dict(sh(i + 1, 10.0 * i, "z_walk", "walk"), intro=True) for i in range(10)] + \
          [dict(sh(11, 130.0, "c1v1_seedance1", "run"), src_in=0.0, src_out=5.0)]
    highlights(zs2, zc + [dict(sd, gen=[130.0], tags={"caption": "c1v1_seedance1"})])
    got = [x["path"] for x in zs2[:10]]
    assert got.count("c1v1_seedance1") == HL_REUSE and got[HL_HEAD] == "c1v1_seedance1" and "z_run" in got, got
    # story truth (plan.md T11): "lionesses hiding to watch prey" never takes a resting male lion, even the best caption
    tc_ = [mk("male lion resting in the grass, watching", "real", species=["lion"], action=["rest"], shot_size="medium"),
           mk("maned lion crouches and stalks", "real", species=["lion"], action=["stalk"], shot_size="medium"),
           mk("lion lies low in tall grass", "real", species=["lion"], action=["stalk"], shot_size="wide"),
           mk("lioness crouches low in tall grass", "real", species=["lion"], action=["stalk"], shot_size="close_up")]
    lf = {"sp": ["lion"], "sex": ["female"], "act": ["stalk", "look"], "size": ["medium"]}
    assert [hard(c, lf)[0] for c in tc_] == ["resting", "sex", None, None] and hard(tc_[2], lf)[1] == "sex"
    ts = [{"slot": 1, "line": 1, "dur": 3, "src": "any", "need": "[L]", "filter": lf, "start": 0.0}]
    match(ts, tc_[:3])
    assert ts[0]["path"].startswith("lion lies") and ts[0]["status"] == "WEAK" and ts[0]["why"] == "kiểm tra sex: female", ts[0]
    ts = [{"slot": 1, "line": 1, "dur": 3, "src": "any", "need": "[L]", "filter": lf, "start": 0.0}]
    match(ts, tc_[:2])
    assert ts[0]["status"] == "THIEU" and ts[0]["rej"] == {"resting": 1, "sex": 1}, ts[0]
    # a kill only where the screenplay confirms it (out=kill) or the line is a meal; a near miss never shows one
    kc = mk("lioness catches a wildebeest calf", "real", species=["lion", "wildebeest"], action=["hunt"])
    assert hard(kc, {"sp": ["lion"], "act": ["hunt"]})[0] == "kill" and hard(kc, {"sp": ["lion"], "out": ["kill"]})[0] is None
    assert hard(kc, {"sp": ["none"]})[0] == "species" and hard(mk("calf", "real", species=["wildebeest"]), {"sp": ["wildebeest"], "age": ["young"]}) == (None, "")
    # fallback after 5 min: same species, other action, but never a contradicting one (resting for a chase)
    fl = [{"slot": 1, "line": 1, "dur": 3, "src": "any", "need": "[L]", "filter": {"sp": ["lion"], "act": ["run"], "kw": ["zzz"]}, "start": 400.0}]
    match(fl, tc_[:1])
    assert fl[0]["status"] == "THIEU", fl[0]
    # '# STORY 2 06:30 no=river': story 2's slots refuse river clips, the intro / story 1 do not
    mr = spec_meta("# STORY 1 01:30\n# STORY 2 06:30 no=river,crocodile\n", end=900.0, intro=90.0)
    rv = [{"start": 100.0, "filter": {"sp": ["lion"]}}, {"start": 400.0, "filter": {"sp": ["lion"], "no": ["hyena"]}}]
    story_rules(rv, mr)
    assert "no" not in rv[0]["filter"] and rv[1]["filter"]["no"] == ["hyena", "river", "crocodile"], rv
    # chase inside one sentence: screen direction kept (left -> left beats a better-sized right)
    dc = [mk("a", "real", species=["impala"], action=["run"], shot_size="wide", direction="left"),
          mk("b", "real", species=["impala"], action=["run"], shot_size="medium", direction="right"),
          mk("c", "real", species=["impala"], action=["run"], shot_size="close_up", direction="left")]
    ds = [{"slot": n, "line": 1, "dur": 2, "src": "any", "need": "[I]", "start": 0.0,
           "filter": {"sp": ["impala"], "act": ["run"], "size": z}} for n, z in ((1, ["wide"]), (2, ["medium", "close_up"]))]
    match(ds, dc)
    assert [x["path"] for x in ds] == ["a", "c"], [x["path"] for x in ds]
    # vision fields (tag-source 2026-10-23): outcome beats the caption; hide / chase / catch match old 'stalk' / 'hunt'
    assert hard(mk("lion catches nothing", "real", species=["lion"], action=["chase"], outcome="miss"), {"sp": ["lion"]})[0] is None
    assert hard(mk("lion runs", "real", species=["lion"], action=["chase"], outcome="catch"), {"sp": ["lion"]})[0] == "kill"
    assert hard(mk("lion lies", "real", species=["lion"], action=["rest"]), {"sp": ["lion"], "act": ["hide"]})[0] == "resting"
    assert fit(mk("x", "real", species=["lion"], action=["hunt"]), {"sp": ["lion"], "act": ["chase"]}, None) == 1.0
    assert fit(mk("x", "real", species=["lion"], action=["hide"]), {"sp": ["lion"], "act": ["stalk"]}, None) == 1.0
    # phase: the in-point goes where the asked action is (frames 3-4 run of a 20 s clip -> around 15.5 s)
    pc = dict(mk("p", "real", species=["impala"], action=["walk", "run"], phase=["walk", "walk", "run", "run"]), duration=20.0)
    pc["tags"]["best"] = [0, 20]
    ps = {"slot": 1, "dur": 3, "src": "any", "start": 0.0, "filter": {"sp": ["impala"], "act": ["run"]}}
    assert window(pc, ps, ()) == 14.0 and window(pc, dict(ps, filter={"sp": ["impala"]}), ()) == 8.5
    # ledger clip: banned before 15:00, usable after
    assert window(dict(pc, recent=True), ps, ()) is None and window(dict(pc, recent=True), dict(ps, start=BAN_UNTIL), ()) == 14.0
    # '9x3 same': three consecutive parts of one long clip, cut where they meet; no long clip -> separate picks
    cs = build([0.0], 9.0, {1: [("*x3 same", "[I] chạy", "any", {"sp": ["impala"], "act": ["run"]}, [])]})
    assert len(cs) == 3 and len({x["chain"] for x in cs}) == 1
    match(cs, [pc, mk("short", "real", species=["impala"], action=["run"], shot_size="wide")])
    assert [x["path"] for x in cs] == ["p"] * 3 and all(abs(a["src_out"] - b["src_in"]) < 0.02 for a, b in zip(cs, cs[1:])), cs
    cs = build([0.0], 9.0, {1: [("*x3 same", "[I] chạy", "any", {"sp": ["impala"], "act": ["run"]}, [])]})
    match(cs, [mk(n, "real", species=["impala"], action=["run"]) for n in "abc"])  # 10 s clips hold the 9 s chain
    assert len({x["path"] for x in cs}) == 1, [x["path"] for x in cs]
    cs = build([0.0], 24.0, {1: [("*x3 same", "[I] chạy", "any", {"sp": ["impala"], "act": ["run"]}, [])]})
    match(cs, [mk(n, "real", species=["impala"], action=["run"]) for n in "abc"])  # 24 s > any clip: one by one
    assert len({x.get("path") for x in cs}) == 3, [x.get("path") for x in cs]
    # epic intro (user 2026-12-20): animal shots over 6 s cut into 1.5-6 s pieces on hits / bars; scenery and audio cues stay
    sp_ = [{"slot": 1, "start": 0.0, "dur": 14.0, "intro": True, "src": "any", "filter": {"sp": ["impala"]}, "audio": ["cue"]},
           {"slot": 2, "start": 14.0, "dur": 7.0, "intro": True, "src": "real", "filter": {"sp": ["none"]}, "audio": []}]
    assert split_intro(sp_, {"conf": 0.5, "events": [{"t": 3.0, "level": 4}], "bars": [8.0], "beats": []}, 0.0) == 2
    assert [(x["start"], x["dur"]) for x in sp_] == [(0.0, 3.0), (3.0, 5.0), (8.0, 6.0), (14.0, 7.0)], sp_
    assert [x["slot"] for x in sp_] == [1, 2, 3, 4] and sp_[0]["audio"] == ["cue"] and sp_[1]["audio"] == []
    # intro outro: music ends at 72 s -> landscape 68-72 fading out, story 1's landscape pulled back to 72, fading in
    io = [{"slot": 1, "line": 1, "start": 0.0, "dur": 40.0, "intro": True, "audio": []},
          {"slot": 2, "line": 2, "start": 40.0, "dur": 30.0, "intro": True, "audio": []},
          {"slot": 3, "line": 3, "start": 70.0, "dur": 10.0, "intro": True, "audio": [{"track": 3}, {"track": 7, "kw": ["off"]}]},
          {"slot": 4, "line": 4, "start": 80.0, "dur": 4.0, "intro": False, "audio": ["A7"], "filter": {"sp": ["none"]}}]
    intro_outro(io, 72.0)
    assert [(x["start"], x["dur"]) for x in io] == [(0.0, 40.0), (40.0, 28.0), (68.0, 4.0), (72.6, 11.4)], io
    assert io[2]["fade_out"] == FADE_OUT and io[2]["audio"] == [{"track": 3}] and io[3]["fade_in"] == FADE_IN and io[3]["slot"] == 4
    # story 1 not on a landscape: an early music end never cuts the intro, it runs to story 1 (no black gap)
    io = [{"slot": 1, "line": 1, "start": 0.0, "dur": 80.0, "intro": True, "audio": []},
          {"slot": 2, "line": 2, "start": 80.0, "dur": 4.0, "intro": False, "audio": [], "filter": {"sp": ["hyena"]}}]
    intro_outro(io, 32.0)
    assert [(x["start"], x["dur"]) for x in io] == [(0.0, 76.0), (76.0, 4.0), (80.6, 3.4)] and "fade_in" not in io[2], io
    # after 5 min a THIẾU jaguar shot may take a neutral side shot; before 5 min it stays THIẾU
    clips2 = clips + [mk("moss", "real", species=[], count="none", shot_size="wide", subject="landscape")]
    late = [{"slot": 1, "dur": 3, "src": "any", "need": "[T]", "filter": {"sp": ["tapir"], "size": ["wide"]}, "start": 400.0},
            {"slot": 2, "dur": 3, "src": "any", "need": "[T]", "filter": {"sp": ["tapir"], "size": ["wide"]}, "start": 10.0}]
    big = [{"slot": 9, "dur": 9, "src": "any", "need": "[J] jaguar", "filter": {"pin": [p]}, "start": 500.0}
           for p in ("j_wide", "j_close")]  # character time after the intro so the 30% budget covers 3 s
    match(late + big, clips2)
    assert late[0]["status"] == "FALLBACK" and late[1]["status"] == "THIEU"
    # side fallback refused when the budget is spent (no character slot) or it would make a run of 3
    late = [{"slot": 1, "dur": 3, "src": "any", "need": "[T]", "filter": {"sp": ["tapir"]}, "start": 400.0}]
    match(late, clips2)
    assert late[0]["status"] == "THIEU"
    clips3 = clips2 + [mk("fern", "real", species=[], count="none", subject="landscape")]
    nb = lambda: [{"slot": 2, "dur": 2, "src": "any", "filter": {"sp": ["none"], "pin": [p]}, "start": 403.0}
                  for p in ("forest", "fern")]
    late = [{"slot": 1, "dur": 3, "src": "any", "need": "[T]", "filter": {"sp": ["tapir"]}, "start": 400.0}] + nb()
    match(late + [dict(x) for x in big], clips3)
    assert late[0]["status"] == "THIEU" and late[1]["status"] == "OK"
    late = [{"slot": 1, "dur": 3, "src": "any", "need": "[T]", "filter": {"sp": ["tapir"]}, "start": 400.0}] + nb()[:1]
    match(late + [dict(x) for x in big], clips3)
    assert late[0]["status"] == "FALLBACK"  # a run of 2 is fine
    late = [{"slot": 1, "dur": 3, "src": "any", "need": "[T]", "filter": {"sp": ["tapir"]}, "start": 400.0, "vo": True}]
    match(late + nb()[:1] + [dict(x) for x in big], clips3)
    assert late[0]["status"] == "THIEU"  # no scenery cutaway while the narrator talks about the tapir
    # spec check after the intro: side share, runs of 3 (rare), runs of 4 never; the intro is free
    sd = lambda n, need="": {"line": n, "dur": 2, "src": "any", "need": need, "filter": {}, "start": 200.0}
    ch = lambda k: [sd(9, "[J]") for _ in range(k)]
    for bad in ([sd(1), sd(1), sd(2, "[J]")],                     # 67% side
                [sd(1)] * 4 + ch(20),                              # run of 4
                [sd(1)] * 3 + ch(8) + [sd(2)] * 3 + ch(8)):        # two runs of 3 in < 5 min
        try:
            check_side(bad); raise SystemExit("side check passed a bad spec")
        except AssertionError:
            pass
    assert check_side([sd(1)] * 3 + ch(9)) == 0.25
    assert check_side([dict(sd(1), intro=True)] * 6 + ch(3)) == 0.0  # intro: anything goes
    one = {1: [("*", "a", "any", {}, [])], 2: [("5", "b", "any", {}, []), ("*", "c", "any", {}, [])]}
    assert intro == 25 and [x["intro"] for x in build([0.0, 20.0], 30.0, one, intro)] == [True, True, False]
    assert same_project("c2_africa1", "africa_1") and same_project("Amazon_2", "amazon_2") and not same_project("c2_africa2", "africa_1")
    assert same_project("vid_021126", "africa_021126_1") and same_project("vid_031126_1", "africa_031126_1")  # day
    assert not same_project("vid_031126_1", "africa_041126_1__Chann_1")  # projects (user 2026-11-02): date must match
    sq = build([0.0], 20.0, {1: [("8x3", "a", "any", {}, [{"track": 6, "kw": ["x"]}]), ("*x4", "b", "any", {}, [])]})
    assert len(sq) == 7 and abs(sum(x["dur"] for x in sq) - 20) < 0.05 and [bool(x["audio"]) for x in sq[:3]] == [1, 0, 0]
    assert len({x["dur"] for x in sq[3:]}) == 4  # uneven parts
    parse_spec("# INTRO 1:30\n")  # long cold open allowed (legacy 0:15-0:30 default stays)
    for bad in ("# INTRO 0:10\n", "# INTRO 2:30\n"):
        try:
            parse_spec(bad); raise SystemExit(f"{bad.strip()} accepted")
        except AssertionError:
            pass
    # long intro (> 30 s): scenery may not take it over
    ib = lambda k, need: [dict(sd(1, need), intro=True, dur=10) for _ in range(k)]
    check_side(ib(4, "[J]") + ib(2, ""))
    try:
        check_side(ib(1, "[J]") + ib(5, "")); raise SystemExit("scenery-only long intro passed")
    except AssertionError:
        pass
    # headers: OPENING / BIOME / STORY ranges / TURN
    assert "ledger" not in spec_meta("# LEDGER off\n")  # old header (africa_061126_2): ignored, the ledger always holds
    assert hard({"tags": {"species": ["lion"], "caption": "a mountain lion walks"}}, {"sp": ["lion"]})[0] == "species"
    mt = spec_meta("# OPENING action\n# BIOME savanna\n# FAST_UNTIL 16:38\n# STORY 1 01:30\n# STORY 2 08:42\n# STORY 3 16:38\n"
                   "## 1\n# TURN\n* | a | any | | \n", end=1800.0, intro=90.0)
    assert mt["opening"] == "action" and mt["biome"] == "savanna" and mt["fast"] == 998 and \
        [t for _, t in mt["stories"]] == [90, 522, 998] and mt["turns"] == {1}
    assert spec_meta("## 1\n* | a | any | | \n")["opening"] == "landscape"  # old spec: unchanged
    for bad in ("# OPENING zoom\n", "# BIOME tundra\n", "# STORY 1 05:00\n# STORY 2 04:00\n", "# STORY 1 00:30\n"):
        try:
            spec_meta(bad, end=1800.0, intro=90.0); raise SystemExit(f"spec_meta accepted {bad!r}")
        except AssertionError:
            pass
    # review 2026-12-15: '# INTRO' is written to 0.01 s (story.py clock): a sentence at 16.066 s under 'INTRO 00:16.07'
    # starts the story, not the intro
    bl = {k: [("*", "x", "real", {"sp": ["none"]}, [])] for k in (1, 2, 3)}
    assert [s["intro"] for s in build([4.0, 8.0, 16.066], 30.0, bl, intro=16.07)] == [True, True, True, False]
    # rhythm: only absurd lengths are errors; a long hold, a flash and a flat run are warnings; no quota
    # user 2026-12-20, every film: body 3-12 s (error < 2 / > 15), intro 1.5-6 s (error < 1 / > 8)
    rs = lambda *d, intro=False: [{"line": k, "dur": x, "src": "any", "lim": shot_lim(intro)} for k, x in enumerate(d)]  # noqa: E731
    for bad in (rs(1.5, 8.0, 6.0), rs(8.0, 16.0, 6.0), rs(0.8, 2.5, 4.0, intro=True), rs(1.5, 9.0, 2.0, intro=True)):
        try:
            check_rhythm(bad); raise SystemExit(f"rhythm check passed {bad}")
        except AssertionError:
            pass
    assert check_rhythm(rs(11.0, 5.0, 8.5, 4.2))[2] == [] and check_rhythm(rs(1.6, 2.4, 4.2, 1.8, intro=True))[2] == []
    assert len(w := check_rhythm(rs(2.5, 9.0, 6.0, 13.0))[2]) == 1 and "3.0-12.0" in w[0], w  # outside 3-12 s: warning
    w = check_rhythm(rs(2.5, 2.6, 2.4, 2.5, 1.2, 7.0, intro=True))[2]
    assert len(w) == 2  # outside 1.5-6 s + metronome
    assert check_rhythm(rs(3.0, 3.1, 4.5, 3.0))[0] == 0.0  # no quota: a slow chapter passes
    # opening: landscape wide/aerial, >= 4 s, longer than the other intro shots; a GFX title before it is fine
    op = lambda d, sp="none", size="wide", src="real": {"line": 1, "dur": d, "src": src, "intro": True,
                                                       "filter": {"sp": [sp], "size": [size]}}
    # opening action: first shot an animal event, a wide/medium animal shot by 20 s
    ac = lambda start, sp, size, act=None: {"line": 1, "dur": 3, "src": "real", "start": start,
                                           "filter": dict({"sp": [sp], "size": [size]}, **({"act": [act]} if act else {}))}
    check_opening([ac(0, "lion", "medium", "attack"), ac(3, "buffalo", "wide")], "action")
    for bad in ([ac(0, "lion", "medium", "attack"), ac(3, "buffalo", "wide")][::-1],         # first shot has no action
                [ac(0, "lion", "medium", "attack"), ac(3, "buffalo", "close_up")],            # nothing places who/where
                [ac(0, "lion", "medium", "attack"), ac(25, "buffalo", "wide")],               # too late
                [ac(0, "none", "wide", "run"), ac(3, "buffalo", "wide")]):                    # landscape is no event
        try:
            check_opening(bad, "action"); raise SystemExit(f"action opening passed {bad}")
        except AssertionError:
            pass
    check_opening([op(3, src="GFX"), op(3.5, size="aerial"), op(2.5), op(2, "jaguar")])
    for bad in ([op(3.5, "jaguar"), op(2)], [op(3.5, size="close_up"), op(2)], [op(2.5), op(2)], [op(5), op(2)],
                [op(3.5), op(3.5)]):
        try:
            check_opening(bad); raise SystemExit(f"opening check passed {bad}")
        except AssertionError:
            pass
    # no= rejects a clip that also shows the excluded species
    mixed = [mk("cb_j", "ai", species=["capybara", "jaguar"])]
    nj = [{"slot": 1, "dur": 3, "src": "any", "filter": {"sp": ["capybara"], "no": ["jaguar"]}, "start": 0.0}]
    match(nj, mixed)
    assert nj[0]["status"] == "THIEU"
    # body THIẾU (after story 1, open_ok False) always takes the substitute tiers; 0:00 -> story 2 stays
    # THIẾU (story 1: prompts; the intro: real footage); slots without open_ok (benchmarks, old tests) keep the flag-only behaviour
    assert subbed({"open_ok": False, "start": 10.0}) and subbed({"open_ok": False, "start": 10.0}, True)
    assert subbed({"open_ok": True, "wait": False, "start": 10.0}) and not subbed({"open_ok": True, "wait": True, "start": 10.0})
    assert not subbed({"open_ok": True, "start": 10.0}, True) and not subbed({"start": 10.0}, True)
    iw = [{"slot": 1, "intro": True, "status": "WEAK", "path": "p1", "source": "ai", "alts": [["p2", "real"]]},
          {"slot": 2, "intro": True, "status": "WEAK", "opener": True, "path": "p0"}, {"slot": 3, "status": "WEAK", "path": "p3"}]
    assert intro_weak(iw) == "intro WEAK -> THIẾU: 1" and iw[0]["status"] == "THIEU" and "path" not in iw[0]
    assert iw[0]["alts"][0] == ["p1", "ai"] and iw[1]["status"] == iw[2]["status"] == "WEAK"
    # whole words (2026-11-05): no=male_lion keeps "female lion"; 'snow' still catches 'snowy'; 'car' never 'carcass'
    assert not has_word("a female lion stalks", ["male lion"]) and has_word("two male lions spar", ["male lion"])
    assert has_word("snowy ridge", BIOME_NO) and not has_word("camera zooms on a lion", BIOME_NO)
    # frozen biomes (user 2026-11-14): snow passes; a mountain film refuses sea / polar, a polar film keeps them
    bm = lambda cap, sp=(): {"tags": {"species": list(sp), "caption": cap, "count": "none" if not sp else "one"}}  # noqa: E731
    mtn = "# REGION frozen\n# BIOME savanna\n# BIBLE 1 01:34-13:30 high cliff face, ledges, scree, one ridge - [SL] ONE snow leopard\n"
    assert set_biome("frozen", spec_meta(mtn), mtn) == "mountain"
    assert hard(bm("snowy ridge at dawn"), {"sp": ["none"]})[0] is None
    assert hard(bm("towering icebergs stuck in a frozen polar ocean"), {"sp": ["none"]})[0] == "biome"
    assert hard(bm("sea of clouds below snowy peaks"), {"sp": ["none"]})[0] is None
    assert hard(bm("sun sets over a sea of glowing orange clouds around peaks"), {"sp": ["none"]})[0] is None
    assert hard(bm("frozen lake with tiny snowmobiles under a snowy mountain"), {"sp": ["none"]})[0] == "biome"
    assert hard(bm("mountain goat kid grazing on rocky tundra", ["mountain goat"]), {"sp": ["mountain goat"]})[0] is None
    assert hard(bm("flat tundra plain in fog"), {"sp": ["none"]})[0] == "biome"
    assert hard({**bm("low aerial over a frozen snowy shore"), "abs": r"Z:\x\arctic-circle-endless-glaciers.mp4"},
                {"sp": ["none"]})[0] == "biome"
    assert hard(bm("penguins on rock", ["penguin"]), {"sp": ["ibex"]}, own=False)[0] == "biome"
    pol = "# REGION frozen\n# BIBLE 1 01:30-13:30 floe with a haul-out of walruses, pack ice - [PB] one polar bear\n"
    assert set_biome("frozen", spec_meta(pol), pol) == "polar"
    assert hard(bm("towering icebergs stuck in a frozen polar ocean"), {"sp": ["none"]})[0] is None
    assert set_biome("africa", spec_meta("# BIOME savanna\n"), "") == "savanna" and has_word("snowy ridge", FILM["no"])
    zc = dict(bm("a cheetah walks", ["cheetah"]), abs="x/graceful-cheetah-at-the-zoo.mp4")
    assert hard(zc, {"sp": ["cheetah"]})[0] == "biome" and hard(bm("a cheetah walks", ["cheetah"]), {"sp": ["cheetah"]})[0] is None
    # frozen A6 (user 2026-11-15): 100 % wind (strong / light, evened out), birds only at a story's first / last
    # FROZEN_EDGE s on a calm daylight shot, one per edge; intro (before STORY 1) and mid-story: wind
    fa = [{"start": t, "need": nd, "filter": fl, "audio": [{"track": 6, "kw": ["footsteps", "grass"]}]} for t, nd, fl in
          [(50, "Ibex gặm cỏ", {"act": ["eat"]}), (100, "Ibex gặm cỏ", {"act": ["eat"]}), (110, "Ibex đi", {"act": ["walk"]}),
           (200, "Ibex nằm", {}), (300, "Báo lao tới", {"act": ["chase"]}), (310, "Bão tuyết", {}),
           (320, "Gió rít trên đỉnh", {}), (380, "Thung lũng yên", {})]]
    kws = lambda: [x["audio"][0]["kw"][0] for x in fa]  # noqa: E731
    n = frozen_a6(fa, [(1, 90), (2, 250)], 400)
    assert kws() == ["wind", "bird", "wind", "wind", "wind", "wind", "wind", "bird"], kws()
    assert n["bird"] == 2 and fa[5]["audio"][0]["prefer"] == WIND_PREFER["strong"]
    assert fa[0]["audio"][0]["prefer"] == WIND_PREFER["light"] and "bird" in fa[0]["audio"][0]["pool_no"]
    assert not has_word("vultures on a carcass", SCENERY_NO) and has_word("a safari jeep on a dirt road", SCENERY_NO)
    # one long clip: <= REUSE_MAX slots >= REUSE_GAP apart; other parts first, then the same frames, no frame more
    # than SAME_MAX times and those repeats >= SAME_GAP apart; real beats a better AI clip
    long_ = [dict(mk("river", "real", species=[], count="none", shot_size="wide"), duration=30.0)]
    long_[0]["tags"]["best"] = [0, 30]
    rv = [{"slot": k, "dur": 8, "src": "any", "filter": {"sp": ["none"]}, "start": t} for k, t in enumerate(range(0, 1500, 100))]
    rv.insert(1, {"slot": 99, "dur": 8, "src": "any", "filter": {"sp": ["none"]}, "start": 50.0})
    match(rv, long_)
    got = [x for x in rv if "path" in x]
    assert len(got) == REUSE_MAX and rv[1]["status"] == "THIEU", [x["status"] for x in rv]  # 50 s: too close
    assert all(b["start"] - a["start"] >= REUSE_GAP for a, b in zip(got, got[1:]))
    assert any(x["same"] for x in got) and max(sum(x["src_in"] <= t < x["src_out"] for x in got) for t in range(30)) <= SAME_MAX
    assert all(abs(a["start"] - b["start"]) >= SAME_GAP for a in got for b in got
               if a is not b and a["src_in"] < b["src_out"] and b["src_in"] < a["src_out"])
    ra = [mk("ai_best", "ai", species=["jaguar"], action=["walk"], shot_size="wide"),   # fit 1.0
          mk("real_ok", "real", species=["jaguar"], action=["walk"], shot_size="medium"),  # fit 0.8
          mk("real_weak", "real", species=["jaguar"], action=["sleep"], shot_size="medium")]  # fit 0.2
    one = lambda: [{"slot": 1, "dur": 3, "src": "any", "filter": {"sp": ["jaguar"], "act": ["walk"], "size": ["wide"]},
                    "start": 0.0}]
    o = one(); match(o, ra)
    assert o[0]["path"] == "real_ok" and o[0]["status"] == "OK", o[0]
    o = one(); match(o, [ra[0], ra[2]])
    assert o[0]["path"] == "ai_best"  # real footage only weak -> AI (budget off in these tests)
    g = globals()
    g["AI_MAX"] = VT_AI_MAX["footage_ai"]
    assert type_ai_max("f_africa_121126_1") == 0 and type_ai_max("amazon_101126_1") == g["AI_MAX"] == 0.20
    o = one(); match(o, [ra[0], ra[2]])
    assert o[0].get("source") != "ai", o[0]  # 3 s > 20 % of a 3 s film: the AI budget refuses it
    o = one(); match(o, [ra[0], ra[2]], ai_max=0)  # f_ footage film: no AI at all
    assert o[0].get("source") != "ai", o[0]
    # AI budget: 5 x 2 s, cap 20 % = 2 s -> the first slot AI, the others real
    o = [dict(one()[0], slot=k, dur=2, start=t) for k, t in enumerate((0.0, 100.0, 200.0, 300.0, 400.0), 1)]
    match(o, [ra[0], ra[2]])
    assert [x.get("source") for x in o][:1] == ["ai"] and "ai" not in [x.get("source") for x in o[1:]], o
    assert abs(ai_share(o) - 1 / 5) < 0.01
    g["AI_MAX"] = 1.0
    o = [dict(one()[0], open_ok=False)]; match(o, [ra[0], ra[2]])  # after story 1: no AI, budget or not
    assert o[0].get("source") != "ai", o[0]
    # fa_ Muse (user 2026-12-17 / 20): <= 42 THIẾU slots of 3-8 s (vtypes.MUSE) of story 1 under the narrator, one per sentence first, the
    # `ai` line before all; never the first shot, the intro, a short / silent slot; the rest is filled with footage
    ms = lambda k, t, d=7.0, ln=None, **kw: {"slot": k, "start": t, "dur": d, "line": ln or k, "src": "any", "need": "[L] x",  # noqa: E731
                                             "status": "THIEU", "filter": {"sp": ["lion"]}, "open_ok": True, "wait": False, "vo": True, **kw}
    md = [ms(1, 0.0, intro=True), ms(2, 10.0), ms(3, 20.0, 2.5), ms(4, 30.0, vo=False), ms(5, 40.0, 12.5), ms(6, 60.0, open_ok=False)]
    assert muse_story1(md, 999).startswith("muse story 1: 0/42") and not any(s.get("muse") for s in md), md
    md = [ms(1, 0.0)] + [ms(k, 10.0 * k, ln=k // 2) for k in range(2, 72)]  # 35 sentences of 2 shots
    md[60]["key"] = True
    msg = muse_story1(md, 999)
    got = [s for s in md if s.get("muse")]
    assert len(got) == 42 and md[60] in got and len({s["line"] for s in got}) == 35 and all(s["wait"] for s in got), msg
    assert "28 more such slots -> footage" in msg and "under the quota" not in msg and not md[0].get("muse"), msg
    md = [ms(1, 0.0)] + [ms(k, 10.0 * k) for k in range(2, 42)]
    assert "AI cap leaves 21 s" in (msg := muse_story1(md, 21)) and sum(bool(s.get("muse")) for s in md) == 3, msg
    md = [ms(1, 0.0), ms(2, 10.0, gen=True, status="OK")] + [ms(k, 10.0 * k) for k in range(3, 52)]
    muse_story1(md, 999)
    assert sum(bool(s.get("muse")) for s in md) == 41  # a clip already made counts
    md = [ms(1, 0.0), ms(2, 10.0, status="WEAK", path="p"), ms(3, 20.0, wait=False)]  # WEAK: THIẾU first, its pick stays
    muse_story1(md, 999)
    assert md[1]["muse"] and not md[1]["wait"] and md[2]["wait"] and md[1]["path"] == "p", md
    # match(): the lion clip shows another action, so the strict match leaves both slots THIẾU: the 7 s one waits for
    # Muse past the substitute tiers, the 3 s one takes the footage at once; its clip then stays on its own slot only
    lion = dict(ra[2], duration=90.0, tags=dict(ra[2]["tags"], species=["lion"], action=["walk"], best=[0, 90.0]))
    film = lambda: [ms(k, t, d, filter={"sp": ["lion"], "act": ["fight"]}) for k, t, d in  # noqa: E731
                    ((1, 300.0, 2.5), (2, 400.0, 7.0), (3, 500.0, 2.5))]
    keep, g["SEEDANCE_S"] = SEEDANCE_S, 0
    md = film(); match(md, [lion], muse=True)
    assert [s["status"] for s in md] == ["FALLBACK", "THIEU", "FALLBACK"] and md[1]["muse"] and "path" not in md[1], md
    md = film(); match(md, [lion])
    assert md[1]["status"] == "FALLBACK", md[1]  # without muse_story1 the substitute would have taken it
    mg = {"abs": "c1v1_1.mp4", "id": "shots/c1v1_1.mp4", "source": "ai", "duration": 8.0, "once": True, "gen": [400.0], "tags": {"caption": "x"}}
    md = film(); match(md, [mg], muse=True)
    assert [s.get("path") for s in md] == [None, "c1v1_1.mp4", None] and not any(s.get("muse") for s in md), md
    # user 2026-12-20: fa_ intro >= 90 % AI: Seedance while the 66 s last (5 s shot -> 6 s clip: 11), the rest Muse
    ia = [ms(k, 5.0 * k, 5.0, intro=True, status="OK" if k % 2 else "THIEU") for k in range(20)]
    msg = intro_ai(ia, "x")
    assert sum(bool(s.get("seedance")) for s in ia) == 11 and sum(bool(s.get("muse")) for s in ia) == 7, msg
    assert all(s.get("seedance") for s in ia if s["status"] == "THIEU") and "AI 18/20" in msg, msg
    ia = [ms(k, 5.0 * k, 5.0, intro=True, status="OK" if k % 2 else "THIEU") for k in range(20)]  # the 7 come out of the 42
    s1 = [ms(100 + k, 200.0 + 8 * k, status="WEAK" if k < 38 else "THIEU", muse=42 - k, wait=k >= 38) for k in range(42)]
    msg = intro_ai(ia + s1, "x")
    assert [s["slot"] for s in s1 if not s["muse"]] == [100, 101, 102, 103, 104, 105, 106] and "Muse 42/42" in msg, msg
    assert "THIẾU left empty" not in msg and all(s["wait"] for s in s1[38:]), msg
    ia = [ms(k, 5.0 * k, 5.0, intro=True, status="OK") for k in range(5)]
    assert "AI 5/5" in intro_ai(ia, "x") and not any(s.get("muse") for s in ia)  # ceil(4.5) = 5, Seedance covers it
    # user 2026-12-20: the intro's Seedance clip also fills a story 1 THIẾU slot of its group (a Muse clip never does)
    sd = dict(mg, abs="c1v1_seedance1.mp4", id="shots/c1v1_seedance1.mp4", duration=9.0, gen=[10.0])
    md = [ms(1, 10.0, 4.0, intro=True, seedance={"id": "c1v1_seedance1", "clip": 5}, filter={"sp": ["lion"], "act": ["fight"]})] + film()
    match(md, [sd], muse=True)
    assert md[0]["path"] == "c1v1_seedance1.mp4" and md[2]["path"] == "c1v1_seedance1.mp4" and "gen reuse" in md[2]["why"], md
    g["SEEDANCE_S"] = keep
    # opening ledger (user 2026-11-06): a clip of the last 9 openings, never before 30:00, penalised after
    assert window(dict(pc, open15=True), dict(ps, start=OPEN15_UNTIL - 1), ()) is None
    assert window(dict(pc, open15=True), dict(ps, start=OPEN15_UNTIL), ()) is not None
    # user 2026-11-09: real ledger clips allowed from story 2 (soft_from), <= SOFT_MAX slots; AI keeps the ban
    sc = dict(pc, recent=True, open15=True, soft=True, soft_from=810.0)
    assert window(sc, dict(ps, start=809.0), ()) is None and window(sc, dict(ps, start=810.0), ()) is not None
    assert window(sc, dict(ps, start=5000.0), [(1000.0, 0.0, 1.0), (3000.0, 2.0, 3.0)]) is None
    assert window(dict(pc, recent=True), dict(ps, start=810.0), ()) is None  # not soft (AI): banned to BAN_UNTIL
    # intro week (user 2026-11-09): never in an intro slot, even from "4. AI_roll"; fine outside the intro
    assert window(dict(pc, intro_week=True, open=True), dict(ps, intro=True), ()) is None
    assert window(dict(pc, intro_week=True), dict(ps, intro=False), ()) is not None
    ig = [{"intro": True, "id": "x", "path": "p", "status": "OK", "start": 1.0},
          {"intro": False, "id": "x", "path": "p", "status": "OK", "start": 200.0},
          {"intro": True, "id": "shots/c1v1_1.mp4", "path": "g", "gen": True, "status": "OK", "start": 2.0}]
    assert intro_guard(ig, {"x", "shots/c1v1_1.mp4"}).startswith("intro week guard: 1") and ig[0]["status"] == "THIEU" \
        and "path" not in ig[0] and ig[1]["path"] == "p" and ig[2]["path"] == "g", ig  # one-time shots/ clip: never banned
    assert ledger.lib_ids([{"id": "a", "start": 1.0}, {"id": "shots/c1v1_1.mp4", "start": 1.0}, {"start": 1.0}]) == {"a"}
    assert old_pen({"open15": True}) == OPEN15_PEN and old_pen({"recent": True, "open15": True}) == OLD_PEN + OPEN15_PEN
    # a part already on timeline Open counts toward REUSE_MAX and is never shown again
    rv = [{"slot": k, "dur": 4, "src": "any", "filter": {"sp": ["none"]}, "start": t} for k, t in enumerate(range(0, 1200, 100))]
    match(rv, long_, taken={"river": [(13.0, 17.0)]})
    assert sum("path" in x for x in rv) == REUSE_MAX - 1, [x["status"] for x in rv]
    assert all(x["src_out"] <= 13.0 or x["src_in"] >= 17.0 for x in rv if "path" in x), rv
    # vary: 30 fps real calm shot -> 80 %, a strike stays 100 %, 60 fps slow motion only on a calm hold, reuse -> zoom
    vc = {"abs": "v30", "source": "real", "fps": 30.0, "width": 3840, "duration": 20.0, "tags": {"shot_size": "wide"}}
    v60 = dict(vc, abs="v60", fps=60.0)
    vs = [{"slot": 2, "path": "v30", "status": "OK", "dur": 3.0, "start": 10.0, "src_in": 1.0, "filter": {"act": ["walk"]}},
          {"slot": 3, "path": "v30", "status": "OK", "dur": 3.0, "start": 200.0, "src_in": 5.0, "filter": {"act": ["run"]}, "reuse": 2},
          {"slot": 4, "path": "v60", "status": "OK", "dur": 4.0, "start": 300.0, "src_in": 1.0, "filter": {"act": ["rest"]}},
          {"slot": 5, "path": "v60", "status": "OK", "dur": 4.0, "start": 310.0, "src_in": 8.0, "filter": {"act": ["rest"]}}]
    vary(vs, [vc, v60])
    assert vs[0]["speed"] == 0.8 and vs[0]["src_out"] == 3.4 and "speed" not in vs[1] and vs[1]["zoom"] == 1.2
    assert vs[2]["speed"] == 0.4 and "speed" not in vs[3]  # one slow motion per SLOW_EVERY s
    # YOLO window: cut only where the subject is in frame; an unreliable measurement (seen < YOLO_SEEN) is ignored
    yc = dict(mk("yj", "real", species=["jaguar"]), yolo={"in": [2.0, 6.0], "seen": 0.8})
    assert usable(yc) == (2.0, 6.0) and usable(dict(yc, yolo={"in": [2.0, 6.0], "seen": 0.1})) == (0, 10)
    # every bad spec line is reported in one run
    try:
        parse_spec("## 1\n* | a | stock | | \n2 | b | real | foo=1 | \n"); raise SystemExit("bad spec accepted")
    except AssertionError as e:
        assert "line 2" in str(e) and "line 3" in str(e), e
    # music: the track that lasts until the next cue wins over a short one
    lib = [{"abs": p, "words": "tense music", "category": "tense_music", "duration": d} for p, d in (("m30", 30), ("m95", 95))]
    sl = [{"start": 0, "audio": [{"track": 7, "kw": ["tense"]}]}, {"start": 90, "audio": [{"track": 7, "kw": ["off"]}]}]
    match_audio(sl, lib, 200)
    assert sl[0]["audio"][0]["path"] == "m95" and sl[0]["audio"][0]["span"] == 90
    # birds bed: other bird recordings (one per name) to rotate + a non-bird bed between them (user 2026-10-27)
    lib = [{"abs": p, "words": w, "category": "ambience_sound", "duration": 60} for p, w in
           (("forest-bird-1.mp3", "forest bird wind"), ("forest-bird-2.mp3", "forest bird wind"),
            ("morning-birds.mp3", "morning birds"), ("wind-grass.mp3", "wind grass"))]
    sl = [{"start": 0, "audio": [{"track": 3, "kw": ["wind", "birds"]}]}]
    match_audio(sl, lib, 200)
    e = sl[0]["audio"][0]
    assert [b[0] for b in e["birds"]] == ["forest-bird-1.mp3", "morning-birds.mp3"] and e["rest"][0] == "wind-grass.mp3", e
    # SFX: no substitute - fly wings never on an eagle, every keyword must hit, a missing sound stays THIẾU
    lib = [{"abs": p, "words": w, "category": "Nature_sound", "duration": 2} for p, w in
           (("fly", "insects house fly wings"), ("flap", "shared wings flap"), ("hoof", "shared footsteps hoof run"))]
    sl = [{"start": 0, "filter": {"sp": ["harpy eagle"]}, "audio": [{"track": 8, "kw": ["wings"]}]},
          {"start": 5, "filter": {"sp": ["jaguar"]}, "audio": [{"track": 6, "kw": ["footsteps"]}]},
          {"start": 9, "filter": {"sp": ["peccary"]}, "audio": [{"track": 6, "kw": ["footsteps"]}]},
          {"start": 12, "filter": {"sp": ["otter"]}, "audio": [{"track": 6, "kw": ["otter", "call"]}]}]
    match_audio(sl, lib, 20)
    assert [s["audio"][0].get("path", "THIEU") for s in sl] == ["flap", "THIEU", "hoof", "THIEU"], sl
    # folder words are whole words: 'chim' (bird) is not inside 'chimpanzee' (2026-12-15: chimp calls were bird files)
    assert en_words(r"nature_sound\chimpanzee screeches.mp3") == [] and en_words(r"x\chim\a.mp3") == ["bird birds"]
    assert en_words("tieng_chim_hot.mp3") == ["bird birds"] and en_words(r"bước chân\a.wav") == ["footsteps walk run"]
    # user 2026-12-16: f_ tense / chase cues (vtypes.music_kw -> tribal) land on the light tribal drums, never RinhRap
    lib = [{"abs": p, "category": "music", "duration": 180.0, "words": " ".join(re.split(r"[^a-z0-9]+", p) + en_words(p))}
           for p in (r"music\rinhrap_nguyhiem\a.mp3", r"music\hoangda_thodan\b.mp3")]
    sl = [{"start": 0, "filter": {}, "audio": [{"track": 7, "kw": music_kw(["tense"], "f2_en_africa_151226_1")}]}]
    match_audio(sl, lib, 60)
    assert sl[0]["audio"][0]["path"].endswith(r"hoangda_thodan\b.mp3"), sl
    # user 2026-12-15: dense A6 'call' -> a crow / chimpanzee voice never on a lion or an elephant
    lib = [{"abs": p, "words": w, "category": "Nature_sound", "duration": 2} for p, w in
           (("crow", "species crow call 01 wav"), ("chimp", "chimpanzee screeches call"), ("lion", "species lion call 01 wav"))]
    sl = [{"start": t, "filter": {"sp": [sp]}, "audio": [{"track": 6, "kw": ["call"]}]}
          for t, sp in ((0, "lion"), (5, "elephant"), (9, "chimpanzee"))]
    match_audio(sl, lib, 20)
    assert [s["audio"][0].get("path", "THIEU") for s in sl] == ["lion", "THIEU", "chimp"], sl
    # a voice / herd file must name the slot's animal or a relative (review 2026-12-15: a herd-into-water file on lions)
    lib = [{"abs": p, "words": w, "category": "Nature_sound", "duration": 2} for p, w in
           (("water", "shared water herd enter 01 mp3"), ("hoof", "shared footsteps hoof herd run 01 wav"),
            ("plural", "elephants trumpet call"))]
    sl = [{"start": t, "filter": {"sp": [sp]}, "audio": [{"track": 6, "kw": [kw]}]}
          for t, sp, kw in ((0, "lion", "herd"), (5, "zebra", "herd"), (9, "lion", "call"))]
    match_audio(sl, lib, 20)
    assert [s["audio"][0].get("path", "THIEU") for s in sl] == ["THIEU", "hoof", "THIEU"], sl
    # 2026-12-16 Suno voices (africa): an ostrich never takes bird song, a jackal never a wild dog's twitter, a zebra
    # never a horse; meerkat / mongoose voices find their own slots
    lib = [{"abs": p, "words": w, "category": "Nature_sound", "duration": 12} for p, w in
           (("song", "morning birds call"), ("wd", "wild dog pack twittering wild dog call"), ("horse", "horse neigh call"),
            ("mk", "meerkat chirps alarm meerkat call chirp"), ("bm", "banded mongoose chattering mongoose call chatter"),
            ("im", "impala alarm snort impala call snort"))]
    sl = [{"start": t, "filter": {"sp": [sp]}, "audio": [{"track": 6, "kw": ["call"]}]}
          for t, sp in ((0, "ostrich"), (4, "jackal"), (8, "zebra"), (12, "meerkat"), (16, "banded mongoose"),
                        (20, "african wild dog"), (24, "impala"), (28, "gazelle"))]
    match_audio(sl, lib, 40)
    assert [s["audio"][0].get("path", "THIEU") for s in sl] == ["THIEU", "THIEU", "THIEU", "mk", "bm", "wd", "im", "THIEU"], sl
    # a slot no single clip covers is cut into 2-3 shots from different clips; audio stays on the first part
    sc = [dict(mk(f"j{k}", "real", species=["jaguar"]), duration=4.0) for k in range(5)]
    for c in sc:
        c["tags"]["best"] = [0, 4.0]
    lg = [{"slot": 1, "dur": 7.0, "src": "any", "filter": {"sp": ["jaguar"]}, "start": 0.0, "audio": [{"track": 6}]},
          {"slot": 2, "dur": 10.0, "src": "any", "filter": {"sp": ["jaguar"]}, "start": 300.0, "audio": []}]
    match(lg, sc)  # parts >= 3 s (vtypes.SHOT): 7 s -> 2 x 3.5, 10 s -> 3 x 3.33
    assert [(x["part"], x["dur"], x["start"]) for x in lg[:2]] == [("1/2", 3.5, 0.0), ("2/2", 3.5, 3.5)], lg[:2]
    assert lg[0]["audio"] and not lg[1]["audio"] and lg[0]["path"] != lg[1]["path"] and lg[2]["part"] == "1/3"
    assert [x["slot"] for x in lg] == [1, 2, 3, 4, 5]
    # intro beat cuts: hit B3+ first, else bar, else beat; A7 entry and opening rule hold; far cuts stay
    op = {"line": 1, "src": "real", "filter": {"sp": ["none"], "size": ["wide"]}, "audio": [{"track": 7}], "intro": True}
    sh = lambda ln, st, d, it=True: {"line": ln, "start": st, "dur": d, "src": "any", "filter": {}, "audio": [], "intro": it}  # noqa: E731
    sl = [dict(op, start=0.0, dur=3.5), sh(2, 3.5, 2.0), sh(3, 5.5, 2.5), sh(4, 8.0, 2.0), sh(5, 10.0, 3.0, False)]
    m = {"conf": 0.8, "events": [{"t": 3.7, "level": 4}, {"t": 5.4, "level": 2}], "bars": [7.85], "beats": [7.85, 10.2]}
    msg = snap_intro(sl, 10.0, m, 0.0)
    assert [x["start"] for x in sl] == [0.0, 3.7, 5.5, 7.85, 10.2] and sl[0]["dur"] == 3.7, (sl, msg)
    assert abs(sum(x["dur"] for x in sl) - 13.0) < 1e-6 and "3/4" in msg and "##3" in msg, msg
    sl = [dict(op, start=0.0, dur=3.5), sh(2, 3.5, 2.0, False)]
    snap_intro(sl, 3.0, {"conf": 0.8, "events": [{"t": 4.2, "level": 5}], "bars": [], "beats": []}, 0.0)
    assert sl[1]["start"] == 3.5, "opening shot may not grow past OPEN_MAX"
    # docs intro: cuts stay on the narrator (2026-12-16), the intro still ends like style 1: landscape fading out,
    # GAP_BLACK of black, story 1 after it (user 2026-12-17)
    sl = [dict(op, start=0.0, dur=4.0, audio=[{"track": 7, "status": "OK", "path": "m.mp3", "dur": 9.0}]),
          sh(2, 4.0, 5.0), sh(3, 9.0, 6.0, False)]
    msg = intro_beats(sl, 9.0, style="docs")
    assert "docs" in msg and sl[-2]["fade_out"] == FADE_OUT and sl[-1]["start"] == 9.0 + GAP_BLACK, (msg, sl)
    assert spec_region("# END 1:00\n# REGION Africa\n## 1\n") == "africa" and spec_region("## 1\n") == "amazon"
    assert [clip_look(x) for x in ("impala in lush green grass", "impala on dry golden grass", "lion in the Kalahari desert",
                                   "green bush on dry grass", "impala at a waterhole")] == ["green", "dry", "desert", None, None]
    assert [clip_look("impala in green grass", g) for g in (0.02, 0.2, 0.6)] == ["dry", None, "green"]
    assert clip_look("lion on desert sand", 0.9) == "desert"
    cl = lambda cap: {"tags": {"caption": cap, "species": ["impala"]}}  # noqa: E731
    g = {"sp": ["impala"], "look": ["green"]}
    assert fit(cl("impala on dry sandy ground"), g, None) == 1.0 - LOOK_PEN and fit(cl("impala in green reeds"), g, None) == 1.0
    assert fit(cl("impala crosses desert dunes"), g, None) is None and fit(cl("impala crosses dry plain"), {"sp": ["impala"]}, None) == 1.0
    assert spec_meta("# LOOK green\n")["look"] == "green" and parse_filter("look=dry", 1) == {"look": ["dry"]}
    mk2 = lambda cap, st=(): {"tags": {"caption": cap, "setting": list(st)}}  # noqa: E731
    assert shows_water(mk2("Impala drinks", ())) and shows_water(mk2("x", ("river",))) and not shows_water(mk2("Lion walks on dry grass", ("savanna",)))
    # narrator from 3.6 s (VO_START): an opener holds 0:00-3.6 and takes ## 1's bed + music; '# OPENER' = a face close-up
    _, _, ob = parse_spec("## 1\n* | a | real | sp=lion act=run size=wide | A3=grass A7=tense A8=hit\n## 2\n* | b | real | sp=lion size=wide |\n")
    os_ = build([3.6, 9.0], 15.0, ob, 90.0)
    assert os_[0]["opener"] and (os_[0]["start"], os_[0]["dur"]) == (0.0, 3.6) and os_[1]["start"] == 3.6
    assert [e["track"] for e in os_[0]["audio"]] == [3, 7] and [e["track"] for e in os_[1]["audio"]] == [8]
    check_opening(os_, "action")  # the action form starts after the opener
    _, _, ob2 = parse_spec("# OPENER Cận mắt sư tử | real | sp=lion size=extreme_close\n## 1\n* | a | real | sp=lion |\n")
    assert build([4.0], 8.0, ob2)[0]["filter"] == {"sp": ["lion"], "size": ["extreme_close"]}
    assert len(build([0.6], 8.0, ob2)) == 1  # older timing (narration from 0:00.6): no opener
    # 2026-11-06 impact: intro_music.json with an impact -> black 0:00 -> hit (GFX, never matched; A7 from the hit + A9
    # riser), the opener cuts in on the hit and keeps ## 1's beds; no impact = the opener from 0:00 as before
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        im = {"source": "m.mp3", "pieces": [[0, 80]], "xf": 0.08, "fade": 1.5, "len": 80.0, "how": "x", "start": 1.0,
              "impact": {"path": "i.mp3", "hit": 1.6, "src_in": 0.6, "at": 1.0, "dur": 5.0}}
        Path(d, "intro_music.json").write_text(json.dumps(im), "utf-8")
        co = build([3.6, 9.0], 81.0, ob, 90.0)
        intro_music(co, Path(d), 90.0)
        assert co[0]["black"] and co[0]["src"] == "GFX" and (co[0]["start"], co[0]["dur"]) == (0.0, 1.0)
        assert [(e["track"], e.get("at"), e.get("src_in")) for e in co[0]["audio"]] == [(7, 1.0, None), (9, None, 0.6)]
        assert co[1]["opener"] and (co[1]["start"], co[1]["dur"]) == (1.0, 2.6) and [e["track"] for e in co[1]["audio"]] == [3]
        assert [s["slot"] for s in co] == [1, 2, 3, 4]
        check_opening(co, "action")
        Path(d, "intro_music.json").write_text(json.dumps(dict(im, start=0.0, impact=None)), "utf-8")
        old = build([3.6, 9.0], 81.0, ob, 90.0)
        intro_music(old, Path(d), 90.0)
        assert old[0]["opener"] and old[0]["start"] == 0.0 and [e["track"] for e in old[0]["audio"]] == [3, 7]
        Path(d, "intro_music.json").write_text(json.dumps(dict(im, impact=None)), "utf-8")  # style 2: black, no A9
        dk = build([3.6, 9.0], 81.0, ob, 90.0)
        intro_music(dk, Path(d), 90.0)
        assert dk[0]["black"] and dk[0]["dur"] == 1.0 and [e["track"] for e in dk[0]["audio"]] == [7] and dk[1]["opener"]
    # bin "4. AI_roll" (user 2026-10-26): its clip fills a 'real' line in 0:00 -> story 2 only (AI: story 1, ai_ok), goes first in its band,
    # comes back OPEN_GAP s apart and is not held by the ledger ban
    oc = {"source": "ai", "open": True, "recent": True, "abs": "o", "duration": 10.0, "tags": {}}
    rc = {"source": "real", "abs": "r", "tags": {}}
    s_in = {"src": "real", "open_ok": True, "start": 100.0, "dur": 2.0, "filter": {}}
    s_out = {"src": "real", "start": 600.0, "dur": 2.0, "filter": {}}
    assert src_ok(s_in, oc) and not src_ok(s_out, oc) and src_ok(s_out, rc)
    assert rank_key((0.7, oc), None, True) > rank_key((0.9, rc), None, True) > rank_key((0.4, oc), None, True)
    assert rank_key((0.9, rc)) > rank_key((0.7, oc))  # outside intro + story 1: real first as before
    assert gap_of(s_in, oc) == OPEN_GAP and gap_of(s_out, oc, 5.0) == 5.0
    assert window(oc, s_in, [(70.0, 0.5, 2.5)], gap_of(s_in, oc)) is not None  # 30 s later, other frames, ledger ignored
    print("selftest ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif sys.argv[1] == "--species":  # --species jaguar,otter,macaw --region amazon [--video <video folder>]
        vid = sys.argv[sys.argv.index("--video") + 1] if "--video" in sys.argv else None
        words = [w for x in sys.argv[2:] if not x.startswith("--") and x.lower() not in REGIONS and x != vid
                 for w in x.lower().split(",") if w]  # comma or space list
        assert "--region" in sys.argv, f"--species needs --region {'|'.join(REGIONS)}"
        region = sys.argv[sys.argv.index("--region") + 1]
        clips = load_clips(region)
        cnt = Counter((x, c["source"]) for c in clips for x in c["tags"].get("species", []) if any(w in x for w in words))
        print(" ".join(f"{sp}({src}):{n}" for (sp, src), n in sorted(cnt.items())) or "none")
        if vid:  # step 0 (user 2026-11-07): ledger shortage per species BEFORE the beats are written
            v = Path(vid).parent if Path(vid).name.lower() == "audios" else Path(vid)
            ban = ledger.banned(v.name, v)[0] | ledger.opening(v.name, v)[0]
            free = Counter(w for c in clips if c["id"] not in ban for w in words
                           if any(w in x for x in c["tags"].get("species", [])))
            alln = Counter(w for c in clips for w in words if any(w in x for x in c["tags"].get("species", [])))
            print("usable in intro + story 1 (not in the recent / opening ledger): "
                  + " ".join(f"{w}:{free[w]}/{alln[w]}" for w in words))
    else:
        main(sys.argv[1], "--no-sem" not in sys.argv)
