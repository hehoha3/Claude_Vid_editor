"""Natural duration engine (input/plan.md, 2026-12-09): one source of truth for create-doc-mov, doc-edit and full-AI.

An asked runtime ("1h", "60m", "about one hour", "khoảng 1 tiếng") is NOMINAL: the story, the measured narrator and the
cut decide the real length inside the policy ranges (config.py DEFAULTS["duration"], [duration] in config.toml).
EXACT only when the user says so ("exact 60m", "đúng 60 phút"); a range ("55-70m", "từ 55 đến 70 phút") or a bound
("max 70m", "ít nhất 50 phút") is the user's own and wins over the policy.

Manifest: .work/doc_edit/<video key>/duration.json, one per video (two videos of one day project never share it).
Writers: build_four_files.py (plan + estimated / measured narrator), fullai conform + render, ledger.py done
(timeline + render). Everything here is measured or computed; nothing asks an AI.

    python -m dvr_cowork duration parse "khoảng 1 tiếng"
    python -m dvr_cowork duration show <video>
"""
from __future__ import annotations

import json
import math
import re
import zlib
import statistics
from datetime import datetime
from pathlib import Path

from .config import ROOT, load_config

POLICY_VERSION = 1
WORK = ROOT / ".work" / "doc_edit"  # footage-type manifests: WORK/<video key>/duration.json
_UNIT = {"h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600, "giờ": 3600, "tiếng": 3600,
         "m": 60, "min": 60, "mins": 60, "minute": 60, "minutes": 60, "p": 60, "phút": 60,
         "s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1, "giây": 1}
_AMT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(hours?|hrs?|h|giờ|tiếng|minutes?|mins?|min|phút|p|seconds?|secs?|sec|giây|s|m)?"
                  r"(?![^\W\d_])", re.I)
_WORDNUM = {"half an": "0.5", "half": "0.5", "nửa": "0.5", "one": "1", "an": "1", "a": "1", "một": "1",
            "two": "2", "hai": "2", "three": "3", "ba": "3"}
_WORDS = re.compile(r"\b(" + "|".join(_WORDNUM) + r")\s+(?=hours?\b|giờ|tiếng|minutes?\b|phút)", re.I)
_EXACT = re.compile(r"\bexact(?:ly)?\b|\bprecisely\b|\bsharp\b|đúng|chính xác", re.I)
_MIN = r"(?:min(?:imum)?|at least|no less than|tối thiểu|ít nhất|không dưới|>=?)"
_MAX = r"(?:max(?:imum)?|at most|no more than|up to|under|tối đa|không quá|dưới|<=?)"
_RANGE = re.compile(r"\s*(?:-|–|—|~|to|đến|tới)\s*", re.I)
_NTSC = {23.976: 24000 / 1001, 29.97: 30000 / 1001, 47.952: 48000 / 1001, 59.94: 60000 / 1001, 119.88: 120000 / 1001}


def parse(text) -> dict:
    """User words -> {text, mode natural|range|exact, nominal_s, min_s, max_s}. A bare number is minutes."""
    raw = str(text).strip()
    t = _WORDS.sub(lambda m: _WORDNUM[m[1].lower()] + " ", raw.lower())
    ms = list(_AMT.finditer(t))
    if not ms:
        raise ValueError(f"no duration in {raw!r}")
    units = [_UNIT[m[2]] if m[2] else None for m in ms]
    amts = []  # [seconds, start, end]
    for i, m in enumerate(ms):
        v = float(m[1].replace(",", "."))
        if units[i] is None and amts and units[i - 1] == 3600 and not t[ms[i - 1].end():m.start()].strip():
            amts[-1][0] += v * 60  # "1h30"
            amts[-1][2] = m.end()
            continue
        u = units[i] or next((x for x in units[i + 1:] if x), None) or next((x for x in reversed(units[:i]) if x), 60)
        amts.append([v * u, m.start(), m.end()])
    mn = mx = None
    plain = []
    for a in amts:
        head = t[max(0, a[1] - 20):a[1]]
        if re.search(_MIN + r"\W*$", head):
            mn = a[0]
        elif re.search(_MAX + r"\W*$", head):
            mx = a[0]
        else:
            plain.append(a)
    if len(plain) >= 2 and _RANGE.fullmatch(t[plain[0][2]:plain[1][1]]):
        lo, hi = sorted((plain[0][0], plain[1][0]))
        return {"text": raw, "mode": "range", "nominal_s": (lo + hi) / 2, "min_s": lo, "max_s": hi}
    nominal = plain[0][0] if plain else ((mn + mx) / 2 if mn and mx else mn or mx)
    mode = "exact" if plain and _EXACT.search(t) else "natural"
    return {"text": raw, "mode": mode, "nominal_s": nominal, "min_s": mn, "max_s": mx}


def ranges(intent, cfg=None, floor_s=None) -> dict:
    """{preferred: [lo, hi], acceptable: [lo, hi]} in seconds. floor_s: the pipeline's shortest film (8 min), applied
    to the policy's own lower bound only (a user's explicit minimum stays theirs)."""
    c, n = (cfg or load_config())["duration"], intent["nominal_s"]
    if intent["mode"] == "exact":
        a = p = (n, n)
    elif intent["mode"] == "range":
        a = p = (intent["min_s"], intent["max_s"])
    else:
        lo, hi = intent.get("min_s"), intent.get("max_s")
        a0 = lo if lo is not None else max(n * c["acceptable_min"], floor_s or 0)
        a = (a0, hi if hi is not None else max(n * c["acceptable_max"], a0))
        p = (min(max(n * c["preferred_min"], a[0]), a[1]), max(min(n * c["preferred_max"], a[1]), a[0]))
    return {"preferred": [round(x, 1) for x in p], "acceptable": [round(x, 1) for x in a]}


def validate(d, actual_s, cfg=None) -> dict:
    """d = a manifest (or intent + ranges). status: exact | preferred | acceptable | short | long; round_minute: a
    non-exact film that still ends on :00 (nudge() could not move it; kept in the manifest, not reported)."""
    tol = (cfg or load_config())["duration"]["exact_tolerance_s"]
    s, n = float(actual_s), d["nominal_s"]
    (pl, ph), (al, ah) = d["preferred"], d["acceptable"]
    if d["mode"] == "exact":
        st = "exact" if abs(s - n) <= tol else "short" if s < n else "long"
    else:
        st = "preferred" if pl <= s <= ph else "acceptable" if al <= s <= ah else "short" if s < al else "long"
    out = {"actual_s": round(s, 2), "status": st, "ok": st in ("exact", "preferred", "acceptable")}
    if d["mode"] != "exact" and is_round(s):
        out["round_minute"] = True
    return out


def advice(d, v) -> str | None:
    """One diagnostic line for an out-of-range film; None when nothing to say. Never pads or cuts."""
    s, (al, ah) = v["actual_s"], d["acceptable"]
    if v["status"] == "short":
        return (f"{fmt(s)} is {fmt(max(al, d['nominal_s']) - s if d['mode'] == 'exact' else al - s)} short: add a story "
                "beat or let action peaks / natural rests breathe; never black, freeze frames, repeats or a slower narrator")
    if v["status"] == "long":
        return (f"{fmt(s)} is {fmt(s - (d['nominal_s'] if d['mode'] == 'exact' else ah))} long: drop the weakest scene "
                "or long rests, or split into two films; never speed the narrator or cut the climax / resolution")
    return None


def is_round(s) -> bool:
    """Shows as mm:00 whether a player floors or rounds the seconds."""
    r = float(s) % 60
    return r < 1 or r >= 59.5


def nudge(d, end_s, seed, room_s=math.inf) -> float:
    """Seconds (0 = none) to add to the last shot so a film does not end on :00 (user 2026-12-09: done silently).
    2-9 s (less when the shot has less room) from the film's seed (deterministic: a resume picks the same; films differ, no fixed offset), inside the
    shot's room and the acceptable max; exact films and films not on :00 get 0. d None = no recorded request."""
    if (d and d.get("mode") == "exact") or not is_round(end_s):
        return 0.0
    if d and d.get("acceptable"):
        room_s = min(room_s, d["acceptable"][1] - end_s)
    k = 2 + zlib.crc32(str(seed).encode()) % 8
    k = k if room_s >= k else math.floor(room_s)
    return float(k) if k >= 1 and not is_round(end_s + k) else 0.0  # little room: 1 s still clears an exact :00


def media_s(p) -> float:
    """ffprobe length of a media file (0 when unreadable)."""
    import subprocess
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                           capture_output=True, text=True, timeout=60)
        return float(r.stdout.strip() or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def fmt(s) -> str:
    s = int(round(float(s)))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def seconds(frames, fps) -> float:
    """Elapsed playback time of `frames` at `fps` (23.976 = 24000/1001: frame count, never timecode digits)."""
    f = float(fps)
    return frames / _NTSC.get(round(f, 3), f)


def path(video) -> Path:
    """Full-AI films keep it with their other state in <video>\\.production; footage types in .work/doc_edit/<key>."""
    from .videokey import video_key
    own = Path(str(video)) / ".production" / "duration.json"
    return own if own.is_file() else WORK / video_key(video) / "duration.json"


def record(video, intent=None, file=None, floor_s=None, **fields) -> dict:
    """Merge into the video's manifest and re-validate against the best measure (render > timeline > plan). intent:
    parse() output (the source / story.json words: deterministic, so a resume never re-decides it)."""
    p = Path(file) if file else path(video)
    m = json.loads(p.read_text("utf-8")) if p.is_file() else {}
    if not m:
        from .videokey import channel_of, day_project, split
        from .vtypes import parse as vparse
        name, ch = split(video)
        info = vparse(name) or {}
        m = {"video_id": name, "project_id": day_project(name), "channel": ch or channel_of(video),
             "video_type": info.get("type"), "lang": info.get("lang")}
    if intent:
        m.update(mode=intent["mode"], request=intent["text"], nominal_s=intent["nominal_s"],
                 constraints={"min_s": intent.get("min_s"), "max_s": intent.get("max_s")},
                 **ranges(intent, floor_s=floor_s), policy_version=POLICY_VERSION)
    m.update({k: round(v, 2) if isinstance(v, float) else v for k, v in fields.items() if v is not None})
    of = next((k for k in ("rendered_s", "timeline_s", "planned_s") if m.get(k)), None)
    if of and m.get("acceptable"):
        v = validate(m, m[of])
        m["validation"] = {**v, "of": of}
        notes = [advice(m, v)]
        if m.get("rendered_s") and m.get("timeline_s") and abs(m["rendered_s"] - m["timeline_s"]) > 1:
            notes.append(f"render {fmt(m['rendered_s'])} differs from timeline {fmt(m['timeline_s'])}")
        m["exception"] = "; ".join(x for x in notes if x) or None
    m["updated"] = datetime.now().isoformat(timespec="seconds")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(m, indent=1, ensure_ascii=False), "utf-8")
    return m


def summary(m) -> str:
    got = " · ".join(f"{k} {fmt(m[k + '_s'])}" for k in ("planned", "narrator", "timeline", "rendered") if m.get(k + "_s"))
    v = m.get("validation") or {}
    rng = f"preferred {'-'.join(map(fmt, m['preferred']))} · acceptable {'-'.join(map(fmt, m['acceptable']))}" \
        if m.get("acceptable") else "no request recorded"
    return (f"{m.get('video_id')} {m.get('mode', '?')} \"{m.get('request', '')}\": {got or 'nothing measured'} -> "
            f"{v.get('status', '-')} ({rng})" + (f"\n  exception: {m['exception']}" if m.get("exception") else ""))


def wpm(lang="en", channel=None, cfg=None) -> float:
    """Planning narrator rate: median of measured films (same channel first = same voice), else config wpm_<lang>."""
    got = {}
    for f in WORK.glob("*/duration.json"):
        try:
            d = json.loads(f.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        if (d.get("lang") or "en") == lang and d.get("narrator_wpm"):
            got.setdefault(d.get("channel") == channel, []).append(d["narrator_wpm"])
    vals = got.get(True) if channel and got.get(True) else sum(got.values(), [])
    return round(statistics.median(vals), 1) if vals else float((cfg or load_config())["duration"][f"wpm_{lang}"])


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="dvr_cowork duration", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("parse", help="user words -> mode + ranges").add_argument("text")
    sub.add_parser("show", help="the video's manifest in one line").add_argument("video")
    a = ap.parse_args(argv)
    if a.cmd == "parse":
        i = parse(a.text)
        r = ranges(i)
        print(f"{i['mode']} {fmt(i['nominal_s'])} | preferred {'-'.join(map(fmt, r['preferred']))} | "
              f"acceptable {'-'.join(map(fmt, r['acceptable']))}")
        return 0
    p = path(a.video)
    if not p.is_file():
        print(f"no duration manifest yet ({p}): build_four_files / ai conform writes it")
        return 1
    print(summary(json.loads(p.read_text("utf-8"))))
    return 0
