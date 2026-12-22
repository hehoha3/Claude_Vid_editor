"""/doc-edit after-gen-vid step (user 2026-11-08): every clip generated for this video goes onto V1 at the slot it was
made for. After plan.py --sub-broad + place.py --fill (empty slots filled), a generated slot (plan.json `gen`) still
covered by another clip gets the generated one: the V1 items inside the slot range go, the clip goes in frame-exact
(same record range), clip color Orange, doc_edit markers of that range go (a _check clip gets a yellow note).

    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/gen_swap.py <video>            # dry run
    .venv/Scripts/python.exe .claude/skills/doc-edit/scripts/gen_swap.py <video> --apply    # backup <timeline>_bak_gen_<stamp>
    ... --from=<list.txt> [--apply]  # instead: every slot whose V1 file is in the list (a path a line, last tab field)
                                     # gets plan.json's pick after a re-plan (user 2026-12-17: refused zoo / gazelle clips), Teal
"""
import datetime as dt, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / ".claude/skills/doc-edit/scripts")]
sys.stdout.reconfigure(encoding="utf-8")
import place  # noqa: E402
from dvr_cowork.config import load_config  # noqa: E402
from dvr_cowork.resolve_conn import connect  # noqa: E402
from dvr_cowork.resolve_ops import _norm, backup_timeline, clip_fps, get_project, import_path, place_exact, pool_root, use_channel, v1_clips, video_timeline  # noqa: E402
from dvr_cowork.videokey import video_key  # noqa: E402

COLOR, FPS, TOL = "Orange", 24.0, 0.07


def todo(slots, items, want=lambda s, inside: s.get("gen")):
    """(slot, [V1 items inside it]) for each wanted slot (default: generated) whose range holds another file than its
    pick. items: (item, path, a, b)."""
    out = []
    for s in (x for x in slots if x.get("path")):
        a, b = s["start"], s["start"] + s["dur"]
        over = [x for x in items if min(x[3], b) - max(x[2], a) > TOL]  # rounding: neighbours share ~1 frame
        inside = [x for x in over if x[2] > a - TOL and x[3] < b + TOL]
        if inside and len(inside) == len(over) and any(p != _norm(s["path"]) for _, p, _, _ in inside) and want(s, inside):
            out.append((s, inside))  # an item running over the slot edge = hand cut: left alone
    return out


def close_gaps(project, tl, st):
    """Khe 1-3 frame giữa hai item V1 (clip gen ngắn hơn slot 1 frame): thêm vào frame cuối của shot trước, đúng khe đó.
    Không đụng item nào khác, không ripple; ghi trên `tl` (guard: phải là timeline đang mở). -> (closed, [mô tả lỗi])."""
    its = v1_clips(tl)
    reqs, at, bad = [], [], []
    for a, b in zip(its, its[1:]):
        gap = int(b.GetStart()) - int(a.GetEnd())
        if not 0 < gap <= 3 or int(a.GetStart()) - st < 1:
            continue
        mpi = a.GetMediaPoolItem()
        cf = clip_fps(mpi, FPS) if mpi else 0
        if not cf:
            bad.append(f"{(int(a.GetEnd()) - st) / FPS:.2f}s"); continue
        reqs.append((mpi, 1, 1, int(a.GetEnd()), gap, (int(a.GetSourceEndFrame()) - round(gap * cf / FPS)) / cf))
        at.append(f"{(int(a.GetEnd()) - st) / FPS:.2f}s")
    got = place_exact(project, tl, reqs, FPS)
    return sum(bool(x) for x in got), bad + [t for t, x in zip(at, got) if not x]


def main(video, apply):
    p = json.loads((ROOT / ".work/doc_edit" / video_key(video) / "plan.json").read_text("utf-8"))
    use_channel(p["video_dir"])
    pm, project = get_project(connect(load_config()))
    tl = video_timeline(project)
    assert tl, "the video's timeline channN_vidK is not in the open project"
    st = int(tl.GetStartFrame())
    items = []
    for ti in v1_clips(tl):  # style 2 Cross Dissolves are V1 items too: never "a hand cut over the slot edge"
        mpi = ti.GetMediaPoolItem()
        items.append((ti, _norm(mpi.GetClipProperty("File Path")) if mpi else "",
                      (int(ti.GetStart()) - st) / FPS, (int(ti.GetEnd()) - st) / FPS))
    gen = [s for s in p["slots"] if s.get("gen")]
    lst = next((a[7:] for a in sys.argv if a.startswith("--from=")), None)
    if lst:  # swap the slots showing a listed file; plan.json (re-planned) has their new pick
        bad = {_norm(l.split("\t")[-1].strip()) for l in Path(lst).read_text("utf-8").splitlines() if l.strip()}
        work = todo(p["slots"], items, lambda s, inside: any(x[1] in bad for x in inside))
        left = [f"{(x[2]):.1f}s" for x in items if x[1] in bad and not any(x in w[1] for w in work)]
        print(f"listed files on V1: {len(left) + len(work)}, to swap {len(work)}" + (f"; left (no new pick / hand cut) {left}" if left else ""))
    else:
        work = todo(p["slots"], items)
    color = "Teal" if lst else COLOR
    on = sum(any(x[1] == _norm(s["path"]) for x in items) for s in gen)
    print(f"generated slots {len(gen)}: on V1 already {on}, to swap {len(work)}")
    if "--close" in sys.argv:  # only close the 1-3 frame gaps (backup first)
        assert backup_timeline(project, tl, f"{tl.GetName()}_bak_gapclose_{dt.datetime.now():%Y%m%d_%H%M%S}"), "backup failed"
        c, bad = close_gaps(project, tl, st)
        pm.SaveProject()
        print(f"gaps of 1-3 frames closed {c}" + (f", FAILED {bad}" if bad else ""))
        return
    if not apply or not work:
        print("dry run: nothing changed (--apply to swap)" if work else "nothing to swap")
        return
    orig = project.GetCurrentTimeline()
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = f"{tl.GetName()}_bak_{'swap' if lst else 'gen'}_{stamp}"
    assert backup_timeline(project, tl, bak), "backup failed, nothing changed"
    project.SetCurrentTimeline(tl)
    print(f"backup: {bak}")
    mp = project.GetMediaPool()
    have = place.bin_index(pool_root(mp))
    marks = tl.GetMarkers() or {}
    fail, queue = [], []
    for s, inside in work:
        it = have.get(_norm(s["path"]))
        if not it:
            mp.SetCurrentFolder(place.ensure_bin(mp, place.video_bin(s)))
            got = mp.ImportMedia([import_path(s["path"])]) or []
            it = have[_norm(s["path"])] = got[0] if got else None
        if not it:
            fail.append(f"import {Path(s['path']).name}"); continue
        # the removed items' own record range (frame-exact with the neighbours); the clip is cut to the slot, so a
        # range 1 frame longer than the file keeps a 1-frame gap instead of failing
        ra, rb = min(int(x[0].GetStart()) for x in inside), max(int(x[0].GetEnd()) for x in inside)
        clip_len = 2 * s["src_in"] + s["dur"]  # plan.py centred the slot in the clip
        n = min(rb - ra, int(clip_len * FPS + 1e-6))
        old_a1 = [x for x in tl.GetItemListInTrack("audio", 1) or [] if int(x.GetStart()) >= ra and int(x.GetEnd()) <= rb]
        tl.DeleteClips([x[0] for x in inside] + old_a1, False)  # the old shot's A1 audio goes too; place --a1-only re-adds
        queue.append((s, ra, rb, (it, 1, 1, ra, n, max(0.0, min(s["src_in"], clip_len - n / FPS)))))
    done = 0
    for (s, ra, rb, _), new in zip(queue, place_exact(project, tl, [r for *_, r in queue], FPS)):
        if not new:
            fail.append(f"place {Path(s['path']).name} at {s['start']:.1f}s (empty now, backup has the old shot)"); continue
        new.SetClipColor(color)
        # an intro Seedance highlight (plan.py highlights, speed 1.36-1.5): same call as place.py, item length + in kept
        if s.get("speed", 1) != 1 and not new.SetSpeed({"Percentage": round(s["speed"] * 100, 2), "RippleTimeline": False}):
            fail.append(f"speed {s['speed']} on {Path(s['path']).name} at {s['start']:.1f}s")
        for fr, m in marks.items():
            if str(m.get("customData", "")).startswith("doc_edit") and ra - st <= fr < rb - st:
                tl.DeleteMarkerAtFrame(fr)
        if s["status"] == "WEAK":
            tl.AddMarker(ra - st, "Yellow", "WEAK", f"{'generated ' if s.get('gen') else ''}{s.get('why', '')}"[:200], rb - ra, "doc_edit gen")
        done += 1
    c, bad = close_gaps(project, tl, st)  # on tl, before the user's timeline comes back (bug: gaps landed there)
    if orig:
        project.SetCurrentTimeline(orig)
    pm.SaveProject()
    print(f"gaps of 1-3 frames closed {c}" + (f", FAILED {bad}" if bad else ""))
    print(f"swapped {done}/{len(work)}, color {color}" + (f"; FAILED {len(fail)}: " + "; ".join(fail) if fail else ""))
    print(place.black_fades(video))  # a swapped shot comes in without its fade


def selftest():
    s = [{"start": 10.0, "dur": 2.0, "gen": True, "path": "g.mp4"}, {"start": 20.0, "dur": 2.0, "gen": True, "path": "h.mp4"},
         {"start": 30.0, "dur": 2.0, "gen": True, "path": "k.mp4"},
         {"start": 2.0, "dur": 3.0, "gen": True, "path": "c1v1_seedance1.mp4", "intro": True, "speed": 1.4, "src_in": 0.0}]
    it = [(i, _norm(f), a, b) for i, f, a, b in
          [(1, "x.mp4", 10.0, 12.0), (2, "h.mp4", 20.0, 22.0), (3, "y.mp4", 29.0, 31.0), (4, "z.mp4", 31.0, 32.0),
           (5, "real.mp4", 2.0, 5.0)]]
    w = todo(s, it)
    # h already there; k covered by a hand cut across its edge; the intro Seedance highlight replaces the real shot
    assert [x[0]["path"] for x in w] == ["g.mp4", "c1v1_seedance1.mp4"], w
    r = [{"start": 40.0, "dur": 2.0, "path": "new.mp4"}, {"start": 50.0, "dur": 2.0, "path": "keep.mp4"}]
    ri = [(6, _norm("zoo.mp4"), 40.0, 42.0), (7, _norm("other.mp4"), 50.0, 52.0)]
    assert [x[0]["path"] for x in todo(r, ri, lambda s, inside: any(x[1] == _norm("zoo.mp4") for x in inside))] == ["new.mp4"]
    print("selftest ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main(sys.argv[1], "--apply" in sys.argv)
