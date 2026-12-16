"""Small shared helpers: actionable stop, atomic JSON, ffprobe (moved from the removed full-AI engine, 2026-12-15)."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile


class Stop(RuntimeError):
    """An actionable failure; never continue with guessed media or timing."""


def video_path(value):
    p = Path(value).expanduser().resolve()
    if p.name.lower() == "audios":
        p = p.parent
    if "_pushed" in [s.lower() for s in p.parts]:
        raise Stop("The _pushed folder is outside this workflow.")
    if p.drive.upper() == "Z:" or str(p).startswith("\\\\"):
        raise Stop("Use a local video folder, not a network media root.")
    return p


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def atomic_text(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=p.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, p)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def write_json(path, data):
    atomic_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run(args, timeout=180):
    try:
        r = subprocess.run([str(x) for x in args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError as e:
        raise Stop(f"Missing executable: {args[0]}") from e
    except subprocess.TimeoutExpired as e:
        raise Stop(f"Timed out: {args[0]}; no result assumed.") from e
    if r.returncode:
        raise Stop(f"{args[0]} failed: {r.stderr[-1600:]}")
    return r.stdout


def probe(path, decode=False):
    p = Path(path)
    if not p.is_file() or not p.stat().st_size:
        raise Stop(f"Missing or empty media: {p}")
    before = (p.stat().st_size, p.stat().st_mtime_ns)
    raw = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", p]))
    streams = raw.get("streams", [])
    duration = float(raw.get("format", {}).get("duration", 0))
    if not math.isfinite(duration) or duration <= 0:
        raise Stop(f"Invalid media duration: {p}")
    if decode:
        run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", p, "-f", "null", "-"], timeout=600)
    after = (p.stat().st_size, p.stat().st_mtime_ns)
    if before != after:
        raise Stop(f"File is still changing/copying: {p}")
    v = next((s for s in streams if s["codec_type"] == "video"), None)
    a = next((s for s in streams if s["codec_type"] == "audio"), None)
    from fractions import Fraction
    fps = float(Fraction(v.get("avg_frame_rate", "0/1"))) if v else 0
    return {"duration": duration, "fps": fps, "video": bool(v), "audio": bool(a),
            "width": v.get("width", 0) if v else 0, "height": v.get("height", 0) if v else 0,
            "size": before[0], "mtime_ns": before[1], "sha256": digest(p)}
