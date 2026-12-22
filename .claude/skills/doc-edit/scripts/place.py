"""doc-edit step 3: plan.json -> the video's timeline channN_vidK (created when missing): V1 clips, audio A3-A9, markers (backup first).

    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/place.py <video> [--replace] [--dry-run] [--video-only] [--a1-only]

<video> = name of the video folder (.work/doc_edit/<video>/plan.json from plan.py).
Refuses if V1 or A3-A9 already hold clips; --replace clears those tracks (after the backup). A2 is never touched.
--fill (after a re-plan with new footage): keeps every existing item, places only the plan's clips whose V1 range
is still empty (+ their A1 if free), removes the markers of those slots only; audio tracks untouched.
--fill --until <s>: only slots starting before <s> (e.g. a re-cut opening, the rest of the film's empty slots wait).
A new video (user 2026-10-31: intro in the same run, no separate /doc-edit intro) = intro.py, plan.py, then a plain
place: intro + body at once. The intro music (its source file, user 2026-10-26: no fitted file) goes into bin
"5. Audio/Music" (user 2026-11-05) as intro.py's bar pieces back to back on A7, short fades at the joints, the tail fade on the last, the 1 s
from black; story 1's bed pre-laps the black before story 1 on A5 (prelap()).
--skip-intro: nothing before the plan's intro end (videos placed before 2026-10-31 left 0:00-intro empty).
--from <s> [--replace] (user 2026-12-18, chapters inserted after a re-plan): V1 / A1 / A3-A9 / markers only from <s> on;
items starting earlier stay. --replace deletes only the items starting at or after <s>. Audio = the whole film's events
cut at <s> (a bed / song already running goes on), after an old item that crosses <s> on that track (from_range()); the
first V1 shot reaches back to the last kept shot over a hole <= SEAM s (seam()).
--intro: only 0:00 -> the plan's intro end, on V1 / A1 / A3-A9 + its markers; that range must be empty (an intro
re-cut, or the videos placed with --skip-intro).
Every run: audio at 0:00 fades in EDGE_IN, at the video end out EDGE_OUT (not A2); then black_fades() sets the V1
joins: the 4 black fades (from black on the first shot + story 1, to black at the intro end + the end) as fade handles
(resolve_ops.apply_fades), every style (user 2026-12-17); style 2 adds Cross Dissolves on the other cuts (2026-12-16).
Multi-channel project: plan.json's video_dir D:/Chann_N_*/... -> bins and timeline channN_vidK inside bin Chann_N (resolve_ops).
Audio rules: A3/A4 entry = bed change, the bed alternates A3/A4 with BED_OVERLAP crossfades until the next change;
A5 / A7 run from their slot until the next entry on that track, 'off', or the timeline end (looped by
re-placing the file); A1 = own audio of every AI clip in the intro + story 1 of a footage+AI film (a1_ok()) at A1_DB (--a1-only adds just that where A1 is free, nothing else touched); A6 = its slot only; A8 = natural SFX, A9 = designed SFX (riser / impact / whoosh...), one hit at the slot start, busy -> dropped.
A5 (Ambience 3) also carries the music crossfades (user 2026-11-09): where A7 changes song, the old song goes on for
MUSIC_XF s on A5 (at A7's level, fading out) under the new one's fade-in; A5 busy there -> a plain A7 fade.
"""
import datetime as dt, json, os, re, subprocess, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from dvr_cowork.config import load_config  # noqa: E402
from dvr_cowork.resolve_conn import connect  # noqa: E402
from dvr_cowork.videokey import video_key  # noqa: E402
from dvr_cowork.resolve_ops import (_norm, audio_bin, ensure_audio_track, ensure_bin, file_path, find_bin, import_path, pool_root, use_channel,  # noqa: E402
                                    find_timeline, get_project, timeline_fps, timeline_label, video_timeline, ai_bin_path, v1_clips)

# starting levels (integrated LUFS per clip); final mix is done by ear in Fairlight
TARGET = {3: -32, 4: -32, 5: -34, 6: -36, 7: -26, 8: -22, 9: -22}  # A6 -36: user 2026-12-17 (-28 was too loud)
# user 2026-11-14 (footage + footage+AI): after the intro A7 is only a background bed under the narrator, low but
# still heard; the intro music keeps TARGET[7].
A7_BODY = -36


def level(tr, start, body):
    """Starting LUFS of an audio piece: A7 starting at / after the body (story 1, intro_end) -> A7_BODY."""
    return A7_BODY if tr == 7 and body is not None and start >= body - 0.05 else TARGET[tr]
BED_OVERLAP = 4.0
SFX_TAIL = 2.0  # s an A8/A9 hit may run past the end of its slot
A1_DB = -12  # AI clips bring their own audio to A1, this much below the clip level (user rule 2026-10-09)


def a1_ok(s, plan):
    """An AI clip's own audio goes on A1 in the intro + story 1 (plan.py open_ok) of every footage+AI film, any
    runtime. Items already on A1 are never removed. `plan` kept for callers."""
    return s.get("source") == "ai" and bool(s.get("open_ok"))
FADE = {3: 4.0, 4: 4.0, 5: 2.0, 6: 0.5, 7: 3.0, 8: 0.0, 9: 0.0}
EDGE_IN, EDGE_OUT = 1.0, 3.0  # s: the video opens from black / ends to black on every track but A2 (user 2026-10-26)
BIRD_ON, BIRD_OFF = 30.0, 30.0  # s: a birds bed = one bird file this long, then the non-bird bed, next time another bird (user 2026-10-27)
PRELAP = 4.0  # s: --intro, story 1's bed on A5 fades in this long before the black after the intro (user 2026-10-26)
MUSIC_XF = 4.0  # s: the old song's tail on A5 at a music change (user 2026-11-09)
# A8 natural / A9 designed SFX (user 2026-11-09): D:\Audio_lib\SXF\* or one of these words in the file name = designed
DESIGNED = re.compile(r"[\\/]SXF[\\/]|(?<![a-z])(riser|impact|hit|boom|braam|whoosh|swell|stinger|sub ?drop|reverse|trailer)", re.I)
# video bins by what the clip shows (user 2026-10-22): attack / run first, everything else Other. audio: audio_bin(track)
BINS = {"other": "1. Other_roll", "attack": "2. Attack_roll", "run": "3. Run_roll"}
ATTACK, RUN = {"attack", "hunt", "chase", "catch", "fight"}, {"run"}  # tag "action" values (chase / catch = old hunt)
# untagged clips: the folder / file name (africa AI_copyright\AI\Chạy\...)
ATTACK_RE, RUN_RE = r"attack|hunt|fight|kill|tấn công|săn", r"(?<![a-z])run|chase|chạy|đuổi"
_ACTS = {}
MARK = {"THIEU": "Red", "WEAK": "Yellow", "FALLBACK": "Cyan", "GFX": "Blue"}


def bin_index(folder, out=None):
    """{normalised file path: media pool item} of a bin and all its sub-bins (resolve_ops.find_clip, walked once)."""
    out = {} if out is None else out
    for c in (folder.GetClipList() or []) if folder else []:
        try:
            out.setdefault(_norm(c.GetClipProperty("File Path")), c)
        except Exception:  # noqa: BLE001  same tolerance as find_clip
            continue
    for sub in (folder.GetSubFolderList() or []) if folder else []:
        bin_index(sub, out)
    return out


def clip_actions(path):
    """Tag actions of an indexed video clip (every video root's index, read once); [] when untagged / unknown."""
    if not _ACTS:
        sys.path.insert(0, str(ROOT / ".claude/skills/scan-source/scripts"))
        from scan_source import ROOTS, index_of
        for root, kind, _ in ROOTS.values():
            if kind == "video" and index_of(root).exists():
                for c in json.loads(index_of(root).read_text("utf-8"))["clips"].values():
                    _ACTS[_norm(str(root / c["path"]))] = (c.get("tags") or {}).get("action") or []
        _ACTS.setdefault("", [])
    return _ACTS.get(_norm(path), [])


def kind_of(path, acts):
    """attack | run | other: tags first (attack wins over run), else words in the folder / file name."""
    a = set(acts)
    if a:
        return "attack" if a & ATTACK else "run" if a & RUN else "other"
    p = path.lower()
    return "attack" if re.search(ATTACK_RE, p) else "run" if re.search(RUN_RE, p) else "other"


def video_bin(s):
    """AI / generated clip -> the video's own "4. AI_roll/vidK" (user 2026-12-17), real footage -> 1-3 by action."""
    return ai_bin_path() if s.get("source") == "ai" else BINS[kind_of(s["path"], clip_actions(s["path"]))]


def rebin():
    """Move every clip of the three video bins (and their sub-bins) into the bin its actions say; nothing else."""
    resolve = connect(load_config())
    pm, project = get_project(resolve)
    mp = project.GetMediaPool()
    bins = {k: ensure_bin(mp, v) for k, v in BINS.items()}
    moves, n = defaultdict(list), 0

    def walk(folder):
        nonlocal n
        for c in folder.GetClipList() or []:
            p = file_path(c)
            if not p or c.GetClipProperty("Type") in ("Timeline", "Compound", "Audio"):
                continue
            n += 1
            k = kind_of(p, clip_actions(p))
            if folder.GetUniqueId() != bins[k].GetUniqueId():
                moves[k].append(c)
        for sub in folder.GetSubFolderList() or []:
            walk(sub)
    for b in bins.values():
        walk(b)
    for k, cl in moves.items():
        assert mp.MoveClips(cl, bins[k]), f"MoveClips into {BINS[k]} failed"
    pm.SaveProject()
    count = {k: len(b.GetClipList() or []) for k, b in bins.items()}
    print(f"video clips {n}; moved {sum(map(len, moves.values()))} "
          + ", ".join(f"-> {BINS[k]} {len(v)}" for k, v in moves.items())
          + " | now " + ", ".join(f"{BINS[k]} {v}" for k, v in count.items()))


def loudness(path, cache):
    if path not in cache:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
        cache[path] = float(m[-1]) if m else None
    return cache[path]


def bed_pieces(cue, p, dur, last, on=BIRD_ON, off=BIRD_OFF):
    """Endless (path, file length, max s on its own) for one A3/A5 cue. A birds cue with plan.py's "birds" / "rest"
    (user 2026-10-27: no bird file looped) alternates BIRD_ON s of a bird file and BIRD_OFF s of the non-bird bed, each
    bird stretch the next file, never the one heard last (last = [path], shared by all cues); else p looped."""
    birds, rest = cue.get("birds"), cue.get("rest")
    if not birds:
        while True:
            yield p, dur, dur
    k = 0
    while True:
        if birds[k % len(birds)][0] == last[0] and len(birds) > 1:
            k += 1
        bp, bd = birds[k % len(birds)]
        last[0], k = bp, k + 1
        yield bp, bd, on
        if rest:
            yield rest[0], rest[1], off


def audio_events(slots, end):
    """-> list of (track, start, length, path, src_in) pieces, seconds."""
    out, spans = [], defaultdict(list)  # track -> [(start, path|None)]
    for s in slots:
        for e in s["audio"]:
            tr = 3 if e["track"] in (3, 4) else e["track"]
            if tr in (3, 5, 7):  # 'at': the intro music starts on the impact's hit (2026-11-06)
                spans[tr].append((s["start"] + e.get("at", 0.0), e.get("path") if e.get("status") == "OK" else None))
            elif e.get("status") == "OK":
                # A6 = its slot; A8/A9 hits ring at most SFX_TAIL into the next shot (a 104 s water file once ran
                # from 12:34 to 14:19 over three other scenes); the impact: its riser from src_in, own fades
                ln = min(e["dur"], s["dur"] + (SFX_TAIL if tr in (8, 9) else 0))
                if tr in (8, 9):  # natural -> A8, designed (file / folder or cue keyword) -> A9
                    tr = 9 if DESIGNED.search(f'{e["path"]} {" ".join(e.get("kw", []))}') else 8
                out.append([tr, s["start"], ln, e["path"], e.get("src_in", 0.0)] + ([tuple(e["fades"])] if e.get("fades") else []))
    i = 0  # bed piece counter, global so a bed change lands on the other track
    last_bird, tails = [None], []
    for tr, ch in spans.items():
        ch.append((end, None))
        for (t0, p), (t1, p1) in zip(ch, ch[1:]):
            if not p:
                continue
            cue = next(e for s in slots for e in s["audio"] if e.get("path") == p)
            dur = cue["dur"]
            if tr == 7 and cue.get("pieces"):  # intro.py: the source's bar pieces back to back, timeline fades
                t, xs = t0, cue["pieces"]
                for i, (a, b) in enumerate(xs):
                    ln = min(b - a, t0 + dur - t)
                    if ln <= 0:
                        break
                    last = i == len(xs) - 1 or t + ln >= t0 + dur - 1e-6
                    out.append([7, t, ln, p, a, (cue["xf"] if i else 0.0, cue["fade"] if last else cue["xf"])])
                    t += ln
                continue
            if tr == 7:  # music plays once, never looped
                out.append([7, t0, min(dur, t1 - t0), p, 0.0])
                if p1 and t1 < end and dur > t1 - t0 + MUSIC_XF:  # cut by the next song: its tail -> A5 crossfade
                    tails.append((out[-1], [5, t1, MUSIC_XF, p, t1 - t0, (0.0, MUSIC_XF), 7]))
                continue
            t, gen = t0, bed_pieces(cue, p, dur, last_bird)
            if tr == 3:  # alternate A3/A4; each piece overlaps the next by BED_OVERLAP (also across bed changes)
                if dur <= 2 * BED_OVERLAP:
                    print(f"warning: bed {Path(p).name} only {dur}s, skipped")
                    continue
                while t < t1 - BED_OVERLAP:
                    pp, d, cap = next(gen)
                    ln = min(d, cap + BED_OVERLAP, t1 + (BED_OVERLAP if t1 < end else 0) - t)
                    out.append([3 + i % 2, t, ln, pp, 0.0])
                    i += 1
                    t += ln - BED_OVERLAP
            else:
                while t < t1 - 0.5:
                    pp, d, cap = next(gen)
                    ln = min(d, cap, t1 - t)
                    out.append([tr, t, ln, pp, 0.0])
                    t += ln
    a5 = [(e[1], e[1] + e[2]) for e in out if e[0] == 5]
    for old, tail in tails:  # A5 free over the tail: old song cut hard on A7, its tail fades out on A5
        if all(tail[1] + tail[2] <= a or b <= tail[1] for a, b in a5):
            old.append((min(FADE[7], old[2] / 2), 0.0))
            out.append(tail)
            a5.append((tail[1], tail[1] + tail[2]))
    # SFX (track set above: A8 natural, A9 designed); a hit on its busy track is dropped
    busy = {8: 0.0, 9: 0.0}
    for ev in sorted((e for e in out if e[0] in (8, 9)), key=lambda e: e[1]):
        if busy[ev[0]] > ev[1]:
            ev[0] = 0
        else:
            busy[ev[0]] = ev[1] + ev[2]
    return sorted((e for e in out if e[0]), key=lambda e: (e[1], e[0]))


SEAM = 2.0  # --from: the first new V1 shot is pulled back over a hole up to this long (its clip's handle allowing)


def from_range(events, frm, busy):
    """--from: events of the whole film -> only [frm, ...), each starting after busy[track] (s, end of the old item
    that crosses frm on that track); a cut piece keeps its source position (src_in + cut)."""
    out = []
    for e in events:
        tr, a, ln, p, sin, *rest = e
        b = max(a, frm, busy.get(tr, 0.0))
        if a + ln - b < 0.5:
            continue
        out.append([tr, b, a + ln - b, p, sin + (b - a)] + rest)
    return out


def seam(s, hole_from):
    """--from: slot s pulled back to start at hole_from (s) when the hole is <= SEAM and its clip has the handle."""
    cut = s["start"] - hole_from
    sp = s.get("speed", 1)
    if 0 < cut <= SEAM and s.get("src_in", 0.0) >= cut * sp:
        return dict(s, start=hole_from, dur=s["dur"] + cut, src_in=s["src_in"] - cut * sp)
    return s


def free(spans, a, b):
    """[a, b) overlaps none of spans (timeline frames)."""
    return all(b <= x or y <= a for x, y in spans)


def skip_intro(slots, t):
    """Slots from the intro end t on (user 2026-10-23: the intro is cut by hand with the user). A slot crossing t
    (story 1's landscape that intro_outro() pulled under the intro music) is trimmed to start at t."""
    out = []
    for s in slots:
        if s.get("intro") or s["start"] + s["dur"] <= t + 0.05:
            continue
        if s["start"] < t:
            cut = t - s["start"]
            s = dict(s, start=t, dur=s["dur"] - cut)
            if "src_in" in s:
                s["src_in"] += cut * s.get("speed", 1)
        out.append(s)
    return out


def only_intro(slots, t):
    """Slots before the intro end t, the last one trimmed to t (--intro, the mirror of skip_intro)."""
    return [dict(s, dur=min(s["dur"], t - s["start"])) for s in slots if s["start"] < t - 0.05]


def edge_fade(a, b, d, fi, fo, end, fps):
    """New (FadeIn, FadeOut) frames of an item [a, b) d frames long: from black at 0:00, to black at the video end;
    an existing longer fade stays, SetFades fails on a fade longer than the item (africa_4's last shot: 2.79 s)."""
    return (max(fi, round(EDGE_IN * fps)) if a == 0 else fi,
            max(fo, min(round(EDGE_OUT * fps), d - 7)) if b >= end - 1 else fo)


def edge_fades(tl, t0, fps, end):
    """edge_fade() on A1, A3-A9 (A2: the narrator's first / last word stay whole; V1: black_fades). end = video end
    frame. -> set."""
    n = 0
    for kind, k in [("audio", k) for k in range(1, int(tl.GetTrackCount("audio") or 0) + 1) if k not in (2, 9)]:
        for ti in tl.GetItemListInTrack(kind, k) or []:
            old = ti.GetFades() or {}
            fi, fo = int(old.get("FadeIn", 0)), int(old.get("FadeOut", 0))
            new = edge_fade(int(ti.GetStart()) - t0, int(ti.GetEnd()) - t0, int(ti.GetDuration()), fi, fo, end, fps)
            if new != (fi, fo):
                n += bool(ti.SetFades({"FadeIn": new[0], "FadeOut": new[1]}))
    return n


def black_fades(video):
    """V1 joins of <video>'s timeline channN_vidK, the one owner (user rules). Every style: the 4 black fades, from black
    on the first shot + story 1's first shot, to black on the last intro shot + the last shot (intro ones: plan.json
    fade_in / fade_out, else 2.5 / 1.5 s; style 2 too since user 2026-12-17). Style 2 also (user 2026-12-16): a Cross
    Dissolve as long as the cut allows on every other touching cut (resolve_ops.apply_dissolves, user 2026-12-17). Only a missing / shorter
    fade is set (a fade handle: resolve_ops.apply_fades), read back and saved. Called at the end of every main() run,
    by after_gen.py last, by ledger.render_done before every render and by hide_logo --overwrite-all. -> line."""
    from dvr_cowork.resolve_ops import CHANNEL_ENV, apply_dissolves, apply_fades, story_start, v1_clips
    from dvr_cowork.vtypes import style_of
    from dvr_cowork.videokey import timeline_name
    plan = json.loads((ROOT / ".work" / "doc_edit" / video_key(video) / "plan.json").read_text("utf-8"))
    docs = style_of(plan.get("video_dir")) == 2
    name = timeline_name(plan.get("video_dir")) or "?"
    m, env = re.search(r"(?i)\bchann_(\d+)", plan.get("video_dir", "")), os.environ.get(CHANNEL_ENV)
    if m:  # this video's channel, whatever was set before (overwrite-all walks several videos)
        os.environ[CHANNEL_ENV] = f"Chann_{m[1]}"
    try:
        pm = connect(load_config()).GetProjectManager()
        pr = pm.GetCurrentProject()
        tl = find_timeline(pr, name)
        if not tl:
            return f"black fades {video}: no {name} in {pr.GetName()}"
        cur = pr.GetCurrentTimeline()
        pr.SetCurrentTimeline(tl)
        fps, t0 = timeline_fps(tl, pr), int(tl.GetStartFrame())
        f = lambda s: round(s * fps)  # noqa: E731
        v = v1_clips(tl)
        slot = {f(s["start"]): s for s in plan["slots"]}
        k = story_start(v, t0 + f(plan.get("intro", 0)), f(10)) \
            or sum(int(i.GetStart()) - t0 < f(plan.get("intro", 0)) - 1 for i in v)  # no black gap: the plan's intro
        # user 2026-11-23: from black on the first shot even when V1 starts at 1.00 s (black + riser before it)
        cap = lambda i, s: min(f(s), int(i.GetDuration()) - 7)  # noqa: E731  (Resolve refuses a fade > the shot)
        want = [(v[0], cap(v[0], EDGE_IN), 0), (v[-1], 0, cap(v[-1], EDGE_OUT))] if v else []
        if 0 < k < len(v):
            want += [(v[k - 1], 0, cap(v[k - 1], slot.get(int(v[k - 1].GetStart()) - t0, {}).get("fade_out") or 1.5)),
                     (v[k], cap(v[k], slot.get(int(v[k].GetStart()) - t0, {}).get("fade_in") or 2.5), 0)]
        fixed, bad = apply_fades(want, t0, fps)
        msg = f"black fades {video}: {len(want)} checked, {fixed} re-set" + (f", NOT SET at {bad}" if bad else "")
        if docs:
            n, plain = apply_dissolves(tl)
            msg += f"; cross dissolves {n} added" + (f", {len(plain)} cuts left plain (no handles) at "
                                                    + ", ".join(f"{(x - t0) / fps:.1f}s" for x in plain[:8]) if plain else "")
        pm.SaveProject()  # user 2026-12-12: always saved after the fades (last step of after-gen-vid)
        if cur:
            pr.SetCurrentTimeline(cur)
        return msg
    finally:
        if env is None:
            os.environ.pop(CHANNEL_ENV, None)
        else:
            os.environ[CHANNEL_ENV] = env


def prelap(project, tl, t0, fps, body):
    """Intro placed (--intro or a full place): story 1's bed (its A3/A4 piece at the body start, frame `body`) is heard through the black before it
    (plan.py GAP_BLACK): a slice of the same file's end on A5 from PRELAP s before the black to PRELAP s into the bed,
    fading in / out PRELAP (the bed itself fades in 4 s from the body start), at the bed's volume. -> summary."""
    bed = [ti for k in (3, 4) for ti in tl.GetItemListInTrack("audio", k) or [] if abs(int(ti.GetStart()) - t0 - body) <= 1]
    black = max((int(ti.GetEnd()) - t0 for ti in tl.GetItemListInTrack("video", 1) or [] if int(ti.GetEnd()) - t0 <= body),
                default=body)
    if not bed:
        return "pre-lap: no A3/A4 bed at story 1, skipped"
    if black >= body:  # f_ docs intro (user 2026-12-16): no black before story 1, the bed's own fade-in is the join
        return "pre-lap: no black before story 1, skipped"
    bed, p = bed[0], round(PRELAP * fps)
    a, b = black - p, body + p
    if not free([(int(ti.GetStart()) - t0, int(ti.GetEnd()) - t0) for ti in tl.GetItemListInTrack("audio", 5) or []], a, b):
        return "pre-lap: A5 busy there, skipped"
    it = bed.GetMediaPoolItem()
    cf = float(it.GetClipProperty("FPS") or fps)
    total = bed.GetSourceStartFrame() + round((int(bed.GetDuration()) + int(bed.GetRightOffset())) * cf / fps)
    k = round((b - a) * cf / fps)
    if k > total - round(0.2 * cf):
        return "pre-lap: bed file too short, skipped"
    s_end = total - round(0.2 * cf)  # the file's end: the A3 piece plays its start, no doubled birds
    from dvr_cowork.resolve_ops import append
    res = append(project, tl, [{"mediaPoolItem": it, "startFrame": s_end - k, "endFrame": s_end, "mediaType": 2,
                                "trackIndex": 5, "recordFrame": t0 + a}])
    if not res[0]:
        return "pre-lap: AppendToTimeline failed"
    res[0].SetFades({"FadeIn": p, "FadeOut": p})
    res[0].SetProperty("AudioVolume", bed.GetProperty("AudioVolume"))
    return f"pre-lap: {bed.GetName()} on A5 {a / fps:.1f}-{(int(res[0].GetEnd()) - t0) / fps:.1f}s, black from {black / fps:.1f}s"


def intro_end(plan):
    """Where the body begins: story 1's first shot, or the intro end when that shot was pulled under it (s)."""
    return max(plan["intro"], next((s["start"] for s in plan["slots"] if not s.get("intro")), plan["intro"]))


OPEN_PLACED = "open_placed.txt"  # .work/doc_edit/<key>/: clips place.py put into "4. AI_roll/vidK" (one lower-case path a line)


def mark_open_placed(work, paths):
    """Add these clips to the work folder's open_placed.txt (kept across runs; plan.py subtracts them)."""
    f = work / OPEN_PLACED
    old = set(f.read_text("utf-8").split("\n")) if f.exists() else set()
    f.write_text("\n".join(sorted((old | {str(Path(p)).lower() for p in paths}) - {""})) + "\n", "utf-8")


def main(video, replace=False, dry=False, video_only=False, a1_only=False, audio_only=False, fill=False, until=1e9,
         no_intro=False, intro_only=False, frm=None):
    work = ROOT / ".work" / "doc_edit" / video_key(video)
    plan = json.loads((work / "plan.json").read_text("utf-8"))
    use_channel(plan.get("video_dir"))  # D:\Chann_N_*\<video>: that channel's bins and timeline channN_vidK
    slots, end = plan["slots"], plan["end"]
    if intro_only:  # --intro: 0:00 -> intro end on every track, the rest of the timeline untouched
        end = intro_end(plan)
        slots = only_intro(slots, end)
        print(f"--intro: V1/A1/A3-A9/markers 0:00-{end:.1f}s only")
    if no_intro:
        assert "intro" in plan, "plan.json has no intro end: re-run plan.py"
        slots = skip_intro(slots, plan["intro"])
        print(f"--skip-intro: V1/audio/markers from {plan['intro']:.1f}s on; 0:00-{plan['intro']:.1f}s left empty")
    events = [] if (video_only or a1_only or fill) else audio_events(slots, end)
    body = intro_end(plan) if "intro" in plan else None  # A7 from here on: background level A7_BODY (level())
    intro_music = any(e.get("pieces") and e.get("status") == "OK" for s in slots for e in s["audio"])
    vids = [s for s in slots if s["status"] in ("OK", "WEAK", "FALLBACK")]
    mslots = slots  # markers + alternatives
    if frm is not None:  # --from: the film's audio events stay whole here, cut at frm below (from_range)
        assert not (fill or audio_only or video_only or a1_only or intro_only or no_intro), "--from goes alone (+ --replace / --dry-run)"
        vids = [s for s in vids if s["start"] >= frm - 0.05]
        mslots = [s for s in slots if s["start"] >= frm - 0.05]
        print(f"--from {frm:.1f}s: {len(vids)} V1 slots, markers + audio from there on; earlier items untouched")
    if audio_only:  # --audio-only: A3-A9 only; V1, A1, A2 and the markers stay as they are
        vids = []
    print(f"plan: {len(vids)} video clips, {len(events)} audio pieces, "
          f"{sum(s['status'] in MARK for s in slots)} markers")

    cfg = load_config()
    resolve = connect(cfg)
    pm, project = get_project(resolve)
    tl = video_timeline(project, create=not dry)  # a new video: channN_vidK made empty in "7. Timeline"
    assert tl, f"timeline {timeline_label()} not found"
    orig = project.GetCurrentTimeline()  # the timeline the user has open; restored at the end
    project.SetCurrentTimeline(tl)
    fps = timeline_fps(tl, project)
    rate = round(fps) if cfg["align"].get("timestamp_clock", "timecode") == "timecode" else fps
    t0 = int(tl.GetStartFrame())
    f = lambda sec: round(sec * rate)  # noqa: E731
    # end frame = the next slot's start frame when they touch: start and dur are rounded to 0.01 s separately, so
    # f(start + dur) could land 1 frame past the next start and Resolve pushed every later clip (africa_1: +5 f drift)
    nxt = {(x["slot"], x["start"]): y["start"] for x, y in zip(slots, slots[1:]) if abs(x["start"] + x["dur"] - y["start"]) < 0.05}
    fe = lambda s: f(nxt.get((s["slot"], s["start"]), s["start"] + s["dur"]))  # split parts share a slot number  # noqa: E731
    tracks = [("audio", n) for n in range(3, 10)] if audio_only else [("audio", 1)] if a1_only else [("video", 1), ("audio", 1)] + ([] if video_only else [("audio", n) for n in range(3, 10)])
    have = {f"{k[0].upper()}{n}": tl.GetItemListInTrack(k, n) or [] for k, n in tracks
            if n <= int(tl.GetTrackCount(k) or 0)}
    full = {k: len(v) for k, v in have.items() if v}
    if frm is not None:  # only [frm, end) must be empty (or is cleared by --replace); what starts earlier stays
        T = f(frm)
        cut = lambda i: int(i.GetStart()) - t0 >= T or (i.GetType() == "transition" and int(i.GetEnd()) - t0 > T)  # noqa: E731
        old = {k: [i for i in v if not cut(i)] for k, v in have.items()}  # a dissolve over the seam goes; black_fades() redoes it
        have = {k: [i for i in v if cut(i)] for k, v in have.items()}
        full = {k: len(v) for k, v in have.items() if v}
        busy = {int(k[1:]): max(int(i.GetEnd()) - t0 for i in v) / rate for k, v in old.items() if k[0] == "A" and v}
        n_ev, events = len(events), from_range(events, frm, busy)
        v1_end = max([int(i.GetEnd()) - t0 for i in old.get("V1", []) if i.GetType() != "transition"] or [0]) / rate
        first = min(vids, key=lambda s: s["start"]) if vids else None
        vids = [seam(s, v1_end) if s is first else s for s in vids]
        print(f"--from: audio pieces {len(events)}/{n_ev} of the film; last kept V1 shot ends {v1_end:.2f}s, first new starts "
              f"{min((s['start'] for s in vids), default=0):.2f}s; in range {full or 'nothing'}")
    if intro_only:  # only the intro range must be empty; --replace never clears whole tracks here
        full = {k: n for k, v in have.items() if (n := sum(int(i.GetStart()) - t0 < f(end) for i in v))}
        if full:
            raise SystemExit(f"intro range 0:00-{end:.1f}s not empty {full}: nothing changed")
    span = lambda k: [(int(i.GetStart()) - t0, int(i.GetEnd()) - t0) for i in have.get(k, [])]  # noqa: E731
    v1_used, a1_used = span("V1"), span("A1")
    if fill:  # user's timeline kept as is: only V1 slots still empty get their clip (new footage after a re-plan)
        vids = [s for s in vids if free(v1_used, f(s["start"]), fe(s)) and s["start"] < until]
        full = {}
        print(f"fill: {len(vids)} empty V1 slots get a clip; existing items untouched")
    if a1_only:  # additive: an AI clip's audio only where A1 is still free
        full, vids = {}, [s for s in vids if a1_ok(s, plan)]
        if not vids:
            raise SystemExit("no AI clips for A1 in plan (intro + story 1 of a footage+AI film)")
    if full and not replace:
        raise SystemExit(f"tracks not empty {full}; re-run with --replace to clear them (backup is made first)")
    if dry:
        print("dry-run: nothing changed")
        return

    mp = project.GetMediaPool()
    root = pool_root(mp)  # the channel's bin in a multi-channel project
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    mp.SetCurrentFolder(root)
    if not a1_only:  # A1-only is purely additive on an empty track: no backup needed
        bak = f"{tl.GetName()}_bak_place_{stamp}"
        from dvr_cowork.resolve_ops import backup_timeline
        assert backup_timeline(project, tl, bak), "backup failed, nothing changed"  # into TIMELINE_BIN
        project.SetCurrentTimeline(tl)
        print("backup:", bak)
    if full:
        tl.DeleteClips([ti for v in have.values() for ti in v], False)
        print("cleared:", full)
    ensure_audio_track(tl, 9, 2, print)

    # import every needed file once, into its bin (video_bin): AI -> "4. AI_roll/vidK", real -> 1-3 by action
    ob = ai_bin_path()
    need = defaultdict(set)
    for s in vids:
        need[video_bin(s)].add(s["path"])
    # alternatives (user 2026-10-21): the next-best clips of every slot, THIẾU ones too, go into the same bins so the
    # user can swap a shot by hand; imported only, never placed. Old plan.json without "alts" -> nothing extra.
    chosen, alt = {_norm(s["path"]) for s in slots if "path" in s}, set()
    for p, src in {tuple(a) for s in mslots if not (a1_only or audio_only) for a in s.get("alts", [])}:
        if _norm(p) not in chosen:
            need[video_bin({"source": src, "path": p})].add(p)
            alt.add(p)
    for e in events:
        need[audio_bin(e[0])].add(e[3])  # 5. Audio/Ambience | Music | SFX by track, the intro's music too (2026-11-05)
    items, seen = {}, {}
    for name, paths in need.items():
        b = ensure_bin(mp, name)
        top = name if name == ob else name.split("/")[0]  # whole "5. Audio": a file in another sub-bin is reused;
        # the AI sub-bin holds its own copy (another video's 4. AI_roll/vidK or bins 1-3 never stand in for it)
        if top not in seen:  # one walk of the bin, not one per file (hundreds of alternatives)
            seen[top] = bin_index(find_bin(root, top))
        new = []
        for p in sorted(paths):
            items[_norm(p)] = seen[top].get(_norm(p)) if name == ob else items.get(_norm(p)) or seen[top].get(_norm(p))
            if not items[_norm(p)]:
                new.append(import_path(p))  # its local media_cache copy when staged
        if new:
            mp.SetCurrentFolder(b)
            for it in mp.ImportMedia(new) or []:
                items[_norm(it.GetClipProperty("File Path"))] = it
    n_alt = sum(1 for p in alt if items.get(_norm(p)))
    print(f"alternatives in bins 1-4: {n_alt}/{len(alt)} (not placed)")
    if need.get(ob):  # user 2026-11-05: clips place.py files into "4. AI_roll/vidK" are not the user's own opening
        mark_open_placed(work, need[ob])  # clips: plan.py open_bin() gives them no priority

    # every clip in one batched, guarded placement (resolve_ops.place_exact: exact length, fps conform corrected)
    failed, reqs, kinds = [], [], []
    for s in vids:
        it, a, b = items.get(_norm(s["path"])), f(s["start"]), fe(s)
        if not it:
            failed += [] if a1_only else [Path(s["path"]).name]
            continue
        if a1_ok(s, plan) and free(a1_used, a, b):  # own audio on A1 (intro + story 1), lowered
            reqs.append((it, 2, 1, t0 + a, b - a, s["src_in"])); kinds.append(("a1", s))
        if not a1_only:
            reqs.append((it, 1, 1, t0 + a, b - a, s["src_in"])); kinds.append(("v1", s))
    for e in events:  # (track, start, length, path, src_in, *rest)
        it = items.get(_norm(e[3]))
        if not it:
            failed.append(Path(e[3]).name)
            continue
        reqs.append((it, 2, e[0], t0 + f(e[1]), f(e[1] + e[2]) - f(e[1]), e[4])); kinds.append(("ev", e))
    from dvr_cowork.resolve_ops import place_exact
    got = place_exact(project, tl, reqs, fps)

    cache_p = work.parent / "loudness.json"
    cache = json.loads(cache_p.read_text("utf-8")) if cache_p.exists() else {}
    dev = v1 = a1 = vol_fail = 0
    for (kind, s), ti in zip(kinds, got):
        if kind == "a1":  # a missing A1 piece is no failure (the shot itself is on V1)
            a1 += bool(ti and ti.SetProperty("AudioVolume", A1_DB))
            continue
        if not ti:
            failed.append(Path(s["path"] if kind == "v1" else s[3]).name)
            continue
        if kind == "v1":
            v1 += 1
            # plan.py vary(): speed keeps the item length and in-point (ripple off), zoom = punch-in crop
            if s.get("speed", 1) != 1 and not ti.SetSpeed({"Percentage": round(s["speed"] * 100, 2), "RippleTimeline": False}):
                print(f"warning: speed {s['speed']} not set on slot {s['slot']}")
            if s.get("zoom", 1) != 1 and not (ti.SetProperty("ZoomX", s["zoom"]) and ti.SetProperty("ZoomY", s["zoom"])):
                print(f"warning: zoom {s['zoom']} not set on slot {s['slot']}")
            dev = max(dev, abs(int(ti.GetStart()) - t0 - f(s["start"])))
            if s["status"] in ("WEAK", "FALLBACK"):
                ti.SetClipColor("Yellow" if s["status"] == "WEAK" else "Cyan")
            continue
        tr, start, ln, path, src_in, *rest = s  # rest: (fade in, fade out) s [, track whose level it takes]
        fade, lvl = (rest[:1], rest[1] if len(rest) > 1 else tr)
        fd = 0 if intro_only and tr == 7 else round(min(FADE[tr], ln / 2) * rate)  # intro music: own start / end
        fi, fo = (round(x * rate) for x in fade[0]) if fade else (fd, fd)  # intro pieces: bar joints + tail fade
        if fi or fo:
            ti.SetFades({"FadeIn": fi, "FadeOut": fo})
        lu = loudness(path, cache)
        if lu is not None and not ti.SetProperty("AudioVolume", round(level(lvl, start, body) - lu, 1)):
            vol_fail += 1
    cache_p.write_text(json.dumps(cache, indent=0), "utf-8")

    placed = [(f(s["start"]), fe(s)) for s in vids]
    for frame, m in list((tl.GetMarkers() or {}).items()) if not audio_only else []:
        # fill: only the markers of slots filled now go (the user's other markers / notes stay)
        if str(m.get("customData", "")).startswith("doc_edit") and (not intro_only or frame < f(end)) and \
                (not fill or not free(placed, frame, frame + int(m.get("duration", 1)))) and (frm is None or frame >= f(frm)):
            tl.DeleteMarkerAtFrame(frame)
    for s in mslots if not (audio_only or fill) else [s for s in vids if s["status"] in MARK]:
        if s["status"] in MARK:
            a, b = f(s["start"]), fe(s)
            why = f" | {s['why']}" if re.search(r"_check|kiểm tra", str(s.get("why", ""))) else ""  # held clip / sex-age unseen
            why += (" | loại: " + ", ".join(f"{k} {n}" for k, n in s["rej"].items())) if s["status"] == "THIEU" and s.get("rej") else ""
            tl.AddMarker(a, MARK[s["status"]], f"{s['status']} #{s['slot']}", (s["need"] + why)[:240], b - a,
                         f"doc_edit:slot{s['slot']}")
    if intro_only or (events and intro_music):  # --intro, or a full place with intro.py's music pieces
        print(prelap(project, tl, t0, fps, f(intro_end(plan))))
    print(f"edge fades (from / to black): {edge_fades(tl, t0, fps, f(plan['end']))} items")
    pm.SaveProject()
    from dvr_cowork.resolve_ops import CHANNEL_ENV, channel_bin
    if channel_bin(mp):  # which day project / channel / timeline holds this video (plan.same_project, gaps, intro)
        (work / "project.txt").write_text(f"{project.GetName()}/{os.environ[CHANNEL_ENV]}/{tl.GetName()}\n", "utf-8")
    if orig and orig.GetName() != tl.GetName():
        project.SetCurrentTimeline(orig)
        print(f'back on timeline "{orig.GetName()}"')
    v = v1_clips(tl)
    small = sum(1 for x, y in zip(v, v[1:]) if 0 < int(y.GetStart()) - int(x.GetEnd()) <= 3)
    print(f"V1 gaps of 1-3 frames: {small}; A1 audio of AI clips: {a1} at {A1_DB} dB (intro + story 1 of a footage+AI film)")
    print(f"V1 placed {v1}/{len(vids)}, max start dev {dev}f; audio pieces {len(events) - (len(failed) - (len(vids) - v1))}"
          f"/{len(events)}; volume not set on {vol_fail}; failed: {failed[:20]}")
    if fill:  # what is still empty on V1 after this fill (the user's next decision), as mm:ss
        e, gaps = 0, []
        for t in v:
            a = int(t.GetStart()) - t0
            if a > e + 3:
                gaps.append(f"{int(e / f(1)) // 60:02d}:{e / f(1) % 60:04.1f}")
            e = max(e, int(t.GetEnd()) - t0)
        print(f"V1 still empty: {len(gaps)} gaps" + (": " + " ".join(gaps[:40]) if gaps else ""))
    print(black_fades(video))  # user 2026-11-03: the V1 joins after every place / fill, not only at render


def selftest():
    S = lambda st, du, au: {"start": st, "dur": du, "audio": au}  # noqa: E731
    bed = lambda p, d: {"track": 3, "kw": ["x"], "status": "OK", "path": p, "dur": d}  # noqa: E731
    slots = [S(0, 300, [bed("a", 116), {"track": 8, "kw": ["x"], "status": "OK", "path": "h", "dur": 3}]),
             S(300, 2, [{"track": 8, "kw": ["x"], "status": "OK", "path": "h2", "dur": 3},
                        {"track": 7, "kw": ["x"], "status": "OK", "path": "m", "dur": 100}]),
             S(302, 298, [bed("b", 60), {"track": 8, "kw": ["x"], "status": "OK", "path": "h3", "dur": 3}]),
             S(600, 1, [{"track": 7, "kw": ["off"]}])]
    ev = audio_events(slots, 601.0)
    for tr in range(3, 10):
        p = sorted((e[1], e[1] + e[2]) for e in ev if e[0] == tr)
        assert all(a[1] <= b[0] + 1e-6 for a, b in zip(p, p[1:])), f"A{tr} overlaps: {p}"
    bed_p = sorted((e[1], e[1] + e[2]) for e in ev if e[0] in (3, 4))
    assert bed_p[0][0] == 0 and abs(max(b for _, b in bed_p) - 601) < 1e-6  # bed covers the whole timeline
    assert all(b[0] < a[1] for a, b in zip(bed_p, bed_p[1:]))  # no holes between bed pieces
    assert [e[0] for e in ev if e[3] == "h2"] == [8] and [e[2] for e in ev if e[3] == "m"] == [100]
    # birds bed (user 2026-10-27): bird BIRD_ON s -> non-bird bed -> another bird file; A5 the same without overlaps
    bc = dict(bed("b1", 90), birds=[["b1", 90], ["b2", 60]], rest=["w", 120])
    for tr in (3, 5):
        ev = [e for e in audio_events([S(0, 200, [dict(bc, track=tr)])], 200.0) if e[0] in (3, 4, 5)]
        assert [e[3] for e in ev][:5] == ["b1", "w", "b2", "w", "b1"], ev
        assert all(e[2] <= BIRD_ON + BED_OVERLAP for e in ev) and abs(max(e[1] + e[2] for e in ev) - 200) < 1e-6
    long = audio_events([S(0, 3, [{"track": 8, "kw": ["x"], "status": "OK", "path": "w", "dur": 104}])], 10.0)
    assert [e[2] for e in long] == [3 + SFX_TAIL], long  # a long SFX file is cut to its slot + tail
    # user 2026-11-09: the old song's tail on A5 at a music change (A7 level); A8 natural / A9 designed SFX
    mx = [S(0, 50, [{"track": 7, "kw": ["x"], "status": "OK", "path": "m1", "dur": 120},
                    {"track": 8, "kw": ["x"], "status": "OK", "path": r"D:\Audio_lib\SXF\riser\r.mp3", "dur": 3},
                    {"track": 9, "kw": ["x"], "status": "OK", "path": "branch snap.wav", "dur": 2}]),
          S(50, 50, [{"track": 7, "kw": ["x"], "status": "OK", "path": "m2", "dur": 120}])]
    xe = audio_events(mx, 100.0)
    assert [e for e in xe if e[0] == 5] == [[5, 50, MUSIC_XF, "m1", 50, (0.0, MUSIC_XF), 7]], xe
    assert next(e for e in xe if e[3] == "m1" and e[0] == 7)[5] == (FADE[7], 0.0)  # cut on A7, the tail fades
    assert [e[0] for e in xe if e[3].endswith("r.mp3")] == [9] and [e[0] for e in xe if e[3] == "branch snap.wav"] == [8]
    busy5 = [dict(mx[0], audio=mx[0]["audio"] + [dict(bed("w", 200), track=5)]), mx[1]]  # A5 busy: no tail
    assert not [e for e in audio_events(busy5, 100.0) if e[0] == 5 and e[3] == "m1"]
    im = {"track": 7, "kw": ["intro"], "status": "OK", "path": "src", "dur": 90.0, "pieces": [[0, 40], [60, 112]],
          "xf": 0.08, "fade": 1.5}  # intro.py: 20 s cut out of a 112 s track, 2 s tail off
    ip = [e for e in audio_events([S(0, 90, [im])], 90.0) if e[0] == 7]
    assert [(e[1], e[2], e[4], e[5]) for e in ip] == [(0, 40, 0, (0.0, 0.08)), (40, 50, 60, (0.08, 1.5))], ip
    # 2026-11-06 impact: the music starts on the hit (at), the impact rides A9 from 0:00 from its riser's src_in
    imp = {"track": 9, "kw": ["impact"], "status": "OK", "path": "imp", "dur": 5.0, "src_in": 0.84, "fades": [0.08, 0.5]}
    ce = audio_events([S(0, 12.6, [dict(im, dur=89.0, at=1.0), imp]), S(12.6, 77.4, [])], 90.0)
    assert [e for e in ce if e[0] == 9] == [[9, 0, 5.0, "imp", 0.84, (0.08, 0.5)]], ce
    assert min(e[1] for e in ce if e[0] == 7) == 1.0
    assert free([(0, 10), (20, 30)], 10, 20) and not free([(0, 10)], 9, 12) and free([], 0, 5)  # --fill gaps
    # --from (2026-12-18): events cut at frm, after an old item crossing it; the first shot reaches back over a hole
    fr = from_range([[3, 90, 20, "bed", 0.0], [4, 95, 30, "bed2", 5.0], [7, 50, 100, "m", 0.0, (1.0, 2.0)], [6, 80, 5, "n", 0.0]],
                    100.0, {4: 104.0})
    assert fr == [[3, 100.0, 10, "bed", 10.0], [4, 104.0, 21.0, "bed2", 14.0], [7, 100.0, 50, "m", 50.0, (1.0, 2.0)]], fr
    assert seam({"start": 101.0, "dur": 5, "src_in": 3.0}, 100.0) == {"start": 100.0, "dur": 6.0, "src_in": 2.0}
    assert seam({"start": 101.0, "dur": 5, "src_in": 0.5}, 100.0)["start"] == 101.0  # no handle: the hole stays
    assert seam({"start": 104.0, "dur": 5, "src_in": 9.0}, 100.0)["start"] == 104.0  # > SEAM: a real gap, not a seam
    ai, lp, sp = {"source": "ai", "open_ok": True}, {"end": 3600}, {"end": 1200}  # A1 (user 2026-11-27: any runtime)
    assert a1_ok(ai, lp) and a1_ok(ai, sp) and not a1_ok(dict(ai, open_ok=False), lp) and not a1_ok(dict(ai, source="real"), lp)
    assert kind_of("x", ["run", "hunt"]) == "attack" and kind_of("x", ["run"]) == "run" and kind_of("x", ["walk"]) == "other"
    assert kind_of(r"Z:\AI\Chạy\lion\a.mp4", []) == "run" and kind_of(r"D:\lion_hunts_zebra.mp4", []) == "attack"
    assert kind_of(r"Z:\savannah\brunei_grass.mov", []) == "other" and kind_of(r"D:\lion_runs.mp4", []) == "run"
    k = skip_intro([{"start": 0, "dur": 50, "intro": True}, {"start": 55, "dur": 40, "src_in": 2.0, "speed": 0.8},
                    {"start": 95, "dur": 3}], 90)  # intro shot gone, story 1's landscape trimmed to 90 s
    assert [(s["start"], s["dur"]) for s in k] == [(90, 5), (95, 3)] and abs(k[0]["src_in"] - 30.0) < 1e-9
    E = 86400  # video end frame at 24 fps; first shot / last 2.79 s shot / mid shot / bed with its own 4 s fades
    assert edge_fade(0, 85, 85, 0, 0, E, 24) == (24, 0) and edge_fade(E - 67, E, 67, 0, 0, E, 24) == (0, 60)
    assert edge_fade(100, 200, 100, 0, 0, E, 24) == (0, 0) and edge_fade(0, E, E, 96, 96, E, 24) == (96, 96)
    # style 2 V1 = Cross Dissolve on every touching cut (user 2026-12-16), as long as the cut allows (2026-12-17):
    # a gap stays a cut, a shorter dissolve is replaced, a clip with no handle for a centred one takes one on the cut
    from dvr_cowork.resolve_ops import apply_dissolves, dissolve_cuts, dissolve_tries
    assert dissolve_cuts([(0, 100), (100, 200), (210, 300), (300, 400)]) == [0, 2]
    # half of the 80 f shot = 40, held to the shorter handle (30); no handle = a plain cut
    assert dissolve_tries(100, 80, 30, 50) == [(30, "center"), (30, "left"), (30, "right")]
    assert dissolve_tries(100, 80, 60, 50)[0] == (40, "center") and dissolve_tries(100, 80, 0, 50) == []

    class It:
        def __init__(self, a, b, kind="video", ok=("center",)):
            self.a, self.b, self.kind, self.ok, self.got = a, b, kind, ok, []

        def GetStart(self): return self.a  # noqa: E704
        def GetEnd(self): return self.b  # noqa: E704
        def GetDuration(self): return self.b - self.a  # noqa: E704
        def GetLeftOffset(self): return 50  # noqa: E704
        def GetRightOffset(self): return 50  # noqa: E704
        def GetType(self): return self.kind  # noqa: E704

        def AddTransition(self, o):
            self.got.append(o)
            return self if o["alignment"] in self.ok else None

    gone = []
    v = [It(0, 100), It(100, 200, ok=("right",)), It(200, 300, ok=()), It(300, 400), It(94, 106, "transition")]
    tl = type("TL", (), {"GetItemListInTrack": lambda self, kind, n: v, "DeleteClips": lambda self, x, r: gone.extend(x)})()
    assert apply_dissolves(tl) == (2, [300]), [x.got for x in v]  # cut 100's 12 f replaced, cut 200 right, 300 plain
    assert gone == [v[4]] and v[0].got[-1]["duration"] == 50 and v[1].got[-1]["alignment"] == "right", (gone, v[0].got)
    v[4].a, v[4].b = 75, 125  # a re-run over a dissolve already as long as the cut allows (50 f) keeps it
    assert apply_dissolves(tl)[0] == 1 and len(gone) == 1  # only cut 200 again (its dissolve is not in the stub's list)
    # review 2026-12-16: an f_ intro runs into story 1 with no black: no pre-lap slice doubling story 1's bed
    bed = It(1000, 5000, "audio")
    tracks = {("video", 1): [It(0, 1000), It(1000, 2000)], ("audio", 3): [bed], ("audio", 4): [], ("audio", 5): []}
    tl2 = type("TL", (), {"GetItemListInTrack": lambda self, kind, n: tracks[(kind, n)]})()
    assert prelap(None, tl2, 0, 24, 1000).startswith("pre-lap: no black"), prelap(None, tl2, 0, 24, 1000)
    print("selftest ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    until = float(sys.argv[sys.argv.index("--until") + 1]) if "--until" in sys.argv else 1e9  # --fill only slots starting before (s)
    frm = float(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else None  # V1 / A1 / A3-A9 / markers from (s) on
    selftest() if "--selftest" in sys.argv else rebin() if "--rebin" in sys.argv else main(a[0], "--replace" in sys.argv, "--dry-run" in sys.argv, "--video-only" in sys.argv, "--a1-only" in sys.argv, "--audio-only" in sys.argv, "--fill" in sys.argv, until, "--skip-intro" in sys.argv, "--intro" in sys.argv, frm)
