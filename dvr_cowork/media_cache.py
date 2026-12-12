r"""Shared local cache of NAS media (audit 2026-12-11: Resolve reading 4K H.264 off the NAS was 9-25x slower and showed
Not Responding; the same timeline on the SSD had none). One copy per NAS file for every project, channel and mode:
<root>\<drive letter>\<same relative path>. Copies only, never moves or deletes; the NAS file and its path stay the
truth: resolve_ops.file_path() reads a cached copy back as its NAS path, so plans, ledgers and anti-repeat rules see
nothing change. Clip choice never depends on the cache (stage reads a finished plan).

    python -m dvr_cowork.media_cache stage <video> [--apply] [--verify]   dry run: files, hits, GB to copy, free, ETA
    python -m dvr_cowork.media_cache relink <video> [--apply] [--back]    the video timeline's pool items -> copies
                                                                          (--back: copies -> their NAS files)
    python -m dvr_cowork.media_cache status                               size, quota, copies no active video uses
"""
import hashlib, json, os, shutil, sqlite3, sys, time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path, PureWindowsPath

from .config import ROOT, load_config


@lru_cache(maxsize=1)
def cfg():
    c = {"root": r"D:\MediaCache", "nas": ["Z:"], "quota_gb": 600, "reserve_free_gb": 100, "readers": 2}
    return c | load_config().get("cache", {})


def is_nas(p):
    return PureWindowsPath(str(p)).drive.upper() in {d.upper() for d in cfg()["nas"]}


def cache_path(src):
    """Z:\\a\\b.mp4 -> <root>\\Z\\a\\b.mp4"""
    p = PureWindowsPath(str(src))
    return Path(cfg()["root"], p.drive.rstrip(":"), *p.parts[1:])


def source(path):
    """A cached copy's NAS path; any other path unchanged (pure string, no lookup)."""
    p, root = PureWindowsPath(str(path)), PureWindowsPath(cfg()["root"])
    try:
        rel = p.relative_to(root)
    except ValueError:
        return str(path)
    return str(PureWindowsPath(rel.parts[0] + ":\\", *rel.parts[1:])) if rel.parts else str(path)


def db():
    from .jobs import db as jobs_db
    c = jobs_db()
    c.executescript("""create table if not exists media_cache(src text primary key, size integer, mtime real, sha text,
        staged text, secs real); create table if not exists media_pins(video text, src text, primary key(video, src));""")
    return c


def local(src):
    """The cached copy to read instead of `src`, or None. Trusts the staging record (no NAS stat at lookup: a NAS
    stat costs ~0.8 s); a copy whose size no longer matches the record is ignored."""
    if not is_nas(src):
        return None
    with db() as c:
        row = c.execute("select size from media_cache where lower(src)=lower(?)", (str(src),)).fetchone()
    lp = cache_path(src)
    return str(lp) if row and lp.is_file() and lp.stat().st_size == row[0] else None


def plan_paths(video):
    """NAS files the video's plan puts on the timeline (V1 clips + audio pieces; alternatives are not placed)."""
    from .videokey import video_key
    plan = json.loads((ROOT / ".work" / "doc_edit" / video_key(video) / "plan.json").read_text("utf-8"))
    ps = {s["path"] for s in plan["slots"] if s.get("status") in ("OK", "WEAK", "FALLBACK") and s.get("path")}
    ps |= {e["path"] for s in plan["slots"] for e in s.get("audio", []) if e.get("path") and e.get("status") == "OK"}
    return sorted(p for p in ps if is_nas(p))


def _copy(src, verify):
    """Atomic: <copy>.part, size check, rename. One NAS read (the sha256 of --verify is taken while copying)."""
    dst = cache_path(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    part, h, t = dst.with_name(dst.name + ".part"), hashlib.sha256() if verify else None, time.time()
    st = os.stat(src)
    with open(src, "rb") as fi, open(part, "wb") as fo:
        while b := fi.read(8 << 20):
            fo.write(b)
            h and h.update(b)
    if part.stat().st_size != st.st_size:
        raise OSError(f"size differs after copy: {src}")
    os.replace(part, dst)
    return src, st.st_size, st.st_mtime, h.hexdigest() if h else None, time.time() - t


def stage(video, apply=False, verify=False):
    """Prefetch the plan's NAS files. Dry run: counts, GB, free disk, ETA. --apply: copy (resume = skip done files),
    pin them to the video. Refuses (nothing copied) past the quota or the free-space reserve."""
    c, srcs = cfg(), plan_paths(video)
    with db() as con:
        rows = {s: (z, m) for s, z, m in con.execute("select lower(src), size, mtime from media_cache")}
        rate = con.execute("select sum(size) / sum(secs) from media_cache where secs > 0").fetchone()[0] or 10 * 2**20
    with ThreadPoolExecutor(c["readers"]) as ex:  # one NAS stat per file, here only (never at lookup)
        stats = dict(zip(srcs, ex.map(lambda s: (os.stat(s).st_size, os.stat(s).st_mtime) if os.path.exists(s) else None, srcs)))
    sizes = {s: st and st[0] for s, st in stats.items()}
    hit = [s for s in srcs if stats[s] and rows.get(s.lower()) == stats[s] and cache_path(s).is_file()]  # same size + mtime
    todo = [s for s in srcs if s not in hit and sizes[s] is not None]
    gone = [s for s in srcs if sizes[s] is None]
    need, used = sum(sizes[s] for s in todo), sum(z for z, _ in rows.values())
    root = Path(c["root"]).anchor or c["root"]
    free = shutil.disk_usage(root).free
    print(f"{video}: {len(srcs)} NAS files in the plan, cache hits {len(hit)} ({len(hit) / max(1, len(srcs)):.0%}), to copy "
          f"{len(todo)} = {need / 2**30:.1f} GB (~{need / rate / 60:.0f} min at {rate / 2**20:.0f} MB/s); cache "
          f"{used / 2**30:.1f}/{c['quota_gb']} GB; {root} free {free / 2**30:.0f} GB" + (f"; missing on NAS {len(gone)}" if gone else ""))
    if used + need > c["quota_gb"] * 2**30 or free - need < c["reserve_free_gb"] * 2**30:
        raise SystemExit("over the cache quota / free-space reserve: nothing copied. Free space with `status` "
                         "(it lists copies no active video uses and the command to remove them)")
    if not apply:
        print("dry run: nothing copied (--apply to stage)")
        return
    done = 0
    with ThreadPoolExecutor(c["readers"]) as ex:
        for src, size, mtime, sha, secs in ex.map(lambda s: _copy(s, verify), todo):
            with db() as con:
                con.execute("insert or replace into media_cache values(?,?,?,?,datetime('now','localtime'),?)",
                            (src, size, mtime, sha, secs))
            done += 1
    with db() as con:
        con.executemany("insert or ignore into media_pins values(?,?)", [(video, s) for s in hit + todo])
    print(f"staged {done} files; {len(hit) + done}/{len(srcs)} of the plan read from {c['root']}")


def relink(video, apply=False, back=False):
    """Pool items of the video's timeline whose NAS file is cached -> the copy (ReplaceClip); back: copies -> their NAS
    file again. An item another video timeline of the project also uses is left alone (other timelines never change)."""
    from .resolve_conn import connect
    from .resolve_ops import VIDEO_TL, file_path, get_project, list_timelines, use_video, video_timeline
    use_video(video)
    pm, project = get_project(connect(load_config()))
    tl = video_timeline(project)
    assert tl, "the video's timeline channN_vidK is not in the open project"
    mine, others = {}, set()
    for t in list_timelines(project):
        if t and (t.GetUniqueId() == tl.GetUniqueId() or VIDEO_TL.fullmatch(t.GetName() or "")):
            for k in ("video", "audio"):
                for n in range(1, int(t.GetTrackCount(k) or 0) + 1):
                    for it in t.GetItemListInTrack(k, n) or []:
                        m = it.GetMediaPoolItem()
                        if m and t.GetUniqueId() == tl.GetUniqueId():
                            mine[m.GetUniqueId()] = m
                        elif m:
                            others.add(m.GetUniqueId())
    free = [m for u, m in mine.items() if u not in others]
    if back:
        todo = [(m, file_path(m)) for m in free if m.GetClipProperty("File Path") != file_path(m)]
    else:
        todo = [(m, l) for m in free if m.GetClipProperty("File Path") == file_path(m) and (l := local(file_path(m)))]
    print(f"{tl.GetName()}: {len(mine)} pool items, {len(todo)} -> {'NAS files' if back else 'cached copies'}, "
          f"{sum(u in others for u in mine)} shared with another video timeline (kept on the NAS)")
    if apply and todo:
        ok = sum(bool(m.ReplaceClip(l)) for m, l in todo)
        pm.SaveProject()
        print(f"relinked {ok}/{len(todo)}")


def status():
    from .jobs import DOC
    active = {d.name for d in DOC.glob("*") if (d / "plan.json").exists()
              and Path(json.loads((d / "plan.json").read_text("utf-8")).get("video_dir", "")).is_dir()}
    with db() as con:
        rows = con.execute("select src, size from media_cache").fetchall()
        pinned = {s for v, s in con.execute("select video, src from media_pins") if v in active}
    idle = [(s, z) for s, z in rows if s not in pinned]
    print(f"cache {sum(z for _, z in rows) / 2**30:.1f}/{cfg()['quota_gb']} GB, {len(rows)} files; no active video uses "
          f"{len(idle)} = {sum(z for _, z in idle) / 2**30:.1f} GB")
    if idle:  # Claude never deletes files (CLAUDE.md rule 5): the user runs this
        print("to free them (PowerShell, check first):\n  " + "\n  ".join(
            f"Remove-Item -LiteralPath '{cache_path(s)}'" for s, _ in idle[:20]) + (f"\n  ... +{len(idle) - 20}" if len(idle) > 20 else ""))


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    {"stage": lambda: stage(a[1], "--apply" in sys.argv, "--verify" in sys.argv),
     "relink": lambda: relink(a[1], "--apply" in sys.argv, "--back" in sys.argv), "status": status}[a[0]]()
