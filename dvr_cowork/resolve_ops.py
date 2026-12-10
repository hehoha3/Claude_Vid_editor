"""Operations against the Resolve scripting API. stdlib-only (also runs inside Resolve).

About "blade": the Resolve scripting API has no Blade/Split command. Blading a clip in the UI
produces N timeline items that all reference the SAME media pool clip with different source
in/out points. apply_plan() creates exactly that structure directly (AppendToTimeline with
startFrame/endFrame/recordFrame on one MediaPoolItem): one source file, no rendered pieces.
You can still roll/slip/ripple each piece in the UI like any bladed clip.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import time
from pathlib import Path

from .layout import layout
from .timecode import frames_to_tc, parse_clock, tc_to_frames


class OpsError(Exception):
    pass


class OverlapError(OpsError):
    def __init__(self, conflicts):
        self.conflicts = conflicts
        lines = ", ".join(f"#{c['line']}->#{c['next']} ({c['overlap_s']}s)" for c in conflicts)
        super().__init__(f"{len(conflicts)} narration line(s) run into the next timestamp: {lines}")


# ----------------------------------------------------------------- lookups
def get_project(resolve):
    pm = resolve.GetProjectManager()
    project = pm.GetCurrentProject() if pm else None
    if not project:
        raise OpsError("No project is open in DaVinci Resolve.")
    return pm, project


def list_timelines(project):
    return [project.GetTimelineByIndex(i) for i in range(1, int(project.GetTimelineCount() or 0) + 1)]


# One project per day (vid_DDMMYY) holds every video of every channel (user 2026-11-06): top bins Chann_1, Chann_2 ...
# each with the sub-bins and, in "Chann_N/6. Timeline", one timeline per video: channN_vidK (K = the video folder's
# _N; replaces "Edit"). DVR_CHANNEL / DVR_TIMELINE (set by use_channel() from the video's path D:\Chann_N_*\<video>)
# point every bin / timeline lookup there; a project without that bin keeps its bins at the root.
CHANNEL_ENV = "DVR_CHANNEL"
TIMELINE_ENV = "DVR_TIMELINE"
_CHANN = re.compile(r"(?i)\bchann_(\d+)")
VIDEO_TL = re.compile(r"(?i)chann(\d+)_vid\d+")
if not os.environ.get(CHANNEL_ENV) and (_m := VIDEO_TL.fullmatch(os.environ.get(TIMELINE_ENV, ""))):
    os.environ[CHANNEL_ENV] = f"Chann_{_m[1]}"  # `DVR_TIMELINE=chann2_vid3 <command>` is enough


def use_channel(path):
    r"""D:\Chann_2_darkAmazona\africa_061126_3\audios -> DVR_CHANNEL=Chann_2 (an explicit other value is an error),
    DVR_TIMELINE=chann2_vid3. -> channel."""
    from .videokey import timeline_name
    m = _CHANN.search(str(path or ""))
    ch = os.environ.get(CHANNEL_ENV)
    if m:
        want = f"Chann_{m[1]}"
        if ch and ch.lower() != want.lower():
            raise OpsError(f"{CHANNEL_ENV}={ch} but {path} belongs to {want}")
        os.environ[CHANNEL_ENV] = ch = want
        os.environ[TIMELINE_ENV] = timeline_name(path)
    return ch


def use_video(video):
    """use_channel() for a video name, work key (<video>__Chann_N) or folder: its D:\\Chann_N_*\\<video> folder when
    found (a name in 2+ channels without its channel stops in video_key, never a guess). -> channel."""
    from .videokey import channel_of, homes, split, video_key
    p = str(video or "")
    if p and not os.path.isabs(p):
        name, ch = split(video_key(p))
        hs = [h for h in homes(name) if not ch or channel_of(h) == ch]
        p = str(hs[0]) if len(hs) == 1 else p
    return use_channel(p)


def timeline_label():
    return os.environ.get(TIMELINE_ENV) or "channN_vidK (pass the video's D:\\Chann_N_*\\<video> path or open its timeline)"


def video_timeline(project, create=False):
    """The video's timeline channN_vidK: DVR_TIMELINE (use_channel), else the current timeline when it is one (of
    DVR_CHANNEL's channel when set). create: a missing DVR_TIMELINE is made in the channel's "6. Timeline" from its
    template (new_timeline). -> timeline or None."""
    name = os.environ.get(TIMELINE_ENV)
    if not name:
        cur = project.GetCurrentTimeline()
        m = VIDEO_TL.fullmatch(cur.GetName() or "") if cur else None
        ch = os.environ.get(CHANNEL_ENV)
        return cur if m and (not ch or ch.lower() == f"chann_{m[1]}") else None
    tl = find_timeline(project, name)
    if tl or not create:
        return tl
    tl = new_timeline(project, project.GetMediaPool(), name)
    if not tl:
        raise OpsError(f'Could not create timeline "{name}" in "{TIMELINE_BIN}"')
    return tl


TEMPLATE_TL = "channN_vidK"  # the template timeline in each channel's "6. Timeline" (tracks, names, format)
# user 2026-11-09, every video timeline (both types): A1 V1's own sound (footage+AI 1-3h keeps it empty), A2 narrator,
# A3/A4 beds, A5 Ambience 3 (extra bed + music crossfades), A6 natural, A7 music, A8 natural SFX, A9 designed SFX
TRACK_NAMES = dict(enumerate(("Audio v1", "Narrator Voice", "Ambience 1", "Ambience 2", "Ambience 3",
                              "Natural sounds", "Music", "SXF 1", "SXF 2"), 1))


def format_timeline(tl):
    """V1 + A1-A9 (stereo) with TRACK_NAMES; only Resolve's default names ("Audio 3") are renamed, the template's or the
    user's own names stay. -> tracks added."""
    added = 0
    while int(tl.GetTrackCount("video") or 0) < 1:
        added += bool(tl.AddTrack("video"))
    added += ensure_audio_track(tl, len(TRACK_NAMES), 2, lambda _: None)
    for i, name in TRACK_NAMES.items():
        if re.fullmatch(r"(?i)audio\s*\d+", str(tl.GetTrackName("audio", i) or "")):
            tl.SetTrackName("audio", i, name)
    return added


def new_timeline(project, mp, name, tb=None):
    """A new video timeline in the channel's "6. Timeline" (user 2026-11-09; tb = that bin when the caller has it): a
    copy of the template "channN_vidK" of that same bin, else an empty one (said on stdout); then format_timeline."""
    cur, tb = project.GetCurrentTimeline(), tb or ensure_bin(mp, TIMELINE_BIN)
    ids = {c.GetUniqueId() for c in tb.GetClipList() or []}
    tpl = next((t for t in list_timelines(project) if t and t.GetName() == TEMPLATE_TL and t.GetMediaPoolItem()
                and t.GetMediaPoolItem().GetUniqueId() in ids), None)
    tl = tpl.DuplicateTimeline(name) if tpl else None
    if not tl:
        print(f'timeline "{name}": no template "{TEMPLATE_TL}" in {os.environ.get(CHANNEL_ENV) or "(root)"}/'
              f"{TIMELINE_BIN} -> empty timeline")
        prev = mp.GetCurrentFolder()
        mp.SetCurrentFolder(tb)
        tl = mp.CreateEmptyTimeline(name)
        mp.SetCurrentFolder(prev or mp.GetRootFolder())
    if not tl:
        return None
    item = tl.GetMediaPoolItem()
    if item and item.GetUniqueId() not in {c.GetUniqueId() for c in tb.GetClipList() or []}:
        mp.MoveClips([item], tb)  # a duplicate may land beside its source or in the current bin
    project.SetCurrentTimeline(tl)  # track edits on a timeline that is not loaded may not stick
    format_timeline(tl)
    if cur:
        project.SetCurrentTimeline(cur)
    return tl


def channel_bin(media_pool):
    """The active channel's top bin, None when no channel is set or this project has no such bin."""
    ch = os.environ.get(CHANNEL_ENV)
    return find_bin(media_pool.GetRootFolder(), ch) if ch else None


def pool_root(media_pool):
    """Root of every bin path ("4. Audio/Music", "6. Timeline"): the channel's bin, else the media pool root."""
    return channel_bin(media_pool) or media_pool.GetRootFolder()


def _clip_ids(folder):
    out, stack = set(), [folder]
    while stack:
        f = stack.pop()
        stack += f.GetSubFolderList() or []
        out |= {c.GetUniqueId() for c in f.GetClipList() or []}
    return out


def find_timeline(project, name):
    """Timeline `name`; in a channel project only the one inside the channel's bin. Several of that name and no
    channel to choose -> OpsError (never a guess: another channel's timeline would be changed)."""
    tls = [t for t in list_timelines(project) if t and t.GetName() == name]
    b = channel_bin(project.GetMediaPool())
    if b:
        ids = _clip_ids(b)
        tls = [t for t in tls if t.GetMediaPoolItem() and t.GetMediaPoolItem().GetUniqueId() in ids]
    if len(tls) > 1:
        raise OpsError(f'{len(tls)} timelines named "{name}" in project {project.GetName()}'
                       + (f" inside bin {os.environ[CHANNEL_ENV]}" if b else
                          f": set {CHANNEL_ENV}=Chann_N (or run on the video's D:\\Chann_N_* path)"))
    return tls[0] if tls else None


def find_bin(root, name):
    """Bin by name or path ("4. Audio/Narrator") under root; None if any level is missing."""
    for part in name.split("/"):
        root = next((f for f in root.GetSubFolderList() or [] if f.GetName() == part), None)
        if not root:
            return None
    return root


OPEN_BIN = "7. Open"  # footage+AI: the intro shots


def open_bin_path(timeline=None):
    """The video's own intro bin "7. Open/vidK" (user 2026-11-09: one sub-bin per video of the channel, so two videos
    of a day never share intro clips); K from timeline channN_vidK (default: DVR_TIMELINE). No K -> "7. Open"."""
    m = re.search(r"_vid(\d+)$", timeline or os.environ.get(TIMELINE_ENV) or "")
    return f"{OPEN_BIN}/vid{m[1]}" if m else OPEN_BIN


TIMELINE_BIN = "6. Timeline"


def tidy_timelines(project):
    """Move every timeline of the project into bin "6. Timeline" (created if missing; user 2026-10-24: timelines always
    live there). Timeline "Master" is never touched; sub-bins of "6. Timeline" are left as they are. -> moved count."""
    mp = project.GetMediaPool()
    dst = ensure_bin(mp, TIMELINE_BIN)
    want = set()
    for i in range(1, (project.GetTimelineCount() or 0) + 1):
        t = project.GetTimelineByIndex(i)
        it = t.GetMediaPoolItem() if t and t.GetName() != "Master" else None
        if it:
            want.add(it.GetUniqueId())
    move, stack = [], [mp.GetRootFolder()]
    ch = (os.environ.get(CHANNEL_ENV) or "").lower() if channel_bin(mp) else ""
    while stack:
        f = stack.pop()
        if f.GetUniqueId() == dst.GetUniqueId() or (_CHANN.fullmatch(f.GetName()) and f.GetName().lower() != ch):
            continue  # another channel's timelines stay in its own bin
        stack += f.GetSubFolderList() or []
        move += [c for c in f.GetClipList() or [] if c.GetUniqueId() in want]
    if move and not mp.MoveClips(move, dst):
        raise OpsError(f'MoveClips of {len(move)} timeline(s) into "{TIMELINE_BIN}" failed')
    return len(move)


def backup_timeline(project, tl, name):
    """Duplicate `tl` as `name` into bin "6. Timeline" (created if missing), then move any other timeline lying outside
    it there too (tidy_timelines; a failure there never blocks the backup), restore the current bin, keep `tl`
    current. -> True when the copy was made. Every Resolve change starts here: one writer process at a time + the
    write log (jobs.writer_begin, V2 spec; a second writer raises before anything changes)."""
    from .jobs import writer_begin
    writer_begin(project.GetName(), os.environ.get(CHANNEL_ENV), tl.GetName(), name)
    mp = project.GetMediaPool()
    root = mp.GetRootFolder()
    prev = mp.GetCurrentFolder()
    mp.SetCurrentFolder(ensure_bin(mp, TIMELINE_BIN))
    try:
        ok = bool(tl.DuplicateTimeline(name))
        try:
            tidy_timelines(project)
        except Exception:  # noqa: BLE001  (bins are housekeeping; the backup is what matters)
            pass
        return ok
    finally:
        mp.SetCurrentFolder(prev or root)
        project.SetCurrentTimeline(tl)


def ensure_bin(media_pool, name):
    """find_bin from pool_root (the channel's bin or the media pool root), creating the missing levels."""
    b = pool_root(media_pool)
    for part in name.split("/"):
        b = find_bin(b, part) or media_pool.AddSubFolder(b, part)
        if not b:
            raise OpsError(f'Could not create bin "{name}"')
    return b


# Sub-bins of "4. Audio" (user 2026-10-16): narration, music, SFX; beds/environment/natural (A3-A6) -> Ambience.
AUDIO_TOP = "4. Audio"
AUDIO_SUB = {2: "Narrator", 7: "Music", 8: "SFX", 9: "SFX"}


def audio_bin(track):
    return f"{AUDIO_TOP}/{AUDIO_SUB.get(track, 'Ambience')}"


def _norm(p):
    return os.path.normcase(os.path.normpath(os.path.abspath(p))) if p else ""


def find_clip(folder, path):
    target = _norm(path)
    for c in folder.GetClipList() or []:
        try:
            if _norm(c.GetClipProperty("File Path")) == target:
                return c
        except Exception:  # noqa: BLE001
            continue
    for sub in folder.GetSubFolderList() or []:
        hit = find_clip(sub, path)
        if hit:
            return hit
    return None


def timeline_fps(tl, project):
    v = tl.GetSetting("timelineFrameRate") or project.GetSetting("timelineFrameRate")
    try:
        return float(v)
    except (TypeError, ValueError) as e:
        raise OpsError(f"Cannot read timeline frame rate (got {v!r})") from e


A2_DB = 3.0  # user 2026-11-30: narrator clip gain on A2 (they liked the A2 fader at +3.0 on chann1_vid2)


FADE_COMP = "BlackFade"  # the Fusion comp (and its BrightnessContrast tool) that dips a V1 shot to / from black


def apply_fades(want, t0, fps):
    """Black fades, never transitions (user 2026-11-23). want = [(item, fade_in, fade_out)] in timeline frames; only a
    missing / shorter fade is raised (a longer hand-made one stays). Audio items: SetFades (it persists). Video items:
    Resolve 21.1 drops every scripted SetFades on video at the next project reopen (tested 2026-12-10: plain, float,
    with a property / clip-color touch, a timeline switch: all lost; hand-made UI fades stay), so the picture dips in
    a Fusion comp FADE_COMP on the item, whose Gain keyframes persist. -> (set, [not set at s])."""
    fixed, bad = 0, []
    def fades(it):
        g = it.GetFades() or {}
        return int(g.get("FadeIn", 0)), int(g.get("FadeOut", 0))

    for it, fi, fo in want:
        old = fades(it)
        if it.GetType() == "video":  # a hand-made fade as long covers it; else the comp carries the fade
            done = fusion_fade(it, fi if fi > old[0] else 0, fo if fo > old[1] else 0)
        else:
            new, done = (max(old[0], fi), max(old[1], fo)), False
            if new != old:
                it.SetFades({"FadeIn": new[0], "FadeOut": new[1]})
                done = True if fades(it) == new else None
        fixed += bool(done)
        if done is None:
            bad.append(f"{(int(it.GetStart()) - t0) / fps:.1f}s")
    return fixed, bad


def fusion_fade(it, fi, fo):
    """Fade (timeline frames) in / out of black inside the item's FADE_COMP comp: BrightnessContrast Gain keyframes
    0 -> 1 / 1 -> 0. Raise-only, idempotent (the comp keeps [in, out] as data). An item carrying another comp is never
    touched (its active comp is someone's work). -> True set, False nothing to do, None not set."""
    comp = it.GetFusionCompByName(FADE_COMP)
    if comp is None:
        if not (fi or fo):
            return False
        if it.GetFusionCompCount():
            return None
        comp = it.AddFusionComp()
        if not comp or not it.RenameFusionCompByName(it.GetFusionCompNameList()[-1], FADE_COMP):
            return None
    pair = lambda d: [int(d[1]), int(d[2])] if isinstance(d, dict) else [int(x) for x in d or (0, 0)]  # noqa: E731  Lua table
    old = pair(comp.GetData(FADE_COMP))
    new = [max(old[0], fi), max(old[1], fo)]
    if new == old and comp.FindTool(FADE_COMP):
        return False
    tool = comp.FindTool(FADE_COMP)
    if not tool:
        tool = comp.AddTool("BrightnessContrast", -32768, -32768)
        tool.SetAttrs({"TOOLS_Name": FADE_COMP})
        tool.ConnectInput("Input", comp.FindToolByID("MediaIn"))
        comp.FindToolByID("MediaOut").ConnectInput("Input", tool)
    a = comp.GetAttrs()
    s0, s1 = a["COMPN_RenderStart"], a["COMPN_RenderEnd"]  # the shot's first / last frame, at the source rate
    k = (s1 - s0 + 1) / int(it.GetDuration())  # comp frames per timeline frame (a 30 fps clip on a 24 fps timeline)
    keys = {s0: 0.0 if new[0] else 1.0, s1: 0.0 if new[1] else 1.0}
    if new[0]:
        keys[s0 + round(new[0] * k)] = 1.0
    if new[1]:
        keys[s1 - round(new[1] * k)] = 1.0
    tool.Gain = comp.BezierSpline({})
    for t, v in sorted(keys.items()):
        tool.Gain[t] = v
    comp.SetData(FADE_COMP, new)
    return True if pair(comp.GetData(FADE_COMP)) == new else None


def v1_clips(tl):
    """V1 items by start, without transitions (none are made; old timelines of 2026-11-21 may still hold some)."""
    items = [i for i in tl.GetItemListInTrack("video", 1) or [] if i.GetType() != "transition"]
    return sorted(items, key=lambda i: int(i.GetStart()))


def story_start(v, near, window):
    """Index of story 1's first shot in the sorted V1 items v (user 2026-11-23): the shot after the real black gap
    (>= 2 f) whose start is nearest frame `near` (plan intro / hook end), within `window` frames; 0 = none. Story 1's
    landscape can sit under the intro music, so the plan's intro time alone is not the cut."""
    gaps = [j for j in range(1, len(v)) if int(v[j].GetStart()) - int(v[j - 1].GetEnd()) >= 2
            and abs(int(v[j].GetStart()) - near) <= window]
    return min(gaps, key=lambda j: abs(int(v[j].GetStart()) - near), default=0)


def clip_fps(item, default):
    try:
        v = float(item.GetClipProperty("FPS"))
        return v if v > 0 else default
    except Exception:  # noqa: BLE001
        return default


def clip_channels(item):
    try:
        return int(str(item.GetClipProperty("Audio Ch")).strip() or 2)
    except Exception:  # noqa: BLE001
        return 2


def ensure_audio_track(tl, idx, channels, log):
    n = int(tl.GetTrackCount("audio") or 0)
    sub = "mono" if channels == 1 else "stereo"
    created = 0
    while n < idx:
        ok = tl.AddTrack("audio", sub)
        if not ok:
            ok = tl.AddTrack("audio", {"audioType": sub})
        new_n = int(tl.GetTrackCount("audio") or 0)
        if not ok or new_n <= n:
            raise OpsError(f"Could not create audio track A{n + 1}")
        n = new_n
        created += 1
        log(f"created audio track A{n} ({sub})")
    return created


def _item_path(ti):
    try:
        mpi = ti.GetMediaPoolItem()
        return mpi.GetClipProperty("File Path") if mpi else ""
    except Exception:  # noqa: BLE001
        return ""


# ----------------------------------------------------------------- vo-sync apply
def apply_plan(resolve, plan, cfg, log=print, dry_run=False, force_clear=False,
               on_overlap=None, markers=None, backup=None):
    rc, ac = cfg["resolve"], cfg["align"]
    track = int(rc["audio_track"])
    markers = ac.get("markers", False) if markers is None else markers
    backup = rc.get("backup_timeline", True) if backup is None else backup
    # one narration file bladed per sentence, or one file per sentence (segment "audio", vo-sync on a folder)
    seg_audio = [s.get("audio") or plan["audio"] for s in plan["segments"]]
    files = sorted(set(seg_audio))
    if missing := [f for f in files if not os.path.isfile(f)]:
        raise OpsError(f"Audio file not found: {missing[0]}" + (f" (+{len(missing) - 1})" if len(missing) > 1 else ""))
    keys = {_norm(f) for f in files}

    pm, project = get_project(resolve)
    use_channel(files[0])  # D:\Chann_N_*\<video>\audios\... -> that video's channN_vidK
    tl = video_timeline(project, create=not dry_run)
    if not tl:
        names = ", ".join(t.GetName() for t in list_timelines(project) if t)
        raise OpsError(f'Timeline {timeline_label()} not found in project '
                       f'"{project.GetName()}". Timelines: {names}')
    try:
        resolve.OpenPage("edit")
    except Exception:  # noqa: BLE001
        pass
    project.SetCurrentTimeline(tl)
    fps_tl = timeline_fps(tl, project)
    tl_start = int(tl.GetStartFrame())
    media_pool = project.GetMediaPool()
    root = pool_root(media_pool)
    pool = find_bin(root, rc["audio_bin"].split("/")[0])  # search all of "4. Audio": no duplicate imports
    found = {_norm(f): find_clip(pool, f) if pool else None for f in files}
    item = next((v for v in found.values() if v), None)  # fps / channels reference (all narration files alike)
    fps_clip = clip_fps(item, fps_tl) if item else fps_tl

    items, conflicts = layout(plan["segments"], fps_tl, fps_clip, ac, on_overlap)
    result = {"project": project.GetName(), "timeline": tl.GetName(), "fps": fps_tl,
              "clip_fps": fps_clip, "tl_start": tl_start, "track": track, "items": items,
              "conflicts": conflicts, "dry_run": dry_run, "bin_created": False,
              "imported": False, "removed": 0, "tracks_created": 0, "backup": None,
              "placed": 0, "failed": [], "max_start_dev": 0, "max_in_dev": None}
    if conflicts:
        raise OverlapError(conflicts)

    existing = []
    if int(tl.GetTrackCount("audio") or 0) >= track:
        existing = tl.GetItemListInTrack("audio", track) or []
    ours = [ti for ti in existing if _norm(_item_path(ti)) in keys]
    others = [ti for ti in existing if ti not in ours]
    if others and not force_clear:
        raise OpsError(f"Track A{track} already holds {len(others)} clip(s) from other media. "
                       f"Move them, or re-run with --force-clear to replace everything on A{track}.")
    if dry_run:
        result["removed"] = len(ours) + (len(others) if force_clear else 0)
        log(f"dry-run: would place {len(items)} segments on A{track} of '{tl.GetName()}' @ {fps_tl:g} fps")
        return result

    # --- from here on the project is modified
    if backup:
        stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        name = f"{tl.GetName()}_bak_{stamp}"
        try:
            if backup_timeline(project, tl, name):
                result["backup"] = name
                log(f"backup timeline: {name}")
        except Exception as e:  # noqa: BLE001
            log(f"warning: backup failed ({e}); continuing")
        project.SetCurrentTimeline(tl)

    new = [f for f in files if not found[_norm(f)]]
    if new:
        result["bin_created"] = not find_bin(root, rc["audio_bin"])
        media_pool.SetCurrentFolder(ensure_bin(media_pool, rc["audio_bin"]))
        for it in media_pool.ImportMedia([os.path.normpath(f) for f in new]) or []:
            found[_norm(it.GetClipProperty("File Path"))] = it
        if bad := [f for f in new if not found[_norm(f)]]:
            raise OpsError(f"Resolve could not import {bad[0]}" + (f" (+{len(bad) - 1})" if len(bad) > 1 else ""))
        result["imported"] = len(new)
        log(f'imported {len(new)} file(s) into bin "{rc["audio_bin"]}"')
    if item is None:  # nothing was in the pool: fps of the first import
        item = found[_norm(files[0])]
        new_fps = clip_fps(item, fps_tl)
        if abs(new_fps - fps_clip) > 1e-3:  # recompute with the real clip rate
            fps_clip = new_fps
            items, conflicts = layout(plan["segments"], fps_tl, fps_clip, ac, on_overlap)
            if conflicts:
                raise OverlapError(conflicts)
            result.update(items=items, clip_fps=fps_clip)

    result["tracks_created"] = ensure_audio_track(tl, track, clip_channels(item), log)
    if ours or (others and force_clear):
        to_del = ours + (others if force_clear else [])
        tl.DeleteClips(to_del, False)
        result["removed"] = len(to_del)
        log(f"removed {len(to_del)} old item(s) from A{track}")

    # one AppendToTimeline per segment -> exact item <-> segment mapping
    placed = []
    for it, src in zip(items, seg_audio):  # layout keeps the segment order
        info = {
            "mediaPoolItem": found[_norm(src)],
            "startFrame": int(it["src_in_f"]),
            # endFrame passed as last frame; whether Resolve treats it inclusive or exclusive,
            # the item is at most 1 frame of tail-silence shorter. verify() reports the result.
            "endFrame": int(it["src_out_f"]) - 1,
            "mediaType": 2,
            "trackIndex": track,
            "recordFrame": tl_start + int(it["rec_f"]),
        }
        res = media_pool.AppendToTimeline([info])
        ti = res[0] if res else None
        if not ti:
            result["failed"].append(it["i"])
            continue
        placed.append((it, ti))
        ti.SetProperty("AudioVolume", A2_DB)
        color = None
        if "pushed" in it["flags"] or "speech_cut" in it["flags"]:
            color = ac.get("color_pushed")
        elif any(f in it["flags"] for f in ("low_confidence", "text_not_heard", "no_pause", "boundary_uncertain")):
            color = ac.get("color_low_confidence")
        if color:
            try:
                ti.SetClipColor(color)
            except Exception:  # noqa: BLE001
                pass
    result["placed"] = len(placed)
    log(f"placed {len(placed)}/{len(items)} segments on A{track}")

    _verify(placed, tl_start, result)
    try:  # a bilingual timestamp file also gives the subtitles; never fails the A2 placement
        place_subtitles(project, tl, plan, items, fps_tl, fps_clip, log)
    except Exception as e:  # noqa: BLE001
        log(f"subtitles: failed ({e})")
    if markers:
        _write_markers(tl, items, ac, fps_tl)
    if rc.get("save_project", True):
        try:
            pm.SaveProject()
        except Exception:  # noqa: BLE001
            pass
    return result


def _srt_time(sec):
    ms = round(sec * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def place_subtitles(project, tl, plan, items, fps_tl, fps_clip, log=print, section="vietnamese"):
    """`## Vietnamese` part of a bilingual timestamp file -> <video>\\subtitles_vi.srt (sentence n shown while
    A2 item n speaks) -> Subtitle 1. Skipped when the file has no such part or Subtitle 1 is not empty."""
    from .timestamps import parse_timestamp_file
    ts = Path(plan["timestamps"])
    if f"## {section}" not in ts.read_text(encoding="utf-8-sig").lower():
        return None
    subs = parse_timestamp_file(ts, section)
    if len(subs) != len(items):
        log(f"subtitles: skipped, {len(subs)} {section} lines vs {len(items)} narration lines")
        return None
    ratio = fps_tl / fps_clip  # speech_*_f / src_in_f are source frames, rec_f timeline frames
    spans = [(it["rec_f"] + (it["speech_in_f"] - it["src_in_f"]) * ratio,
              it["rec_f"] + (it["speech_out_f"] - it["src_in_f"]) * ratio) for it in items]
    rows = []
    for k, ((a, b), c) in enumerate(zip(spans, subs)):
        if k + 1 < len(spans):
            b = min(b, spans[k + 1][0] - 1)
        rows.append(f"{k + 1}\n{_srt_time(a / fps_tl)} --> {_srt_time(b / fps_tl)}\n{c.text}\n")
    srt = ts.parent.parent / f"subtitles_{section[:2]}.srt"
    srt.write_text("\n".join(rows), encoding="utf-8")
    log(f"subtitles: {len(rows)} lines -> {srt}")

    n = int(tl.GetTrackCount("subtitle") or 0)
    if n and tl.GetItemListInTrack("subtitle", 1):
        log("subtitles: Subtitle 1 is not empty, not placed (the .srt is written)")
        return srt
    if not n:
        tl.AddTrack("subtitle")
    media_pool = project.GetMediaPool()
    sub_bin = ensure_bin(media_pool, "5. Graphics/sub-title")  # the user's bin (2026-11-06)
    if old := find_clip(sub_bin, str(srt)):  # 2026-11-06: a re-sync re-imported the stale pool item (old times, +1 h)
        media_pool.DeleteClips([old])
        log("subtitles: stale .srt pool item replaced")
    media_pool.SetCurrentFolder(sub_bin)
    clip = (media_pool.ImportMedia([str(srt)]) or [None])[0]
    if not clip or not media_pool.AppendToTimeline([{"mediaPoolItem": clip, "recordFrame": int(tl.GetStartFrame())}]):
        log("subtitles: import/append failed, drag the .srt onto the timeline by hand")
        return srt
    got = tl.GetItemListInTrack("subtitle", 1) or []
    log(f"subtitles: {len(got)} item(s) on Subtitle 1, first at frame "
        f"{got[0].GetStart() - int(tl.GetStartFrame()) if got else '-'} (expected {round(spans[0][0])})")
    return srt


def _verify(placed, tl_start, result):
    start_dev, in_dev, rows = 0, None, []
    for it, ti in placed:
        try:
            s = int(ti.GetStart()) - (tl_start + it["rec_f"])
        except Exception:  # noqa: BLE001
            s = None
        try:
            lo = ti.GetLeftOffset()
            d_in = None if lo is None else int(round(float(lo))) - it["src_in_f"]
        except Exception:  # noqa: BLE001
            d_in = None
        if s is not None:
            start_dev = max(start_dev, abs(s))
        if d_in is not None:
            in_dev = max(in_dev or 0, abs(d_in))
        if (s or 0) != 0 or (d_in or 0) != 0:
            rows.append({"line": it["i"], "start_dev_f": s, "src_in_dev_f": d_in})
    result["max_start_dev"] = start_dev
    result["max_in_dev"] = in_dev
    result["deviations"] = rows


def _write_markers(tl, items, ac, fps_tl):
    try:
        for frame, m in list((tl.GetMarkers() or {}).items()):
            if str(m.get("customData", "")).startswith("vo_sync"):
                tl.DeleteMarkerAtFrame(frame)
    except Exception:  # noqa: BLE001
        pass
    for it in items:
        onset = it["rec_f"] + round(it["speech_in_f"] - it["src_in_f"])
        try:
            tl.AddMarker(int(onset), "Sky", f"VO {it['i']}", it["text"][:240], 1, f"vo_sync:{it['i']}")
        except Exception:  # noqa: BLE001
            pass


# ----------------------------------------------------------------- read-only helpers
def verify_track(resolve, plan, cfg):
    """Compare what is on the VO track now with the plan (after manual edits, etc.)."""
    rc = cfg["resolve"]
    _, project = get_project(resolve)
    use_channel(plan["audio"])
    tl = video_timeline(project)
    if not tl:
        raise OpsError(f"Timeline {timeline_label()} not found")
    fps = timeline_fps(tl, project)
    start = int(tl.GetStartFrame())
    track = int(rc["audio_track"])
    on_track = [ti for ti in (tl.GetItemListInTrack("audio", track) or [])
                if _norm(_item_path(ti)) == _norm(plan["audio"])]
    starts = sorted(int(ti.GetStart()) - start for ti in on_track)
    rate = round(fps) if cfg["align"].get("timestamp_clock", "timecode") == "timecode" else fps
    return {"fps": fps, "items_on_track": len(on_track), "segments_in_plan": len(plan["segments"]),
            "first_starts": [frames_to_tc(s + start, fps) for s in starts[:5]],
            "expected_first": [frames_to_tc(round(s["ts"] * rate) + start, fps) for s in plan["segments"][:5]]}


def project_info(resolve, cfg):
    _, project = get_project(resolve)
    rc = cfg["resolve"]
    cur = project.GetCurrentTimeline()
    tl = video_timeline(project) or cur
    info = {"project": project.GetName(), "channel": os.environ.get(CHANNEL_ENV) if channel_bin(project.GetMediaPool()) else None,
            "timelines": [t.GetName() for t in list_timelines(project) if t],
            "current_timeline": cur.GetName() if cur else None}
    try:
        info["resolve_version"] = resolve.GetVersionString()
    except Exception:  # noqa: BLE001
        pass
    if tl:
        fps = timeline_fps(tl, project)
        tracks = {}
        for kind in ("video", "audio", "subtitle"):
            n = int(tl.GetTrackCount(kind) or 0)
            tracks[kind] = [{"n": i, "name": tl.GetTrackName(kind, i),
                             "items": len(tl.GetItemListInTrack(kind, i) or [])} for i in range(1, n + 1)]
        info["timeline"] = {
            "name": tl.GetName(), "fps": fps,
            "resolution": f'{tl.GetSetting("timelineResolutionWidth")}x{tl.GetSetting("timelineResolutionHeight")}',
            "start_tc": frames_to_tc(int(tl.GetStartFrame()), fps),
            "duration_tc": frames_to_tc(int(tl.GetEndFrame()) - int(tl.GetStartFrame()), fps),
            "tracks": tracks}
        bin_ = find_bin(pool_root(project.GetMediaPool()), rc["audio_bin"])
        info["audio_bin_exists"] = bool(bin_)
    return info


def export_frames(resolve, cfg, times, out_dir):
    """Export graded stills at timeline positions ('mm:ss', 'hh:mm:ss' or full 'hh:mm:ss:ff' TC)."""
    _, project = get_project(resolve)
    tl = video_timeline(project) or project.GetCurrentTimeline()
    if not tl:
        raise OpsError("No timeline available")
    project.SetCurrentTimeline(tl)
    fps = timeline_fps(tl, project)
    start = int(tl.GetStartFrame())
    out_dir = Path(out_dir).resolve()  # Resolve writes nothing for a relative path
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        page = resolve.GetCurrentPage()
    except Exception:  # noqa: BLE001
        page = None
    results, last = [], None

    def grab(tc, path):
        # africa_1 2026-10-22: exported right after the jump, the 2nd still was the 1st frame again -> wait until the
        # playhead is there, and re-export once when the file is byte-identical to the previous still
        tl.SetCurrentTimecode(tc)
        for _ in range(20):
            if tl.GetCurrentTimecode() == tc:
                break
            time.sleep(0.05)
        time.sleep(0.15)
        return project.ExportCurrentFrameAsStill(str(path))
    for t in times:
        if t.count(":") == 3:
            frame = tc_to_frames(t, fps)
        else:
            frame = start + round(parse_clock(t) * round(fps))
        tc = frames_to_tc(frame, fps)
        path = out_dir / f"frame_{tc.replace(':', '-')}.png"
        ok = grab(tc, path)
        if not ok and page != "color":
            resolve.OpenPage("color")
            ok = grab(tc, path)
        if ok and path.exists() and last is not None and path.read_bytes() == last:
            time.sleep(0.5)
            ok = grab(tc, path)
        last = path.read_bytes() if path.exists() else None
        results.append({"at": t, "tc": tc, "path": str(path), "ok": bool(ok) and path.exists()})
    if page:
        try:
            resolve.OpenPage(page)
        except Exception:  # noqa: BLE001
            pass
    return results
