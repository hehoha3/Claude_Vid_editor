"""python -m dvr_cowork - DaVinci Resolve co-worker CLI, one entry point for both video types (user 2026-11-05).

  dvr profile detect|context|stories|list ...   which type a video is, the step's numbers + reference
  dvr duration parse "khoảng 1 tiếng" | show <video>   natural duration policy + the video's duration manifest
  dvr pacing <video> [--timeline]   narrator gaps / coverage per phase (vo-sync speech, A2 read back)
  dvr youtube login|remove|channels|seo ...
  dvr jobs status|decide|check|fill-report|reject|metrics ...
  dvr doctor
  dvr info
  dvr frames --at 01:10 02:05 [--stats]
  dvr prefetch
  dvr at 21:09 05:12 [--tl chann1_vid2] [--audio] [--near 1]
  dvr find shot_028 capybara
  dvr offline [--relink D:/old_folder D:/new_folder [--apply]]
  dvr vo-sync run     AUDIO TIMESTAMPS [--dry-run] [--on-overlap push|trim|abort] [--markers] [--force-clear] [--no-backup]
  dvr vo-sync analyze AUDIO TIMESTAMPS
  dvr vo-sync apply   [PLAN] [...]
  dvr vo-sync verify  [PLAN]

Exit codes: 0 ok | 1 error | 2 bad input | 3 overlap (abort) | 4 Resolve not reachable / project issue
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import __version__
from .config import POINTER, load_config, models_dir, work_root

EXIT_OK, EXIT_ERR, EXIT_INPUT, EXIT_OVERLAP, EXIT_RESOLVE = 0, 1, 2, 3, 4


def log(msg=""):
    print(msg, flush=True)


def elog(msg=""):
    print(msg, file=sys.stderr, flush=True)


# ----------------------------------------------------------------- helpers
def _connect(cfg, lock=True):
    from .resolve_conn import connect
    return connect(cfg, lock)


def _load_plan(path: str | None) -> tuple[dict, Path]:
    if not path:
        if not POINTER.exists():
            raise FileNotFoundError("No plan given and no previous analysis found. Run `vo-sync analyze` first.")
        path = json.loads(POINTER.read_text(encoding="utf-8"))["plan"]
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")), p


def _apply_and_report(plan, plan_path, cfg, args):
    from .report import summary, write_report
    from .resolve_ops import apply_plan
    resolve = _connect(cfg)
    result = apply_plan(resolve, plan, cfg, log=elog, dry_run=args.dry_run,
                        force_clear=args.force_clear, on_overlap=args.on_overlap,
                        markers=True if args.markers else None,
                        backup=False if args.no_backup else None)
    rp = write_report(plan_path.parent / ("report_dryrun.md" if args.dry_run else "report.md"), plan, result)
    log(summary(plan, result, rp))
    return EXIT_OK


# ----------------------------------------------------------------- commands
def cmd_doctor(args, cfg):
    ok = True

    def line(status, msg):
        log(f"[{status}] {msg}")

    v = sys.version_info
    line("OK" if v >= (3, 11) else "WARN", f"Python {v.major}.{v.minor}.{v.micro} ({sys.executable})")
    for mod in ("numpy", "faster_whisper", "PIL"):
        try:
            m = __import__(mod)
            line("OK", f"{mod} {getattr(m, '__version__', '')}")
        except ImportError:
            ok = False
            line("FAIL", f"{mod} missing -> run: .venv\\Scripts\\python.exe -m pip install -e . (README 2)")
    md = models_dir(cfg)
    has_model = any(md.rglob("model.bin"))
    line("OK" if has_model else "WARN",
         f"Whisper model '{cfg['whisper']['model']}' " + ("cached" if has_model else "not downloaded yet (run: dvr prefetch)"))
    try:
        from .resolve_ops import VIDEO_TL, project_info
        resolve = _connect(cfg, lock=False)
        info = project_info(resolve, cfg)
        line("OK", f"Resolve {info.get('resolve_version', '')} | project '{info['project']}'")
        t = info.get("timeline")
        if t and VIDEO_TL.fullmatch(t["name"]):
            line("OK", f"timeline '{t['name']}' {t['fps']:g} fps {t['resolution']} | audio tracks: {len(t['tracks']['audio'])}")
        else:  # no video path given and the current timeline is no channN_vidK: nothing to check yet
            line("INFO", f"no video timeline channN_vidK open. Timelines: {', '.join(info['timelines'])}")
        line("OK" if info.get("audio_bin_exists") else "INFO",
             f"bin '{cfg['resolve']['audio_bin']}' " + ("exists" if info.get("audio_bin_exists") else "will be created"))
    except Exception as e:  # noqa: BLE001
        ok = False
        line("FAIL", f"Resolve: {e}")
    return EXIT_OK if ok else EXIT_RESOLVE


def cmd_info(args, cfg):
    from .resolve_ops import project_info
    i = project_info(_connect(cfg, lock=False), cfg)
    if args.json:
        log(json.dumps(i, ensure_ascii=False, indent=1))
        return EXIT_OK
    # 3 lines instead of ~50 lines of indented JSON (read every session: tokens)
    names = i["timelines"]
    bak = [n for n in names if "_bak" in n]
    log(f"project {i['project']} | Resolve {i.get('resolve_version', '?')} | current {i['current_timeline']} | "
        f"timelines {len(names)} ({len(bak)} backups{': prune -> dvr_cowork backups' if len(bak) > 6 else ''}): "
        + ", ".join(n for n in names if "_bak" not in n))
    t = i.get("timeline")
    if t:
        tr = " ".join(f"{k[0].upper()}{x['n']}:{x['items']}" for k, v in t["tracks"].items() for x in v)
        log(f"{(i['channel'] + '/') if i.get('channel') else ''}{t['name']} {t['fps']:g} fps {t['resolution']} start {t['start_tc']} dur {t['duration_tc']} | {tr} | "
            f"audio bin {'ok' if i.get('audio_bin_exists') else 'MISSING'}")
    return EXIT_OK


def _project(cfg, lock=True):
    return _connect(cfg, lock).GetProjectManager().GetCurrentProject()


def _timelines(project, name=None):
    """Yield timeline `name`, else the video's channN_vidK (DVR_TIMELINE from a video path, or the current one). Its
    items read without making it current (Resolve 21.1, checked 2026-12-11): the user's timeline is never switched."""
    from .resolve_ops import OpsError, find_timeline, timeline_label, video_timeline
    t = find_timeline(project, name) if name else video_timeline(project)
    if not t:
        raise OpsError(f"timeline {name or timeline_label()} not found")
    yield t


def _items(tl, kinds=("video", "audio")):
    """(track label, start s, end s, src_in s, file path) of every item on the timeline."""
    fps, t0 = float(tl.GetSetting("timelineFrameRate")), tl.GetStartFrame()
    for kind in kinds:
        for n in range(1, int(tl.GetTrackCount(kind)) + 1):
            for it in tl.GetItemListInTrack(kind, n) or []:
                if it.GetType() == "transition":  # style 2 Cross Dissolves: no clip, offsets read None
                    continue
                from .resolve_ops import file_path
                yield (f"{kind[0].upper()}{n}", (it.GetStart() - t0) / fps, (it.GetEnd() - t0) / fps,
                       it.GetLeftOffset() / fps, file_path(it.GetMediaPoolItem()) or it.GetName())


def cmd_at(args, cfg):
    from .timecode import fmt_seconds, parse_clock
    times = [parse_clock(t) for t in args.times]
    kinds = ("video", "audio") if args.audio else ("video",)
    for tl in _timelines(_project(cfg, lock=False), args.tl):
        for tr, s, e, src, p in _items(tl, kinds):
            for t in times:
                if s - args.near <= t < e + args.near:
                    log(f"{fmt_seconds(t)}  {tr:<3} {fmt_seconds(s)}-{fmt_seconds(e)}  src_in {src:.2f}s  {p}")
    return EXIT_OK


def v1_gaps(spans, thieu, fps, intro_end=None):
    """Empty V1 spans (frames from timeline start) -> (to fill, THIEU count, intro gap or None).
    Allowed empty (user 2026-10-26): inside THIEU spans; one gap <= 0.7 s at the intro end (plan) = intro -> story 1
    black (no plan: the first such gap before 3:00); 0:00 -> the impact's hit (<= 1 s, user 2026-11-06)."""
    gaps, e = [], 0
    for a, b in sorted(spans):
        if a > e:
            gaps.append((e, a))
        e = max(e, b)
    bad, n_thieu, intro = [], 0, None
    for a, b in gaps:
        if a == 0 and b <= fps + 1:  # black under the riser until the impact's hit (dvr_cowork/impact.py)
            continue
        rest = [(a, b)]
        for ma, mb in thieu:  # what no THIEU marker covers
            rest = [p for x, y in rest for p in ((x, min(y, ma)), (max(x, mb), y)) if p[1] > p[0]]
        if not rest:
            n_thieu += 1
        elif intro is None and b - a <= 0.7 * fps and (a - fps <= intro_end <= b + fps if intro_end is not None
                                                        else a < 180 * fps):
            intro = (a, b)
        else:
            bad += rest
    return bad, n_thieu, intro


def cmd_gaps(args, cfg):
    """Every empty span on V1 that must be filled (THIEU slots and the intro -> story 1 black excluded).
    THIEU = timeline markers + the doc-edit plan's THIEU slots (video: --video, else the one whose project.txt
    names this project and timeline: <project>/Chann_N/channN_vidK)."""
    from .timecode import fmt_seconds
    project, bad = _project(cfg, lock=False), []
    root = work_root(cfg) / "doc_edit"
    for tl in _timelines(project, args.tl):
        if args.video:
            from .videokey import video_key
            pf = root / video_key(args.video) / "plan.json"
        else:
            want = (project.GetName().lower(), tl.GetName().lower())
            pf = next((p.parent / "plan.json" for p in root.glob("*/project.txt")
                       if (k := p.read_text("utf-8").strip().lower().split("/"))[0] == want[0] and k[-1] == want[1]),
                      None)
        plan = json.loads(pf.read_text("utf-8")) if pf and pf.exists() else None
        fps, t0 = float(tl.GetSetting("timelineFrameRate")), tl.GetStartFrame()
        spans = [(it.GetStart() - t0, it.GetEnd() - t0) for it in tl.GetItemListInTrack("video", 1) or []]
        thieu = [(f, f + int(m.get("duration", 1))) for f, m in (tl.GetMarkers() or {}).items()
                 if str(m.get("name", "")).startswith("THIEU")]
        if plan:
            thieu += [(round(s["start"] * fps), round((s["start"] + s["dur"]) * fps))
                      for s in plan["slots"] if s["status"] == "THIEU"]
        intro_end = round(plan["intro"] * fps) if plan and plan.get("intro") else None
        bad, n_thieu, intro = v1_gaps(spans, thieu, fps, intro_end)
        log(f"{tl.GetName()} V1 (plan {pf.parent.name if plan else 'none: markers only'}): {len(bad)} gaps to fill"
            f" | THIEU gaps {n_thieu} | intro gap "
            + (f"{fmt_seconds(intro[0] / fps)} {(intro[1] - intro[0]) / fps:.2f}s" if intro else "none"))
        for a, b in bad:
            log(f"  {fmt_seconds(a / fps)}-{fmt_seconds(b / fps)}  {(b - a) / fps:.2f}s")
    return EXIT_ERR if bad else EXIT_OK


def cmd_find(args, cfg):
    import os
    from .timecode import fmt_seconds
    keys = [k.lower() for k in args.fragments]
    hits = 0
    for tl in _timelines(_project(cfg, lock=False)):
        for tr, s, e, _src, p in _items(tl):
            if any(k in p.lower() for k in keys):
                hits += 1
                log(f"{tl.GetName()} {tr:<3} {fmt_seconds(s)}-{fmt_seconds(e)}  {'' if os.path.exists(p) else 'OFFLINE '}{p}")
    log(f"{hits} items")
    return EXIT_OK


def cmd_offline(args, cfg):
    """Media pool clips whose file is gone; --relink OLD NEW swaps a path prefix (ReplaceClip keeps timeline edits)."""
    import os
    from collections import Counter

    def walk(f):
        yield from f.GetClipList() or []
        for s in f.GetSubFolderList() or []:
            yield from walk(s)

    project = _project(cfg)
    clips = [(c, c.GetClipProperty("File Path") or "") for c in walk(project.GetMediaPool().GetRootFolder())]
    gone = [(c, p) for c, p in clips if p and not os.path.exists(p)]
    log(f"project {project.GetName()} | pool {len(clips)} | offline {len(gone)} "
        f"{dict(Counter(os.path.splitdrive(p)[0] or '?' for _c, p in gone))}")
    if not args.relink:
        for _c, p in gone[: args.show]:
            log(f"  {p}")
        return EXIT_OK
    old, new = (os.path.join(os.path.normpath(x), "") for x in args.relink)  # D:/a == D:\a\
    todo = [(c, p, new + p[len(old):]) for c, p in gone if p.lower().startswith(old.lower())]
    found = [x for x in todo if os.path.exists(x[2])]
    log(f"relink {old} -> {new}: {len(todo)} offline under it, {len(found)} found at the new path")
    for _c, p, n in [x for x in todo if x not in found][: args.show]:
        log(f"  NOT FOUND {n}")
    if not args.apply:
        log("dry run: add --apply to relink")
        return EXIT_OK
    ok = sum(bool(c.ReplaceClip(n)) for c, _p, n in found)
    _connect(cfg).GetProjectManager().SaveProject()
    log(f"relinked {ok}/{len(found)}, project saved")
    return EXIT_OK if ok == len(found) else EXIT_ERR


def cmd_frames(args, cfg):
    from .resolve_ops import export_frames, source_frames
    out = Path(args.out) if args.out else work_root(cfg) / "stills" / time.strftime("%Y%m%d_%H%M%S")
    res = (source_frames(_connect(cfg, lock=False), cfg, args.at, out) if args.source
           else export_frames(_connect(cfg), cfg, args.at, out))
    if args.stats:
        from .stills import still_stats
        for r in res:
            if r["ok"]:
                r["stats"] = still_stats(r["path"])
    verdicts, gstats = {}, None
    if args.gemini and any(r["ok"] for r in res):  # vision pre-screen: Claude views only the flagged stills
        from .gemini import screen_frames
        try:
            verdicts, gstats = screen_frames([r["path"] for r in res if r["ok"]])
        except SystemExit as e:
            log(f"gemini: {e} -> view the stills yourself")
    # Claude Reads 1280 px JPEG copies (~1.2k image tokens instead of ~1.8k for 1080p; colour / exposure read the
    # same); Gemini and the stats used the full stills above
    from PIL import Image
    view = out / "view"
    view.mkdir(parents=True, exist_ok=True)
    for r in res:
        if r["ok"]:
            im = Image.open(r["path"]).convert("RGB")
            im.thumbnail((1280, 1280))
            im.save(view / (Path(r["path"]).stem + ".jpg"), "JPEG", quality=90)
    log(f"stills in {out}; Read the copies in {view} (same names, .jpg)")  # one compact line per still
    for r in res:
        st = json.dumps(r.get("stats"), ensure_ascii=False, separators=(",", ":")) if r.get("stats") else ""
        g = verdicts.get(Path(r["path"]).name, "?" if gstats else "")
        log(f"{r['at']} {r['tc']} {'ok' if r['ok'] else r.get('skipped') or 'FAILED'} {Path(r['path']).name} {st}"
            + (f" | gemini: {g}" if g else ""))
    if gstats:
        n_flag = sum(v.startswith("FLAG") for v in verdicts.values())
        log(f"gemini: {n_flag} flagged / {len(verdicts)} ({gstats.get('model')}, in {gstats.get('in', 0)} "
            f"out {gstats.get('out', 0)} tok) -> view the flagged + '?' stills and one OK as control"
            + (f" | {gstats['warning']}" if gstats.get("warning") else ""))
    return EXIT_OK if all(r["ok"] for r in res) else EXIT_ERR


def cmd_timelines(args, cfg):
    """Every timeline of the open project into bin "6. Timeline" (user 2026-10-24; scripts also do it at each backup)."""
    from .resolve_ops import TIMELINE_BIN, tidy_timelines
    project = _project(cfg)
    n = tidy_timelines(project)
    _connect(cfg).GetProjectManager().SaveProject()
    log(f'project {project.GetName()}: {n} timeline(s) moved into "{TIMELINE_BIN}", project saved')
    return EXIT_OK


def cmd_backups(args, cfg):
    """Backup timelines (<name>_bak_*) of the open project: many of them make Resolve slow. --keep N --apply deletes
    all but the newest N per timeline (CLAUDE.md rule 1: `<timeline>_bak_*`, any kind: place / light / gaps...), by the
    stamp at the end of the name; destructive: only after the user's yes."""
    import re
    from collections import defaultdict
    project = _project(cfg)
    tls = [project.GetTimelineByIndex(i + 1) for i in range(int(project.GetTimelineCount() or 0))]
    bak = [t for t in tls if "_bak" in t.GetName()]
    kinds = defaultdict(list)
    for t in bak:
        kinds[t.GetName().split("_bak")[0]].append(t)
    stamp = lambda t: re.findall(r"\d{8}_\d{6}|\d{6}", t.GetName())[-1:] or [""]  # noqa: E731  newest last
    old = [t for ts in kinds.values() for t in sorted(ts, key=stamp)[:-args.keep or None]] if args.keep else []
    cur = project.GetCurrentTimeline()
    log(f"project {project.GetName()} | timelines {len(tls)} | backups {len(bak)}: "
        + ", ".join(f"{k} {len(v)}" for k, v in kinds.items()))
    if not args.keep:
        return EXIT_OK
    log(f"keep newest {args.keep} per timeline -> delete {len(old)}: " + " ".join(t.GetName() for t in old[:30]))
    if not args.apply:
        log("dry run: add --apply to delete (user yes first)")
        return EXIT_OK
    assert cur is None or cur not in old, "the open timeline is a backup: open the video timeline first"
    ok = project.GetMediaPool().DeleteTimelines(old) if old else True
    _connect(cfg).GetProjectManager().SaveProject()
    log(f"deleted {len(old) if ok else 0}/{len(old)}, project saved")
    return EXIT_OK if ok else EXIT_ERR


def cmd_prefetch(args, cfg):
    from .transcribe import load_model
    log(f"downloading/loading Whisper model '{cfg['whisper']['model']}' into {models_dir(cfg)} ...")
    load_model(cfg)
    log("model ready")
    return EXIT_OK


def cmd_analyze(args, cfg):
    from .report import summary, write_report
    from .vosync import analyze, write_pointer
    plan, plan_path = analyze(args.audio, args.timestamps, cfg, log=elog, transcript_json=args.transcript)
    write_pointer(plan_path, {"on_overlap": args.on_overlap, "markers": args.markers,
                              "force_clear": args.force_clear, "no_backup": args.no_backup}, args.config)
    rp = write_report(plan_path.parent / "analysis.md", plan, None)
    log(summary(plan, None, rp))
    log(f"plan: {plan_path}")
    return EXIT_OK


def cmd_apply(args, cfg):
    plan, plan_path = _load_plan(getattr(args, "plan", None))
    return _apply_and_report(plan, plan_path, cfg, args)


def cmd_run(args, cfg):
    from .resolve_conn import ResolveConnectionError
    from .vosync import analyze, write_pointer
    # Fail fast if Resolve is not reachable, before spending time on transcription.
    try:
        _connect(cfg)
    except ResolveConnectionError as e:
        elog(f"warning: {e}\n-> analysing anyway; apply later with `vo-sync apply` or the in-app script.")
    plan, plan_path = analyze(args.audio, args.timestamps, cfg, log=elog, transcript_json=args.transcript)
    write_pointer(plan_path, {"on_overlap": args.on_overlap, "markers": args.markers,
                              "force_clear": args.force_clear, "no_backup": args.no_backup}, args.config)
    return _apply_and_report(plan, plan_path, cfg, args)


def cmd_verify(args, cfg):
    from .resolve_ops import verify_track
    plan, _ = _load_plan(args.plan)
    log(json.dumps(verify_track(_connect(cfg), plan, cfg), indent=1))
    return EXIT_OK


# ----------------------------------------------------------------- parser
def build_parser():
    p = argparse.ArgumentParser(prog="dvr", description="DaVinci Resolve co-worker tools")
    p.add_argument("--config", help="path to config.toml (default: workspace config.toml)")
    p.add_argument("--version", action="version", version=f"dvr {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="check Python deps, Whisper model and the Resolve connection").set_defaults(fn=cmd_doctor)
    inf = sub.add_parser("info", help="project / timeline / track summary (3 lines; --json = full JSON)")
    inf.add_argument("--json", action="store_true")
    inf.set_defaults(fn=cmd_info)
    sub.add_parser("prefetch", help="download the Whisper model now").set_defaults(fn=cmd_prefetch)
    f = sub.add_parser("frames", help="export graded stills at timeline positions")
    f.add_argument("--at", nargs="+", required=True, help="mm:ss | hh:mm:ss | hh:mm:ss:ff (absolute TC)")
    f.add_argument("--out", help="output folder")
    f.add_argument("--stats", action="store_true", help="add luma/saturation/colour-cast numbers")
    f.add_argument("--gemini", action="store_true", help="Gemini vision QA per still (OK / FLAG); view only flagged")
    f.add_argument("--source", action="store_true", help="ungraded source frames by ffmpeg (content QA; Resolve untouched)")
    f.set_defaults(fn=cmd_frames)
    a = sub.add_parser("at", help="items under timeline positions (file, src_in)")
    a.add_argument("times", nargs="+", help="mm:ss[.s] | hh:mm:ss")
    a.add_argument("--tl", help="timeline name (default: the video's channN_vidK / the current one)")
    a.add_argument("--audio", action="store_true", help="audio tracks too")
    a.add_argument("--near", type=float, default=0.0, help="also items within N s (neighbours of a cut)")
    a.set_defaults(fn=cmd_at)
    g = sub.add_parser("gaps", help="empty V1 spans to fill (THIEU slots + intro -> story 1 black excluded)")
    g.add_argument("--tl", help="timeline name (default: the video's channN_vidK / the current one)")
    g.add_argument("--video", help="doc-edit video whose plan.json gives the THIEU slots (default: from project.txt)")
    g.set_defaults(fn=cmd_gaps)
    fd = sub.add_parser("find", help="where files matching path fragments sit on the video timeline")
    fd.add_argument("fragments", nargs="+")
    fd.set_defaults(fn=cmd_find)
    o = sub.add_parser("offline", help="offline media of the open project; --relink OLD NEW swaps a path prefix")
    o.add_argument("--relink", nargs=2, metavar=("OLD", "NEW"))
    o.add_argument("--apply", action="store_true", help="really relink (default dry run)")
    o.add_argument("--show", type=int, default=15, help="max paths listed")
    o.set_defaults(fn=cmd_offline)
    b = sub.add_parser("backups", help="backup timelines of the open project; --keep N --apply prunes the rest")
    b.add_argument("--keep", type=int, default=0, help="newest backups kept per timeline")
    b.add_argument("--apply", action="store_true", help="really delete (default dry run)")
    b.set_defaults(fn=cmd_backups)
    tt = sub.add_parser("timelines", help='move every timeline (not "Master") into bin "6. Timeline"')
    tt.set_defaults(fn=cmd_timelines)

    vo = sub.add_parser("vo-sync", help="sync narration to a [mm:ss] timestamp file on the VO track")
    vsub = vo.add_subparsers(dest="vo_cmd", required=True)

    def common(sp, with_inputs):
        if with_inputs:
            sp.add_argument("audio")
            sp.add_argument("timestamps")
            sp.add_argument("--transcript", help="use an existing transcript JSON instead of Whisper")
        sp.add_argument("--on-overlap", choices=["push", "trim", "abort"], default=None,
                        help="when a line runs into the next timestamp (default from config: push)")
        sp.add_argument("--markers", action="store_true", help="add a timeline marker with the text at every onset")
        sp.add_argument("--force-clear", action="store_true", help="replace ANY clip already on the VO track")
        sp.add_argument("--no-backup", action="store_true", help="skip the backup copy of the timeline")
        sp.add_argument("--dry-run", action="store_true", help="compute and report, change nothing")

    r = vsub.add_parser("run", help="analyze + apply in one go")
    common(r, True)
    r.set_defaults(fn=cmd_run)
    a = vsub.add_parser("analyze", help="transcribe + match + build plan.json (Resolve not needed)")
    common(a, True)
    a.set_defaults(fn=cmd_analyze)
    ap = vsub.add_parser("apply", help="apply a plan.json (default: last analyzed)")
    ap.add_argument("plan", nargs="?")
    common(ap, False)
    ap.set_defaults(fn=cmd_apply)
    v = vsub.add_parser("verify", help="compare the VO track with the plan")
    v.add_argument("plan", nargs="?")
    v.set_defaults(fn=cmd_verify)
    return p


# One CLI (user 2026-11-05): `python -m dvr_cowork <group> ...` runs the sub-tool, everything else is a Resolve tool.
GROUPS = {"profile": ".profile", "youtube": ".youtube", "jobs": ".jobs", "impact": ".impact",
          "duration": ".duration", "pacing": ".pacing"}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in GROUPS:
        from importlib import import_module
        return import_module(GROUPS[argv[0]], __package__).main(argv[1:]) or 0
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)
    from .align import AlignError
    from .resolve_conn import ResolveConnectionError
    from .resolve_ops import OpsError, OverlapError, use_channel
    from .timestamps import TimestampError
    try:  # a D:\Chann_N_*\<video> path -> that channel's bin and the video's timeline channN_vidK
        use_channel(next((v for v in vars(args).values() if isinstance(v, str) and "chann_" in v.lower()), None))
        return args.fn(args, cfg)
    except OverlapError as e:
        elog(f"ERROR (overlap): {e}\n-> shorten/move those timestamps, or re-run with --on-overlap push|trim")
        return EXIT_OVERLAP
    except (TimestampError, FileNotFoundError, AlignError, ValueError) as e:
        elog(f"ERROR (input): {e}")
        return EXIT_INPUT
    except (ResolveConnectionError, OpsError) as e:
        elog(f"ERROR (resolve): {e}")
        return EXIT_RESOLVE
    except KeyboardInterrupt:
        return EXIT_ERR
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        elog(f"ERROR: {e}")
        return EXIT_ERR


if __name__ == "__main__":
    raise SystemExit(main())
