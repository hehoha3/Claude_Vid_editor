"""Build the four wildlife-documentary files from one production source file.

usage: python build_four_files.py SOURCE.src.md OUT_DIR [--wpm 150] [--mp3 DIR | --durations-json FILE] [--check]

Source = '=== NAME' sections: META, BIBLE, SP_HEAD, SP_TAIL, VP_HEAD, VP_TAIL, SCENES.
SCENES, per scene:
  @ 1.4 | 04:30 | 05:30 | Title
  key: value          see, animals, sound, fn, clips, gate, audio, need (MUST/ALT/PENDING ...),
                      lead (s before first voice), tail (hold weight after last line), vend (mm:ss voice end limit),
                      music (intro per-second table), grid (bar start s + bar length s, intro only),
                      beat (action | transition | aftermath: pacing gap cap; default observation), visual_only (why a
                      longer rest is right: approved, weighted rests kept)
  - dur | size | picture / observable action | A5 natural sound | why the viewer keeps watching | flags
                      dur in s or '*' (= rest of the scene span, once); flags: ! key shot, long (<= 12 s),
                      black, cb (callback: other frames of a used clip)
  > NARRATION || VI || hold weight || @shot+offset   (narration in META lang: en (default) | es)
                      weight = share of the scene's spare time after this line; @3+0.5 pins the onset
                      0.5 s after shot 3 starts (picture-locked line; unpinned lines float around pins)
Onsets: planned from words at --wpm (+0.4 s) or conformed to measured 1.mp3..N.mp3 durations (--mp3 / --durations-json).
Placeholders in the text sections: {{shot:1.4-09}} = shot in-time, {{line:12}} = onset, {{budget}}, {{status}}, {{lastend}}.
--check: run every gate and print the report without writing files.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from dvr_cowork import duration, pacing  # noqa: E402  natural duration + narration pacing (input/plan.md, plan_2.md)
from dvr_cowork.videokey import channel_of  # noqa: E402
from dvr_cowork.vtypes import (MIN_MINUTES, SUBJECTS, body_of, intro_mix, intro_of, intro_ok,  # noqa: E402
                               parse as parse_name, screen_shot, stories)

END = 3600.0  # the film's planned end = where its last scene ends (the story decides; META target: is nominal)
LANGS = {"en": "English", "es": "Spanish"}  # narrator language (META lang:, user 2026-11-17)
REST_LIST, REST_HOOK = 3.0, 6.0
MIN_GAP, PIN_SLIP, HEADROOM = 0.2, 1.5, 0.10


def secs(t):
    m, s = t.split(":")
    return int(m) * 60 + float(s)


def stamp(x):
    x = int(round(x * 10, 6)) / 10  # floor to 0.1 so an onset is never later than planned
    return f"{int(x // 60):02d}:{x % 60:04.1f}"


def parse(src):
    parts = re.split(r"^=== (\w+)\s*$", src, flags=re.M)
    sec = {parts[i]: parts[i + 1].strip("\n") for i in range(1, len(parts), 2)}
    meta = dict(l.split(": ", 1) for l in sec["META"].splitlines() if l.strip())
    scenes = []
    for line in sec["SCENES"].splitlines():
        if line.startswith("@ "):
            sid, a, b, title = [x.strip() for x in line[2:].split("|")]
            scenes.append({"id": sid, "start": secs(a), "end": secs(b), "title": title, "lines": [], "shots": []})
        elif line.startswith("> "):
            bits = [x.strip() for x in line[2:].split("||")] + ["", ""]
            pin = re.fullmatch(r"@(\d+)([+-][\d.]+)?", bits[3]) if bits[3] else None
            scenes[-1]["lines"].append({"en": bits[0], "vi": bits[1], "w": float(bits[2] or 1),
                                        "pin": (int(pin[1]), float(pin[2] or 0)) if pin else None})
        elif line.startswith("- "):
            f = [x.strip() for x in line[2:].split("|")] + ["", "", ""]
            scenes[-1]["shots"].append({"dur": f[0], "size": f[1], "act": f[2], "snd": f[3], "hook": f[4],
                                        "flags": f[5].split()})
        elif re.match(r"^\w+: ", line):
            k, v = line.split(": ", 1)
            scenes[-1][k] = v.strip()
    return meta, sec, scenes


def probe(mp3_dir, n):
    out = []
    for i in range(1, n + 1):
        p = Path(mp3_dir) / f"{i}.mp3"
        if not p.is_file():
            sys.exit(f"missing {p}: need 1.mp3 .. {n}.mp3 in transcript order")
        if not (s := duration.media_s(p)):
            sys.exit(f"unreadable {p}: ffprobe gave no length")
        out.append(s)
    return out


def shot_bounds(named, sc):
    """vtypes.screen_shot of the film's type, intro bounds for 0.x scenes."""
    return screen_shot((named or {}).get("code"), sc["id"].startswith("0."))


def time_shots(sc, err, bounds=None):
    bounds = bounds or shot_bounds(None, sc)
    span = sc["end"] - sc["start"]
    fixed = sum(float(s["dur"]) for s in sc["shots"] if s["dur"] != "*")
    stars = [s for s in sc["shots"] if s["dur"] == "*"]
    if len(stars) > 1:
        err.append(f"{sc['id']}: more than one '*' shot")
    for s in stars:
        s["dur"] = round(span - fixed, 3)
    t = sc["start"]
    for i, s in enumerate(sc["shots"], 1):
        s["dur"] = float(s["dur"])
        s["id"] = f"{sc['id']}-{i:02d}"
        s["t"], t = t, t + s["dur"]
        lim = bounds[2] if "long" in s["flags"] else bounds[1]
        lo = 0.5 if "black" in s["flags"] else bounds[0]
        if not lo <= s["dur"] <= lim + 1e-6:
            err.append(f"{s['id']}: {s['dur']:.1f} s outside {lo}-{lim} s")
    if sc["shots"] and abs(t - sc["end"]) > 0.05:
        err.append(f"{sc['id']}: shots sum {t - sc['start']:.1f} s, span {span:.1f} s")
    if not sc["shots"]:
        err.append(f"{sc['id']}: no shots")


def time_voice(sc, first, err, warn=None, planned=True, cap=None):
    """Onsets: pinned lines on their shot; the others share the spare time between anchors by weight.
    cap(t, sc) (pacing policy, plan_2): weights shape the gaps, each at most the phase's preferred gap (a scene with
    `visual_only: <why>` keeps its weighted rests); the rest of the spare time stays before the next anchor / scene
    end, a visual-only rest the pacing report shows instead of narration spread thin.
    A pin is 'at or just after its shot': real audio may push it up to PIN_SLIP later (warning), more is an error.
    While planning, each pinned segment keeps HEADROOM of its voice time free so slower audio still fits."""
    warn = [] if warn is None else warn
    L = sc["lines"]
    if not L:
        return
    vend = secs(sc["vend"]) if sc.get("vend") else sc["end"]
    for l in L:
        if l["pin"]:
            k, off = l["pin"]
            if not 1 <= k <= len(sc["shots"]):
                err.append(f"{sc['id']}: pin @{k} has no shot")
                l["pin"] = None
            else:
                l["fix"] = sc["shots"][k - 1]["t"] + off
    if "fix" not in L[0]:
        L[0]["fix"] = sc["start"] + (0.6 if first else float(sc.get("lead", 1.5)))
    anchors = [i for i, l in enumerate(L) if "fix" in l] + [len(L)]
    for a, b in zip(anchors, anchors[1:]):
        t_b = L[b]["fix"] if b < len(L) else vend
        seg = L[a:b]
        weights = [l["w"] for l in seg]
        if b == len(L):
            weights[-1] = float(sc.get("tail", 1.5))
        voice = sum(l["d"] for l in seg)
        spare = t_b - L[a]["fix"] - voice
        if planned and b < len(L) and spare < HEADROOM * voice:
            warn.append(f"{sc['id']}: only {spare:.1f} s free before the pin of line {L[b]['n']} "
                        f"(< {HEADROOM:.0%} of {voice:.1f} s voice): slower audio would push it off its shot")
        t = L[a]["fix"]
        for l, w in zip(seg, weights):
            l["t"] = t
            g = max(spare, 0) * w / sum(weights)
            t += l["d"] + (min(g, cap(t + l["d"], sc)) if cap and not sc.get("visual_only") else g)
    for prev, l in zip(L, L[1:]):  # real audio longer than planned: slide forward, never overlap
        need = prev["t"] + prev["d"] + MIN_GAP
        if l["t"] < need:
            slip = need - l["t"]
            if l["pin"] and slip > PIN_SLIP:
                err.append(f"{sc['id']}: line {l['n']} would start {slip:.1f} s after its shot (max {PIN_SLIP} s): "
                           "split/shorten an earlier block (EN + VI) or move the pin")
            elif l["pin"]:
                warn.append(f"{sc['id']}: line {l['n']} slips {slip:.1f} s after its pinned shot")
            l["t"] = need


def rests(scenes, lines):
    """Voice-free intervals, cut at scene boundaries; each with the shots that play in it."""
    busy = [(l["t"], l["t"] + l["d"]) for l in lines]
    free, cur = [], 0.0
    for a, b in busy:
        if a > cur:
            free.append((cur, a))
        cur = max(cur, b)
    free.append((cur, END))
    for sc in scenes:
        sc["rests"] = []
        for a, b in free:
            a2, b2 = max(a, sc["start"]), min(b, sc["end"])
            if b2 - a2 >= REST_LIST:
                shots = [s for s in sc["shots"] if s["t"] < b2 - 0.05 and s["t"] + s["dur"] > a2 + 0.05]
                sc["rests"].append((a2, b2, shots))


CTA_VI = ("like", "đăng ký", "comment")  # the closing CTA's ideas (user 2026-12-13), checked on its VI text


def src_story(s):
    """Intro shot flag 'src:1' (story) / 'src:1.2-03' (that story shot, other frames) -> (story no, shot id | None)."""
    f = next((x[4:] for x in s["flags"] if x.startswith("src:")), "")
    m = re.fullmatch(r"(\d+)(?:\.\d+-\d+)?", f)
    return (int(m[1]), f if "." in f else None) if m else (None, None)


def intro_check(scenes, vtype=None, shot_at=None):
    """Intro contract (user 2026-12-13) -> (errors, review notes, mix line). 0.x scenes = the intro, its length in
    the type's vtypes.INTRO range (fa_ 30-75 s, f_ 80-100 s); scene keys `form:` (on 0.1: the opening form + why),
    `question:` (the scene that poses it), `cta:` (the last intro scene, its last line = the Like / subscribe /
    comment CTA); every picture shot (not black) has `src:`, the type's Story 1 share from Story 1 (fa_ >= 90 %, f_
    any story: vtypes.intro_mix); story 1's first scene has `link:` (what from the intro it continues). Story 1
    timing (action in its first 30 s, first event before 03:00) is a note: not every story has an attack."""
    intro = [sc for sc in scenes if sc["id"].startswith("0.")]
    if not intro:
        return [], [], ""
    err, note, end = [], [], intro[-1]["end"]
    (lo, hi), share = intro_of(vtype)["range"], intro_of(vtype)["story1"]
    if not intro_ok(end, vtype):
        err.append(f"intro ends {stamp(end)} = {end:.1f} s, outside {lo}-{hi} s (frame 0 to story 1): cut or add "
                   "real beats, never scenery padding")
    if not intro[0].get("form"):
        err.append(f"{intro[0]['id']}: no `form:` (the opening form chosen for this film + why)")
    q = [k for k, sc in enumerate(intro) if sc.get("question")]
    c = intro[-1]
    if not q:
        err.append("intro: no scene with `question:` (f_ the film's question, fa_ the one Story 1 sets up)")
    if not c.get("cta") or not c["lines"] or not all(w in c["lines"][-1]["vi"].lower() for w in CTA_VI):
        err.append(f"{c['id']}: the last intro scene needs `cta:` and its last line = the CTA "
                   f"(VI with {' / '.join(CTA_VI)})")
    shot_at = shot_at or {s["id"]: s for sc in scenes for s in sc["shots"]}
    pics = [s for sc in intro for s in sc["shots"] if "black" not in s["flags"]]
    ids = []
    for s in pics:
        k, ref = src_story(s)
        if k is None or k == 0 or (ref and (ref not in shot_at or ref.startswith("0."))):
            err.append(f"{s['id']}: needs `src:<story>` or `src:<story shot id>` (Story 1+, an existing body shot)")
            continue
        ids.append(k)
        if k != 1 and share:
            note.append(f"duyệt {s['id']} <- story {k}{' ' + ref if ref else ''}: only a motif match (same species / "
                        "behaviour / place), never narrated, never cut as the same animal or event")
    mix = intro_mix(ids, vtype) if ids else None
    if mix and not mix["ok"]:
        err.append(f"intro sources {mix['line']}: take Story 1 shots, or THIẾU for footage+AI / fewer shots")
    s1 = [sc for sc in scenes if sc["id"].startswith("1.")]
    if s1 and not s1[0].get("link"):
        err.append(f"{s1[0]['id']}: no `link:` (the detail / action / sound / question from the intro it continues, "
                   "with new information, not the intro again)")
    if s1 and body_of(vtype)["arc"] == "story":
        t1 = s1[0]["start"]
        act = [sc["start"] for sc in s1 if sc.get("beat") == "action"] + \
              [s["t"] for sc in s1 for s in sc["shots"] if "!" in s["flags"]]
        if not any(t <= t1 + 30 for t in act):
            note.append(f"story 1: no `beat: action` scene / ! shot in its first 30 s ({stamp(t1)}-{stamp(t1 + 30)})")
        if not any(t < 180 for t in act):
            note.append("story 1: first event (approach / clash / reversal / survival decision) not before 03:00")
    return err, note, mix["line"] if mix else ""


def chapters_of(scenes):
    """{k: [scenes k.x]} without the intro (0.x)."""
    out = {}
    for sc in scenes:
        k = sc["id"].split(".")[0]
        if k.isdigit() and int(k):
            out.setdefault(int(k), []).append(sc)
    return out


def topic_of(sc):
    """`topic: <kind> -- <what the chapter tells>` -> (kind, text); anything else -> (None, '')."""
    kind, _, text = sc.get("topic", "").partition(" -- ")
    kind = kind.strip().lower()
    return (kind, text.strip()) if kind in SUBJECTS and text.strip() else (None, "")


def body_check(scenes, vtype=None, meta=None):
    """Docs body contract (f_, user 2026-12-16) -> (errors, notes). META `subject: <kind>`; every chapter: `topic:
    <kind> -- <what it tells>` on its first scene, `takeaway:` on its last, at least one `fact: claim -- source --
    limit`. Chapter lengths are never judged, only listed. Story films (fa_, legacy): nothing."""
    if body_of(vtype)["arc"] != "docs":
        if vtype and (meta or {}).get("subject"):  # a docs source in a style 1 folder would be cut as a trailer
            return [f"META `subject:` = a docs film (style 2), but the folder says {vtype}: rename it ({vtype[:-1]}2_...)"], []
        return [], []
    err, kinds, lens = [], [], []
    if (meta or {}).get("subject", "").strip().lower() not in SUBJECTS:
        err.append(f"META: `subject:` must be one of {', '.join(SUBJECTS)}")
    for k, scs in chapters_of(scenes).items():
        kind, _ = topic_of(scs[0])
        if not kind:
            err.append(f"{scs[0]['id']}: no `topic: <kind> -- <what chapter {k} tells>` (kind: {', '.join(SUBJECTS)})")
        kinds.append(kind)
        lens.append(f"{k} {kind or '?'} {stamp(scs[-1]['end'] - scs[0]['start'])}")
        if not scs[-1].get("takeaway"):
            err.append(f"{scs[-1]['id']}: no `takeaway:` (what the viewer now knows, what stays open)")
        facts = [(sc["id"], sc["fact"]) for sc in scs if sc.get("fact")]
        if not facts:
            err.append(f"chapter {k}: no `fact:` (claim -- source -- limit)")
        err += [f"{i}: `fact:` needs 'claim -- source -- limit'" for i, f in facts
                if len([x for x in f.split(" -- ") if x.strip()]) != 3]
    note = ["chapters (length free): " + " | ".join(lens)] if lens else []
    if len(kinds) >= 3 and None not in kinds and len(set(kinds)) == 1:
        note.append(f"all {len(kinds)} chapters are '{kinds[0]}': vary what they are about, or check they do not repeat")
    return err, note


def build(src_path, out, check=False):
    global END
    meta, sec, scenes = parse(Path(src_path).read_text(encoding="utf-8"))
    intent = duration.parse(meta.get("target", "60"))  # "60" / "1h" natural, "exact 60", "55-70", "max 70"
    nominal, END = intent["nominal_s"] / 60, scenes[-1]["end"]
    named = parse_name(Path(out).parent) if out else None  # films before the f_ / fa_ prefixes keep their count
    floor = MIN_MINUTES * 60 if named and named["type"] else None
    rng = {**intent, **duration.ranges(intent, floor_s=floor)}
    lang = meta.get("lang", "en").strip().lower()
    if lang not in LANGS:
        sys.exit(f"META lang: {lang!r} - use en or es")
    code, lang_name = lang.upper(), LANGS[lang]
    err, warn = [], []
    check = check or "--report" in sys.argv
    # --wpm, else measured films of this voice (channel), else config wpm_<lang>
    wpm = float(sys.argv[sys.argv.index("--wpm") + 1]) if "--wpm" in sys.argv else duration.wpm(lang, channel_of(out))
    lines = [l for sc in scenes for l in sc["lines"]]
    for n, l in enumerate(lines, 1):
        l["n"] = n
        l["d"] = len(l["en"].split()) * 60 / wpm + 0.4
        if not l["vi"] or l["vi"] == l["en"] or l["vi"].isascii():
            err.append(f"line {n}: Vietnamese missing or untranslated: {l['vi'][:60]!r} (Claude writes it, SKILL.md C 4b)")
    status = f"PLANNED — onsets estimated from word counts at {wpm:.0f} wpm (+0.4 s per block); not yet conformed to audio"
    meas = None
    if "--mp3" in sys.argv:
        meas = probe(sys.argv[sys.argv.index("--mp3") + 1], len(lines))
    elif "--durations-json" in sys.argv:
        raw = json.loads(Path(sys.argv[sys.argv.index("--durations-json") + 1]).read_text(encoding="utf-8"))
        meas = [float(raw[str(i)]) for i in range(1, len(lines) + 1)] if isinstance(raw, dict) else [float(x) for x in raw]
    if meas:
        if len(meas) != len(lines):
            sys.exit(f"{len(meas)} durations for {len(lines)} voice blocks")
        for l, d in zip(lines, meas):
            l["d"] = d
        if not check:
            Path(src_path).with_name("durations.json").write_text(json.dumps(meas), encoding="utf-8")
        status = f"CONFORMED — onsets re-timed to the measured durations of 1.mp3 … {len(lines)}.mp3"

    # Off a :00 end (user 2026-12-09, silent): the last scene's latest shot with room grows 2-9 s (duration.nudge)
    last = scenes[-1]
    fixed = sum(float(s["dur"]) for s in last["shots"] if s["dur"] != "*")
    room = {i: shot_bounds(named, last)[2 if "long" in s["flags"] else 1] - (
            last["end"] - last["start"] - fixed if s["dur"] == "*" else float(s["dur"]))
            for i, s in enumerate(last["shots"]) if "black" not in s["flags"]}
    if room and (k := duration.nudge(rng, END, meta.get("slug"), max(room.values()))):
        s = last["shots"][max(room, key=lambda i: (room[i] >= k, i))]
        if s["dur"] != "*":  # a '*' shot grows with the span by itself
            s["dur"] = str(float(s["dur"]) + k)
        last["end"] = END = END + k

    # Pacing (plan_2): gaps capped per phase for new films; films already voiced (vo-sync) keep their timing
    pol = pacing.policy()
    pol = {**pol, "intro_s": max([sc["end"] for sc in scenes if sc["id"].startswith("0.")] or [pol["intro_s"]])}
    pace = pacing.version_for(Path(out).parent if named else None, meta.get("pacing")) if pol["enabled"] else 0
    cap = (lambda t, sc: pol["gaps"][pacing.zone(t, 0, float("inf"), pol, sc.get("beat"))][0]) if pace else None

    prev = 0.0
    for i, sc in enumerate(scenes):
        if abs(sc["start"] - prev) > 0.01:
            err.append(f"{sc['id']}: starts {stamp(sc['start'])}, previous ended {stamp(prev)}")
        prev = sc["end"]
        time_shots(sc, err, shot_bounds(named, sc))
        time_voice(sc, i == 0, err, warn, planned=not meas, cap=cap)
        if sc["lines"] and sc["lines"][-1]["t"] + sc["lines"][-1]["d"] > (secs(sc["vend"]) if sc.get("vend") else sc["end"]) + 0.05:
            err.append(f"{sc['id']}: last voice block runs past the scene's voice end")
        if not sc.get("need"):
            warn.append(f"{sc['id']}: no footage status (need:)")
    chk = rng if meas else {**rng, "range": [rng.get("plan_floor", rng["range"][0]), rng["range"][1]]}
    fit = duration.validate(chk, END)  # planned: >= plan_floor (1h: 63:00), the cut + measured voice shrink it
    if note := duration.advice(chk, fit):  # planned: the writer fixes the story; conformed: diagnostic only
        (err if not fit["ok"] and not meas else warn).append(
            f"runtime {duration.fmt(END)} for {intent['text']!r} ({intent['mode']}, {'range' if meas else 'planned'} "
            f"{'-'.join(map(duration.fmt, chk['range']))}): {note}")
    # story count from the runtime (user 2026-11-12, dvr_cowork.vtypes.stories): scene ids k.x, 0.x = intro
    ks = {int(sc["id"].split(".")[0]) for sc in scenes if sc["id"].split(".")[0].isdigit()} - {0}
    # a docs film (f_) has no fixed count: its outline decides
    if (named and named["type"] and body_of(named["code"])["arc"] == "story" and nominal >= MIN_MINUTES
            and not meta.get("stories_reason")):
        opts = [o["stories"] for o in stories(nominal, exact=intent["mode"] != "natural", vtype=named["code"])["options"]]
        if len(ks) not in opts:
            warn.append(f"{len(ks)} stories in {nominal:g} min; options {opts} (profile stories), "
                        "or a `stories_reason:` header line")
    # intro contract for new typed films while planning; films already voiced / before 2026-12-13 get it as warnings
    ierr, inote, imix = intro_check(scenes, (named or {}).get("code"))
    berr, bnote = body_check(scenes, (named or {}).get("code"), meta)
    ierr += berr
    (err if named and named["type"] and not meas else warn).extend(ierr)
    warn.extend(inote + [x for x in bnote if not x.startswith("chapters")])
    for a, b in zip(lines, lines[1:]):
        if a["t"] + a["d"] > b["t"] + 0.05:
            err.append(f"voice block {a['n']} overlaps block {b['n']} by {a['t'] + a['d'] - b['t']:.1f} s")
    seen = {}
    shots = [s for sc in scenes for s in sc["shots"]]
    for s in shots:
        key = re.sub(r"\W+", " ", s["act"].lower()).strip()
        if key in seen:
            err.append(f"{s['id']} repeats {seen[key]} (same picture): no repeated footage as filler")
        seen[key] = s["id"]
    rests(scenes, lines)
    for sc in scenes:
        for a, b, ss in sc["rests"]:
            if b - a >= REST_HOOK and not any(s["hook"] for s in ss):
                warn.append(f"{sc['id']} rest {stamp(a)}–{stamp(b)}: no shot says why the viewer keeps watching")
    longest = max(shots, key=lambda s: s["dur"])
    words = sum(len(l["en"].split()) for l in lines)
    voiced = sum(l["d"] for l in lines)
    last_end = lines[-1]["t"] + lines[-1]["d"]
    allrests = [r for sc in scenes for r in sc["rests"]]
    # projected pacing (doc-edit re-measures real speech on A2; vo-sync's ~3 s shift never changes an overlap test)
    vis = [[sc["start"], sc["end"], sc["visual_only"], "PENDING" in sc.get("need", "")]
           for sc in scenes if sc.get("visual_only")]  # scene key `visual_only: <why>` = an approved rest
    vis.append([END - 28, END, "channel ending: last line by E-0:28, final wide + end screen", False])
    pr = pacing.report([(l["t"], l["t"] + l["d"]) for l in lines], END, {"pacing": pol}, exceptions=vis,
                       beats=[(sc["start"], sc["end"], sc.get("beat")) for sc in scenes],
                       quality="PLANNED estimate" if not meas else "CONFORMED clip edges")
    qa = [f"- Status: **{status}**.",
          f"- Runtime: {duration.fmt(END)} (asked {intent['text']!r}, {intent['mode']}: {fit['status']}; range "
          f"{'-'.join(map(duration.fmt, rng['range']))}). Timing here is planned; the measured narrator and the cut decide.",
          *[f"- {x[0].upper()}{x[1:]}." for x in bnote if x.startswith("chapters")],
          f"- Scenes: {len(scenes)}, contiguous 00:00.0–{stamp(prev)}; every scene's shots add up to its span (checked to 0.05 s).",
          f"- Shots: {len(shots)}; median {sorted(s['dur'] for s in shots)[len(shots) // 2]:.1f} s; longest {longest['id']} {longest['dur']:.1f} s; "
          f"no shot over {shot_bounds(named, scenes[-1])[1]:.0f} s unless marked long (≤ {shot_bounds(named, scenes[-1])[2]:.0f} s, "
          "continuous action); no repeated picture.",
          f"- Voice: {len(lines)} blocks, {words} words, {voiced / 60:.1f} min ({voiced / END:.0%} of runtime); "
          f"{sum(1 for l in lines if l['pin'])} blocks pinned to picture; no overlaps; last block ends {stamp(last_end)}.",
          f"- Rests without narrator ≥ {REST_LIST:.0f} s: {len(allrests)}, total {sum(b - a for a, b, _ in allrests) / 60:.1f} min; "
          f"each listed with its shots, sound and viewer hook (rests ≥ {REST_HOOK:.0f} s are checked for a hook).",
          f"- Intro sources (picture shots, black not counted): {imix or 'no src: flags'}; a label count, "
          "same individual / same event is checked by eye (duyệt lines below).",
          f"- Pacing (rules v{pace}): " + pacing.text(pr).replace("\n", "\n  ")]
    qa += [f"- WARN: {w}" for w in warn] or ["- Warnings: none."]
    report = "\n".join(qa)
    if "--report" in sys.argv:  # planning table: what a writer needs to place shots and hooks, nothing else
        for sc in scenes:
            print(f"{sc['id']} {stamp(sc['start'])}-{stamp(sc['end'])} lines "
                  + " ".join(f"#{l['n']}@{l.get('t', 0) - sc['start']:.1f}+{l['d']:.1f}" for l in sc["lines"]))
            for a, b, ss in sc.get("rests", []):
                if b - a >= REST_HOOK and not any(s["hook"] for s in ss):
                    print(f"   no hook {stamp(a)}-{stamp(b)}: " + " / ".join(f"{s['id']} {s['act'][:40]}" for s in ss))
    if err:
        sys.exit("ERRORS:\n" + "\n".join(err) + "\n\n" + report)
    if check:
        print(report)
        return

    shot_at = {s["id"]: s for s in shots}

    def fill(text):
        def rep(m):
            k, v = m[1], m[2]
            if k == "shot":
                return stamp(shot_at[v]["t"])
            if k == "line":
                return stamp(lines[int(v) - 1]["t"])
            return {"budget": f"{words:,} words in {len(lines)} voice blocks ≈ {voiced / 60:.1f} min of voice "
                              f"({voiced / END:.0%} of runtime); the other {(END - voiced) / 60:.1f} min are the picture-and-sound "
                              f"passages listed under every scene",
                    "status": status, "lastend": stamp(last_end)}[k]
        return re.sub(r"\{\{(\w+)(?::([\w.-]+))?\}\}", rep, text)

    for sc in scenes:
        for k in ("see", "animals", "sound", "fn", "clips", "gate", "audio", "need"):
            sc[k] = fill(sc.get(k, ""))

    slug, out = meta["slug"], Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "transcript.md").write_text(
        "\n\n".join("\n".join(l["en"] for l in sc["lines"]) for sc in scenes if sc["lines"]) + "\n", encoding="utf-8")

    ts = [f"# {meta['title']} — Timestamp {code} / VI", "",
          f"{status}. One onset per voice block (1.mp3 … {len(lines)}.mp3). "
          f"{sum(1 for l in lines if l['pin'])} onsets are locked to picture events; the others float inside their scene "
          f"and are re-timed by `build_four_files.py --mp3 <mp3 folder>` once the audio exists.", "",
          f"## {lang_name}", ""]
    ts += [f"[{stamp(l['t'])}] {l['en']}" for l in lines]
    ts += ["", "## Vietnamese", ""]
    ts += [f"[{stamp(l['t'])}] {l['vi']}" for l in lines]
    (out / f"{slug}_Timestamp_{code}_VI.md").write_text("\n".join(ts) + "\n", encoding="utf-8")

    def shot_txt(s):
        return f"{s['id']} {stamp(s['t'])} {s['dur']:.1f} s {s['size']} — {s['act']}"

    sp = [fill(sec["SP_HEAD"]), "", "## Animal bible", "", sec["BIBLE"], "", "## Timed screenplay", "",
          "Beat line = `**NNN · in–out**`; every rest without narrator lists its shots (id, in, duration, size), the natural sound "
          "and why the viewer keeps watching. `*Narrator:*` lines carry the planned onsets.", ""]
    for n, sc in enumerate(scenes, 1):
        keys = [s for s in sc["shots"] if "!" in s["flags"]]
        sp += [f"**{n:03d} · {stamp(sc['start'])}–{stamp(sc['end'])}** — {sc['id']} {sc['title']}. {sc.get('see', '')}", "",
               f"*Animals / sex / young:* {sc.get('animals', '')}", "",
               f"**Sound / music:** {sc.get('sound', '')}", "",
               f"**Footage:** {sc.get('need', '')}", "",
               *[x for k in ("topic", "question", "fact", "takeaway") if sc.get(k) and not sc["id"].startswith("0.")
                 for x in (f"**{k.capitalize()}:** {sc[k]}", "")],
               f"**Shots:** {len(sc['shots'])} ({min(s['dur'] for s in sc['shots']):.1f}–{max(s['dur'] for s in sc['shots']):.1f} s)"
               + (f"; key shots: " + "; ".join(f"{s['id']} {stamp(s['t'])} {s['act']}" for s in keys) if keys else "") + ".", ""]
        if sc["rests"]:
            sp += ["**Without narrator:**", ""]
            for a, b, ss in sc["rests"]:
                hooks = [s["hook"] for s in ss if s["hook"]]
                snd = "; ".join(dict.fromkeys(s["snd"] for s in ss if s["snd"]))
                sp.append(f"- {stamp(a)}–{stamp(b)} ({b - a:.1f} s): " + " → ".join(
                    f"{s['id']} ({s['dur']:.1f} s) {s['act']}" for s in ss)
                    + f". *Sound:* {snd or 'scene bed'}. *Why watch:* {' / '.join(hooks) or 'continuation of the action above'}.")
            sp.append("")
        sp += [f"*Narrator:* [{stamp(l['t'])}] {l['en']}" for l in sc["lines"]] + [""] if sc["lines"] else \
            ["*Narrator:* none — picture and natural sound only.", ""]
    sp += [fill(sec["SP_TAIL"])]
    (out / f"{slug}_Screenplay_{code}.md").write_text("\n".join(sp) + "\n", encoding="utf-8")

    # intro: one row per second
    intro = [sc for sc in scenes if sc["id"].startswith("0.")]
    vp = [fill(sec["VP_HEAD"]), "", "## Animal bible", "", sec["BIBLE"], ""]
    if intro:
        vp += [f"## Intro cut map, every second ({stamp(intro[0]['start'])}–{stamp(intro[-1]['end'])})", "",
               "Shot = what is on screen during that second (a cut inside the second is shown as `→`). "
               "Music bars are a 120 BPM planning grid; `/doc-edit intro` fits the real track and moves cuts onto its beats.", "",
               "| s | Shot | Source | Picture | Narrator | Music |", "| --- | --- | --- | --- | --- | --- |"]
        ishots = [s for sc in intro for s in sc["shots"]]
        for t in range(int(intro[0]["start"]), int(intro[-1]["end"])):
            on = [s for s in ishots if s["t"] < t + 1 - 1e-6 and s["t"] + s["dur"] > t + 1e-6]
            sc = next(x for x in intro if x["start"] <= t < x["end"])
            vo = next((l for l in lines if l["t"] <= t + 0.95 and l["t"] + l["d"] > t), None)
            vtxt = "" if not vo else (f"#{vo['n']} starts {stamp(vo['t'])}: {vo['en']}" if int(vo["t"]) == t else f"#{vo['n']} …")
            if sc.get("grid"):
                g0, gl = map(float, sc["grid"].split())
                mus = f"bar {int((t - g0) // gl) + 1}" + (" ↓downbeat" if abs((t - g0) % gl) < 1e-6 else "")
            else:
                mus = sc.get("music", "")
            pic = " → ".join(s["act"] for s in on if s["t"] >= t - 1e-6) or "(continues)"
            srcs = " → ".join("black" if "black" in s["flags"] else f"S{k} {ref} {stamp(shot_at[ref]['t'])}"
                              if ref in shot_at else f"S{k}" if k else "?" for s, (k, ref) in ((s, src_story(s)) for s in on))
            vp.append(f"| {t // 60:02d}:{t % 60:02d} | {' → '.join(s['id'] for s in on)} | {srcs} | {pic} | {vtxt} | {mus} |")
        vp.append("")
    vp += ["## Footage status", "",
           "MUST = the scene cannot be cut as written without this footage. ALT = a named fallback keeps the voice. "
           "PENDING = cannot be locked before the clips exist (outcome, species name or callbacks decide the wording or the cut).", "",
           "| Status | Scenes |", "| --- | --- |"]
    for tag in ("MUST", "ALT", "PENDING"):
        vp.append(f"| {tag} | " + "; ".join(f"{sc['id']} {sc['need']}" for sc in scenes if tag in sc.get("need", "").split("—")[0]) + " |")
    vp += ["", f"## Cut map, every shot (00:00–{stamp(END)[:-2]})", "",
           "Flags: ! key shot (must exist), long = continuous take up to 12 s, cb = callback (other frames of a clip used earlier, never the same frames), black = black slug. "
           "Voice = narrator blocks heard over the shot (planned).", "",
           "| Shot | In | Out | Dur | Size | Picture / observable action | A5 natural sound | Voice | Flags |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for sc in scenes:
        for s in sc["shots"]:
            vo = [str(l["n"]) for l in sc["lines"] if l["t"] < s["t"] + s["dur"] and l["t"] + l["d"] > s["t"]]
            vp.append(f"| {s['id']} | {stamp(s['t'])} | {stamp(s['t'] + s['dur'])} | {s['dur']:.1f} | {s['size']} | {s['act']} | "
                      f"{s['snd']} | {','.join(vo) or '—'} | {' '.join(s['flags'])} |")
    vp += ["", "## Beat table (footage index)", "",
           "| Beat / time | Clip requirements and direction | Animals / sex / young | Story function | Source and continuity gate | Audio and fallback | Footage |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for sc in scenes:
        vp.append(f"| {sc['id']} {stamp(sc['start'])[:5]}–{stamp(sc['end'])[:5]} {sc['title']} | {sc.get('clips', '')} | "
                  f"{sc.get('animals', '')} | {sc.get('fn', '')} | {sc.get('gate', '')} | {sc.get('audio', '')} | {sc.get('need', '')} |")
    vp += ["", "## Production QA (generated)", "", report, "", fill(sec["VP_TAIL"])]
    (out / f"{slug}_Visual_Edit_Plan_EN.md").write_text("\n".join(vp) + "\n", encoding="utf-8")
    print(report)
    # the skill's own contract check, run on what was just written
    cmd = [sys.executable, str(Path(__file__).with_name("validate_four_files.py")), str(out),
           "--target-minutes", f"{END / 60:.6f}", "--wpm", f"{wpm:g}"]
    if meas:
        cmd += ["--durations-json", str(Path(src_path).with_name("durations.json"))]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    print("validator:", (r.stdout + r.stderr).strip().replace("\n", " | "))
    if r.returncode:
        sys.exit("validator failed")
    if named:  # the video's duration manifest (doc-edit / done read it); measured MP3s also teach the voice's wpm
        voice_s = sum(l["d"] for l in lines)
        duration.record(Path(out).parent, intent, floor_s=floor, lang=lang, planned_s=END,
                        estimated_narrator_s=None if meas else voice_s, narrator_s=voice_s if meas else None,
                        narrator_wpm=round(words * 60 / voice_s, 1) if meas else None, pacing_version=pace,
                        pacing_exceptions=vis)


SELFTEST = """=== META
slug: Test_Film
title: Test Film
target: 0.5-0.75
=== BIBLE
| ID | Species | Sex / age | Young | Markers | metaphor |
=== SP_HEAD
# Test — strike at {{shot:1.1-03}}, {{budget}}
=== SP_TAIL
end {{lastend}}
=== VP_HEAD
# Test plan
=== VP_TAIL
tail
=== SCENES
@ 0.1 | 00:00 | 00:10 | Open
need: ALT — any
grid: 0 2
- 5.0 | W | river at dawn | water | calm start |
- * | M | herd walking | hooves | |
> The river is calm. || Dòng sông yên ả.
@ 1.1 | 00:10 | 00:30 | Strike
need: MUST — the lunge
- 4.0 | W | herd drinking | lapping | |
- 4.0 | C | wake closing | hiss | tension |
- 3.0 | W | the lunge | splash | climax | !
- 4.0 | M | herd scattering | hooves | relief |
- * | W | river smoothing over | lapping | |
> The wake stops. || Vệt sóng dừng lại. ||  || @2
> It misses. || Nó vồ trượt. ||  || @4+0.2
"""


def selftest():
    import tempfile
    f, fa = parse_name("f2_en_africa_151226_1"), parse_name("fa_en_africa_151226_1")  # user 2026-12-15: f_ cuts 4-12 s
    assert shot_bounds(f, {"id": "1.2"}) == (3.0, 12.0, 15.0) and shot_bounds(f, {"id": "0.1"}) == (2.0, 8.0, 12.0)
    assert shot_bounds(fa, {"id": "1.2"}) == shot_bounds(None, {"id": "1.2"}) == shot_bounds(fa, {"id": "0.1"}) == (0.8, 8.0, 12.0)
    sc = {"id": "1.2", "start": 0.0, "end": 12.0, "shots": [{"dur": "2.0", "flags": []}, {"dur": "*", "flags": []}]}
    e = []; time_shots(dict(sc, shots=[dict(s) for s in sc["shots"]]), e, shot_bounds(f, sc))
    assert e and "outside 3.0-12.0" in e[0], e
    e = []; time_shots(dict(sc, end=9.0, shots=[dict(s) for s in sc["shots"]]), e)  # fa_: the 2 s shot is fine
    assert not e, e
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "t.src.md"
        src.write_text(SELFTEST, encoding="utf-8")
        build(src, Path(d) / "out")
        ts = (Path(d) / "out" / "Test_Film_Timestamp_EN_VI.md").read_text(encoding="utf-8")
        assert "[00:00.6] The river is calm." in ts and "[00:14.0] The wake stops." in ts, ts
        assert "[00:21.2] Nó vồ trượt." in ts  # pinned 0.2 s after shot 1.1-04 (00:21.0)
        sp = (Path(d) / "out" / "Test_Film_Screenplay_EN.md").read_text(encoding="utf-8")
        assert "strike at 00:18.0" in sp and "**002 · 00:10.0–00:30.0**" in sp
        vp = (Path(d) / "out" / "Test_Film_Visual_Edit_Plan_EN.md").read_text(encoding="utf-8")
        assert "| 00:00 | 0.1-01 | ? |" in vp and "| MUST | 1.1" in vp
        bad = SELFTEST.replace("|| @4+0.2", "|| @2+0.1")  # second line pinned 0.1 s after the first: slips 1.7 s
        src.write_text(bad, encoding="utf-8")
        try:
            build(src, Path(d) / "out2", check=True)
            raise AssertionError("a pin pushed 1.7 s off its shot was not caught")
        except SystemExit as e:
            assert "after its shot" in str(e), e
        src.write_text(SELFTEST.replace("Nó vồ trượt.", "It misses."), encoding="utf-8")  # VI left in English
        try:
            build(src, Path(d) / "out3", check=True)
            raise AssertionError("untranslated Vietnamese was not caught")
        except SystemExit as e:
            assert "untranslated" in str(e), e
        es = SELFTEST.replace("target: 0.5-0.75", "target: 0.5-0.75\nlang: es").replace("The river is calm.", "El río está en calma.")
        src.write_text(es, encoding="utf-8")
        build(src, Path(d) / "es")  # the validator inside must accept the ES names
        names = sorted(x.name for x in (Path(d) / "es").iterdir())
        assert names == ["Test_Film_Screenplay_ES.md", "Test_Film_Timestamp_ES_VI.md",
                         "Test_Film_Visual_Edit_Plan_EN.md", "transcript.md"], names
        ts = (Path(d) / "es" / "Test_Film_Timestamp_ES_VI.md").read_text(encoding="utf-8")
        assert "## Spanish" in ts and "## English" not in ts and "[00:00.6] El río está en calma." in ts, ts
        src.write_text(es.replace("lang: es", "lang: fr"), encoding="utf-8")
        try:
            build(src, Path(d) / "fr", check=True)
            raise AssertionError("lang: fr was not refused")
        except SystemExit as e:
            assert "use en or es" in str(e), e
    intro_selftest()
    print("selftest ok")


def intro_selftest():
    """Intro contract at 30 / ~50 / 75 s passes, 76 s fails; 18 + 2 sources pass, 17 + 3 fail; CTA / link checked."""
    cta = {"en": "Thanks for watching ...", "vi": "Cảm ơn đã xem, hãy Like và Đăng ký kênh, comment nếu bạn yêu hoang dã."}

    def film(end, other=2, n=20):
        ids = ["src:1.1-01"] * (n - other) + ["src:2.1-01"] * other
        intro = [{"id": "0.1", "start": 0.0, "end": end, "form": "danger coming: the flood rises", "question": "will she cross?",
                  "cta": "yes", "lines": [cta],
                  "shots": [{"id": f"0.1-{i:02d}", "t": i * end / n, "flags": [f]} for i, f in enumerate(ids)]}]
        s1 = {"id": "1.1", "start": end, "end": end + 60, "link": "the same rising water", "beat": "action", "lines": [],
              "shots": [{"id": "1.1-01", "t": end, "flags": []}]}
        s2 = {"id": "2.1", "start": end + 60, "end": end + 99, "lines": [], "shots": [{"id": "2.1-01", "t": end + 60, "flags": []}]}
        return intro + [s1, s2]

    for end in (30.0, 50.0, 75.0):
        e, note, mix = intro_check(film(end))
        assert not e and mix.startswith("Story 1: 18/20"), (end, e)
        assert len([x for x in note if x.startswith("duyệt")]) == 2, note  # other-story shots go to review
    assert any("outside 30-75" in x for x in intro_check(film(76.0))[0])
    assert any("FAIL" in x for x in intro_check(film(70.0, other=3))[0])
    f = film(70.0)
    f[0]["lines"] = [{"en": "x", "vi": "Cảm ơn đã xem."}]
    f[1]["link"] = ""
    e = intro_check(f)[0]
    assert any("CTA" in x for x in e) and any("link:" in x for x in e), e
    f = film(70.0)
    f[0]["shots"][0]["flags"] = ["black"]  # black is not counted: 17 + 2 of 19 picture shots, need ceil(17.1) = 18
    assert intro_check(f)[2] == "Story 1: 17/19, Other: 2/19 (need >= 18) FAIL", intro_check(f)[2]
    # user 2026-12-16: f_ docs intro 80-100 s, shots from any story, no motif review notes
    e, note, mix = intro_check(film(90.0, other=12), "f2")
    assert not e and not [x for x in note if x.startswith("duyệt")] and "Other: 12/20" in mix, (e, note, mix)
    assert any("outside 80-100" in x for x in intro_check(film(76.0), "f2")[0])
    assert any("outside 30-75" in x for x in intro_check(film(90.0))[0])
    # f_ = docs: no "action within 30 s / first event before 03:00" notes; subject + topic / fact / takeaway instead
    calm = film(90.0)
    calm[1]["beat"] = ""
    assert not intro_check(calm, "fa2")[1] and any("first event" in x for x in intro_check(calm)[1])

    def docs(*kinds, mins=(4, 11, 7)):  # chapters of very different lengths: never an error
        out, t = [{"id": "0.1", "start": 0.0, "end": 90.0}], 90.0
        for k, (kind, m) in enumerate(zip(kinds, mins), 1):
            out.append({"id": f"{k}.1", "start": t, "end": t + m * 60, "topic": f"{kind} -- t{k}", "takeaway": "x",
                        "fact": "claim -- source -- limit"})
            t += m * 60
        return out
    e, n = body_check(docs("place", "animal", "issue"), "f2", {"subject": "place"})
    assert not e and n == ["chapters (length free): 1 place 04:00.0 | 2 animal 11:00.0 | 3 issue 07:00.0"], (e, n)
    assert any("vary" in x for x in body_check(docs("animal", "animal", "animal"), "f2", {"subject": "animal"})[1])
    assert body_check([{"id": "1.1"}]) == ([], [])  # fa_ / legacy: no docs contract
    bad = body_check([{"id": "1.1", "start": 0, "end": 60, "topic": "lion", "fact": "claim only"}], "f2", {})[0]
    assert body_check([], "f1", {"subject": "place"})[0] and not body_check([], "fa2", {"subject": "place"})[0]
    assert len(bad) == 4, bad  # subject, topic, takeaway, fact


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    if "--selftest" in sys.argv:
        selftest()
    else:
        build(sys.argv[1], sys.argv[2], check="--check" in sys.argv)
