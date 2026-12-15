"""Natural duration engine (input/plan.md 2026-12-09): policy, intent words, manifest, create-doc-mov build, full-AI,
doc-edit render check. No Resolve, no real render: ffprobe and Resolve are mocked or skipped."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dvr_cowork import duration as D
from dvr_cowork.config import ROOT

BUILD = ROOT / ".claude" / "skills" / "create-doc-mov" / "scripts" / "build_four_files.py"
CFG = {"duration": {"min": 1.0, "max": 1.5, "aim": 1.1, "plan_min": 1.05,
                    "exact_tolerance_s": 1.0, "wpm_en": 150.0, "wpm_es": 140.0}}


def rng(text, floor_s=None):
    i = D.parse(text)
    return {**i, **D.ranges(i, CFG, floor_s)}


class Policy(unittest.TestCase):
    def test_natural_ranges_every_runtime(self):
        for m in (5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 37.5):
            r = rng(f"{m:g}m")
            self.assertEqual(r["mode"], "natural")
            self.assertEqual(r["range"], [round(m * 60, 1), round(m * 60 * 1.5, 1)], m)
        self.assertEqual(rng("10m")["range"], [600.0, 900.0])  # 10m-15m
        self.assertEqual(rng("120m")["range"], [7200.0, 10800.0])  # 120m-180m

    def test_words_are_nominal(self):
        for t in ("1h", "60m", "60", "about one hour", "khoảng 1 tiếng", "60 phút", "60p", "1 giờ"):
            i = D.parse(t)
            self.assertEqual((i["mode"], i["nominal_s"]), ("natural", 3600), t)
        self.assertEqual(D.parse("1h30")["nominal_s"], 5400)
        self.assertEqual(D.parse("half an hour")["nominal_s"], 1800)
        with self.assertRaises(ValueError):
            D.parse("long film")

    def test_exact_range_and_bounds(self):
        for t in ("exact 60m", "exactly 1 hour", "đúng 60 phút", "chính xác 1 tiếng"):
            r = rng(t)
            self.assertEqual((r["mode"], r["range"]), ("exact", [3600, 3600]), t)
        for t in ("55-70m", "55 to 70 minutes", "từ 55 đến 70 phút"):
            r = rng(t)
            self.assertEqual((r["mode"], r["range"]), ("range", [3300, 4200]), t)
        r = rng("about 1 hour, max 70m")  # the user's bound beats the policy's 90 min
        self.assertEqual(r["range"], [3600.0, 4200])
        r = rng("at least 50 phút")
        self.assertEqual((r["nominal_s"], r["range"][0]), (3000, 3000))
        r = rng("ít nhất 65 phút, khoảng 1 tiếng")
        self.assertEqual(r["range"][0], 3900)
        self.assertEqual(rng("8m", floor_s=480)["range"][0], 480)  # pipeline floor
        self.assertEqual(rng("8m")["range"][0], 480)

    def test_validate_in_and_out_and_round_minute(self):
        r = rng("60m")
        self.assertEqual(D.validate(r, 63 * 60 + 17, CFG)["status"], "ok")
        self.assertEqual(D.validate(r, 64 * 60 + 42, CFG)["status"], "ok")
        v = D.validate(r, 45 * 60, CFG)
        self.assertEqual((v["status"], v["ok"]), ("short", False))
        self.assertIn("never black", D.advice(r, v))
        v = D.validate(r, 95 * 60 + 3, CFG)
        self.assertEqual(v["status"], "long")
        self.assertIn("never speed the narrator", D.advice(r, v))
        v = D.validate(r, 3600.4, CFG)  # 01:00:00 on screen: flagged in the manifest only, never reported
        self.assertTrue(v["ok"] and v["round_minute"])
        self.assertIsNone(D.advice(r, v))
        self.assertTrue(D.validate(r, 3599.6, CFG).get("round_minute"))  # a player that rounds shows 01:00:00
        self.assertNotIn("round_minute", D.validate(r, 3600 + 47, CFG))
        e = rng("exact 60m")
        self.assertEqual(D.validate(e, 3600.5, CFG)["status"], "exact")
        self.assertNotIn("round_minute", D.validate(e, 3600, CFG))  # exact wins over the non-round preference
        self.assertEqual(D.validate(e, 3597, CFG)["status"], "short")

    def test_nudge_off_whole_minute(self):
        r = rng("60m")
        ks = {D.nudge(r, 3600.0, f"film {i}") for i in range(40)}
        self.assertTrue(ks <= set(map(float, range(2, 10))) and len(ks) > 3)  # 2-9 s, no fixed offset
        self.assertEqual(D.nudge(r, 3600.0, "a"), D.nudge(r, 3600.0, "a"))  # resume picks the same
        for k in ks:
            self.assertFalse(D.is_round(3600 + k) or D.is_round(3599.6 + k))
        self.assertEqual(D.nudge(r, 3647.0, "a"), 0)  # not on :00
        self.assertEqual(D.nudge(rng("exact 60m"), 3600.0, "a"), 0)  # exact wins
        self.assertEqual(D.nudge(rng("50-60m"), 3600.0, "a"), 0)  # the user's max is never passed
        self.assertEqual(D.nudge(r, 3600.0, "a", room_s=1.5), 1)  # little room: 1 s clears 01:00:00.0
        self.assertEqual(D.nudge(r, 3599.6, "a", room_s=1.5), 0)  # ... but not 00:59:59.6 (would show 01:00:00)
        self.assertEqual(D.nudge(r, 3600.0, "a", room_s=0.5), 0)
        self.assertLessEqual(D.nudge(r, 3600.0, "a", room_s=3.2), 3)
        self.assertGreaterEqual(D.nudge(None, 600.0, "a"), 2)  # no recorded request: still off :00

    def test_frames_not_timecode(self):
        self.assertAlmostEqual(D.seconds(86314, 23.976), 86314 * 1001 / 24000)
        self.assertAlmostEqual(D.seconds(107892, 29.97), 107892 * 1001 / 30000)
        self.assertEqual(D.seconds(1440, 24), 60)
        self.assertEqual(D.fmt(3857.4), "01:04:17")


class Manifest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = Path(self.tmp.name) / "work"
        self.p = patch.object(D, "WORK", self.work)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_two_videos_one_project_resume_and_policy_pin(self):
        a = D.record("fa_en_africa_091299_1", D.parse("1h"), planned_s=3550.0)
        b = D.record("fa_es_africa_091299_2", D.parse("exact 30m"), planned_s=1800.0)
        self.assertEqual((a["project_id"], b["project_id"]), ("vid_091299", "vid_091299"))
        self.assertEqual((a["video_type"], a["lang"], b["lang"]), ("footage_ai", "en", "es"))
        self.assertNotEqual(D.path("fa_en_africa_091299_1"), D.path("fa_es_africa_091299_2"))
        self.assertEqual((a["mode"], b["mode"]), ("natural", "exact"))
        # a new session / later step: measures only, the recorded request and ranges never move
        with patch.object(D, "load_config", return_value={"duration": {**CFG["duration"], "max": 2.0}}):
            a2 = D.record("fa_en_africa_091299_1", timeline_s=3557.0, rendered_s=3557.2)
        self.assertEqual((a2["range"], a2["policy_version"], a2["planned_s"]), (a["range"], 1, 3550.0))
        self.assertEqual(a2["validation"]["of"], "rendered_s")
        self.assertEqual(json.loads(D.path("fa_es_africa_091299_2").read_text("utf-8"))["mode"], "exact")

    def test_types_and_render_mismatch(self):
        for name, t in (("f_en_amazon_091299_1", "footage"), ("fa_en_frozen_091299_1", "footage_ai"),
                        ("a_es_africa_091299_1", "full_ai")):
            self.assertEqual(D.record(name, D.parse("20m"))["video_type"], t)
        m = D.record("f_en_amazon_091299_1", timeline_s=1290.0, rendered_s=1200.0)
        self.assertIn("differs from timeline", m["exception"])
        m = D.record("f_en_amazon_091299_1", timeline_s=1200.0, rendered_s=1200.2)
        self.assertTrue(m["validation"]["round_minute"] and m["exception"] is None)
        self.assertIn("rendered 00:20:00", D.summary(m))

    def test_wpm_per_language_and_voice(self):
        self.assertEqual((D.wpm("en", cfg=CFG), D.wpm("es", cfg=CFG)), (150.0, 140.0))
        D.record(r"D:\Chann_3_x\f_en_africa_091299_1", narrator_wpm=158.0)
        D.record(r"D:\Chann_1_y\f_en_africa_091299_2", narrator_wpm=142.0)
        D.record(r"D:\Chann_1_y\f_es_africa_091299_3", narrator_wpm=131.0)
        self.assertEqual(D.wpm("en", "Chann_3", CFG), 158.0)  # the same voice first
        self.assertEqual(D.wpm("en", "Chann_9", CFG), 150.0)  # median of every EN voice
        self.assertEqual(D.wpm("es", cfg=CFG), 131.0)


def source(total_s, target, lang="en"):
    """A film whose scenes end at total_s (a 60 s intro meeting the intro contract, 30 s scenes + one remainder),
    one voice line per scene."""
    spans, t = [], 0.0
    while t < total_s - 1e-6:
        spans.append((t, min(t + (60 if not spans else 30), total_s)))
        t = spans[-1][1]
    out = [f"=== META\nslug: T\ntitle: T\ntarget: {target}\nlang: {lang}\n=== BIBLE\n| male female young | metaphor |",
           "=== SP_HEAD\nhead\n=== SP_TAIL\ntail\n=== VP_HEAD\nvp\n=== VP_TAIL\nvt\n=== SCENES"]
    for n, (a, b) in enumerate(spans):
        st = lambda x: f"{int(x // 60):02d}:{x % 60:04.1f}"  # noqa: E731
        keys = "\nform: danger coming\nquestion: q?\ncta: yes" if n == 0 else "\nlink: the same water" if n == 1 else ""
        out.append(f"@ {'0.1' if n == 0 else f'1.{n}'} | {st(a)} | {st(b)} | Scene {n}\nneed: ALT — any{keys}")
        k = math.ceil((b - a) / 5) - 1
        src = " src:1" if n == 0 else ""
        out += [f"- 5.0 | W | act {n}-{j} | water | why {n}-{j} |{src}" for j in range(k)] + [f"- * | W | act {n}-end | water | why |{src}"]
        vi = "Cảm ơn đã xem, hãy Like và Đăng ký kênh, comment nếu bạn yêu hoang dã." if n == 0 else f"Lời dẫn số {n}."
        out.append(f"> {' '.join(f'word{n}x{j}' for j in range(20))}. || {vi}")
    return "\n".join(out) + "\n", len(spans)


class CreateDocMovBuild(unittest.TestCase):
    """build_four_files.py end to end on a named film folder (its manifest kept inside the temp video folder)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def run_build(self, total_s, target, name="f_en_africa_091299_1", lang="en", durations=None):
        v = Path(self.tmp.name) / "Chann_9_T" / name
        (v / ".production").mkdir(parents=True, exist_ok=True)
        man = v / ".production" / "duration.json"
        if not man.exists():
            man.write_text("{}", "utf-8")
        src, n = source(total_s, target, lang)
        (v / "t.src.md").write_text(src, "utf-8")
        cmd = [sys.executable, str(BUILD), str(v / "t.src.md"), str(v / "audios")]
        if durations:
            (v / "d.json").write_text(json.dumps([durations] * n), "utf-8")
            cmd += ["--durations-json", str(v / "d.json")]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        return r, json.loads(man.read_text("utf-8")), v

    def test_story_end_is_not_forced_to_the_request(self):
        r, m, v = self.run_build(1900, "30")  # 31:40 for "30 minutes": >= the planned floor 31:30, not 30:00 exactly
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("Runtime: 00:31:40", r.stdout)
        self.assertEqual((m["planned_s"], m["mode"], m["video_type"], m["validation"]["status"]),
                         (1900.0, "natural", "footage", "ok"))
        self.assertIn("(00:00–31:40)", next(v.glob("audios/*_Visual_Edit_Plan_EN.md")).read_text("utf-8"))
        r, m, _ = self.run_build(1787, "30", durations=12.5)  # measured narrator longer than the estimate
        self.assertEqual(r.returncode, 0, r.stderr)
        n = source(1787, "30")[1]  # voice blocks (one per scene)
        self.assertEqual(m["narrator_s"], 12.5 * n)
        self.assertTrue(m["estimated_narrator_s"] and m["narrator_wpm"])
        r, m, _ = self.run_build(1787, "30", durations=6.0)  # and shorter
        self.assertEqual((r.returncode, m["narrator_s"]), (0, 6.0 * n))

    def test_out_of_range_planned_error_conformed_warning(self):
        r, _, _ = self.run_build(1860, "30")  # 31:00 is inside 30-45 but under the planned floor 31:30 (x 1.05)
        self.assertEqual(r.returncode, 1)
        self.assertIn("planned 00:31:30-00:45:00", r.stderr)
        r, _, _ = self.run_build(1787, "60")
        self.assertEqual(r.returncode, 1)
        self.assertIn("short", r.stderr)
        r, m, _ = self.run_build(1787, "60", durations=10.0)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARN: runtime 00:29:47", r.stdout)
        self.assertEqual(m["validation"]["status"], "short")
        self.assertIn("never black", m["exception"])

    def test_round_minute_and_exact(self):
        r, m, v = self.run_build(1920, "30")  # ends 32:00 as written: the last shot grows 2-9 s, nothing reported
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(1922 <= m["planned_s"] <= 1929 and m["exception"] is None, m)
        self.assertNotIn("minute", r.stdout + r.stderr)
        ts = next(v.glob("audios/*_Visual_Edit_Plan_EN.md")).read_text("utf-8")
        self.assertIn(f"(00:00–{int(m['planned_s']) // 60:02d}:{int(m['planned_s']) % 60:02d})", ts)
        r2, m2, _ = self.run_build(1920, "30")  # rebuilt (resume / conform): the same end
        self.assertEqual(m2["planned_s"], m["planned_s"])
        r, m, _ = self.run_build(1800, "exact 30", name="fa_es_frozen_091299_2", lang="es")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((m["mode"], m["lang"], m["video_type"], m["exception"]), ("exact", "es", "footage_ai", None))
        r, _, _ = self.run_build(1787, "exact 30", name="fa_es_frozen_091299_2", lang="es")
        self.assertEqual(r.returncode, 1)


class FullAI(unittest.TestCase):
    def test_story_window_natural_policy(self):
        from dvr_cowork.fullai import core, story
        from dvr_cowork import profile
        from dvr_cowork.fullai.tests.fixtures import source as fsource
        v2 = profile.load("full_ai_mountain", 2)  # the fixture film is a v2 one
        s = {**fsource(40), "target_minutes": 25}  # no duration words: target_minutes is nominal, 25 -> 25-37.5 min
        with self.assertRaisesRegex(core.Stop, "allowed 25–37.5 min"):
            story.compile_story(s, None, v2)
        s = {**fsource(25), "duration": "25m"}  # 25:00 on the dot -> the last shot grows
        p = story.compile_story(s, None, v2)
        self.assertTrue(25 * 60 * 24 < p["runtime_f"] <= 25 * 60 * 24 + 9 * 24 and not D.is_round(p["runtime_f"] / 24))
        self.assertEqual(p["slots"][-1]["end_f"], p["runtime_f"])
        self.assertEqual(p["scenes"][-1]["end_f"], p["runtime_f"])
        s["duration"] = "exact 30m"
        with self.assertRaisesRegex(core.Stop, "allowed 30–30 min"):
            story.compile_story(s, None, v2)

    def test_init_records_the_request(self):
        from dvr_cowork.fullai import pipeline
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "Chann_3_x" / "a_en_frozen_091299_1"
            pipeline.initialize(v, None, None, None, "full_ai", "exact 30m")
            st = json.loads((v / ".production" / "story.json").read_text("utf-8"))
            m = json.loads((v / ".production" / "duration.json").read_text("utf-8"))
            self.assertEqual((st["target_minutes"], st["duration"]), (30, "exact 30m"))
            self.assertEqual((m["mode"], m["range"], m["video_type"]), ("exact", [1800, 1800], "full_ai"))
            self.assertEqual(D.path(v), v / ".production" / "duration.json")


class DocEditDone(unittest.TestCase):
    def test_render_check_returns_length_and_records(self):
        sys.path.insert(0, str(BUILD.parents[2] / "doc-edit" / "scripts"))
        import ledger
        probe = json.dumps({"format": {"duration": "3797.3"}, "streams": [{"codec_type": "video"}, {"codec_type": "audio"}]})
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, probe, "")):
            self.assertEqual(ledger.render_problem("x.mp4", 3797.0), (None, 3797.3))
            bad, have = ledger.render_problem("x.mp4", 3600.0)
            self.assertIn("timeline is 3600.0s", bad)
        with tempfile.TemporaryDirectory() as d, patch.object(D, "WORK", Path(d)):
            D.record("f_en_africa_091299_5", D.parse("1h"))
            ledger.duration_check("f_en_africa_091299_5", 3797.0, 3797.3)
            m = json.loads(D.path("f_en_africa_091299_5").read_text("utf-8"))
            self.assertEqual((m["timeline_s"], m["rendered_s"], m["validation"]["status"]), (3797.0, 3797.3, "ok"))


if __name__ == "__main__":
    unittest.main()
