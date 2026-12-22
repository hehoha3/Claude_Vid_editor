"""Prompt rules of footage+AI prompts (missing.py, seedance.py; user 2026-11-05).

Every generated shot (user 2026-12-14, input/plan.md): real contact allowed but no gore, every beat at real speed, no
rear-diagonal POV, natural colors, every animal in frame keeps moving, never a silent stare-down. No character / environment / light locks. Every prompt carries the
shot_id + slot + length and the prompt as one paragraph, in missing-prompt.txt (user 2026-11-17).
"""
import csv
import io
import math
import re
from pathlib import Path

# Gore (user 2026-12-14: bites, grabs, pins, tackles, rams, grapples, claws hooking the hide are real contact and fine;
# blood, wounds, death and feeding stay off screen). A keyword gate, not proof: QC still views the frames.
GORE = re.compile(r"\b(?:blood\w*|gor(?:e|y)|wound(?:s|ed)?|flesh|entrails|guts|dismember\w*|disembowel\w*|"
                  r"kill(?:s|ed|ing)|kills? (?:it|him|her|them|the)|maul\w* to death|dies|dying|death|corpse|carcass\w*|"
                  r"lifeless|dead\b(?! (?:tree|wood|grass|branch\w*|leaves|logs?|reeds?|stumps?))|"
                  r"(?:eat|eats|eating|feed|feeds|feeding) on (?:the |its |a )?(?:prey|carcass|meat|kill|body)|"
                  r"suffer\w*|agony|in pain)\b", re.I)
# Slow-motion words (user 2026-12-14: fights came back slow; "a slow push-in" camera move stays allowed). "drifts"
# stays out: drifting mist / dust is the motion of an environment clip.
SLOWMO = re.compile(r"\b(?:slow[- ]?(?:motion|mo)|slowly|high[- ]speed camera|phantom|(?:120|240) ?fps|cinematic|"
                    r"bbc|nat ?geo|national geographic|majestic|graceful(?:ly)?|glid(?:e|es|ing)|soar\w*|"
                    r"float(?:s|ing)?|hangs? in the air|suspended in mid-?air|launch\w* upward|time seems to stop|"
                    r"every detail frozen)\b", re.I)
# User 2026-12-14, permanent: never the POV from diagonally behind a running animal, past its body to the prey.
CAMERA = re.compile(r"\b(?:over[- ](?:the[- ])?shoulder|from behind (?:its|the|a) (?:shoulder|hip|back|stalker|predator|hunter)|"
                    r"(?:pov|point[- ]of[- ]view)\b[^.,;]{0,40}\b(?:behind|past|over)|looking (?:forward )?past (?:its|the) "
                    r"(?:body|back|shoulder)|behind the (?:running|chasing) (?:cat|animal|predator))\b", re.I)
# User 2026-12-14: rich / deep colors kill realism; ungraded true-to-life camera colors (HEAD says it).
OVERSAT = re.compile(r"\b(?:vivid|vibrant|saturated|(?:rich|deep) colou?rs?|deep (?:gold|golden|orange|amber|green)|punchy|"
                     r"hdr|teal[- ]and[- ]orange|colou?r[- ]graded|dramatic grade|golden[- ]hour glow)\b", re.I)
# Silent stare-downs: two animals frozen, looking at each other.
STARE = re.compile(r"\b(?:star(?:e|es|ing)|gaz(?:e|es|ing)|look(?:s|ing)?|glar(?:e|es|ing)) at each other\b|"
                   r"\blocks? eyes\b|\beyes lock(?:ed)?\b|\bface to face\b|\bstare-?down\b|\bstand-?off\b", re.I)
# Words that make a pose instead of motion ("slow" stays allowed here: sloths, slow push-in camera moves). The
# adverb "still" ("the animal still clearly lit", 2026-11-05: 68 false errors) is not a pose: only "stands still" etc.
CALM = re.compile(r"\b(?:stillness|(?:stand|stay|hold|keep|remain|lie|sit|freez|stood|kept)\w*\s+(?:very\s+|perfectly\s+)?still|motionless|gentl[ey]|calm(?:ly)?|paus(?:e|es|ing)|wait(?:s|ing)?|"
                  r"rest(?:s|ing)?|settl(?:e|es|ing)|idle|freez(?:e|es|ing)|frozen|pos(?:e|es|ing)|"
                  r"stands? (?:still|watching)|small movement)\b", re.I)
NEG = re.compile(r"\b(?:no|not|never|without|avoid)\b[^,.;]*", re.I)  # "no standing still" is a request, not a pose
# User 2026-11-10: generated clips kept coming back in slow motion (both types). Said positively at the very start
# of every prompt (generators weight early text, "Cinematic / BBC Earth" wording pulls high-speed-camera looks); the
# one negative stays at the end of TAIL.
SPEED = "Real-time footage at true natural speed (1x playback, 24 fps, natural motion blur, every movement at its real-world pace)"
# Appended to every prompt of both engines, after the authored text (so the gates never read it).
TAIL = ("Every animal in frame keeps moving for the whole shot, never standing still, never silently staring at each "
        "other. Contact is real and forceful but shows no blood, no open wounds, no gore and no death on screen. "
        "Natural anatomy, correct number of animals and limbs, no merging or morphing bodies, consistent screen "
        "direction, one continuous shot with no cuts, natural sound only, no narration, no music, no text, no logos, "
        "no watermark. Real-time speed throughout: no slow motion, no speed ramp, no high-frame-rate look.")
# Real-speed verbs: every beat needs one (or two actions joined by "then"), else the generator stretches a single
# small action over the clip = slow motion (user 2026-11-10; every beat of every clip, fight verbs too, user
# 2026-12-14). "spring" stays out: "frozen spring".
FAST = re.compile(r"\b(?:run|runs|running|ran|sprint\w*|bolt\w*|dash\w*|rac(?:e|es|ing)|gallop\w*|charg(?:e|es|ing)|"
                  r"lung(?:e|es|ing)|leap\w*|jump\w*|bound(?:s|ing)|pounc\w+|scrambl\w+|flee\w*|fled|chas(?:e|es|ing)|"
                  r"dart\w*|burst\w*|explod\w+|swerv\w+|veer\w*|wheel(?:s|ing)|whip\w*|spin\w*|plung\w+|div(?:e|es|ing)|"
                  r"dove|splash\w*|flap\w*|swoop\w*|launch\w*|scatter\w*|stamped\w+|hurtl\w+|careen\w*|skid\w*|"
                  r"tumbl\w+|surg(?:e|es|ing)|swing(?:s|ing)|swung|hop(?:s|ping)?|takes? off|taking off|zigzag\w*|"
                  r"accelerat\w+|full[- ]speed|flat out|slam\w*|snap\w*|clamp\w*|swat\w*|swip\w+|rak(?:e|es|ing)|"
                  r"hook(?:s|ed|ing)?|tackl\w+|wrestl\w+|grappl\w+|twist\w*|thrash\w*|buck(?:s|ed|ing)|kick\w*|"
                  r"rear(?:s|ed|ing)|clash\w*|shov\w+|drag(?:s|ged|ging)?|jerk\w*|wrench\w*|roll(?:s|ed|ing))\b", re.I)
THEN = re.compile(r"\bthen\b", re.I)
SIZES = re.compile(r"\b(extreme wide|very wide|medium[- ]wide|wide|establishing|medium[- ]long|medium|close[- ]up|extreme close[- ]up|"
                   r"detail|aerial|top-down)\b", re.I)


# Header of every 1h prompt (input/SKILL.md formula): the clip's own length, camera, place, light.
HEAD = (SPEED + ". Wildlife documentary, ultra-photorealistic 4K, {s}single continuous shot, 16:9, shot on {cam}, "
        "{place}, {light}. Natural true-to-life colors like ungraded camera footage: neutral white balance, moderate "
        "natural saturation, realistic skin, fur, grass and sky tones.")  # colors: user 2026-12-14


def paced(beats):
    """Pace gate shared by both engines (every beat, user 2026-12-14): None, or the first beat without a real-speed
    verb or two actions joined by 'then'."""
    slow = [b for b in beats if not (FAST.search(NEG.sub("", b)) or THEN.search(b))]
    return slow and (f"pace: '{slow[0][:50]}' needs a real-speed verb (bolts, slams, snaps, tackles, bucks...) or two "
                     "actions joined by 'then'; one small action gets stretched into slow motion") or None


def shot_id(video, n):
    """shot_id = file name of the clip (user 2026-11-10): D:\\Chann_3_x\\africa_101126_6, shot 9 -> 'c3v6_9'.
    A folder outside a channel keeps the plain number."""
    from .videokey import timeline_name
    m = re.fullmatch(r"chann(\d+)_vid(\d+)", timeline_name(video) or "")
    return f"c{m[1]}v{m[2]}_{n}" if m else str(n)


def render(cam, place, light, beats, d=None):
    """Full prompt of one clip d seconds long (None: no number): header, beats (3+ beats on a known length are timed
    across the whole clip, no static hold), the shared TAIL."""
    head = HEAD.format(s=f"{d:g}-second " if d else "", cam=cam, place=place, light=light)
    beats = [b.rstrip(". ") + "." for b in beats]
    if d and len(beats) >= 3:
        ticks = [round(x * d * 2) / 2 for x in ([0, .3, .7, 1] if len(beats) == 3 else [0, .2, .5, .7, 1])]
        beats = [f"{ticks[i]:g}-{ticks[i + 1]:g}s: {b}" for i, b in enumerate(beats)]
    return " ".join([head] + beats + [TAIL])


def dur_s(seconds):
    """Generated clip length for a timeline slot: the slot + 1 s, up to the whole second, at least 4 s (user
    2026-12-14, every video type and Seedance: 4 -> 5, 3.2 -> 5, 2 -> 4, 8 -> 9)."""
    return max(4, math.ceil(float(seconds) + 1 - 1e-9))


GATES = (("gore", GORE, "contact is fine; no blood, wounds, death or feeding on screen"),
         ("stare", STARE, "keep both animals moving"), ("motion", CALM, "every animal keeps moving"),
         ("slowmo", SLOWMO, "every action at real 1x speed"),
         ("camera", CAMERA, "rear-diagonal POV past the animal's body is banned, user 2026-12-14"),
         ("color", OVERSAT, "natural ungraded colors, moderate saturation"))


def issues(text):
    """Gore / stare / pose / slow-motion / banned-camera / oversaturation words in what the prompt asks for (its
    'no ...' clauses removed)."""
    pos = NEG.sub("", text)
    return list(dict.fromkeys(f"{k}: '{m[0].lower()}' ({why})" for k, rx, why in GATES for m in rx.finditer(pos)))


def shot_size(camera):
    m = SIZES.search(camera or "")
    return m[1].lower() if m else ""


# User 2026-11-17: the prompts file is a .txt (no CSV any more); videos prompted before keep their .csv (read only).
PROMPT_FILES = ("missing-prompt.txt", "missing-prompt.csv")
# user 2026-12-18: Seedance blocks (same label + paragraph format) are their own file beside missing-prompt.txt.
SEEDANCE_FILE = "seedance-prompt.txt"


def txt_text(rows):
    """One block per prompt (user 2026-11-17): a label line 'shot_id | tc_in -> tc_out | dur_s s' (file name to save,
    timeline slot, clip length), then the prompt as ONE paragraph (no line break: copy-paste into the generator; it
    already says length, camera, place, light, the action + direction, the shared TAIL). A blank line between blocks.
    One clip cut into several slots (user 2026-11-28): `also` = the other slots, 'tc -> tc, tc -> tc' after the first."""
    out = []
    for r in rows:
        slot = ", ".join([f"{r['tc_in']} -> {r['tc_out']}"] + list(r.get("also") or [])) if r.get("tc_in") else "no slot"
        out.append(f"{r['shot_id']} | {slot} | {r.get('dur_s') or '?'} s\n" + " ".join(str(r["generation_prompt"]).split()))
    return "\n\n".join(out) + "\n"


def prompt_file(vdir):
    """<vdir>/missing-prompt.txt, else the .csv of a video prompted before 2026-11-17, else the .txt path."""
    return next((p for p in (Path(vdir) / n for n in PROMPT_FILES) if p.exists()), Path(vdir) / PROMPT_FILES[0])


def prompt_rows(vdir):
    """[{shot_id, tc_in, tc_out, dur_s, generation_prompt}] of the video's missing-prompt.txt (the old .csv: all its
    columns) + seedance-prompt.txt; [] when there is none."""
    p = prompt_file(vdir)
    return (rows_of(p) if p.exists() else []) + seedance_rows(vdir)


def seedance_rows(vdir):
    p = Path(vdir) / SEEDANCE_FILE
    return rows_of(p) if p.exists() else []


def rows_of(p):
    text = p.read_text("utf-8-sig")
    if p.suffix == ".csv":
        return list(csv.DictReader(io.StringIO(text)))
    rows = []
    for block in re.split(r"\n\s*\n", text.strip()):
        head, _, prompt = block.partition("\n")
        sid, slot, dur = (x.strip() for x in (head.split("|") + ["", ""])[:3])
        ranges = [(a.strip(), b.strip()) for a, arrow, b in (x.partition("->") for x in slot.split(",")) if arrow]
        tin, tout = ranges[0] if ranges else ("", "")
        rows.append({"shot_id": sid, "tc_in": tin, "tc_out": tout, "slots": ranges,
                     "dur_s": dur.removesuffix("s").strip(), "generation_prompt": " ".join(prompt.split())})
    return rows


if __name__ == "__main__":
    assert [dur_s(x) for x in (3.2, 5, 3.5, 6, 8.7, 2.0, 4, 8, 1.2)] == [5.0, 6.0, 5.0, 7.0, 10.0, 4.0, 5.0, 9.0, 4.0]
    assert issues("A lioness sprints left to right, no standing still, no blood") == []
    assert issues("the leopard bites the kid") == [] and issues("jaws clamp onto the zebra's muzzle, it drags it") == []
    assert issues("blood pours from the wound")[0].startswith("gore")
    assert issues("a slow-motion leap")[0].startswith("slowmo") and issues("a slow push-in on the lion") == []
    assert issues("over-shoulder POV behind the cheetah")[0].startswith("camera")
    assert issues("vivid saturated colors")[0].startswith("color")
    assert issues("hyenas drive the lioness off her kill past a dead tree") == []
    assert issues("two ibex stare at each other on the ledge")[0].startswith("stare")
    assert issues("the fox stands still, watching")[0].startswith("motion")
    assert issues(TAIL) == []
    assert paced(["A golden cat trots left to right"]).startswith("pace")
    assert paced(["A golden cat bolts left to right"]) is None and paced(["trots, then turns"]) is None
    assert paced(["no running, it trots"]) and paced(["bolts", "trots"]) and paced(["rear, clash and crash"]) is None
    assert shot_id(r"D:\Chann_3_Wild\africa_101126_6", 9) == "c3v6_9" and shot_id(r"C:\tmp\x", 9) == "9"
    assert shot_size("medium-wide 300mm pan") == "medium-wide" and shot_size("medium close-up") == "medium"
    assert render("long lens", "savanna", "daylight", ["a"], 4.5).startswith(SPEED + ". Wildlife documentary")
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        assert prompt_rows(d) == [] and prompt_file(d).name == "missing-prompt.txt"
        (Path(d) / "missing-prompt.csv").write_text("shot_id,tc_in\nc1v1_1,00:05\n", "utf-8-sig")
        assert prompt_rows(d) == [{"shot_id": "c1v1_1", "tc_in": "00:05"}]  # old videos' .csv still read
        src = [{"shot_id": "c1v1_1", "tc_in": "00:12.0", "tc_out": "00:15.5", "dur_s": 4.5, "generation_prompt": 'a | b\nc'},
               {"shot_id": "c1v1_2", "tc_in": "", "dur_s": "", "generation_prompt": "x"},
               {"shot_id": "c1v1_3", "tc_in": "01:00.0", "tc_out": "01:02.0", "also": ["02:10.0 -> 02:13.0"],
                "dur_s": 6.0, "generation_prompt": "y"}]
        txt = txt_text(src)
        assert txt.startswith("c1v1_1 | 00:12.0 -> 00:15.5 | 4.5 s\na | b c\n\nc1v1_2 | no slot | ? s\nx")
        assert "c1v1_3 | 01:00.0 -> 01:02.0, 02:10.0 -> 02:13.0 | 6.0 s\ny" in txt, txt
        prompt_file(d).with_suffix(".txt").write_text(txt, "utf-8")
        rows = prompt_rows(d)  # .txt wins over the .csv
        assert rows[0] == {"shot_id": "c1v1_1", "tc_in": "00:12.0", "tc_out": "00:15.5", "dur_s": "4.5",
                           "slots": [("00:12.0", "00:15.5")], "generation_prompt": "a | b c"}
        assert rows[1]["shot_id"] == "c1v1_2" and rows[1]["tc_in"] == "" and rows[1]["generation_prompt"] == "x"
        assert rows[2]["tc_in"] == "01:00.0" and rows[2]["slots"] == [("01:00.0", "01:02.0"), ("02:10.0", "02:13.0")]
        (Path(d) / SEEDANCE_FILE).write_text("c1v1_seedance1 | 00:01.0 -> 00:05.0 | 5 s\nz\n", "utf-8")
        assert [r["shot_id"] for r in prompt_rows(d)][-1] == "c1v1_seedance1" and len(prompt_rows(d)) == 4  # both files
    print("prompt_rules ok")
