#!/usr/bin/env python3
"""Logo removal with MiniMax-Remover: logo-free copies in NOLOGO (originals untouched until --overwrite-all),
relinked on V1 of the video timeline. Commands: see ../SKILL.md."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from dvr_cowork.resolve_conn import connect  # noqa: E402
from dvr_cowork.config import load_config  # noqa: E402

TIMELINE = "the video timeline channN_vidK"  # DVR_TIMELINE, else the open one
WORK = ROOT / ".work" / "hide_logo"
CACHE, LIST = WORK / "scan.json", WORK / "check_list.txt"
MANIFEST = WORK / "nologo.json"           # copy -> original (read by plan.py / ledger.py)
OVERWRITTEN = WORK / "overwritten.json"   # replaced copies to relink back after a Resolve quit
EXTS = {".mp4", ".mov", ".mkv", ".mxf", ".avi", ".m4v"}
NOLOGO = Path(os.environ.get("NOLOGO_DIR") or Path(load_config()["paths"]["ai_video"]) / "_nologo")
MINIMAX_PY = Path(r"D:\tools\minimax_remover\venv\Scripts\python.exe")
WORKER = Path(__file__).with_name("minimax_worker.py")
LOGOS = Path(__file__).resolve().parent.parent / "logos"   # known-logo gradient templates at 640x360
PREFIXES = ("LOGO", "[LOGO-")
W, H, N = 640, 360, 8          # analysis size, frames sampled per file
HI, LO = 0.45, 0.33            # NCC: >= HI logo, LO..HI suspect
SHIFT, PAD = 8, 6              # template search radius, template margin (px at 640x360)
EDGE_PAD = 3                   # extra px around the logo box, at source resolution
FPS_END = 8                    # decode rate for the late / early logo search
KNOWN_HI, BAND_W, BAND_H, ANCHOR = 0.47, 160, 80, (20, 16)   # NCC, corner band (px), max gap to the frame edge (x, y)
DONE = {}                      # originals done in this run (normcase path -> stem): --at skips a file a second time


def manifest():
    return json.loads(MANIFEST.read_text("utf-8")) if MANIFEST.exists() else {}


def record(src, dst):
    m = manifest()
    m[str(dst)] = str(src)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(m, indent=1, ensure_ascii=False), "utf-8")


def original_of(path):
    """A clip already relinked to its logo-free copy -> the untouched original (always redo from it)."""
    m = {os.path.normcase(k): v for k, v in manifest().items()}
    return m.get(os.path.normcase(str(path)), str(path))


def known_logo(med):
    """Best known logo on the median frame `med` (640x360): (score, (x0, y0, x1, y1), name) or None below KNOWN_HI."""
    import cv2
    g, best = grad(med).astype(np.float32), None
    for f in sorted(LOGOS.glob("*.npy")):
        tpl = np.load(f).astype(np.float32)
        for c, (y, x) in {"tl": (0, 0), "tr": (0, g.shape[1] - BAND_W), "bl": (g.shape[0] - BAND_H, 0),
                          "br": (g.shape[0] - BAND_H, g.shape[1] - BAND_W)}.items():
            band = g[y:y + BAND_H, x:x + BAND_W]
            for s in np.arange(0.7, 1.45, 0.05):
                t = cv2.resize(tpl, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
                if t.shape[0] >= BAND_H or t.shape[1] >= BAND_W:
                    continue
                _, v, _, (lx, ly) = cv2.minMaxLoc(cv2.matchTemplate(band, t, cv2.TM_CCOEFF_NORMED))
                bx = (x + lx, y + ly, x + lx + t.shape[1], y + ly + t.shape[0])
                gap = (min(bx[0], W - bx[2]), min(bx[1], H - bx[3]))   # distance to the nearest frame edges
                if v >= KNOWN_HI and gap[0] <= ANCHOR[0] and gap[1] <= ANCHOR[1] and (not best or v > best[0]):
                    best = (round(float(v), 3), bx, f"{f.stem} {c}")
    return best


def tail(med, per, bx, gap_max=8):
    """Known-logo box widened toward the frame centre while the logo's text continues ('BBC' -> 'BBC EARTH'):
    static edges or pixels as bright as the logo, letter gaps <= gap_max, at most 1.5x the box width."""
    x0, y0, x1, y1 = bx
    y0 = max(0, y0)
    hot = 0.8 * np.percentile(med[y0:y1, x0:x1], 99)
    step = 1 if x0 < W / 2 else -1
    c, edge, gap = (x1, x0 - 1)[step < 0], (x1, x0)[step < 0], 0
    for _ in range(int(1.5 * (x1 - x0))):
        if not 0 <= c < per.shape[1]:
            break
        if per[y0:y1, c].any() or med[y0:y1, c].max() >= hot:
            edge, gap = c + (step > 0), 0
        else:
            gap += 1
            if gap > gap_max:
                break
        c += step
    return (x0, y0, max(x1, edge), y1) if step > 0 else (min(x0, edge), y0, x1, y1)


def edges_in(per, boxes):
    """Persistent-edge pixels inside boxes (640x360): logo evidence before / after a fill."""
    return sum(int(per[max(0, b[1]):b[3], max(0, b[0]):b[2]].sum()) for b in boxes)


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:format=duration", "-of", "json", path], capture_output=True, text=True)
    j = json.loads(out.stdout or "{}")
    s = (j.get("streams") or [{}])[0]
    return s.get("width"), s.get("height"), float(j.get("format", {}).get("duration") or 0)


def frame_count(p):
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                           "stream=nb_read_packets", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip()


def sample(path):
    """Temporal median + persistent-edge mask of N frames spread over the whole file."""
    _, _, dur = probe(path)
    grab = lambda k: subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{dur * (k + 0.5) / N:.3f}", "-i", path, "-frames:v", "1",
                                     "-vf", f"scale={W}:{H}", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
                                    capture_output=True).stdout
    with ThreadPoolExecutor(N) as pool:
        raws = list(pool.map(grab, range(N)))
    fr = [np.frombuffer(raw[:W * H], np.uint8).reshape(H, W).astype(np.float32) for raw in raws if len(raw) >= W * H]
    if len(fr) < 3:
        return None, None
    f = np.stack(fr)
    g = np.abs(np.diff(f, axis=2))[:, :-1, :] + np.abs(np.diff(f, axis=1))[:, :, :-1]
    return np.median(f, axis=0), (g.min(axis=0) > 20) & (f.std(axis=0)[:-1, :-1] < 6)


def grad(m):
    return np.hypot(np.diff(m, axis=1)[:-1], np.diff(m, axis=0)[:, :-1])


def ncc(a, b):
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-6))


def best_match(g, tpl, x0, y0):
    th, tw = tpl.shape
    best = (-1.0, x0, y0)
    for y in range(max(0, y0 - SHIFT), min(g.shape[0] - th, y0 + SHIFT) + 1):
        for x in range(max(0, x0 - SHIFT), min(g.shape[1] - tw, x0 + SHIFT) + 1):
            best = max(best, (ncc(g[y:y + th, x:x + tw], tpl), x, y))
    return best


def logo_box(g, x, y, w, h):
    """Logo rect inside the matched window, widened to the right while a text tail continues. (x0, y0, x1, y1)."""
    lx0, ly0, lx1, ly1 = x + PAD, y + PAD, x + w - PAD, y + h - PAD
    inside = g[ly0:ly1, lx0:lx1].mean(axis=0)
    ref = float(np.median(g[ly0:ly1, lx1:min(W - 1, lx1 + 2 * (lx1 - lx0))]))   # background level beside the logo
    if inside.mean() > 3 * ref:
        limit, gap, x_end = min(W - 2, lx1 + int(1.3 * (lx1 - lx0))), 0, lx1
        for cx in range(lx1, limit):
            if g[ly0:ly1, cx].mean() > max(2 * ref, 0.35 * inside.mean()):
                x_end, gap = cx + 1, 0
            else:
                gap += 1
                if gap > 10:   # wider than a letter gap: the tail has ended
                    break
        lx1 = x_end
    return lx0, ly0, lx1, ly1


def timeline_files(name=None):
    """Read only: [(file path, start s, end s)] of every V1 item of timeline <name> (default the current one)."""
    project = connect().GetProjectManager().GetCurrentProject()
    from dvr_cowork.resolve_ops import find_timeline
    tl = project.GetCurrentTimeline() if not name else find_timeline(project, name)
    fps, t0 = float(tl.GetSetting("timelineFrameRate")), tl.GetStartFrame()
    out = []
    for it in tl.GetItemListInTrack("video", 1) or []:
        if mp := it.GetMediaPoolItem():
            out.append((mp.GetClipProperty("File Path"), (it.GetStart() - t0) / fps, (it.GetEnd() - t0) / fps))
    return tl.GetName(), out


def report_timeline(name=None):
    """--timeline [name]: which V1 shots carry the logo. Writes nothing. The template comes from this timeline's
    files, so a timeline where almost no shot has the logo may name a wrong recurring edge: check the top hits."""
    tname, items = timeline_files(name)
    files = sorted({p for p, _, _ in items if Path(p).is_file()})
    print(f"timeline '{tname}': {len(items)} V1 shots, {len(files)} files")
    scan(None, files=files, report=lambda fo, side: _print_hits(fo, items, side))


def _print_hits(files_out, items, side):
    def tc(s):
        return f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{s % 60:04.1f}" if s >= 3600 else f"{int(s // 60):02d}:{s % 60:04.1f}"
    rows = [(a, b, v["score"], Path(p).name) for p, a, b in items
            if (v := files_out.get(os.path.normcase(p))) and v["score"] >= LO]
    print(f"logo template at {side}; shots with score >= {LO} (>= {HI} = logo, below = suspect), {len(rows)} shots:")
    for a, b, s, n in rows:
        print(f"  {tc(a)}-{tc(b)}  {s:.2f} {'LOGO' if s >= HI else 'suspect'}  {n[:60]}")


def scan(folder, files=None, report=None):
    """Self-calibrating: static edges shared by many files locate the logo, the strongest files become the template,
    every file is scored by NCC against it. Writes scan.json + check_list.txt and marks V1 clips."""
    files = files or sorted(str(p) for p in Path(folder).iterdir() if p.suffix.lower() in EXTS and p.is_file())
    if not files:
        sys.exit(f"No video files in {folder}")
    res = [sample(f) for f in files]
    ok = [(f, med, per) for f, (med, per) in zip(files, res) if med is not None]
    acc = sum(per.astype(np.int32) for _, _, per in ok)
    ys, xs = np.nonzero(acc >= max(3, acc.max() * 0.3))
    if len(xs) < 20:
        sys.exit(f"{len(ok)} files scanned | no recurring logo found")
    x0, x1 = max(0, xs.min() - PAD), min(W - 1, xs.max() + 1 + PAD)
    y0, y1 = max(0, ys.min() - PAD), min(H - 1, ys.max() + 1 + PAD)
    grads = [grad(med) for _, med, _ in ok]
    top = np.argsort([per[y0:y1, x0:x1].sum() for _, _, per in ok])[::-1][:7]
    tpl = np.mean([grads[i][y0:y1, x0:x1] for i in top], axis=0)

    files_out = {}
    for (f, _, _), g in zip(ok, grads):
        s, x, y = best_match(g, tpl, x0, y0)
        bx = logo_box(g, x, y, x1 - x0, y1 - y0)
        files_out[os.path.normcase(f)] = {"score": round(s, 3), "box": [v / (W if i % 2 == 0 else H) for i, v in enumerate(bx)]}
    default = [(x0 + PAD) / W, (y0 + PAD) / H, (x1 - PAD) / W, (y1 - PAD) / H]
    side = ("top" if y0 < H / 2 else "bottom") + "-" + ("left" if x0 < W / 2 else "right")
    if report:
        return report(files_out, side)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps({"folder": str(Path(folder).resolve()), "default_box": default, "files": files_out}))

    hit = sorted(Path(f).name for f, v in files_out.items() if v["score"] >= HI)
    sus = sorted((Path(f).name, v["score"]) for f, v in files_out.items() if LO <= v["score"] < HI)
    score = {f: files_out[os.path.normcase(f)]["score"] for f, *_ in ok}
    # review list for --list: LOGO lines active (kept '#' if skipped in the last review), SUSPECT lines '#? '
    skipped = set(map(os.path.normcase, skipped_paths(LIST.read_text("utf-8") if LIST.exists() else "")))
    LIST.write_text("# LOGO (delete a line = keep that clip as is; '#' = skipped in your last review)\n"
                    + "".join(f"{'#' if os.path.normcase(f) in skipped else ''}{f}  # {s:.2f}\n"
                              for f, s in sorted(score.items()) if s >= HI)
                    + "# SUSPECT (#? = skipped; delete '#? ' to delogo it)\n"
                    + "".join(f"#? {f}  # {s:.2f}\n" for f, s in sorted(score.items()) if LO <= s < HI), "utf-8")
    try:
        marked = mark(files_out)
    except (SystemExit, Exception):  # noqa: BLE001  no Resolve / no video timeline: the list file is the review
        marked = 0
    print(f"{len(ok)} files scanned | logo at {side} | {len(hit)} with logo, {len(sus)} suspect | "
          f"{marked} markers on '{TIMELINE}' (Purple = logo, Yellow = suspect)")
    print("LOGO: " + ", ".join(n.rsplit(".", 1)[0] for n in hit))
    print("SUSPECT: " + (", ".join(f"{n.rsplit('.', 1)[0]}({s:.2f})" for n, s in sus) or "none"))
    print(f"list: {LIST}")


def skipped_paths(text):
    """Paths of a review list's commented lines ('#D:\\x.mp4', '#? D:\\x.mp4')."""
    return [p for p in (ln.lstrip("#? ").split("  #")[0].strip() for ln in text.splitlines()
                        if ln.startswith("#") and ":\\" in ln) if p]


def list_paths(text):
    """Active path lines of a review list ('#' lines and '  # score' tails ignored)."""
    return [p for p in (ln.split("  #")[0].strip() for ln in text.splitlines() if not ln.lstrip().startswith("#")) if p]


def run_list(path):
    """Delogo every active path of the reviewed list with its scan box -> NOLOGO copy, no relink."""
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {"files": {}, "default_box": None}
    paths = list_paths(Path(path).read_text("utf-8"))
    gone = [p for p in paths if not Path(p).is_file()]
    done, failed = 0, []
    for p in (p for p in paths if Path(p).is_file()):   # one at a time: MiniMax needs the whole GPU
        box = cache["files"].get(os.path.normcase(p), {}).get("box") or cache["default_box"]
        if box is None:
            failed.append(f"{Path(p).name}: not in the last scan")
            continue
        src = original_of(p)
        dst, err = delogo(src, box)
        if dst:
            record(src, dst)
            done += 1
        else:
            failed.append(f"{Path(p).name}: {err}")
    print(f"delogo {done}/{len(paths) - len(gone)} listed clips -> {NOLOGO}")
    print("FAILED: " + ("; ".join(failed) or "none") + " | gone (skipped): "
          + (", ".join(Path(p).name for p in gone) or "none"))


def edit_timeline():
    from dvr_cowork.resolve_ops import video_timeline
    project = connect().GetProjectManager().GetCurrentProject()
    tl = video_timeline(project)
    if not tl:
        sys.exit(f"Timeline '{TIMELINE}' not found")
    project.SetCurrentTimeline(tl)
    return project, tl


def clip_path(it):
    mpi = it.GetMediaPoolItem()
    return os.path.normcase(mpi.GetClipProperty("File Path") or "") if mpi else ""


def mark(files_out):
    _, tl = edit_timeline()
    base = tl.GetStartFrame()
    for f, m in tl.GetMarkers().items():
        if m["name"].startswith(PREFIXES):
            tl.DeleteMarkerAtFrame(f)
    n = 0
    for it in tl.GetItemListInTrack("video", 1):
        v = files_out.get(clip_path(it))
        if not v or v["score"] < LO:
            continue
        sure = v["score"] >= HI
        if tl.AddMarker(int(it.GetStart()) - base, "Purple" if sure else "Yellow",
                        f"{'LOGO' if sure else 'LOGO?'}: {it.GetName()}", f"logo match {v['score']:.2f}",
                        int(it.GetDuration()), "logo"):
            n += 1
    return n


def nologo_path(src):
    """One flat folder on D: (Z: originals -> NOLOGO/z, never written); a name already used by another original
    gets its folder name appended."""
    base = NOLOGO if Path(src).drive.upper() == "D:" else NOLOGO / "z"
    dst = base / Path(src).name
    if os.path.normcase(manifest().get(str(dst), src)) != os.path.normcase(src):
        dst = base / f"{Path(src).stem}__{Path(src).parent.name}{Path(src).suffix}"
    assert dst.drive.upper() != "Z:", dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    return dst


def delogo(src, box, start=0.0, end=None):
    """MiniMax-Remover fill of one or more boxes (fractions of the frame) in [start, end) -> (copy, None) | (None, err)."""
    if not MINIMAX_PY.exists():
        return None, f"MiniMax-Remover not installed ({MINIMAX_PY})"
    w, h, _ = probe(src)
    dst = nologo_path(src)
    bxs = [f"{max(0, int(b[0] * w) - EDGE_PAD)},{max(0, int(b[1] * h) - EDGE_PAD)},"
           f"{min(w, int(np.ceil(b[2] * w)) + EDGE_PAD)},{min(h, int(np.ceil(b[3] * h)) + EDGE_PAD)}"
           for b in (box if isinstance(box[0], (list, tuple)) else [box])]
    r = subprocess.run([str(MINIMAX_PY), str(WORKER), src, str(dst), f"{start:.3f}",
                        f"{-1 if end is None else end:.3f}", *bxs], capture_output=True, text=True)
    if r.returncode:
        return None, (r.stderr.strip() or r.stdout.strip())[-200:]
    if frame_count(src) != frame_count(dst):
        return None, "frame count changed"
    return str(dst), None


def execute():
    if not CACHE.exists():
        sys.exit("No scan found. Run the scan on the folder first.")
    cache = json.loads(CACHE.read_text())
    _, tl = edit_timeline()
    base = tl.GetStartFrame()
    items = tl.GetItemListInTrack("video", 1)
    todo, used = {}, []
    for f, m in tl.GetMarkers().items():
        it = next((i for i in items if int(i.GetStart()) - base <= f < int(i.GetEnd()) - base), None)
        if it is None or not clip_path(it):
            continue
        used.append(f)
        todo.setdefault(os.path.normcase(original_of(clip_path(it))), it.GetMediaPoolItem())
    if not todo:
        sys.exit("No markers on V1 clips.")
    done, failed = 0, []
    for src, mpi in todo.items():   # one at a time: MiniMax needs the whole GPU
        dst, err = delogo(src, cache["files"].get(src, {}).get("box", cache["default_box"]))
        if dst and mpi.ReplaceClip(dst):
            done += 1
            record(src, dst)
        else:
            failed.append(f"{Path(src).name}: {err or 'ReplaceClip failed'}")
    if not failed:
        for f in used:
            tl.DeleteMarkerAtFrame(f)
    print(f"delogo {done}/{len(todo)} clips -> {NOLOGO}, media pool relinked | "
          + ("markers deleted" if not failed else "markers kept (failures): " + "; ".join(failed)))


def _run(idx, gap):
    """Longest run in sorted indices allowing holes up to `gap` (letter spacing) -> (first, last)."""
    if len(idx) == 0:
        return 0, 0
    runs, s = [], idx[0]
    for a, b in zip(idx, idx[1:]):
        if b - a > gap:
            runs.append((s, a)); s = b
    runs.append((s, idx[-1]))
    return max(runs, key=lambda r: r[1] - r[0])


def late_logo(src, quads, h2, w2, head=False):
    """Logo that pops in late and stays: its pixels all stop changing at the same frame, packed in one small
    window, while the background settles at scattered times. head=True: logo at the start, gone later.
    Returns (share, corner, box@640x360, start_s | end_s when head) or None."""
    from numpy.lib.stride_tricks import sliding_window_view
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-vf", f"fps={FPS_END},scale={W}:{H}",
                          "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    f = np.frombuffer(raw, np.uint8)[:len(raw) // (W * H) * W * H].reshape(-1, H, W).astype(np.float32)
    if len(f) < 16:
        return None
    if head:   # logo gone later = a late logo in the reversed clip
        f = f[::-1].copy()
    best = None
    for corner, (oy, ox) in quads.items():
        c = f[:, oy:oy + h2, ox:ox + w2]
        dev = np.abs(c - c[-1]) > 10
        fs = np.where(dev.any(0), len(c) - np.argmax(dev[::-1], axis=0), 0)   # frame from which pixel = end look
        for t in range(3, int(np.median(fs)) - 4):
            # settled at t AND changed abruptly around t: a logo pops in, background settles gradually
            m = ((np.abs(fs - t) <= 1) & (np.abs(c[min(t + 1, len(c) - 1)] - c[t - 3]) > 25)).astype(np.float32)
            if m.sum() < 30:
                continue
            d = sliding_window_view(m, (24, 64)).sum(axis=(2, 3))
            share = d.max() / m.sum()    # logo ~0.7, scattered background ~0.1
            if share > 0.4 and (best is None or share > best[0]):
                r0, r1 = _run(np.nonzero(m.sum(1) >= 3)[0], 2)
                c0, c1 = _run(np.nonzero(m[r0:r1 + 1].sum(0) >= 2)[0], 8)
                if r1 - r0 < 3 or c1 - c0 < 6:   # no dense rows / columns: not a logo
                    continue
                bx = (ox + c0 - 2, oy + r0 - 2, ox + c1 + 3, oy + r1 + 3)
                tt = (len(f) - t + 2) / FPS_END if head else max(0.0, (t - 2) / FPS_END)
                best = (share, corner, bx, tt)
    return best


def static_edges(src, bx, t0, t1):
    """Pixels of box bx (640x360) that are an edge in every frame of [t0, t1] and do not change (sample()'s test)."""
    x0, y0, x1, y1 = (int(v) for v in bx)
    x0, y0 = max(x0, 0), max(y0, 0)
    span = ["-ss", f"{t0:.3f}"] + (["-to", f"{t1:.3f}"] if t1 is not None else [])
    raw = subprocess.run(["ffmpeg", "-v", "error", *span, "-i", src, "-vf", f"fps={FPS_END},scale={W}:{H}",
                          "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    f = np.frombuffer(raw, np.uint8)[:len(raw) // (W * H) * W * H].reshape(-1, H, W)[:, y0:y1, x0:x1].astype(np.float32)
    if len(f) < 3 or f.shape[1] < 2 or f.shape[2] < 2:
        return 0
    g = np.abs(np.diff(f, axis=2))[:, :-1, :] + np.abs(np.diff(f, axis=1))[:, :, :-1]
    return int(((g.min(axis=0) > 20) & (f.std(axis=0)[:-1, :-1] < 6)).sum())


def part_logo(src, corner, heads):
    """Logo on part of the clip only (head=True: at the start then gone; False: popping in late). Best share wins
    -> (corner, box@640x360, start_s, end_s | None) or None."""
    bh, bw = H // 5, W * 3 // 10    # channel logos hug the frame edge: search a corner band, not a quadrant
    bands = {"tl": (0, 0), "tr": (0, W - bw), "bl": (H - bh, 0), "br": (H - bh, W - bw)}
    best = None
    for head in heads:
        f = late_logo(src, {c: bands[c] for c in ([corner] if corner else bands)}, bh, bw, head)
        # late_logo also fires on water / animals: keep it only if the box holds persistent edges while the logo
        # is there (span pulled 0.5 s inward past the padded pop-in time)
        if f and static_edges(src, f[2], *((0.0, f[3] - 0.5) if head else (f[3] + 0.5, None))) >= 20 \
                and (best is None or f[0] > best[0][0]):
            best = (f, head)
    if not best:
        return None
    (_, c, bx, t), head = best
    return (c, bx, 0.0, t) if head else (c, bx, t, None)


def one_clip(name, corner=None, endpart=False, head=False, manual=None, known=None):
    """One shot name or video path: find its logo (known template, else persistent edges, else a logo on part of
    the clip), fill it, relink the V1 clip using it (if any). A video path also works without Resolve (copy only)."""
    try:
        _, tl = edit_timeline()
        items = tl.GetItemListInTrack("video", 1)
    except (SystemExit, Exception):  # noqa: BLE001
        if not Path(name).is_file():
            raise
        items = []
    if Path(name).is_file():
        src = str(Path(name).resolve())
        it = next((i for i in items if os.path.normcase(original_of(clip_path(i))) == os.path.normcase(src)), None)
    else:
        it = next((i for i in items if Path(name).stem.lower() in i.GetName().lower()), None)
        if it is None:
            sys.exit(f"'{name}' is not a file and not on V1 of '{TIMELINE}'")
        src = it.GetMediaPoolItem().GetClipProperty("File Path")
    mpi = it.GetMediaPoolItem() if it else None
    src = original_of(src)
    h2, w2 = H // 2, W // 2
    quads = {"tl": (0, 0), "tr": (0, w2), "bl": (h2, 0), "br": (h2, w2)}
    start, end = 0.0, None
    med, per = sample(src)
    if not (manual or endpart or head):
        known = known or (known_logo(med) if med is not None else None)
        if known:   # known template beats the edge test: its box + text tail, 3 px around
            b = tail(med, per, known[1])
            manual = [(max(0, b[0] - 3), max(0, b[1] - 3), min(W, b[2] + 3), min(H, b[3] + 3))]
    if manual:
        bx, corner = manual[0], (known[2] if known else "manual")
    elif endpart or head:
        found = part_logo(src, corner, [head])
        if not found:
            sys.exit(f"no logo {'leaving' if head else 'appearing late'} found in corner {corner or 'any'}")
        corner, bx, start, end = found
    else:
        if per is None:
            sys.exit("could not decode " + src)
        want = corner
        corner = corner or max(quads, key=lambda c: per[quads[c][0]:quads[c][0] + h2, quads[c][1]:quads[c][1] + w2].sum())
        oy, ox = quads[corner]
        ys, xs = np.nonzero(per[oy:oy + h2, ox:ox + w2])
        if len(xs) >= 20:
            k = (abs(xs - np.median(xs)) < 80) & (abs(ys - np.median(ys)) < 40)   # densest cluster, drops stray edges
            bx = (ox + xs[k].min() - 2, oy + ys[k].min() - 2, ox + xs[k].max() + 3, oy + ys[k].max() + 3)
        else:   # no logo through the whole clip: one only at the start, or popping in late
            found = part_logo(src, want, [True, False])
            if not found:
                sys.exit(f"no logo found in corner {want or 'any'} (whole clip, start or late)")
            corner, bx, start, end = found
    boxes = manual or [bx]
    dst, err = delogo(src, [[b[0] / W, b[1] / H, b[2] / W, b[3] / H] for b in boxes], start, end)
    if not dst or (mpi and not mpi.ReplaceClip(dst)):
        sys.exit(f"failed: {err or 'ReplaceClip failed'}")
    record(src, dst)
    DONE[os.path.normcase(src)] = Path(src).stem
    left = None   # self-check: the logo's edges / template still there?
    if start == 0 and end is None and per is not None:
        ib = [[int(v) for v in b] for b in boxes]
        dmed, dper = sample(dst)
        before, after = edges_in(per, ib), (edges_in(dper, ib) if dper is not None else 0)
        if (dmed is not None and known_logo(dmed)) or after > max(15, 0.3 * before):
            left = f"RESIDUE edges {before}->{after}"
    when = f" 0-{end:.1f}s" if end is not None else f" from {start:.1f}s" if start else ""
    print(f"{Path(src).stem}: {corner} {[int(v) for v in bx]}{when} -> _nologo, "
          + ("relinked" if mpi else "file only") + (f" | {left}" if left else ""))


def at_clip(tc, corner=None):
    """Timeline position (mm:ss / hh:mm:ss) -> the V1 clip there or a neighbour within 1 s (a reported time often
    lands just before the cut), whichever shows the logo best."""
    _, tl = edit_timeline()
    fps, t0 = float(tl.GetSetting("timelineFrameRate")), int(tl.GetStartFrame())
    sec = sum(float(v) * 60 ** i for i, v in enumerate(reversed(tc.split(":"))))
    fr, pad = t0 + round(sec * fps), round(fps)
    h2, w2 = H // 2, W // 2
    quads = {"tl": (0, 0), "tr": (0, w2), "bl": (h2, 0), "br": (h2, w2)}
    best, srcs = None, []
    for it in tl.GetItemListInTrack("video", 1):
        if not (it.GetStart() <= fr + pad and it.GetEnd() > fr - pad) or not it.GetMediaPoolItem():
            continue
        src = original_of(it.GetMediaPoolItem().GetClipProperty("File Path"))
        med, per = sample(src)
        if per is None:
            continue
        score = max(int(np.count_nonzero(per[y:y + h2, x:x + w2])) for c, (y, x) in quads.items() if c in (corner or quads))
        known = known_logo(med)
        # a known logo wins; else a clip starting at / after the time wins, a neighbour ending there only if alone
        rank = (known[0] if known else 0, score >= 20 and it.GetStart() >= fr - pad, score)
        if best is None or rank > best[2]:
            best = (score, src, rank, known)
        srcs.append(src)
    if best and (best[3] or best[0] >= 20) and os.path.normcase(best[1]) in DONE:
        return print(f"{DONE[os.path.normcase(best[1])]}: same file, done above")
    if best and (best[3] or best[0] >= 20):
        return one_clip(best[1], corner, known=best[3])
    bh, bw = H // 5, W * 3 // 10
    bands = {"tl": (0, 0), "tr": (0, W - bw), "bl": (H - bh, 0), "br": (H - bh, W - bw)}
    part = None
    for src in srcs:
        for head in (True, False):
            f = late_logo(src, {c: bands[c] for c in ([corner] if corner else bands)}, bh, bw, head)
            if f and (part is None or f[0] > part[0]):
                part = (f[0], src, head)
    if not part:
        sys.exit(f"no logo found near {tc}")
    one_clip(part[1], corner, endpart=not part[2], head=part[2])


def _relink(project, paths, target):
    """Media pool items whose FULL path is one of `paths` -> `target` (all bins). Never match by file name:
    shot_NNN.mp4 exists in many folders."""
    paths = {os.path.normcase(str(x)) for x in paths}
    def walk(f):
        yield from f.GetClipList() or []
        for s in f.GetSubFolderList() or []:
            yield from walk(s)
    hits = [c for c in walk(project.GetMediaPool().GetRootFolder())
            if os.path.normcase(c.GetClipProperty("File Path") or "") in paths
            and os.path.normcase(c.GetClipProperty("File Path")) != os.path.normcase(str(target))]
    return sum(bool(c.ReplaceClip(str(target))) for c in hits)


def _move_id(ss, orig, old_id):
    """Tags (library index), YOLO cache and clip ledger follow the file to its new content hash."""
    new_id, moved = ss.fast_hash(orig), []
    for key, (root, kind, _) in ss.ROOTS.items():
        p = ss.index_of(root)
        if root.drive.upper() == orig.drive.upper() and p.exists():
            idx = json.loads(p.read_text("utf-8"))
            if old_id in idx["clips"]:
                idx["clips"][new_id] = idx["clips"].pop(old_id)
                ss.save(root, kind, idx)
                moved.append(key + " index")
    p = ROOT / ".work" / "library" / "yolo.json"
    if p.exists():
        cache = json.loads(p.read_text("utf-8"))
        if old_id in cache:
            cache[new_id] = cache.pop(old_id)
            p.write_text(json.dumps(cache, separators=(",", ":")), "utf-8")
            moved.append("yolo cache")
    for led in (ROOT / ".work" / "doc_edit" / "ledgers").glob("*.json"):
        if old_id in led.read_text("utf-8"):
            led.write_text(led.read_text("utf-8").replace(old_id, new_id), "utf-8")
            moved.append(f"ledger {led.stem}")
    return f"id {old_id} -> {new_id} ({', '.join(moved) or 'not indexed'})"


def pending():
    """Logo-free copies waiting for the overwrite question when the video is finished."""
    m = manifest()
    for clean, orig in m.items():
        z = " (Z: read-only, copy stays)" if Path(orig).drive.upper() != "D:" else ""
        print(f"  {Path(orig).name}{z}" + ("" if Path(clean).exists() else "  MISSING copy " + clean))
    print(f"{len(m)} logo-free copies in {NOLOGO}")


def relink_pending():
    """Open project: originals -> their logo-free copy; replaced copies -> the original again (after a Resolve quit)."""
    project = connect().GetProjectManager().GetCurrentProject()
    m, back = manifest(), (json.loads(OVERWRITTEN.read_text("utf-8")) if OVERWRITTEN.exists() else {})
    n = sum(_relink(project, {c, o}, c) for c, o in m.items() if Path(c).exists())
    k = sum(_relink(project, {c, o}, o) for c, o in back.items() if Path(o).exists())
    OVERWRITTEN.unlink(missing_ok=True)
    print(f"relinked {n} item(s) to {len(m)} logo-free copies, {k} item(s) back to {len(back)} overwritten originals")


def _replace_all(jobs):
    import time
    done, locked = [], []
    for c, o, old_id in jobs:
        for _ in range(10):  # Resolve releases the media handles a moment after the close
            try:
                c.replace(o)
                done.append((c, o, old_id))
                break
            except PermissionError:
                time.sleep(1)
        else:
            locked.append((c, o, old_id))
    return done, locked


def overwrite_all():
    """Video finished, user said yes: each D: copy replaces its original (Z: stays), Resolve relinked to the original
    paths, tags / YOLO cache / ledger moved to the new content hash. The project is saved + closed around the
    replaces (Resolve holds the files) and reopened; a file still locked -> Resolve is quit, user reopens, --relink."""
    import time
    sys.path.insert(0, str(ROOT / ".claude" / "skills" / "scan-source" / "scripts"))
    import scan_source as ss
    m = manifest()
    jobs, kept, bad = [], [], []
    for clean, orig in m.items():
        c, o = Path(clean), Path(orig)
        if o.drive.upper() != "D:":
            kept.append(o.name)
        # frame count only: a copy later graded by process-ai-video is 1920x1080 on purpose
        elif not (c.is_file() and o.is_file()) or frame_count(c) != frame_count(o):
            bad.append(f"{o.name}: missing file or frame count differs")
        else:
            jobs.append((c, o, ss.fast_hash(o)))
    if not jobs:
        sys.exit(f"nothing to overwrite | kept (Z:) {kept} | problems {bad}")
    resolve = connect()
    pm = resolve.GetProjectManager()
    project = pm.GetCurrentProject()
    name, cur = project.GetName(), (project.GetCurrentTimeline() or project.GetTimelineByIndex(1)).GetName()
    assert pm.SaveProject(), "project not saved - nothing changed"
    assert pm.CloseProject(project), "could not close the project - nothing changed"
    done, locked = _replace_all(jobs)
    quit_ = bool(locked)
    if quit_:
        resolve.Quit()
        for _ in range(60):
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Resolve.exe"], capture_output=True, text=True).stdout
            if "Resolve.exe" not in out:
                break
            time.sleep(1)
        more, locked = _replace_all(locked)
        done += more
    for c, o, old_id in done:
        print(f"  {o.name}: {_move_id(ss, o, old_id)}")
        m.pop(str(c), None)
    MANIFEST.write_text(json.dumps(m, indent=1, ensure_ascii=False), "utf-8")
    back = {str(c): str(o) for c, o, _ in done}
    end = f" | kept (Z: read-only) {len(kept)} | still locked {[o.name for _, o, _ in locked]} | problems {bad}"
    if quit_:
        OVERWRITTEN.write_text(json.dumps(back, indent=1, ensure_ascii=False), "utf-8")
        print(f"overwritten {len(done)}/{len(jobs)} originals | Resolve was quit to free the files: reopen project "
              f"'{name}', then run --relink" + end)
        return
    project = pm.LoadProject(name)
    if not project:
        OVERWRITTEN.write_text(json.dumps(back, indent=1, ensure_ascii=False), "utf-8")
        sys.exit(f"overwritten {len(done)} originals; reopen project '{name}' by hand, then run --relink")
    tl = next((t for t in (project.GetTimelineByIndex(i) for i in range(1, project.GetTimelineCount() + 1))
               if t.GetName() == cur), None)
    if tl:
        project.SetCurrentTimeline(tl)
    n = sum(_relink(project, {c, o}, o) for c, o, _ in done)
    print(f"overwritten {len(done)}/{len(jobs)} originals | relinked {n} media pool item(s) | "
          f"project '{name}' reopened on '{cur}'" + end)
    # the reopen drops V1 fades set by the API: put back the 4 black fades of every video of this project
    sys.path.insert(0, str(ROOT / ".claude/skills/doc-edit/scripts"))
    import place
    for p in sorted((ROOT / ".work" / "doc_edit").glob("*/project.txt")):
        if p.read_text("utf-8").split("/")[0].strip().lower() == name.lower() and (p.parent / "plan.json").exists():
            print(place.black_fades(p.parent.name))
    if tl:
        project.SetCurrentTimeline(tl)


def selftest():
    assert list_paths("# LOGO\nD:\\a\\x 1.mp4  # 0.52\n# D:\\a\\y.mp4  # 0.40\n\n  D:\\a\\z.mp4\n") == \
        ["D:\\a\\x 1.mp4", "D:\\a\\z.mp4"]
    assert skipped_paths("# LOGO\n#D:\\a\\x.mp4  # 0.52\nD:\\a\\y.mp4  # 0.5\n#? D:\\a\\z.mp4  # 0.4\n") == \
        ["D:\\a\\x.mp4", "D:\\a\\z.mp4"]
    med, per = np.full((H, W), 60.0), np.zeros((H - 1, W - 1), bool)   # 'BBC' squares x 10-40, 'EARTH' x 43-70
    med[10:20, 10:40] = med[12:18, 43:70] = 230
    assert tail(med, per, (10, 10, 40, 20)) == (10, 10, 70, 20), "tail: text after the squares"
    assert tail(med, per, (10, 10, 70, 20)) == (10, 10, 70, 20), "tail: nothing more"
    print("selftest ok")


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k: a[a.index(k) + 1] if k in a and len(a) > a.index(k) + 1 else None
    if "--execute" in a:
        execute()
    elif "--at" in a:   # --at 21:38 tl 05:12 tr 07:40   (corner optional after each time)
        jobs = []
        for v in a[a.index("--at") + 1:]:
            if v in ("tl", "tr", "bl", "br") and jobs:
                jobs[-1][1] = v
            else:
                jobs.append([v, None])
        for tc, corner in jobs:
            print(f"{tc} ", end="", flush=True)
            try:
                at_clip(tc, corner)
            except SystemExit as e:   # one shot failing must not stop the others
                print(f"FAILED: {e}")
    elif "--timeline" in a:
        report_timeline(opt("--timeline"))
    elif "--selftest" in a:
        selftest()
    elif "--list" in a:
        run_list(opt("--list") or LIST)
    elif "--pending" in a:
        pending()
    elif "--overwrite-all" in a:
        overwrite_all()
    elif "--relink" in a:
        relink_pending()
    elif a and Path(a[0]).is_dir():
        scan(a[0])
    elif a:
        boxes = [v for v in a if v.count(",") == 3]   # --box 584,302,607,324 619,346,638,355 (at 640x360)
        rest = [v for v in a if v not in ("--end", "--box") and v not in boxes]
        one_clip(rest[0], rest[1] if len(rest) > 1 else None, "--end" in a,
                 manual=[[int(x) for x in b.split(",")] for b in boxes] or None)
    else:
        sys.exit("usage: hide_logo.py <folder> | --execute | --list [file] | --timeline [name] | "
                 "<shot_NNN|video path> [tl|tr|bl|br] [--end] [--box x0,y0,x1,y1 ...] | --at <mm:ss> [corner] ... | "
                 "--pending | --overwrite-all | --relink")
