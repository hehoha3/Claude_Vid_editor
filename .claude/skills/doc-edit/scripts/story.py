"""doc-edit story tools (2026-10-24): read the film cheaply, write the spec from a beat sheet.

    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/story.py brief <audios-folder>
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/story.py expand <audios-folder> [--out=<spec path>]
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/story.py --selftest

brief: .work/doc_edit/<video>/brief.md = the one reading pack for the spec, instead of opening the screenplay, the
Visual Edit Plan and the timestamp file (~40 % of their size): the screenplay as written, each beat's `*Narrator:*`
line replaced by its numbered sentences with timing, a `*Character lock:*` printed only when it changes, then the
Visual Edit Plan without its beat table (it repeats the screenplay beats). Sentence line: `12 01:23.4 4.1s vo2.6 | text` = sentence 12 starts 01:23.4, its slot
(until sentence 13) is 4.1 s, the voice 2.6 s (the rest is a voice-free pause). Unknown screenplay layout -> the
screenplay as is + the sentence table.

expand: .work/doc_edit/<video>/beats.txt (or beats_parts/*.txt joined in name order) -> spec.txt for plan.py. The
beat sheet holds what needs judgement (story, emotion, what each shot shows, truth tokens); the rules of edit-grammar
that are mechanical become code: shot lengths from the emotion (short and shortening under tension, a long hold after
the climax, never a metronome), side shots only in voice-free pauses of quiet beats, the music cue per change of
emotion, music off before a strike + a hit on it, a riser before a strike (style 1's only designed SFX), natural sound
from the action and the shot size (every NAT_GAP s at most, nat()), `# TURN` on strikes.

    # REGION africa                 every '#' line goes to the spec unchanged (headers, FILM / BIBLE / HOOK lines)
    # CAST [L] sp=lion sex=female   tag -> tokens added to every shot line that starts with that one tag (truth tokens
                                    are never forgotten; a line's own token of the same key wins)
    # INTRO @16                     @N = start of sentence N (INTRO, STORY, FAST_UNTIL lines)
    # STORY 1 @16 no=lion,leopard
    >> 1-15 raw                     raw: the lines below are spec lines ('## n' blocks), copied as they are (the hook)
    >> 16-18 calm A3=water A5=water sentences 16-18, emotion, audio for the beat's first shot; 'turn' = # TURN here
    [W] Wildebeest wait on the bank | real | sp=wildebeest size=wide count=many    shot pool: used in order, cycling
    17: [CR] Crocodile surges | real | sp=crocodile act=attack size=medium | A8=splash   'N:' = sentence N first
    ~ Empty brown water | real | sp=none size=wide set=river                       side shot: a voice-free pause only

Shot line: `need | [real|ai|any|GFX] | filter [| audio]` (src default any). Emotions (mean shot length start -> end
of the beat on the EMO_RANGE 1.2-6 s scale, mapped onto the film's range: body 3-12 s (vtypes.SHOT: calm ~9.5, chase
~4.1), intro 1.5-6 s (INTRO_SHOT); music cue): calm 4.5, wonder 5.0 -> 4.5, observe 3.2 -> 3.0, build 3.0 -> 1.8 (tense), tense 2.4 -> 2.0,
chase 1.8 -> 1.3, strike 1.6 -> 1.4 (style 1: music off, hit, turn; the only designed SFX, user 2026-12-20), release 5.5 -> 3.5 (calm), sad 5.0 -> 4.5 (calm).
A7 written on a beat or a line wins over the automatic cue; plan.py still checks everything (rhythm, side share,
truth, audio) and picks the footage.
"""
import math, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import plan  # noqa: E402  spec parser, narration spans, tc
from dvr_cowork.vtypes import SHOT, body_of, parse as parse_name, shot_lim  # noqa: E402  (plan.py put the root on sys.path)

# emotion -> (mean shot length at the beat start, at its end, A7 keywords or None = no new cue)
# (africa_3 benchmark 2026-10-24: 3.2 / 2.4 / 1.8 gave 1352 shots vs 955 = +40% footage and THIẾU; these give ~1150)
EMO = {"calm": (4.5, 4.5, "calm"), "wonder": (5.0, 4.5, "wonder"), "observe": (3.6, 3.2, "neutral"),
       "build": (3.4, 1.8, "tense"), "tense": (3.0, 2.4, "tense"), "chase": (1.9, 1.4, "chase"),
       "strike": (1.6, 1.4, None), "release": (5.5, 3.5, "calm"), "sad": (5.0, 4.5, "calm")}
QUIET = {"calm", "wonder", "observe", "release", "sad"}  # side shots allowed in their voice-free pauses
W = (1.25, 0.8, 1.05, 0.9, 1.15, 0.85, 1.1, 0.75)  # uneven lengths inside a sentence (plan.SEQ_W idea)
WR = (1.45, 0.8, 1.15, 0.75, 1.35, 0.85, 1.05, 0.7)  # build / chase: flashes of ~0.9 s next to 2 s images
SIDE_PAUSE, SIDE_MIN, SIDE_MAX, SIDE_SHARE = 3.0, 2.5, 5.0, 0.22  # pause (s) that takes a side shot; its length;
# share of the beat (one shot always allowed) and of the film so far
NAT_GAP = 4.0  # s between two automatic natural sounds (user 2026-12-15: dense; the same sound again after 2 x)
SPACING = 3  # user 2026-11-02: a shot line may come back, but with at least 3 other shots between two uses
# act -> A6 keywords (Z:\Unseen\SFX shared_* files: footsteps_walk_grass, grass_rustle, drinking_lapping...; a voice /
# growl file names its animal, plan.py KIN keeps it to that species or a relative, else audio THIẾU)
NAT = (("drink", "drinking"), ("eat", "eating"), ("feed", "eating"), ("swim", "water"), ("fly", "wings"),
       ("chase", "footsteps"), ("run", "footsteps"), ("attack", "footsteps"), ("stalk", "grass,rustle"),
       ("hide", "grass,rustle"), ("climb", "rustle"), ("carry_young", "footsteps"), ("walk", "footsteps,grass"))
NEAR = {"extreme_close", "close_up", "medium"}  # foley distance; a shot without size counts as near (older beats)
HEAD = re.compile(r">>\s*(\d+)(?:\s*-\s*(\d+))?\s+(\w+)(.*)$")
AT = re.compile(r"^(#\s*(?:STORY|INTRO|FAST_UNTIL)\b.*?)@(\d+)")


def clock(t):
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


# ------------------------------------------------------------------ brief
# Visual-plan sections a beat sheet never needs (2026-11-05: brief.md was ~250 KB, 3 Reads per film); the intro's
# per-second map repeats the per-shot cut map + the timed sentences
BRIEF_DROP = re.compile(r"track map|animal bible|production qa|clip sourcing|conform to the real|every second")
CUT_ROW = re.compile(r"\|\s*[^|]+\|\s*([\d:.]+)\s*\|")  # '| 0.1-01 | 00:00.0 | 00:05.0 | ...' -> its In
BEAT = re.compile(r"\*\*(\d+)\s*·\s*([\d:.]+)\s*[–-]\s*([\d:.]+)\*\*")


def story1_only(text, s2):
    """brief_s1.md for the prompt step (intro + story 1 only): the screenplay beats that start at story 2 or later,
    with their sentences, are left out; every other part stays."""
    if s2 is None:
        return text
    out, late = [], False
    for s in text.splitlines():
        if m := BEAT.match(s):
            late = plan.parse_clock(m[2]) >= s2
        elif s.startswith("#") or s.startswith("="):
            late = False
        if not late:
            out.append(s)
    return "\n".join(out) + "\n"


def story2_start(screenplay):
    """Start of story 2 from the screenplay's runtime map: a table row ('| Story 2 — ... | 14:00–26:30 |') or the
    one-line map (2026-11-06: 'Intro 00:00–01:30 · Story 1 ... · Story 2 the clan arrives 14:00–27:30 · ...'), else None."""
    m = (re.search(r"^\|\s*(?:Story|Chapter)\s*2\b[^|]*\|\s*([\d:.]+)\s*[–-]", screenplay, re.M | re.I)
         or re.search(r"\b(?:Story|Chapter)\s*2\b[^|·\n]*?(\d{1,2}:\d{2}(?:\.\d+)?)\s*[–-]\s*\d", screenplay, re.I))
    return plan.parse_clock(m[1]) if m else None


def brief(folder):
    folder = Path(folder)
    cues, vo, vmsg = plan.narration(folder, wait=False)
    nxt = [c.t for c in cues[1:]] + [vo[-1][1] + 2.0]
    line = {c.index: f"{c.index} {plan.tc(c.t)} {n - c.t:.1f}s vo{b - a:.1f} | {c.text}"
            for c, n, (a, b) in zip(cues, nxt, vo)}
    sp = [p for p in folder.glob("*.md") if "screenplay" in p.name.lower()]
    vp = [p for p in folder.glob("*.md") if "visual" in p.name.lower() and "plan" in p.name.lower()]
    out, done, beats, lock = [], set(), 0, None
    beat = BEAT
    cur = None

    def flush():
        if cur:
            a, b = cur
            ids = [c.index for c in cues if a - 0.05 <= c.t < b - 0.05 and c.index not in done]
            out.extend("  " + line[i] for i in ids)
            done.update(ids)

    if len(sp) == 1:
        for raw in sp[0].read_text("utf-8").splitlines():
            s = raw.rstrip()
            if m := beat.match(s):
                flush()
                beats += 1
                cur = (plan.parse_clock(m[2]), plan.parse_clock(m[3]))
                out.append(s)
            elif s.startswith("*Narrator:*"):
                flush()
                cur = None
            elif s.startswith("*Character lock:*"):
                if s != lock:
                    out.append(s)
                lock = s
            else:
                if s.startswith("#"):
                    flush()
                    cur = None
                if s or (out and out[-1]):
                    out.append(s)
        flush()
    left = [line[c.index] for c in cues if c.index not in done]
    if left:
        out += ["", f"## Sentences{' outside the screenplay beats' if beats else ''} (n start slot voice | text)"] + left
    s2 = story2_start(sp[0].read_text("utf-8")) if len(sp) == 1 else None
    if len(vp) == 1:
        out += ["", "=" * 20 + f" {vp[0].name} (left out: beat table, track map, 2nd animal bible, production QA, "
                f"sourcing spec, conform steps, intro per-second map" +(f"; cut-map rows from story 2 at {plan.tc(s2)} on" if s2 else "") + ")"]
        skip, cutmap = False, False
        for raw in vp[0].read_text("utf-8").splitlines():
            s = raw.rstrip()
            if s.startswith("## "):
                low = s.lower()
                skip = ("beat" in low and ("ledger" in low or "index" in low or "level" in low)) or bool(BRIEF_DROP.search(low))
                cutmap = "cut map" in low and "every shot" in low
            if cutmap and s2 is not None and (m := CUT_ROW.match(s)) and plan.parse_clock(m[1]) >= s2:
                continue  # 2026-11-05: the body's per-shot rows repeat the screenplay; prompts + hand work = intro + story 1
            if not skip and (s or (out and out[-1])):
                out.append(s)
    src = sum(len(p.read_text("utf-8")) for p in sp + vp + [x for x in folder.glob("*.md") if "timestamp" in x.name.lower()])
    text = "\n".join(out) + "\n"
    dst = plan.ROOT / ".work" / "doc_edit" / plan.video_key(folder.parent) / "brief.md"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, "utf-8")
    s1 = story1_only(text, s2)
    (dst1 := dst.with_name("brief_s1.md")).write_text(s1, "utf-8")
    print(f"brief: {len(cues)} sentences, {beats} screenplay beats, {len(left)} sentences outside them; {vmsg}; "
          f"{len(text)} chars instead of {src} (screenplay + visual plan + timestamp file), {text.count(chr(10))} lines"
          f"\n-> {dst}\n-> {dst1} (intro + story 1, for the prompts step): {len(s1)} chars")


# ------------------------------------------------------------------ expand
def parse_shot(s, n, cast):
    """'need | [src] | filter [| audio]' -> (need, src, filter tokens, audio tokens)."""
    p = [x.strip() for x in s.split("|")]
    if len(p) >= 3 and p[1] in plan.SRC:
        need, src, flt, aud = p[0], p[1], p[2], (p[3] if len(p) > 3 else "")
    else:
        need, src, flt, aud = p[0], "any", (p[1] if len(p) > 1 else ""), (p[2] if len(p) > 2 else "")
    assert need and len(p) <= 4, f"beats line {n}: need 'shot | [src] | filter [| audio]'"
    flt = cast_tokens(need, flt, cast)
    plan.parse_filter(flt, n)
    plan.parse_audio(aud, n)
    return need, src, flt, aud


def cast_tokens(need, flt, cast):
    """A shot that starts with one [TAG] of a '# CAST' line gets its tokens, unless the line has that key itself."""
    m = re.match(r"\[(\w+)\](?!\s*\[)", need)
    if not (m and m[1] in cast):
        return flt
    toks = flt.split()
    have = {t.split("=")[0] for t in toks}
    cno = [t[3:] for t in cast[m[1]] if t.startswith("no=")]
    if cno and "no" in have:  # 2026-11-07: a line's no= adds to its CAST no=, never replaces it
        toks = [t + "," + cno[0] if t.startswith("no=") else t for t in toks]
    return " ".join(toks + [t for t in cast[m[1]] if t.split("=")[0] not in have])


def cast_raw(line, cast):
    """A raw spec shot line 'dur | need | src | filter [| audio]' gets the '# CAST' tokens too (2026-11-05: raw
    intro lines had none, so the hook took male lions for lionesses and a cub for its mother)."""
    p = line.split("|")
    if len(p) < 4 or p[0].strip().startswith("#") or not re.fullmatch(r"[\d.*x]+(\s+same)?", p[0].strip()):
        return line
    p[3] = " " + cast_tokens(p[1].strip(), p[3].strip(), cast) + (" " if len(p) > 4 else "")
    return "|".join(p)


def read_beats(text):
    """-> (items, cast): items = ('#', line) | beat dicts in file order."""
    items, cast, errs, b = [], {}, [], None
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        try:
            if m := re.match(r"#\s*CAST\s+\[(\w+)\]\s+(.*)$", s):
                plan.parse_filter(m[2], n)
                cast[m[1]] = m[2].split()
                items.append(("#", s))
            elif b and b["emo"] == "raw" and not s.startswith(">>"):
                b["raw"].append(raw.rstrip())
            elif s.startswith("#"):
                items.append(("#", s))
            elif m := HEAD.match(s):
                a, z = int(m[1]), int(m[2] or m[1])
                assert m[3] in EMO or m[3] == "raw", f"beats line {n}: emotion {m[3]!r} not in {sorted(EMO) + ['raw']}"
                assert z >= a, f"beats line {n}: sentences {a}-{z}"
                rest = m[4].split()
                aud = " ".join(t for t in rest if re.match(r"A\d=", t))
                assert all(t == "turn" or re.match(r"A\d=", t) for t in rest), f"beats line {n}: unknown {rest}"
                plan.parse_audio(aud, n)
                b = {"a": a, "z": z, "emo": m[3], "turn": "turn" in rest, "aud": aud, "pool": [], "side": [],
                     "at": {}, "raw": [], "n": n}
                items.append(b)
            elif s:
                assert b, f"beats line {n}: shot line before the first '>>' beat"
                if s.startswith("~"):
                    b["side"].append(parse_shot(s[1:].strip(), n, cast))
                elif m := re.match(r"(\d+):\s*(.*)$", s):
                    assert b["a"] <= int(m[1]) <= b["z"], f"beats line {n}: sentence {m[1]} outside beat {b['a']}-{b['z']}"
                    b["at"].setdefault(int(m[1]), []).append(parse_shot(m[2], n, cast))
                else:
                    b["pool"].append(parse_shot(s, n, cast))
        except AssertionError as e:
            errs.append(str(e))
    beats = [x for x in items if isinstance(x, dict)]
    seen = [i for x in beats for i in range(x["a"], x["z"] + 1)]
    if dup := sorted({i for i in seen if seen.count(i) > 1}):
        errs.append(f"sentences in two beats: {dup[:20]}")
    for x in beats:
        if x["emo"] != "raw" and not x["pool"] and set(x["at"]) != set(range(x["a"], x["z"] + 1)):
            errs.append(f"beats line {x['n']}: beat {x['a']}-{x['z']} has no shot pool and not every sentence has 'N:' shots")
    assert not errs, f"{len(errs)} beat sheet errors:\n" + "\n".join(errs)
    return items, cast


EMO_RANGE = (1.2, 6.0)  # the scale EMO's lengths are written on


def scale(x, lim):
    """An EMO length (EMO_RANGE) on the slot's range `lim` (vtypes.shot_lim): body 3-12 s, intro 1.5-6 s."""
    a, b = EMO_RANGE
    return lim[1] + (x - a) * (lim[2] - lim[1]) / (b - a)


def lengths(total, mean, k, ramp=False, lim=SHOT):
    """total s as shots of about `mean` s: uneven (W rotated by k), each >= ~lim[1] s and <= ~lim[2] s; ramp =
    getting shorter across the shots (tension) and still uneven, never a sorted metronome run."""
    n = max(1, round(total / mean), math.ceil(total / (lim[2] - 0.5)))  # a shot up to ~lim[2] s stays whole
    n = max(1, min(n, int(total // (lim[1] + 0.4))))
    v = WR if ramp else W  # fast cuts: a wider swing, else 4 cuts of ~1.5 s read as a metronome (plan.py FLAT)
    w = [v[(k + j) % len(v)] * ((1.25 - 0.45 * j / (n - 1)) if ramp and n > 1 else 1) for j in range(n)]
    ls = [total * x / sum(w) for x in w]
    lo, hi, pin = lim[1], lim[2], {}
    while n * lo <= total <= n * hi:  # the swing / ramp pushed shots out of lo-hi: pin them there, the rest share
        new = {j: lo if x < lo else hi for j, x in enumerate(ls) if j not in pin and not lo <= x <= hi}
        if not new or len(pin) + len(new) == n:
            break
        pin.update(new)
        free = sum(x for j, x in enumerate(ls) if j not in pin)
        ls = [pin.get(j, x * (total - sum(pin.values())) / free) for j, x in enumerate(ls)]
    return ls


def nat(flt):
    """filter tokens -> automatic A6 keywords from its action (None: no sound to add). Only what a microphone there
    would hear (user 2026-12-15): a voice at any distance, foley on close_up / medium, on a wide shot only running
    (a hoofed herd: herd, else footsteps), nothing on an aerial (the beds carry it)."""
    f = dict(t.split("=", 1) for t in flt.split())
    acts, size, sp = f.get("act", "").split(","), set(f.get("size", "").split(",")) - {""}, f.get("sp", "none")
    kin = plan.kin(sp.replace("_", " ").split(","))
    if sp == "none" or size == {"aerial"}:
        return None
    if "call" in acts:
        return "call"
    if size and not size & NEAR:
        herd = f.get("count") in ("few", "many") and "hoof" in kin  # a hoofed herd thunders; a pack is footsteps
        return ("herd" if herd else "footsteps") if {"run", "chase"} & set(acts) else None
    if {"rest", "sleep"} & set(acts) and size & {"close_up", "extreme_close"}:
        return "breathing"
    if "fight" in acts:  # a predator growls; hoofed rivals scuffle
        return "growl" if "carnivore" in kin else "footsteps"
    return next((kw for a in acts for k, kw in NAT if a == k), None)


def expand(text, starts, vo, end=None, vtype=None):
    """beat sheet text, sentence starts, voice spans -> (spec text, summary dict). vtype = the film's type
    ('f2', 'fa1'...; None = style 1): its style (docs or story). Shot and side-shot lengths: vtypes.SHOT after the
    intro, INTRO_SHOT inside it (user 2026-12-20, every film)."""
    docs = body_of(vtype)["arc"] == "docs"  # style 2: no designed strike sound, no automatic # TURN
    n = len(starts)
    if m := re.search(r"^(\s*#\s*INTRO\s+)([\d:.]+)", text, re.M):  # a screenplay clock -> '@N' = the sentence that
        # opens chapter 1: A2 sits later than the screenplay (VO_START shift), so the clock would cut the intro's last
        # sentence (CTA) off the intro (chann2_vid3 2026-12-20)
        k = next((i for i, s in enumerate(starts, 1) if s >= plan.parse_clock(m[2]) - 0.005), n)
        text = f"{text[:m.start(2)]}@{k}{text[m.end(2):]}"
    items, cast = read_beats(text)
    beats = [x for x in items if isinstance(x, dict)]
    covered = {i for x in beats for i in range(x["a"], x["z"] + 1)}
    assert covered == set(range(1, n + 1)), \
        f"beats must cover sentences 1-{n}: missing {sorted(set(range(1, n + 1)) - covered)[:30]}, extra {sorted(covered - set(range(1, n + 1)))[:10]}"
    m = re.search(r"^\s*#\s*END\s+([\d:.]+)", text, re.M)
    end = plan.film_end(end or (plan.parse_clock(m[1]) if m else None), vo)
    bounds = [0.0] + starts[1:] + [end]
    m = re.search(r"^\s*#\s*INTRO\s+@(\d+)", text, re.M)
    intro_t = starts[int(m[1]) - 1] if m and 1 <= int(m[1]) <= n else plan.INTRO_MIN
    out, sm = [], {"shots": 0, "side": 0, "side_s": 0.0, "foot_s": 0.0, "a7": 0, "off": 0, "hit": 0,
                   "riser": 0, "a6": 0, "turns": 0, "emo": {}, "repeat": []}
    music, last_nat, last_nat_kw, prev = None, -1e9, None, None  # prev = last written shot (dict, mutable)
    hist = []  # needs of the shots written so far (SPACING)

    def at(s):  # '# STORY 1 @16' -> '# STORY 1 01:31.75' (start of sentence 16)
        if a := AT.match(s.strip()):
            k = int(a[2])
            assert 1 <= k <= n, f"{s}: sentence {k} not in 1-{n}"
            return AT.sub(lambda m_: m_[1] + clock(starts[k - 1]), s.strip())
        return s
    for it in items:
        if not isinstance(it, dict):
            out.append(at(it[1]))
            continue
        b = it
        if b["emo"] == "raw":
            out.extend(at(cast_raw(x, cast)) for x in b["raw"])
            if a7 := re.findall(r"A7=(\S+)", "\n".join(b["raw"])):
                music = a7[-1]
            prev, hist = None, []
            continue
        l0, l1, mood = EMO[b["emo"]]
        t0, t1 = bounds[b["a"] - 1], bounds[b["z"]]
        sm["emo"][b["emo"]] = sm["emo"].get(b["emo"], 0) + 1
        if b["emo"] == "strike" and prev is not None and not docs:  # silence before the strike: music off on the shot before it
            if music != "off":
                prev["aud"]["7"] = "off"; sm["off"] += 1
            if prev["emo"] == "build" and "8" not in prev["aud"]:
                prev["aud"]["8"] = "riser"; sm["riser"] += 1
            music = "off"
        pi = si = side_t = 0
        first = True
        for i in range(b["a"], b["z"] + 1):
            ts, te = bounds[i - 1], bounds[i]
            # per sentence, as plan.py judges each slot: the intro cuts fast in every type (a beat may cross its end)
            lim = shot_lim(ts < intro_t - 0.005)
            sc = lambda x: scale(x, lim)  # noqa: E731
            d = te - ts
            out.append(f"## {i}")
            if (b["turn"] or (b["emo"] == "strike" and not docs)) and i == b["a"]:
                out.append("# TURN"); sm["turns"] += 1
            p = ((ts + te) / 2 - t0) / max(t1 - t0, 1e-6)
            mean = sc(l0 + (l1 - l0) * p)
            pause = te - max(vo[i - 1][1], ts)
            side = (b["emo"] in QUIET and b["side"] and pause >= sc(SIDE_PAUSE) and d - pause >= sc(1.5)
                    and (prev is None or not prev["side"])
                    and (side_t == 0 or side_t + min(pause, sc(SIDE_MAX)) <= SIDE_SHARE * (t1 - t0))
                    and sm["side_s"] + min(pause, sc(SIDE_MAX)) <= SIDE_SHARE * te)  # plan.py's limit is 30%
            side_len = min(max(pause, sc(SIDE_MIN)), sc(SIDE_MAX)) if side else 0.0
            main = d - side_len
            fixed = b["at"].get(i, [])
            ls = lengths(main, mean, i, ramp=b["emo"] in ("build", "chase"), lim=lim)  # shorter as tension rises
            if b["emo"] == "release" and i == b["a"]:  # the shot right after the climax is the long one
                ls.insert(0, ls.pop(ls.index(max(ls))))
            if len(ls) < len(fixed) and main / len(fixed) >= lim[1]:
                ls = [main / len(fixed)] * len(fixed)
            shots = []
            for j, x in enumerate(ls):
                if j < len(fixed):
                    tpl = fixed[j]
                else:  # next pool line (or this sentence's own lines) not used in the last SPACING shots, if any
                    cand = b["pool"] or fixed
                    rec = set((hist + [s[1][0] for s in shots])[-SPACING:])
                    k = next((k for k in range(len(cand)) if cand[(pi + k) % len(cand)][0] not in rec), 0)
                    tpl = cand[(pi + k) % len(cand)]; pi += k + 1
                shots.append((x, tpl, False))
            if side:
                shots.append((side_len, b["side"][si % len(b["side"])], True)); si += 1
                side_t += side_len
            t, star = ts, max(range(len(shots)), key=lambda j_: shots[j_][0])  # '*' on the longest: rounding lands there
            for j, (x, (need, src, flt, aud), is_side) in enumerate(shots):
                a = {m_[0]: m_[1] for m_ in re.findall(r"A(\d)=(\S+)", aud)}
                if first:
                    a = {**{m_[0]: m_[1] for m_ in re.findall(r"A(\d)=(\S+)", b["aud"])}, **a}
                    if "7" not in a and mood and mood != music:
                        a["7"] = mood
                    if b["emo"] == "strike" and "8" not in a and not docs:
                        a["8"] = "hit"; sm["hit"] += 1
                    first = False
                if "6" not in a and t - last_nat >= NAT_GAP and x >= 1.5 and (kw := nat(flt)) \
                        and (kw != last_nat_kw or t - last_nat >= 2 * NAT_GAP):
                    a["6"] = kw; last_nat, last_nat_kw = t, kw; sm["a6"] += 1
                elif "6" in a:
                    last_nat, last_nat_kw = t, a["6"]
                if "7" in a:
                    music = a["7"]
                shot = {"dur": "*" if j == star else f"{x:.1f}", "need": need, "src": src, "flt": flt,
                        "aud": a, "side": is_side, "emo": b["emo"]}
                if need in hist[-SPACING:] and f"{b['a']}-{b['z']}" not in sm["repeat"]:
                    sm["repeat"].append(f"{b['a']}-{b['z']}")  # the beat has too few lines to keep the spacing
                out.append(shot)
                prev = shot
                hist.append(need)
                t += x
                sm["shots"] += 1
                sm["foot_s"] += x
                if is_side:
                    sm["side"] += 1; sm["side_s"] += x
    lines = []
    for x in out:
        if isinstance(x, dict):
            sm["a7"] += "7" in x["aud"] and x["aud"]["7"] != "off"
            aud = " ".join(f"A{k}={v}" for k, v in sorted(x["aud"].items()))
            lines.append(f"{x['dur']} | {x['need']} | {x['src']} | {x['flt']} | {aud}".rstrip())
        else:
            lines.append(x)
    return "\n".join(lines) + "\n", sm


def beats_text(work):
    parts = sorted((work / "beats_parts").glob("*.txt")) if (work / "beats_parts").is_dir() else []
    files = parts or [work / "beats.txt"]
    assert files[0].exists(), f"write {work / 'beats.txt'} (or beats_parts/01.txt ...) first"
    return "".join(p.read_text("utf-8").rstrip("\n") + "\n" for p in files)


def main_expand(folder):
    folder = Path(folder)
    cues, vo, vmsg = plan.narration(folder, wait=False)
    work = plan.ROOT / ".work" / "doc_edit" / plan.video_key(folder.parent)
    out = next((Path(a[6:]) for a in sys.argv if a.startswith("--out=")), work / "spec.txt")
    spec, sm = expand(beats_text(work), [c.t for c in cues], vo, vtype=(parse_name(folder.parent) or {}).get("code"))
    out.write_text("# generated by story.py expand from the beat sheet: edit the beats, expand again\n" + spec, "utf-8")
    emo = ", ".join(f"{k} {v}" for k, v in sm["emo"].items())
    print(f"expand: {len(cues)} sentences -> {sm['shots']} shots (beats: {emo}); side shots {sm['side']} "
          f"({sm['side_s']:.0f}s = {sm['side_s'] / max(sm['foot_s'], 1):.0%}); music cues {sm['a7']}, off before a strike "
          f"{sm['off']}, hits {sm['hit']}, riser {sm['riser']}, natural A6 {sm['a6']}, turns "
          f"{sm['turns']}; {vmsg}\n-> {out}")
    if sm["repeat"]:
        print(f"shot line back within {SPACING} shots (give the beat >= {SPACING + 1} lines) in beats: " + ", ".join(sm["repeat"]))


def selftest():
    assert story2_start("Intro 00:00–01:30 · Story 1 a 01:30–14:00 · Story 2 b 14:00–27:30") == 840.0
    assert story2_start("| Story 2 — b | 14:00–26:30 |") == 840.0 and story2_start("Story 2 later") is None
    # brief_s1.md: beats from story 2 on (with their sentences) out, every heading / visual-plan part kept
    b = ("## Timed screenplay\n**001 · 00:00.0–01:30.0** — hook\n  1 00:00.6 3.0s vo2.0 | a\n"
         "**009 · 14:00.0–15:00.0** — story 2\n  40 14:00.5 3.0s vo2.0 | b\n## Alternate edits\nx\n"
         "==== plan.md\n| 0.1-01 | 00:00.0 | 00:04.4 |\n")
    s1 = story1_only(b, 840.0)
    assert "| a" in s1 and "story 2" not in s1 and "| b" not in s1 and "## Alternate edits\nx" in s1 and "0.1-01" in s1
    assert story1_only(b, None) == b
    assert cast_tokens("[L] x", "act=run no=zebra", {"L": ["sp=lion", "no=cougar"]}) == "act=run no=zebra,cougar sp=lion"
    text = """# REGION africa
# CAST [L] sp=lion sex=female
# INTRO @3
# STORY 1 @3 no=river
>> 1-2 raw
## 1
* | hook a | real | sp=none size=wide | A7=tense
## 2
* | [L] hook b | any | act=run |
>> 3-4 calm A3=wind
[L] Lioness rests in the shade | sp=lion act=rest size=close_up
[L] Lioness watches the herd | size=wide sex=male
~ Grass in the wind | real | sp=none size=wide
>> 5 build
[L] Lioness stalks | act=stalk size=medium
>> 6 strike
6: [L] Lioness bursts out | real | act=attack size=medium
>> 7-8 release
[L] Lioness pants | act=rest size=close_up
"""
    starts = [0.0, 8.0, 16.0, 40.0, 64.0, 80.0, 92.0, 120.0]  # body shots 3-12 s (user 2026-12-20): sentences of 8-28 s
    vo = [(t, t + 6.0) for t in starts]
    spec, sm = expand(text, starts, vo, end=128.0)
    end, intro, blocks = plan.parse_spec(spec)
    slots = plan.build(starts, end or 128.0, blocks, intro)  # the expanded spec is valid for plan.py
    assert intro == 16.0 and "# STORY 1 00:16.00 no=river" in spec
    assert abs(sum(s["dur"] for s in slots) - 128.0) < 1e-6
    assert "sp=lion act=rest size=close_up sex=female" in spec  # cast tokens added
    assert "* | [L] hook b | any | act=run sp=lion sex=female |" in spec  # raw lines too (2026-11-05)
    assert cast_raw("# TURN", {"L": ["sp=lion"]}) == "# TURN" and cast_raw("## 2", {}) == "## 2"
    assert "sex=male" in spec and "sex=male sp=lion sex=female" not in spec  # the line's own sex wins
    s5 = [s for s in slots if s["line"] == 5]
    assert s5[-1]["audio"] and {"track": 7, "kw": ["off"]} in s5[-1]["audio"]  # music off before the strike
    assert {"track": 8, "kw": ["riser"]} in s5[-1]["audio"]
    s6 = [s for s in slots if s["line"] == 6]
    assert {"track": 8, "kw": ["hit"]} in s6[0]["audio"] and "## 6\n# TURN" in spec
    assert any(e["track"] == 7 and e["kw"] == ["calm"] for s in slots if s["line"] == 7 for e in s["audio"])
    side = [s for s in slots if s["need"] == "Grass in the wind"]
    assert side and all(s["start"] >= starts[s["line"] - 1] + 6.0 - 1e-6 for s in side)  # in the voice-free pause
    assert [e for s in slots if s["line"] == 3 for e in s["audio"] if e["track"] == 3] == [{"track": 3, "kw": ["wind"]}]
    s3 = [s for s in slots if s["line"] in (3, 4)]
    assert any(e["track"] == 6 for s in s3 for e in s["audio"])  # breathing on the resting close-up
    assert all(3.0 - 1e-6 <= s["dur"] <= 12.5 for s in slots if s["line"] > 2), [s["dur"] for s in slots]
    assert sm["turns"] == 1 and sm["hit"] == 1 and sm["off"] == 1
    # user 2026-12-20: every film cuts 3-12 s after the intro (vtypes.SHOT); the raw hook keeps its own lengths
    long_starts = [0.0, 8.0, 16.0, 40.0, 64.0, 80.0, 92.0, 120.0]
    long_vo = [(t, t + 6.0) for t in long_starts]
    fend = plan.film_end(150.0, long_vo)  # expand ends the film <= 8 s after the last word
    fspec, fsm = expand(text, long_starts, long_vo, end=fend, vtype="f2")
    fe, fi, fb = plan.parse_spec(fspec)
    body = [s for s in plan.build(long_starts, fend, fb, fi) if s["line"] > 2]
    assert all(3.0 <= s["dur"] <= 15.0 for s in body) and sum(s["dur"] for s in body) / len(body) > 6.0, \
        [s["dur"] for s in body]
    abody = [s for s in plan.build(long_starts, fend, plan.parse_spec(expand(text, long_starts, long_vo, end=fend)[0])[2],
                                   fi) if s["line"] > 2]
    # style 2 = docs: the same strike beats add no designed hit, riser, music drop or automatic turn
    assert [fsm[k] for k in ("hit", "riser", "off", "turns")] == [0] * 4, fsm
    assert story2_start("Intro 0:00–1:30 · Chapter 1 a 01:30–09:00 · Chapter 2 b 09:00–17:00") == 540.0
    assert [s["dur"] for s in abody] == [s["dur"] for s in body]  # one shot range in both styles
    # user 2026-12-20: every intro cuts 1.5-6 s (vtypes.INTRO_SHOT)
    docs = ("# REGION africa\n# INTRO @6\n>> 1-5 wonder\n[L] Lioness walks | sp=lion act=walk size=wide\n"
            "[L] Lioness looks | sp=lion act=look size=close_up\n[L] Lioness drinks | sp=lion act=drink size=medium\n"
            "[L] Lioness rests | sp=lion act=rest size=medium\n>> 6-8 calm\n[L] Lioness sleeps | sp=lion act=sleep size=wide\n"
            "[L] Lioness yawns | sp=lion act=rest size=close_up\n[L] Lioness grooms | sp=lion act=groom size=medium\n"
            "[L] Lioness sits | sp=lion act=look size=wide\n")
    def di(vt):
        _, i, b = plan.parse_spec(expand(docs, long_starts, long_vo, end=fend, vtype=vt)[0])
        return [s["dur"] for s in plan.build(long_starts, fend, b, i) if s.get("intro")]
    fi_, ai_ = di("f2"), di(None)
    assert fi_ == ai_ and all(1.5 - 1e-6 <= d <= 6.0 + 1e-6 for d in fi_), (fi_, ai_)
    # review 2026-12-15: a beat across the intro end takes each sentence's own range (plan.py judges per slot);
    # the clock form '# INTRO m:ss' counts too; a clock before a sentence start (A2 shifted by VO_START) snaps to it
    for head in ("# INTRO @4", "# INTRO 00:40.00", "# INTRO 00:35.00"):
        cross = (f"# REGION africa\n{head}\n>> 1-2 raw\n## 1\n* | hook a | real | sp=none size=wide |\n## 2\n"
                 "* | hook b | real | sp=none size=wide |\n>> 3-8 calm\n[L] Lioness rests | sp=lion act=rest size=close_up\n"
                 "[L] Lioness watches | sp=lion size=wide\n[L] Lioness yawns | sp=lion act=rest size=medium\n")
        ce, ci, cb = plan.parse_spec(expand(cross, long_starts, long_vo, end=fend, vtype="f2")[0])
        assert ci == 40.0, (head, ci)
        cs = plan.build(long_starts, fend, cb, ci)
        for s in cs:
            s["lim"] = shot_lim(s.get("intro"))
        plan.check_rhythm(cs)  # raises on a fa_-length shot judged by the f_ body bounds
    for bad, why in (("# REGION africa\n>> 1-7 calm\nx | sp=none\n", "missing [8]"),
                     (">> 1-8 calm\nx | sp=none\n>> 8 tense\ny | sp=none\n", "two beats"),
                     (">> 1-8 happy\nx | sp=none\n", "emotion")):
        try:
            expand(bad, starts, vo, end=128.0)
            raise SystemExit(f"selftest: no error for {why}")
        except AssertionError as e:
            assert why.split()[0] in str(e) or why in str(e), (why, str(e))
    # SPACING (user 2026-11-02): 4 lines -> no line back within 3 shots; 2 lines -> expand names the beat
    pool = lambda n: "".join(f"[L] Lioness shot {c} | sp=lion act=rest\n" for c in "abcd"[:n])  # noqa: E731
    spec4, sm4 = expand("# REGION africa\n>> 1-8 calm\n" + pool(4), starts, vo, end=128.0)
    e4, i4, b4 = plan.parse_spec(spec4)
    n4 = [s["need"] for s in plan.build(starts, e4 or 128.0, b4, i4)]
    assert len(n4) > 8 and all(n4[k] not in n4[max(0, k - SPACING):k] for k in range(len(n4))) and not sm4["repeat"], n4
    assert expand("# REGION africa\n>> 1-8 calm\n" + pool(2), starts, vo, end=128.0)[1]["repeat"] == ["1-8"]
    # natural sound (user 2026-12-15: dense, but only what a microphone there would hear)
    for flt, want in (("sp=lion act=call size=wide", "call"), ("sp=lion act=walk size=wide", None),
                      ("sp=lion act=walk size=medium", "footsteps,grass"), ("sp=zebra act=run size=aerial", None),
                      ("sp=zebra act=run size=wide count=many", "herd"), ("sp=lion act=fight size=close_up", "growl"),
                      ("sp=none size=wide", None), ("sp=lion act=rest size=close_up", "breathing"),
                      ("sp=lion act=walk", "footsteps,grass"), ("sp=monkey act=climb size=medium", "rustle"),
                      ("sp=eagle act=fly size=wide", None), ("sp=eagle act=fly size=close_up", "wings"),
                      ("sp=cheetah act=run size=wide", "footsteps"), ("sp=zebra act=fight size=medium", "footsteps"),
                      ("sp=zebra act=walk size=wide count=many", None),
                      ("sp=lion act=chase size=wide count=few", "footsteps"),  # a pack is no hoofed herd
                      ("sp=african_wild_dog act=run size=wide count=many", "footsteps")):
        assert nat(flt) == want, (flt, nat(flt), want)
    walk = ("# REGION africa\n>> 1-8 observe\n[L] Lioness walks | sp=lion act=walk size=medium\n"
            "[L] Lioness drinks | sp=lion act=drink size=close_up\n[L] Lioness on the ridge | sp=lion act=walk size=wide\n"
            "~ A bee eater calls | real | sp=bird act=call size=close_up\n")
    ws, wsm = expand(walk, long_starts, long_vo, end=fend, vtype="f2")
    we, wi, wb = plan.parse_spec(ws)
    a6 = [(s["start"], e["kw"]) for s in plan.build(long_starts, fend, wb, wi) for e in s["audio"] if e["track"] == 6]
    assert len(a6) >= 8 and ["drinking"] in [k for _, k in a6] and all(b[0] - a[0] >= NAT_GAP - 1e-6 for a, b in zip(a6, a6[1:])), a6
    assert all(b[0] - a[0] >= 2 * NAT_GAP - 1e-6 for a, b in zip(a6, a6[1:]) if a[1] == b[1]), a6
    assert ["call"] in [k for _, k in a6], a6  # the side shot's bird gets its own voice
    from dvr_cowork.vtypes import INTRO_SHOT
    hl = lengths(12.0, 2.0, 0, lim=INTRO_SHOT)
    assert len(hl) >= 5 and abs(sum(hl) - 12.0) < 1e-9 and min(hl) >= 1.5 and max(hl) - min(hl) > 0.4, hl
    for total, mean in ((30.0, scale(1.9, SHOT)), (30.0, scale(1.4, SHOT)), (13.0, 5.0)):
        fl = lengths(total, mean, 0, ramp=True, lim=SHOT)  # a chase: never under 3 s
        assert 3.0 - 1e-6 <= min(fl) and max(fl) <= 12.0 + 1e-6 and abs(sum(fl) - total) < 1e-6 and len(fl) > 1, fl
    assert min(lengths(30.0, 1.9, 0, ramp=True, lim=INTRO_SHOT)) >= 1.5  # intro chase flashes keep >= 1.5 s
    print("selftest ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a[:1] == ["--selftest"]:
        selftest()
    elif a[:1] == ["brief"] and len(a) > 1:
        brief(a[1])
    elif a[:1] == ["expand"] and len(a) > 1:
        main_expand(a[1])
    else:
        print(__doc__)
