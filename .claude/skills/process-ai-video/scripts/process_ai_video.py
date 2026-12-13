#!/usr/bin/env python3
"""Make AI-generated clips look like camera footage, in place or filed into a library root.

    process_ai_video.py                      every clip under D:\\AI_video not processed yet (overwrites!)
    process_ai_video.py <folder or file>...  only these, in place (same name + extension)
    process_ai_video.py <folder or file>... --location DIR   then filed into DIR by organize.py (species / landscape,
                                             else DIR\\_check 'needs tagging'); the source goes only after that
    process_ai_video.py --compare OUTDIR <file>...   side-by-side test renders (original | graded), no overwrite
    process_ai_video.py --selftest

Per clip: measure 6 frames, then grade toward the user's real stock footage (luma p1 ~0.08, p99 ~0.85,
sat p95 ~0.76, neutral greys): white balance from near-grey pixels, levels, saturation, softer micro-detail,
fill 1920x1080 (lanczos), fine temporal luma grain. A metadata marker prevents grading a clip twice.
Leading character-sheet frames (grid of labelled views the AI generator puts before the shot) are cut off.
Each render goes to a temp file (next to the original, or in DIR), is checked (frame count, audio streams), then
replaces the original / is filed. A failed render or check keeps the source."""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
sys.path[:0] = [str(Path(__file__).resolve().parents[4]), str(Path(__file__).resolve().parents[2] / "tag-source/scripts")]
import organize  # noqa: E402  filing, tags, index follow (shared with organize.py / hide_logo.py)
from dvr_cowork.config import load_config  # noqa: E402
ROOT = Path(load_config()["paths"]["ai_video"])  # AI clips root of this machine (config.toml)
MARK = "ai_look_v3cs"   # graded + character sheet cut
V3 = "ai_look_v3"        # graded earlier, not checked for a character sheet: sheet cut only
OLD = "ai_look_v2"       # base grade done earlier: only the v3 colour stage is added (+ sheet cut)
LOG = Path(__file__).resolve().parents[4] / ".work" / "process_ai_video" / "log.jsonl"
# path -> [size, mtime_ns] of clips known to need nothing: unchanged files are skipped without ffprobe
INDEX = LOG.parent / "done_index.json"
EXTS = {".mp4", ".mov", ".m4v", ".mkv"}
W, H = 640, 360
# targets measured on 20 random clips of Z:\Unseen\Amazona\video
BLACK, WHITE, SAT = 0.075, 0.86, 0.76
JOBS = 3


def ffprobe(p, *args):
    return subprocess.run(["ffprobe", "-v", "error", *args, str(p)], capture_output=True, text=True).stdout.strip()


def mark(p):
    return ffprobe(p, "-show_entries", "format_tags=comment", "-of", "csv=p=0")


def fps(p):
    return Fraction(ffprobe(p, "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0"))


# Character sheet at the head of the clip: a sheet frame then a hard cut to footage (biggest frame-to-frame jump in
# the first CS_MAX frames > CUT_MIN and >= CUT_RATIO x the clip's median jump), or else leading frames that show a
# panel grid (long straight borders in both directions). Frames are native, decoded in memory.
CS_W, CS_H, CS_SCAN, CS_MAX = 480, 270, 24, 8
EDGE, CUT_MIN, CUT_RATIO = 30, 35.0, 3.0


def border_lines(edges, min_run=0.25):
    """Number of distinct rows of `edges` (bool) that hold a straight run >= min_run of the width."""
    h, w = edges.shape
    need = int(min_run * w)
    count, last = 0, -10
    for y in range(int(h * 0.03), int(h * 0.97)):
        d = np.diff(np.concatenate(([0], edges[y].astype(np.int8), [0])))
        runs = np.flatnonzero(d == -1) - np.flatnonzero(d == 1)
        if runs.size and runs.max() >= need:
            if y - last > 4:
                count += 1
            last = y
    return count


def has_panels(f):
    return border_lines(np.abs(np.diff(f, axis=0)) > EDGE) + border_lines((np.abs(np.diff(f, axis=1)) > EDGE).T) >= 2


def sheet_frames(p):
    """Count of leading frames that are a character sheet (0 if none)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-frames:v", str(CS_SCAN), "-vf", f"scale={CS_W}:{CS_H}",
                          "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    n = len(raw) // (CS_W * CS_H)
    fr = np.frombuffer(raw, np.uint8)[: n * CS_W * CS_H].reshape(-1, CS_H, CS_W).astype(np.int16)
    if len(fr) < 3:
        return 0
    d = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
    k = int(np.argmax(d[:CS_MAX]))
    if d[k] > CUT_MIN and d[k] / max(float(np.median(d)), 3.0) >= CUT_RATIO:
        return k + 1
    n = 0
    for f in fr[:CS_MAX]:
        if not has_panels(f):
            break
        n += 1
    return n


def frames(p, vf=""):
    dur = float(ffprobe(p, "-show_entries", "format=duration", "-of", "csv=p=0") or 0)
    out = []
    for t in (0.1, 0.25, 0.4, 0.55, 0.7, 0.85):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{dur * t:.2f}", "-i", str(p), "-frames:v", "1",
                              "-vf", (vf + "," if vf else "") + f"scale={W}:{H}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                             capture_output=True).stdout
        if len(raw) == W * H * 3:
            out.append(np.frombuffer(raw, np.uint8).reshape(H, W, 3).astype(np.float32) / 255)
    return np.stack(out) if out else None


def params(f):
    """Grade parameters that move this clip's statistics toward the real-footage targets."""
    y = f @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    mx, mn = f.max(-1), f.min(-1)
    sat = (mx - mn) / (mx + 1e-6)
    p1, p99, s95 = (float(np.percentile(y, 1)), float(np.percentile(y, 99)), float(np.percentile(sat, 95)))
    # white balance from near-neutral midtone pixels only (foliage is saturated, so it does not vote)
    grey = (sat < 0.22) & (y > 0.15) & (y < 0.85)
    r, g, b = (f[..., i][grey].mean() for i in range(3)) if grey.sum() > 2000 else (0.0, 0.0, 0.0)
    rb, gm = float(r - b), float(g - (r + b) / 2)
    # levels: lift blacks to BLACK; raise whites toward WHITE but never more than +20 % (dark scenes stay dark)
    lo = max(p1, BLACK)
    hi = min(max(p99, min(WHITE, p99 * 1.2)), 0.95)
    a = (hi - lo) / max(p99 - p1, 0.05)
    b0 = max(0.0, lo - a * p1)
    top = min(1.0, hi + (1 - p99) * a)
    curve = (f"0/{lo:.3f}" if p1 < 0.01 else f"0/{b0:.3f} {p1:.3f}/{lo:.3f}") + f" {p99:.3f}/{hi:.3f} 1/{top:.3f}"
    return {"p1": round(p1, 3), "p99": round(p99, 3), "sat95": round(s95, 3), "rb": round(rb, 3), "gm": round(gm, 3),
            "curve": curve,
            "sat": round(float(np.clip(0.95 / max(s95, 0.01), 0.95, 1.0)), 3),
            # teal/blue casts are the AI "cinematic" look -> remove hard (colorbalance needs ~3x the measured cast);
            # warm casts are usually real light (sun, golden hour) -> touch lightly
            "wb_r": round(float(np.clip(-rb * (3.0 if rb < 0 else 0.6), -0.12, 0.12)), 3),
            "wb_g": round(float(np.clip(-gm * 0.8, -0.06, 0.06)), 3)}


# v3 colour targets: ~20 % under the user's real stock footage (measured: s90 0.705; per-hue p75
# R .48 Y .56 G .59 C .37 B .27 M .28). Saturation is only ever pulled down, never pushed up.
S90 = 0.55
HUE_T = {"r": 0.38, "y": 0.45, "g": 0.47, "c": 0.30, "b": 0.22, "m": 0.22}
HUE_BAND = {"r": (-30, 30), "y": (30, 75), "g": (75, 165), "c": (165, 210), "b": (210, 270), "m": (270, 330)}


def colour(f):
    """Measure saturation overall (s90) and per hue band (p75), return the pull-down that reaches the targets."""
    mx, mn = f.max(-1), f.min(-1)
    s = (mx - mn) / (mx + 1e-6)
    c = mx - mn + 1e-6
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    hue = np.where(mx == r, ((g - b) / c) % 6, np.where(mx == g, (b - r) / c + 2, (r - g) / c + 4)) * 60
    hue = np.where(hue > 330, hue - 360, hue)
    lit = mx > 0.15
    s90 = float(np.percentile(s[lit], 90))
    k = float(np.clip(S90 / s90, 0.65, 1.0))
    out = {"s90": round(s90, 3), "vsat": round(k, 3), "hue": {}}
    for name, (lo, hi) in HUE_BAND.items():
        m = lit & (hue >= lo) & (hue < hi) & (s > 0.1)
        if m.sum() < 0.01 * m.size:   # colour hardly present: leave it
            continue
        p75 = float(np.percentile(s[m], 75)) * k
        if p75 > HUE_T[name] * 1.05:
            out["hue"][name] = round(float(np.clip(HUE_T[name] / p75 - 1, -0.35, 0)), 3)
    return out


def refine(src, pre, cs):
    """eq=saturation acts weaker than its factor on real images: measure the result once and correct."""
    f = frames(src, ",".join(x for x in (pre, colour_chain(cs)) if x))
    if f is not None:
        mx = f.max(-1)
        got = float(np.percentile(((mx - f.min(-1)) / (mx + 1e-6))[mx > 0.15], 90))
        if got > S90 * 1.03:
            cs["vsat"] = round(float(np.clip(cs["vsat"] * S90 / got, 0.55, 1.0)), 3)
        cs["s90_out"] = round(got, 3)
    return cs


def colour_chain(cs):
    return ",".join([f"eq=saturation={cs['vsat']}"] +
                    [f"huesaturation=saturation={v}:colors={n}" for n, v in cs["hue"].items()])


def base(pr):
    wb = f"colorbalance=rs={pr['wb_r'] * 0.6:.3f}:rm={pr['wb_r']:.3f}:bs={-pr['wb_r'] * 0.6:.3f}:bm={-pr['wb_r']:.3f}" \
         f":gm={pr['wb_g']:.3f}"
    return ",".join([
        wb,
        f"curves=master='{pr['curve']}'",
        f"eq=saturation={pr['sat']}",
        "huesaturation=saturation=-0.08:colors=r+y",
        "huesaturation=saturation=-0.08:colors=c+b",
    ])


FINISH = "unsharp=7:7:-0.30:7:7:0,scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,"          "crop=1920:1080,setsar=1,noise=c0s=5:c0f=t"


def frame_count(p):
    return int(ffprobe(p, "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets",
                       "-of", "csv=p=0") or 0)


def verify(src, out, cut=0):
    """ffprobe the render against its source: frame count = source - cut, same number of audio streams."""
    if frame_count(out) != frame_count(src) - cut:
        return "frame count changed"
    a = lambda p: len(ffprobe(p, "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0").split())  # noqa: E731
    return None if a(out) == a(src) else "audio streams changed"


def render(src, vf, dst, compare=False, cut=0):
    """cut = leading frames dropped (character sheet); audio is then trimmed by the same time and re-encoded."""
    trim = f"trim=start_frame={cut},setpts=PTS-STARTPTS," if cut else ""
    audio = ["-af", f"atrim=start={float(cut / fps(src)):.4f},asetpts=PTS-STARTPTS", "-c:a", "aac", "-b:a", "192k"] \
        if cut else ["-c:a", "copy"]
    fc = f"[0:v]{trim}split[a][b];[b]{vf}[g];[a]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080[o];" \
         f"[o][g]hstack[v]" if compare else f"[0:v]{trim}{vf}[v]"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-filter_complex", fc, "-map", "[v]",
                        "-map", "0:a?", "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p",
                        *audio, "-map_metadata", "0", "-metadata", f"comment={MARK}",
                        "-movflags", "+faststart", str(dst)], capture_output=True, text=True)
    return r.returncode == 0, r.stderr.strip()[-200:]


def process(src, compare_dir=None, out_dir=None):
    """out_dir (--location): the checked render stays there as r['out'] for organize.file_into; else replaces src."""
    try:
        m = mark(src)
        if compare_dir is None and m == MARK:
            return {"file": str(src), "status": "skipped"}
        cut = sheet_frames(src)
        if m == V3:   # graded already: only cut the sheet, never grade twice
            if not cut and compare_dir is None:
                return {"file": str(src), "status": "skipped"}
            f, pr, vf = True, {"base": "v3"}, "null"
        elif m == OLD:   # base grade, softening, 1080p and grain already in the file: colour stage only
            f = frames(src)
            pr = {} if f is None else refine(src, "", {"base": "v2", **colour(f)})
            vf = None if f is None else colour_chain(pr)
        else:
            f = frames(src)
            if f is not None:
                pr = params(f)
                f = frames(src, base(pr))   # measure colour after the base grade, render in one encode
                if f is not None:
                    pr.update(refine(src, base(pr), colour(f)))
                    vf = f"{base(pr)},{colour_chain(pr)},{FINISH}"
        if f is None:
            return {"file": str(src), "status": "failed", "error": "cannot decode"}
        pr["cs"] = cut
        if compare_dir:
            dst = Path(compare_dir) / f"{src.parent.name}_{src.stem}_compare.mp4"
            ok, err = render(src, vf, dst, compare=True, cut=cut)
            return {"file": str(src), "status": "compare" if ok else "failed", "error": err or None, **pr}
        tmp = (Path(out_dir) / f"{src.parent.name}_{src.stem}.processing{src.suffix}" if out_dir
               else src.with_name(src.stem + ".processing" + src.suffix))
        ok, err = render(src, vf, tmp, cut=cut)
        err = verify(src, tmp, cut) if ok else err
        if not err and not out_dir:
            try:
                organize.put(tmp, src, src)
            except OSError as e:   # e.g. open in Resolve
                err = f"source not replaced: {e}"
        if err:
            tmp.unlink(missing_ok=True)
            return {"file": str(src), "status": "failed", "error": err, **pr}
        return {"file": str(src), "status": "done", **pr, **({"out": str(tmp)} if out_dir else {})}
    except Exception as e:  # one bad clip must not stop the batch
        return {"file": str(src), "status": "failed", "error": repr(e)[-200:]}


def stamp(p):
    s = p.stat()
    return [s.st_size, s.st_mtime_ns]


def targets(args, compare_dir=None, location=None):
    out, loc = [], location and Path(os.path.abspath(location))
    for a in args or [str(ROOT)]:
        p = Path(os.path.abspath(a))
        # user rule 2026-10-11: Z: is READ + COPY only: in place needs a writable drive (--compare / --location write elsewhere)
        assert not organize.read_only(p) or compare_dir or loc, f"refusing to overwrite on read-only drive Z: {p} (use --location)"
        inner = loc if loc and p in loc.parents else None   # output root inside the scanned folder: never re-scanned
        out += sorted(x for x in p.rglob("*") if x.suffix.lower() in EXTS and ".processing" not in x.name
                      and not {"_nologo", "_z_nologo"} & set(x.parts) and not (inner and inner in x.parents)) \
            if p.is_dir() else [p]
    return out


def run(argv):
    ap = argparse.ArgumentParser(prog="process_ai_video.py")
    ap.add_argument("source", nargs="*", help="clip files / folders (default: the whole AI root, in place)")
    ap.add_argument("--compare", metavar="OUTDIR", help="side-by-side test renders only: sources never touched")
    ap.add_argument("--location", metavar="DIR", help="output root: processed clips filed there by organize.py")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.compare and a.location:
        ap.error("--compare only makes test renders (sources untouched, nothing filed): it cannot take --location")
    if a.location and (not a.source or Path(a.location).suffix.lower() in EXTS or organize.read_only(a.location)):
        ap.error("--location DIR needs source files / folders and a writable output folder (not a file, not Z:)")
    compare_dir, loc = a.compare, a.location
    for d in (compare_dir, loc):
        if d:
            Path(d).mkdir(parents=True, exist_ok=True)
    files = targets(a.source, compare_dir, loc)
    for leftover in {*ROOT.rglob("*.processing.*"), *(Path(loc).glob("*.processing.*") if loc else ())}:   # interrupted run
        try:
            leftover.unlink()
        except PermissionError:   # locked = another run is rendering it right now
            pass
    LOG.parent.mkdir(parents=True, exist_ok=True)
    index = json.loads(INDEX.read_text("utf-8")) if INDEX.exists() else {}
    cached = set() if compare_dir else {f for f in files if index.get(str(f)) == stamp(f)}
    files = [f for f in files if f not in cached]
    # content id + tags read before anything is replaced (scan-source keys = content hash)
    tags = {} if compare_dir else organize.tags_of(files + sorted(cached) if loc else files)
    res, moves = [], []

    def settle(r, log):
        """Log + done_index by the final path; tags follow a clip whose content they still describe (no sheet cut)."""
        log.write(json.dumps(r, ensure_ascii=False) + "\n")
        log.flush()
        f = Path(r.get("final") or r["file"])
        if compare_dir is None and r["status"] in ("done", "skipped", "needs tagging") and f.exists():
            index.pop(r["file"], None)
            index[str(f)] = stamp(f)
            old, t = tags.get(Path(r["file"]), (None, None))
            if t and not r.get("cs") and (r["status"] != "skipped" or str(f) != r["file"]):
                moves.append((Path(r["file"]), old, f))

    try:
        with ThreadPoolExecutor(JOBS) as pool, open(LOG, "a", encoding="utf-8") as log:
            for r in pool.map(lambda p: process(p, compare_dir, loc), files):
                res.append(r)
                if not loc:
                    settle(r, log)
            if loc:   # file the checked renders (and clips graded before) into DIR; only then the sources go
                res += [{"file": str(f), "status": "skipped"} for f in sorted(cached)]
                ok = [r for r in res if r["status"] in ("done", "skipped")]
                got = {o: (d, st, why) for o, d, st, why in organize.file_into(loc, [
                    (Path(r["file"]), "character sheet cut" if r.get("cs") else tags[Path(r["file"])][1],
                     Path(r.get("out", r["file"]))) for r in ok])}
                for r in ok:
                    d, st, why = got[Path(r["file"])]
                    r.update(final=str(d) if d else None, note=why, status=r["status"] if st == "done" else st)
                    if d is None and r.get("out"):
                        Path(r["out"]).unlink(missing_ok=True)
                for r in res:
                    settle(r, log)
        organize.follow(moves)
    finally:   # keep what was learned even if the run is interrupted
        if compare_dir is None:
            INDEX.write_text(json.dumps(index, ensure_ascii=False), "utf-8")
    count = {s: sum(1 for r in res if r["status"] == s) for s in ("done", "skipped", "needs tagging", "compare", "failed")}
    print(" | ".join(f"{k} {v}" for k, v in count.items() if v) + f" | of {len(res)} | unchanged (index) {len(cached)}")
    strong = [f"{Path(r['file']).parent.name}/{Path(r['file']).name} (wb {r['wb_r']:+.2f})"
              for r in res if r["status"] != "failed" and abs(r.get("wb_r", 0)) >= 0.08]
    if strong:
        print("STRONG WB SHIFT (check by eye): " + ", ".join(strong[:20]) + (f" ... +{len(strong) - 20}" if len(strong) > 20 else ""))
    cs = [f"{Path(r['file']).parent.name}/{Path(r['file']).name} ({r['cs']}f)"
          for r in res if r["status"] != "failed" and r.get("cs")]
    if cs:
        print(f"CHARACTER SHEET CUT ({len(cs)}): " + ", ".join(cs[:30]) + (f" ... +{len(cs) - 30}" if len(cs) > 30 else ""))
    for r in res:
        if loc:   # per clip: source -> final path | status (why)
            print(f"{r['file']} -> {r.get('final') or '-'} | {r['status']}"
                  + "".join(f" ({x})" for x in (r.get("note") or r.get("error"),) if x))
        elif r["status"] == "failed":
            print(f"FAILED: {r['file']}: {r.get('error')}")
    return res


def selftest():
    """Temp clips only (ffmpeg testsrc, paths with spaces): in place keeps name + extension and never grades twice;
    a failed render keeps the source; --compare + --location refused; --location files into DIR\\_check (no tags)
    with the sheet cut reported; a read-only (simulated Z:) source is only read; empty folder."""
    global INDEX, LOG, ROOT, render
    import tempfile

    def clip(p, sheet=False):   # 1 s 320x180 + audio; sheet = 3 white head frames, then a hard cut
        v = "gradients=s=320x180:r=24:d=1"   # no straight edges (testsrc reads as a panel grid)
        v = f"color=c=white:s=320x180:r=24:d=0.125[w];{v}[t];[w][t]concat=n=2:v=1:a=0" if sheet else v
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", v, "-f", "lavfi", "-i", "sine=d=1",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(p)], check=True)

    def refused(argv, exc):
        try:
            run(argv)
        except exc:
            return True
        return False

    keep = INDEX, LOG, ROOT, render, organize.read_only
    with tempfile.TemporaryDirectory(prefix="pav test ") as tmp:
        tmp = Path(tmp)
        ROOT, INDEX, LOG = tmp, tmp / "done_index.json", tmp / "log.jsonl"
        src, lib = tmp / "in box", tmp / "out lib"
        src.mkdir()
        (tmp / "empty").mkdir()
        a, b, c, z = src / "shot 1.mp4", src / "shot 2.mov", src / "shot 3.mp4", src / "shot 4.mp4"
        for p in (a, b, c, z):
            clip(p, sheet=p == c)
        try:
            assert run([str(tmp / "empty")]) == []
            (r,) = run([str(a)])
            assert r["status"] == "done" and a.exists() and mark(a) == MARK and not list(src.glob("*.processing*"))
            assert r["cs"] == 0 and frame_count(a) == 24 and ffprobe(a, "-show_entries", "stream=width", "-of", "csv=p=0").split()[0] == "1920"
            assert run([str(a)]) == [], "unchanged clip not skipped by done_index"
            INDEX.unlink()
            assert run([str(a)])[0]["status"] == "skipped", "graded twice"
            before, render = b.read_bytes(), lambda *x, **k: (False, "mock render failure")
            (r,) = run([str(b)])
            render = keep[3]
            assert r["status"] == "failed" and b.read_bytes() == before and not list(src.glob("*.processing*"))
            assert refused(["--compare", str(tmp / "cmp"), "--location", str(lib), str(a)], SystemExit)
            assert refused(["--location", str(lib)], SystemExit), "--location without sources"
            r = {Path(x["file"]).name: x for x in run([str(a), str(c), "--location", str(lib)])}
            s3 = lib / "_check" / "shot 3.mp4"
            assert r["shot 3.mp4"]["status"] == "needs tagging" and r["shot 3.mp4"]["note"] == "character sheet cut"
            assert r["shot 3.mp4"]["cs"] == 3 and r["shot 3.mp4"]["final"] == str(s3) and frame_count(s3) == 24 and not c.exists()
            assert r["shot 1.mp4"]["final"] == str(lib / "_check" / "shot 1.mp4") and mark(lib / "_check" / "shot 1.mp4") == MARK
            assert not a.exists() and not list(lib.glob("*.processing*"))
            organize.read_only = lambda p: src == Path(p) or src in Path(p).parents   # in box = simulated Z:
            assert refused([str(z)], AssertionError), "in place on a read-only drive"
            before = z.read_bytes()
            (r,) = run([str(z), "--location", str(lib)])
            assert r["status"] == "needs tagging" and z.read_bytes() == before and mark(r["final"]) == MARK
        finally:
            INDEX, LOG, ROOT, render, organize.read_only = keep
    print("selftest ok")


if __name__ == "__main__":
    run(sys.argv[1:])
