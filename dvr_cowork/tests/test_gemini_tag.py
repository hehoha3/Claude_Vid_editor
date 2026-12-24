"""Gemini tagger + tag safety (plan 2026-12-24 section 7A), offline: synthetic clips made with ffmpeg, a fake
Gemini endpoint, temp index / work folders. No API call, nothing of the real .work touched."""
import json, os, re, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".claude" / "skills" / "tag-source" / "scripts"))
import gemini_tag as g  # noqa: E402
import scan_source as ss  # noqa: E402
import tag_source as ts  # noqa: E402

OLD = time.time() - 120


def ffmpeg(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)


def clip(p, dur, vfr=False, audio=False):
    p.parent.mkdir(parents=True, exist_ok=True)
    src = ["-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=25:duration={dur}"]
    src += ["-f", "lavfi", "-i", f"sine=duration={dur}"] if audio else []
    vf = ["-vf", "select='lt(t,2)+not(mod(n,3))'", "-fps_mode", "vfr"] if vfr else []
    ffmpeg(*src, *vf, "-c:v", "libx264", "-preset", "ultrafast", *(["-c:a", "aac"] if audio else []), str(p))
    os.utime(p, (OLD, OLD))


def item(cid, video, dur_ms, **over):
    o = {"id": cid, "species": ["lion"], "count": "one", "action": ["run"], "phase": ["walk", "run", "chase", "chase"],
         "sex": "female", "age": "adult", "outcome": "none", "shot_size": "wide", "angle": "eye", "camera": "moving",
         "light": "day", "setting": ["savanna"], "weather": "clear", "mood": "tense", "direction": "left",
         "good": [2, 3], "issues": [], "caption": "Lioness runs across the savanna", "sure": True, "review": []}
    if video:
        o |= {"segments": [{"in_ms": 1000, "out_ms": 4000, "action": "chase", "direction": "left", "evidence_ms": [2000]},
                           {"in_ms": 4000, "out_ms": 5000, "action": "catch", "outcome": "catch", "evidence_ms": []},
                           {"in_ms": 3000, "out_ms": dur_ms + 5000, "action": "run"}],
              "best_ranges": [{"in_ms": 1200, "out_ms": 3900, "role": "buildup"}]}
    return o | over


def resp(text, finish="STOP"):
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}],
            "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 300, "thoughtsTokenCount": 50},
            "modelVersion": "gemini-3.5-flash-lite-test"}


class Fake:
    """The Gemini endpoint: script = list of 'ok' | 'badjson' | 'empty' | 'dupe' | ApiError | Exception, then 'ok'."""
    def __init__(self, *script):
        self.script, self.bodies = list(script), []

    def __call__(self, key, url, body, timeout=60):
        self.bodies.append(body)
        step = self.script.pop(0) if self.script else "ok"
        if isinstance(step, BaseException):
            raise step
        heads = [re.match(r"=== ITEM (c\d+) .*duration_ms (\d+) \| (\w+)", p["text"]) for p in
                 body["contents"][0]["parts"] if "text" in p and p["text"].startswith("=== ITEM")]
        arr = [item(m[1], m[3] == "VIDEO", int(m[2])) for m in heads]
        if step == "badjson":
            return resp('[{"id": "c01", ')
        if step == "empty":
            return resp("")
        if step == "cut":  # thinking used the output cap (3.1 Lite live 2026-12-24)
            return resp(json.dumps(arr)[:60], "MAX_TOKENS")
        if step == "dupe":
            arr = arr + [dict(arr[0])] + [item("c99", False, 0)]
        return resp(json.dumps(arr))

    @property
    def n(self):
        return len(self.bodies)


class Env(unittest.TestCase):
    """Temp library of 4 synthetic clips (one broken), scanned + prepared into batch_01."""
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.lib = self.t / "lib"
        clip(self.lib / "lion" / "action" / "chase.mp4", 8)
        clip(self.lib / "lion" / "rest.mp4", 6, audio=True)
        clip(self.lib / "lion" / "vfr.mp4", 8, vfr=True)
        (self.lib / "lion" / "broken.mp4").write_bytes(os.urandom(50000))
        os.utime(self.lib / "lion" / "broken.mp4", (OLD, OLD))
        self.saved = {"ss.WORK": ss.WORK, "ss.LISTS": ss.LISTS, "ts.WORK": ts.WORK, "ts.HISTORY": ts.HISTORY,
                      "g.DB": g.DB, "g.PROXY": g.PROXY, "g.LOG": g.LOG, "call": g.gb.call, "secret": g.gb.secret,
                      "cfg": dict(g.CFG), "uniform": g.random.uniform}
        ss.WORK, ss.LISTS = self.t / "library", self.t / "library" / "last_scan.txt"
        ts.WORK = g.ts.WORK = self.t / "tag"
        ts.HISTORY = ts.WORK / "history.jsonl"
        g.DB, g.PROXY, g.LOG = ts.WORK / "gemini.sqlite3", ts.WORK / "proxy", self.t / "usage.jsonl"
        g.gb.secret = lambda: "test-key"
        g.CFG.update(requests_per_day=50, tier="free", fallback="")
        ss.ROOTS["tst"] = (self.lib, "video", "real")
        self.quiet()
        ss.scan("tst")
        ts.prepare(["tst"], 0, 0)

    def tearDown(self):
        ss.ROOTS.pop("tst", None)
        ss.WORK, ss.LISTS, ts.WORK, ts.HISTORY = (self.saved[k] for k in ("ss.WORK", "ss.LISTS", "ts.WORK", "ts.HISTORY"))
        g.ts.WORK = ts.WORK
        g.DB, g.PROXY, g.LOG = self.saved["g.DB"], self.saved["g.PROXY"], self.saved["g.LOG"]
        g.gb.call, g.gb.secret = self.saved["call"], self.saved["secret"]
        g.random.uniform = self.saved["uniform"]
        g.CFG.clear()
        g.CFG.update(self.saved["cfg"])
        sys.stdout = sys.__stdout__
        shutil.rmtree(self.t, ignore_errors=True)

    def quiet(self):
        self.out = open(self.t / "stdout.txt", "w", encoding="utf-8")
        sys.stdout = self.out

    def said(self):
        self.out.flush()
        return (self.t / "stdout.txt").read_text("utf-8")

    def idx(self):
        return json.loads(ss.index_of(self.lib).read_text("utf-8"))["clips"]

    def fake(self, *script):
        g.gb.call = f = Fake(*script)
        return f

    def run_b(self, **kw):
        g.run_batch("batch_01", yolo=False, **kw)


class GeminiTag(Env):
    def test_prepare_skips_broken_file(self):
        rows = json.loads((ts.WORK / "batch_01.json").read_text("utf-8"))
        self.assertEqual(len(rows), 3)  # broken.mp4: no sheet, never batched
        self.assertIn("FAILED sheet", self.said())

    def test_run_applies_then_rerun_makes_no_call(self):
        f = self.fake()
        self.run_b()
        self.assertEqual(f.n, 2)  # 2 sheets in one request, 1 action video in another
        tagged = [c for c in self.idx().values() if (c.get("tags") or {}).get("v") == ts.V]
        self.assertEqual(len(tagged), 3)
        self.assertTrue(all(c["tags"]["by"]["model"] == "gemini-3.5-flash-lite-test" for c in tagged))
        self.assertIn("readback: 3/3", self.said())
        self.assertFalse(any(g.PROXY.glob("*.mp4")), "the job's proxies are cleaned")
        self.run_b()
        self.run_b(mode="video")
        self.assertEqual(f.n, 2, "applied batch: 0 calls, no proxy made again")
        self.assertFalse(any(g.PROXY.glob("*.mp4")))
        log = [json.loads(x) for x in g.LOG.read_text("utf-8").splitlines()]
        self.assertEqual([r["code"] for r in log], [200, 200])
        self.assertEqual(log[0]["usd"], 0.0)  # tier free
        self.assertNotIn("test-key", g.LOG.read_text("utf-8"))
        self.assertNotIn(str(self.lib), g.LOG.read_text("utf-8"))

    def test_video_times_are_checked_and_outcome_never_invented(self):
        self.fake()
        self.run_b()
        c = next(c for c in self.idx().values() if c["path"].endswith("chase.mp4"))
        t = c["tags"]
        self.assertEqual(t["by"]["input"], "video")
        self.assertEqual(t["best"], [1.2, 3.9])  # source seconds from best_ranges

    def test_whole_clip_best_range_never_replaces_the_good_frames(self):
        self.fake()
        real = item
        globals()["item"] = lambda cid, video, dur_ms, **o: real(cid, video, dur_ms, **o) | (
            {"best_ranges": [{"in_ms": 0, "out_ms": dur_ms, "role": "action"}]} if video else {})
        try:
            self.run_b()
        finally:
            globals()["item"] = real
        t = next(c for c in self.idx().values() if c["path"].endswith("chase.mp4"))["tags"]
        self.assertEqual(t["best"], ts.best_range([2, 3], 8.0))  # B2 live: [0, dur] said nothing
        self.assertEqual(len(t["segments"]), 2)  # the segment past the clip end is dropped
        self.assertEqual(t["segments"][1]["outcome"], "unknown")  # a catch without evidence
        self.assertIn("outcome_no_evidence", t["review"])
        self.assertIn("segments_partial", t["review"])  # 1-4 s + 4-5 s seen of 8 s
        self.assertEqual(t["audio"], "unchecked")
        sheet = next(c for c in self.idx().values() if c["path"].endswith("rest.mp4"))["tags"]
        self.assertEqual(sheet["by"]["input"], "sheet")
        self.assertNotIn("segments", sheet)

    def test_bad_json_and_empty_answer_are_asked_once_more(self):
        f = self.fake("badjson", "ok", "empty", "ok")  # video: bad JSON then ok; sheets: empty then ok
        self.run_b()
        self.assertEqual(f.n, 4)
        self.assertEqual(sum((c.get("tags") or {}).get("v") == ts.V for c in self.idx().values()), 3)

    def test_answer_cut_at_max_tokens_is_never_applied_whole(self):
        f = self.fake("cut", "ok", "cut", "ok")
        self.run_b()
        self.assertEqual(f.n, 4)
        self.assertEqual(sum((c.get("tags") or {}).get("v") == ts.V for c in self.idx().values()), 3)

    def test_two_bad_answers_leave_the_clip_untagged_without_a_loop(self):
        f = self.fake("badjson", "badjson", "badjson", "badjson")
        self.run_b()
        self.assertEqual(f.n, 4)  # 2 requests x 2 generations, then stop
        self.assertFalse(any((c.get("tags") or {}).get("v") == ts.V for c in self.idx().values()))
        self.assertFalse((ts.WORK / "batch_01_result.json").exists())
        self.run_b()
        self.assertEqual(f.n, 4, "failed rows are not re-sent without --force")

    def test_repeated_and_unknown_ids_are_never_written(self):
        f = self.fake("dupe")
        self.run_b()
        self.assertEqual(f.n, 3)  # the repeated id c01 is asked again, c99 ignored
        self.assertEqual(sum((c.get("tags") or {}).get("v") == ts.V for c in self.idx().values()), 3)

    def test_daily_429_blocks_the_route_until_pacific_midnight(self):
        f = self.fake(g.gb.ApiError("HTTP 429", 429, None, True))
        with self.assertRaises(g.Stop):
            self.run_b()
        self.assertTrue(g.blocked(g.CFG["model"]))
        with self.assertRaises(g.Stop):
            self.run_b()
        self.assertEqual(f.n, 1, "blocked: no second call")
        g.db().execute("update routes set until=0")
        self.run_b()
        self.assertEqual(sum((c.get("tags") or {}).get("v") == ts.V for c in self.idx().values()), 3)

    def test_503_is_retried_once_then_the_batch_waits(self):
        e = g.gb.ApiError("HTTP 503", 503)
        f = self.fake(e, e)
        g.random.uniform = lambda a, b: 0
        with self.assertRaises(g.Stop):
            self.run_b()
        self.assertEqual(f.n, 2)
        self.assertEqual(g.db().execute("select status from jobs").fetchone()[0], "saved")  # known failure, not uncertain
        self.run_b()  # next run: allowed, completes
        self.assertEqual(sum((c.get("tags") or {}).get("v") == ts.V for c in self.idx().values()), 3)

    def test_three_service_errors_pause_the_route(self):
        e = g.gb.ApiError("timeout", 0)
        self.fake(e, e, e)
        g.random.uniform = lambda a, b: 0
        for _ in range(2):
            try:
                self.run_b()
            except g.Stop:
                pass
        self.assertIn("3 service errors", g.blocked(g.CFG["model"])[1])

    def test_404_stops_the_route_and_names_the_fix(self):
        f = self.fake(g.gb.ApiError("HTTP 404 model not found", 404))
        with self.assertRaises(g.Stop) as cm:
            self.run_b()
        self.assertIn("unblock", str(cm.exception))
        with self.assertRaises(g.Stop):
            g.run_batch("batch_01", model=g.CFG["model"], yolo=False)
        self.assertEqual(f.n, 1)

    def test_crash_mid_call_is_uncertain_until_forced(self):
        f = self.fake(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.run_b()
        self.run_b()
        self.assertIn("UNCERTAIN batch_01", self.said())
        self.assertEqual(f.n, 1)
        self.run_b(force=True)
        self.assertEqual(sum((c.get("tags") or {}).get("v") == ts.V for c in self.idx().values()), 3)

    def test_second_session_never_sends_a_claimed_batch(self):
        f = self.fake()
        self.assertTrue(g.claim("batch_01"))
        g.db().execute("update jobs set owner='other@pc'")
        self.run_b()
        self.assertIn("busy, claimed by other@pc", self.said())
        self.assertEqual(f.n, 0)

    def test_dry_run_calls_nothing_and_writes_nothing(self):
        f = self.fake()
        before = sorted(p.name for p in ts.WORK.rglob("*"))
        tot = g.plan(["batch_01"], "auto", 1.0)
        self.assertEqual((tot["sheet"], tot["video"], tot["requests"]), (2, 1, 2))
        self.assertEqual(f.n, 0)
        self.assertFalse(g.DB.exists() or g.LOG.exists())
        self.assertEqual(before, sorted(p.name for p in ts.WORK.rglob("*")))

    def test_daily_budget_stops_and_resumes_without_resending(self):
        f = self.fake()
        g.CFG["requests_per_day"] = 1
        with self.assertRaises(g.Stop):
            self.run_b()
        self.assertEqual(f.n, 1)
        self.assertFalse(any((c.get("tags") or {}).get("v") == ts.V for c in self.idx().values()), "nothing half-applied")
        g.CFG["requests_per_day"] = 2
        self.run_b()
        self.assertEqual(f.n, 2, "only the group without a saved answer is sent")
        self.assertEqual(sum((c.get("tags") or {}).get("v") == ts.V for c in self.idx().values()), 3)

    def test_changed_or_unreadable_file_is_never_tagged_under_its_old_hash(self):
        f = self.fake()
        p = self.lib / "lion" / "rest.mp4"
        p.write_bytes(p.read_bytes() + b"x")
        os.utime(p, (OLD, OLD))
        real = g.fast_hash
        g.fast_hash = lambda q: (_ for _ in ()).throw(PermissionError("nas")) if q.name == "vfr.mp4" else real(q)
        try:
            self.run_b()
        finally:
            g.fast_hash = real
        self.assertIn("content changed", self.said())
        self.assertIn("pending 1", self.said())
        self.assertFalse(any((c.get("tags") or {}).get("v") == ts.V for c in self.idx().values()), "batch waits")
        self.run_b()
        tagged = {c["path"] for c in self.idx().values() if (c.get("tags") or {}).get("v") == ts.V}
        self.assertEqual(tagged, {str(Path("lion/action/chase.mp4")), str(Path("lion/vfr.mp4"))})
        self.assertEqual(f.n, 2)

    def test_proxy_keeps_source_time_for_vfr_and_refuses_broken_files(self):
        for name, dur in (("vfr.mp4", 8), ("rest.mp4", 6)):
            out = g.proxy(self.lib / "lion" / name, dur, self.t / f"p_{name}", 1)
            self.assertIsNotNone(out)
            self.assertAlmostEqual(g.probe_duration(out), dur, delta=0.5)
            a = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
            self.assertEqual(a, "", "no audio is sent")
        self.assertIsNone(g.proxy(self.lib / "lion" / "broken.mp4", 5, self.t / "p_broken.mp4", 1))


class TagSafety(Env):
    """apply / undo / scan keep every old tag."""
    def apply_sonnet(self, caption="Lion walks"):
        rows = json.loads((ts.WORK / "batch_01.json").read_text("utf-8"))
        res = {r["id"]: {k: v for k, v in item("x", False, 0, caption=caption).items() if k != "id"} for r in rows}
        (ts.WORK / "batch_01_result.json").write_text(json.dumps(res), "utf-8")
        ts.apply("batch_01")

    def test_apply_never_overwrites_tags_written_meanwhile_and_undo_restores(self):
        self.apply_sonnet("First tags")
        self.apply_sonnet("Second tags")
        self.assertIn("kept 3 already tagged", self.said())
        caps = {c["tags"]["caption"] for c in self.idx().values() if c.get("tags")}
        self.assertEqual(caps, {"First tags"})
        self.assertEqual(next(iter(self.idx().values()))["tags"]["by"], {"model": "sonnet", "input": "sheet"})
        ts.undo("batch_01")
        self.assertFalse(any(c.get("tags") for c in self.idx().values()))

    def test_retag_keeps_user_confirmed_fields_and_values(self):
        self.apply_sonnet()
        ix = json.loads(ss.index_of(self.lib).read_text("utf-8"))
        for c in ix["clips"].values():
            if c.get("tags"):
                c["tags"].update(sex="male", manual=["sex"], rt=[])
        ss.save(self.lib, "video", ix)
        rows = [r | {"fields": ["sex", "outcome"]} for r in json.loads((ts.WORK / "batch_01.json").read_text("utf-8"))]
        (ts.WORK / "batch_02.json").write_text(json.dumps(rows), "utf-8")
        (ts.WORK / "batch_02_result.json").write_text(json.dumps({r["id"]: {"sex": "female", "outcome": "bogus"}
                                                                   for r in rows}), "utf-8")
        ts.apply("batch_02")
        t = next(c["tags"] for c in self.idx().values() if c.get("tags"))
        self.assertEqual(t["sex"], "male", "a user-confirmed field is never retagged")
        self.assertEqual(t["outcome"], "none", "an off-vocab answer (null) never replaces a value")

    def test_scan_keeps_tags_of_gone_and_unreadable_files(self):
        self.apply_sonnet()
        p = self.lib / "lion" / "rest.mp4"
        hid = self.t / "hidden.mp4"
        cid = ss.fast_hash(p)
        shutil.move(p, hid)
        ss.scan("tst")
        ix = json.loads(ss.index_of(self.lib).read_text("utf-8"))
        self.assertNotIn(cid, ix["clips"])
        self.assertEqual(ix["gone"][cid]["tags"]["caption"], "Lion walks")
        shutil.move(hid, self.lib / "lion" / "renamed.mp4")
        ss.scan("tst")
        c = self.idx()[cid]
        self.assertEqual((c["path"], c["tags"]["caption"]), (str(Path("lion/renamed.mp4")), "Lion walks"))
        real = ss.fast_hash
        ss.fast_hash = lambda q: (_ for _ in ()).throw(PermissionError("nas")) if q.name == "renamed.mp4" else real(q)
        try:
            ss.scan("tst")
        finally:
            ss.fast_hash = real
        self.assertTrue(self.idx()[cid]["unreadable"], "unreadable: entry and tags stay, flagged")
        self.assertEqual(self.idx()[cid]["tags"]["caption"], "Lion walks")

    def test_audit_twice_same_counts_no_write(self):
        self.apply_sonnet()
        before = ss.index_of(self.lib).read_bytes()
        a = ts.audit()
        self.assertEqual(a, ts.audit())
        self.assertEqual(before, ss.index_of(self.lib).read_bytes())
        self.assertEqual(a["tst"]["tagged"], 3)
        self.assertEqual(a["tst"]["by"], {"sonnet": 3})


class RemovedChains(unittest.TestCase):
    """The two retired compound commands are gone from every live instruction (plan 2026-12-24 section 2)."""
    CHAINS = (r"/scan-source\s*/tag-source\s*(và|va)\s*ti[eế]p", r"/doc-edit\s+colou?r\s+n\s+done")

    def test_no_live_instruction_names_them(self):
        files = [ROOT / "CLAUDE.md", ROOT / "README.md", *(ROOT / ".claude").rglob("*.md"), *(ROOT / "docs").rglob("*.md"),
                 *(ROOT / ".claude").rglob("*.json"), *(ROOT / "dvr_cowork").rglob("*.py"),
                 *(ROOT / ".claude" / "skills").rglob("*.py")]
        mem = Path.home() / ".claude" / "projects" / "c--Users-ADMIN-Claude-editor" / "memory"
        files += list(mem.glob("*.md")) if mem.exists() else []
        hits = [f"{f}" for f in files if f.name != Path(__file__).name and f.is_file()
                and any(re.search(c, f.read_text("utf-8", errors="replace"), re.I) for c in self.CHAINS)]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
