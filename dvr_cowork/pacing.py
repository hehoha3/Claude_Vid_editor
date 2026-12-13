"""Narration pacing (input/plan_2.md, 2026-12-09): where the narrator really speaks, gaps and local coverage per phase.

gap = end of real speech -> start of the next real speech (not clip edges). Speech comes from vo-sync's Whisper
onset / offset inside each clip (leading / trailing silence excluded) at the clip's A2 position (read back from Resolve
with --timeline, else vo-sync's planned ts), from planned timestamps (build_four_files), or from full-AI voice clips
(ESTIMATED: clip edges). Status PASS | REVIEW | BLOCK | UNKNOWN; numbers only, the editor decides. No AI.

    python -m dvr_cowork pacing <video> [--timeline]
"""
from __future__ import annotations

import json
import math
import statistics

from .config import ROOT, load_config
from .duration import fmt, seconds

VERSION = 1


def policy(cfg=None) -> dict:
    return (cfg or load_config())["pacing"]


def union(iv):
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def covered(u, a, b) -> float:
    return sum(max(0.0, min(y, b) - max(x, a)) for x, y in u)


def p90(xs):
    """Nearest rank: the ceil(0.9 n)-th smallest."""
    s = sorted(xs)
    return s[math.ceil(.9 * len(s)) - 1]


def zone(t, first, last, P, beat=None) -> str:
    if t < first:
        return "cold_open"
    if t >= last:
        return "outro"
    if t < P["intro_s"]:
        return "intro"
    if t < P["opening_end_s"]:
        return "opening"
    return beat if beat in P["gaps"] else "body"


def report(iv, end_s=None, cfg=None, beats=(), exceptions=(), problems=(), quality="MEASURED") -> dict:
    """iv: speech (start, end) s on the timeline; beats: (start, end, type); exceptions: approved visual-only spans
    (start, end, reason, pending); problems: BLOCK reasons found by the caller (missing clip, voice cut)."""
    P = policy(cfg)
    if not iv:
        return {"status": "UNKNOWN", "quality": quality, "flags": ["no narration intervals"]}
    iv = sorted(iv)
    u = union(iv)
    first, last = iv[0][0], u[-1][1]
    block = list(problems) + [f"narrator overlap at {fmt(b[0])}" for a, b in zip(iv, iv[1:]) if b[0] < a[1] - .05]
    beat_at = lambda t: next((k for a, b, k in beats if a <= t < b), None)  # noqa: E731
    gaps = [(0.0, first)] + [(a[1], b[0]) for a, b in zip(u, u[1:])] + ([(last, end_s)] if end_s else [])
    by, flags, approved = {}, [], []
    for a, b in gaps:
        if b - a <= 0:
            continue
        z = zone(a, first, last, P, beat_at(a))
        by.setdefault(z, []).append(b - a)
        if b - a > P["gaps"][z][1]:
            ex = next((e for e in exceptions if e[0] < b and e[1] > a), None)
            if ex and not ex[3]:
                approved.append(f"{fmt(a)} {b - a:.1f}s [APPROVED: {ex[2]}]")
            else:
                flags.append(f"{z} gap {fmt(a)} {b - a:.1f}s > {P['gaps'][z][1]}s"
                             + (" [PENDING_VISUAL: recheck after fill]" if ex else ""))
    stats = {z: {"n": len(x), "median": round(statistics.median(x), 1), "max": round(max(x), 1),
                 **({"p90": round(p90(x), 1)} if len(x) >= 5 else {})} for z, x in by.items()}
    cov = {}
    for z, (a, b) in {"intro": (0, min(P["intro_s"], last)), "opening": (P["intro_s"], min(P["opening_end_s"], last)),
                      "body": (P["opening_end_s"], last)}.items():
        if b - a <= 0:
            continue
        lo, hi, w, step = P["coverage"][z]
        wins = [covered(u, a + k * step, a + k * step + w) / w for k in range(int((b - w - a) // step) + 1)] \
            if b - a >= w else [covered(u, a, b) / (b - a)]
        pct = covered(u, a, b) / (b - a)
        cov[z] = {"pct": round(pct * 100), "win_min": round(min(wins) * 100), "win_max": round(max(wins) * 100)}
        if any(not e[3] and covered([e[:2]], a, b) >= (b - a) / 2 for e in exceptions):
            approved.append(f"{z} coverage {pct:.0%} [APPROVED visual-only phase, measured, not flagged]")
        elif not lo <= pct <= hi:
            flags.append(f"{z} coverage {pct:.0%} outside {lo:.0%}-{hi:.0%} (30-120 s windows {cov[z]['win_min']}-"
                         f"{cov[z]['win_max']}%)")
    runs = union([(a, b + P["dense_gap_s"]) for a, b in iv])
    longest = max(b - a - P["dense_gap_s"] for a, b in runs)
    if longest > P["dense_run_s"]:
        flags.append(f"dense: {longest:.0f}s of narration without a {P['dense_gap_s']}s breath")
    return {"status": "BLOCK" if block else "REVIEW" if flags else "PASS", "quality": quality,
            "first_voice_s": round(first, 1), "gaps": stats, "coverage": cov, "longest_run_s": round(longest, 1),
            "block": block, "flags": flags, "approved": approved}


def text(r, name="") -> str:
    if r["status"] == "UNKNOWN":
        return f"NARRATION PACING {name}: UNKNOWN ({'; '.join(r['flags'])})"
    g, c = r["gaps"], r["coverage"]
    line = lambda z: (f"{z} gaps n{g[z]['n']} median {g[z]['median']}s" + (f" P90 {g[z]['p90']}s" if "p90" in g[z] else "")  # noqa: E731
                      + f" max {g[z]['max']}s" + (f", coverage {c[z]['pct']}%" if z in c else "")) if z in g else None
    out = [f"NARRATION PACING {name} ({r['quality']}): {r['status']}; first voice {r['first_voice_s']}s; "
           f"longest run {r['longest_run_s']}s"]
    out += [x for z in ("intro", "opening", "body", "action", "transition", "aftermath") if (x := line(z))]
    out += [f"BLOCK: {x}" for x in r["block"]] + [f"REVIEW: {x}" for x in r["flags"][:8]]
    out += [f"(+{len(r['flags']) - 8} more)"] if len(r["flags"]) > 8 else []
    out += [f"approved: {x}" for x in r["approved"][:3]]
    return "\n".join(out)


def version_for(video, explicit=None) -> int:
    """Pacing rules a film builds with: META `pacing:` (0 / legacy | 1), else what its manifest recorded, else 0 for a
    film already voiced on the timeline (a vo-sync job: reviewed timing never moves), else VERSION."""
    if explicit not in (None, ""):
        return 0 if str(explicit).strip().lower() in ("0", "legacy", "off") else VERSION
    if video is None:
        return VERSION
    from . import duration
    from .videokey import video_key
    m = duration.path(video)
    if m.is_file() and "pacing_version" in (d := json.loads(m.read_text("utf-8"))):
        return d["pacing_version"]
    return 0 if (ROOT / ".work" / f"{video_key(video)}_mp3" / "plan.json").is_file() else VERSION


def vosync_speech(plan, placed=None, tol=1.0):
    """vo-sync plan.json -> (speech intervals, problems). placed: A2 items [(start_s, src_in_s, dur_s)] read back from
    Resolve. Same count as the plan -> clip n is segment n (by order: files share a source in of ~0, so it cannot tell
    them apart; a hand-moved clip is measured where it really is); else each segment takes the item starting within
    `tol` s of its planned start, none -> a missing clip (BLOCK)."""
    iv, problems = [], []
    segs = sorted(plan["segments"], key=lambda s: s["ts"])
    items = sorted(placed) if placed is not None else None
    for n, s in enumerate(segs):
        t, cut = s["ts"], math.inf
        if items is not None:
            if len(items) == len(segs):
                hit = items[n]
            else:
                hit = min(items, key=lambda p: abs(p[0] - s["ts"]), default=None)
                if not hit or abs(hit[0] - s["ts"]) > tol:
                    problems.append(f"segment {s['i']} not on A2")
                    continue
            t, cut = hit[0] - hit[1] + s["src_in"], hit[0] + hit[2]  # item start already skips its trimmed head
        a, b = t + s["onset"] - s["src_in"], t + s["offset"] - s["src_in"]
        if b > cut + .05:
            problems.append(f"segment {s['i']} voice cut at {fmt(cut)}")
        iv.append((a, min(b, cut)))
    return iv, problems


def read_a2(project, tl, track=2):
    """A2 items of a Resolve timeline -> ([(start_s, src_in_s, dur_s)], timeline end s): frames / fps, never timecode."""
    from .resolve_ops import timeline_fps
    fps, t0 = timeline_fps(tl, project), int(tl.GetStartFrame())
    items = [(seconds(int(it.GetStart()) - t0, fps), seconds(int(it.GetLeftOffset()), fps), seconds(int(it.GetDuration()), fps))
             for it in tl.GetItemListInTrack("audio", track) or []]
    return items, seconds(int(tl.GetEndFrame()) - t0, fps)


def video_report(video, project=None, tl=None) -> dict:
    """The video's pacing from its own evidence: footage types = vo-sync job (+ A2 readback when a timeline is given);
    full-AI = its plan's voice clips (ESTIMATED). Approved exceptions and the end from its duration manifest."""
    from pathlib import Path
    from . import duration
    from .videokey import video_key
    v = Path(str(video))
    man = duration.path(v)
    m = json.loads(man.read_text("utf-8")) if man.is_file() else {}
    ex = [tuple(e) for e in m.get("pacing_exceptions", [])]
    end = m.get("timeline_s") or m.get("planned_s")
    job = ROOT / ".work" / f"{video_key(v)}_mp3" / "plan.json"
    de = ROOT / ".work" / "doc_edit" / video_key(v) / "plan.json"  # the intro zone = this film's real intro (45-90 s)
    P = policy()
    if job.is_file():
        placed = None
        if tl is not None:
            placed, end = read_a2(project, tl)
        iv, problems = vosync_speech(json.loads(job.read_text("utf-8")), placed)
        if de.is_file():
            P = {**P, "intro_s": float(json.loads(de.read_text("utf-8")).get("intro") or P["intro_s"])}
        r = report(iv, end, {"pacing": P}, exceptions=ex, problems=problems,
                   quality="MEASURED A2" if tl is not None else "MEASURED")
    elif (fa := v / ".production" / "plan.json").is_file():
        p = json.loads(fa.read_text("utf-8"))
        hook = next((x["end_f"] / p["fps"] for x in p.get("slots", []) if x.get("id") == "HOOK"), None)
        r = report([(x["start_f"] / p["fps"], x["end_f"] / p["fps"]) for x in p["voice"]], p["runtime_f"] / p["fps"],
                   {"pacing": {**P, "intro_s": hook or P["intro_s"]}}, quality="ESTIMATED clip edges")
    else:
        r = report([])
    return r


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="dvr_cowork pacing", description=__doc__.split("\n\n")[0])
    ap.add_argument("video")
    ap.add_argument("--timeline", action="store_true", help="read A2 back from the open Resolve timeline channN_vidK")
    a = ap.parse_args(argv)
    project = tl = None
    if a.timeline:
        from .resolve_conn import connect
        from .resolve_ops import get_project, use_channel, video_timeline
        use_channel(a.video)
        _, project = get_project(connect(load_config()))
        tl = video_timeline(project)
        if not tl:
            raise SystemExit("video timeline not found in the open project: open it, nothing measured")
    r = video_report(a.video, project, tl)
    from pathlib import Path
    print(text(r, Path(a.video).name))
    return 2 if r["status"] == "BLOCK" else 0
