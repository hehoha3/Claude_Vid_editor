"""Narration pacing (input/plan_2.md 2026-12-09): measurement, QA status, build gap caps, legacy guard. No Resolve:
a fake timeline stands in for A2 read back."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dvr_cowork import pacing as P
from dvr_cowork.config import DEFAULTS, ROOT

BUILD = ROOT / ".claude" / "skills" / "create-doc-mov" / "scripts" / "build_four_files.py"
CFG = {"pacing": DEFAULTS["pacing"]}


def voiced(starts, dur):
    return [(t, t + dur) for t in starts]


class Report(unittest.TestCase):
    def test_good_intro_passes(self):
        # ~68 % intro voice, gaps 5-7 s, then an opening and body in range
        iv = [(5, 17), (22, 35), (42, 55), (62, 76), (81, 90)] + voiced(range(95, 290, 12), 8) + voiced(range(300, 900, 14), 8)
        r = P.report(iv, 900, CFG)
        self.assertEqual(r["status"], "PASS", r["flags"])
        self.assertEqual((r["first_voice_s"], r["coverage"]["intro"]["pct"]), (5, 68))
        self.assertIn("p90", r["gaps"]["body"])

    def test_late_first_voice_and_purposeless_intro_gap(self):
        r = P.report([(30, 40), (60, 70)] + voiced(range(95, 300, 10), 7), 300, CFG)
        self.assertEqual(r["status"], "REVIEW")
        self.assertTrue(any(f.startswith("cold_open gap 00:00:00 30.0s") for f in r["flags"]), r["flags"])
        self.assertTrue(any(f.startswith("intro gap 00:00:40 20.0s > 7s") for f in r["flags"]), r["flags"])
        self.assertTrue(any("intro coverage" in f for f in r["flags"]))

    def test_approved_visual_only_and_pending(self):
        iv = voiced(range(300, 600, 10), 7) + voiced(range(618, 700, 10), 7)  # 18 s silent chase at 597-618
        base = voiced(range(4, 300, 7), 5)
        r = P.report(base + iv, 700, CFG, beats=[(590, 620, "action")], exceptions=[(597, 618, "the chase tells it", False)])
        self.assertFalse(any("00:09:57" in f for f in r["flags"]), r["flags"])
        self.assertTrue(r["approved"] and "the chase tells it" in r["approved"][0])
        self.assertIn("action", r["gaps"])  # measured, not hidden
        r = P.report(base + iv, 700, CFG, exceptions=[(597, 618, "chase", True)])
        self.assertTrue(any("PENDING_VISUAL" in f for f in r["flags"]))

    def test_music_only_intro_approved(self):
        iv = [(88, 95)] + voiced(range(100, 300, 9), 6)
        r = P.report(iv, 300, CFG, exceptions=[(0, 88, "approved music-only cold open", False)])
        self.assertFalse([f for f in r["flags"] if f.startswith(("cold_open", "intro"))], r["flags"])
        self.assertTrue(any("intro coverage" in a for a in r["approved"]))

    def test_dense_is_review_not_block(self):
        r = P.report(voiced([x * 5.5 for x in range(1, 60)], 5.0), 340, CFG)
        self.assertEqual(r["status"], "REVIEW")
        self.assertTrue(any(f.startswith("dense:") for f in r["flags"]))
        self.assertGreater(r["longest_run_s"], 35)

    def test_overlap_blocks_and_unknown(self):
        self.assertEqual(P.report([(0, 5), (4, 9)], 20, CFG)["status"], "BLOCK")
        self.assertEqual(P.report([], 20, CFG)["status"], "UNKNOWN")
        self.assertEqual(P.p90([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]), 9)  # nearest rank


class VoSyncSpeech(unittest.TestCase):
    PLAN = {"segments": [{"i": 1, "ts": 3.6, "onset": 0.4, "offset": 5.0, "src_in": 0.1, "src_out": 5.6},
                         {"i": 2, "ts": 12.0, "onset": 6.3, "offset": 9.0, "src_in": 6.0, "src_out": 9.5}]}

    def test_speech_not_clip_edges(self):
        iv, pr = P.vosync_speech(self.PLAN)
        self.assertEqual(([tuple(round(x, 3) for x in i) for i in iv], pr), ([(3.9, 8.5), (12.3, 15.0)], []))  # leading / trailing silence left out
        same, _ = P.vosync_speech(self.PLAN, [(3.6, 0.1, 5.5), (12.0, 6.0, 3.5)])  # A2 where vo-sync put it
        self.assertEqual(same, iv)  # no rest / offset added twice

    def test_missing_moved_and_cut(self):
        iv, pr = P.vosync_speech(self.PLAN, [(3.6, 0.1, 5.5)])  # clip 2 gone
        self.assertEqual(pr, ["segment 2 not on A2"])
        iv, pr = P.vosync_speech(self.PLAN, [(3.6, 0.1, 5.5), (30.0, 6.0, 3.5)])  # clip 2 moved by hand
        self.assertEqual(pr, [])
        self.assertEqual([tuple(round(x, 3) for x in i) for i in iv][1], (30.3, 33.0))
        iv, pr = P.vosync_speech(self.PLAN, [(3.6, 0.1, 2.0), (12.0, 6.0, 3.5)])
        self.assertEqual(pr, ["segment 1 voice cut at 00:00:06"])
        self.assertEqual(P.report(iv, 20, CFG, problems=pr)["status"], "BLOCK")

    def test_read_a2_frames_per_rate(self):
        class It:
            def __init__(s, a, lo, d): s.a, s.lo, s.d = a, lo, d
            def GetStart(s): return s.a
            def GetLeftOffset(s): return s.lo
            def GetDuration(s): return s.d

        class TL:
            def __init__(s, fps): s.fps = fps
            def GetSetting(s, k): return s.fps
            def GetStartFrame(s): return 86400
            def GetEndFrame(s): return 86400 + 3000
            def GetItemListInTrack(s, kind, n): return [It(86400 + 2400, 24, 240)]

        for fps, rate in (("23.976", 24000 / 1001), ("25", 25), ("29.97", 30000 / 1001)):
            items, end = P.read_a2(None, TL(fps))
            self.assertAlmostEqual(items[0][0], 2400 / rate)
            self.assertAlmostEqual(end, 3000 / rate)


class LegacyGuard(unittest.TestCase):
    def test_voiced_films_keep_old_timing_and_resume_is_stable(self):
        with tempfile.TemporaryDirectory() as d, patch.object(P, "ROOT", Path(d)), \
                patch("dvr_cowork.duration.WORK", Path(d) / "doc_edit"):
            self.assertEqual(P.version_for("f_en_africa_091299_8"), 1)
            (Path(d) / ".work" / "fa_en_frozen_091299_7_mp3").mkdir(parents=True)
            (Path(d) / ".work" / "fa_en_frozen_091299_7_mp3" / "plan.json").write_text("{}")
            self.assertEqual(P.version_for("fa_en_frozen_091299_7"), 0)  # A2 already placed: reviewed, untouched
            self.assertEqual(P.version_for("fa_en_frozen_091299_7", "1"), 1)  # only the user's explicit META
            from dvr_cowork import duration
            duration.record("f_en_africa_091299_8", pacing_version=1)
            (Path(d) / ".work" / "f_en_africa_091299_8_mp3").mkdir()
            (Path(d) / ".work" / "f_en_africa_091299_8_mp3" / "plan.json").write_text("{}")
            self.assertEqual(P.version_for("f_en_africa_091299_8"), 1)  # recorded at its first build: kept on resume


INTRO = """=== META
slug: P
title: P
target: 2-3
pacing: {v}
=== BIBLE
| male female young | metaphor |
=== SP_HEAD
h
=== SP_TAIL
t
=== VP_HEAD
v
=== VP_TAIL
w
=== SCENES
@ 0.1 | 00:00 | 01:30 | Intro
need: ALT — any
{vis}{shots}
{lines}
@ 1.1 | 01:30 | 02:00 | Story
need: ALT — any
- 5.0 | W | s0 | water | why |
- 5.0 | W | s1 | water | why |
- 5.0 | W | s2 | water | why |
- 5.0 | W | s3 | water | why |
- 5.0 | W | s4 | water | why |
- 5.0 | W | s5 | water | why |
> {body}. || Lời dẫn thân phim.
"""


class BuildCaps(unittest.TestCase):
    def build(self, v, vis=""):
        words = lambda n: " ".join(f"w{n}x{j}" for j in range(12))  # noqa: E731  12 words = 5.2 s at 150 wpm
        src = INTRO.format(v=v, vis=vis, shots="\n".join(f"- 5.0 | W | a{j} | wind | why {j} |" for j in range(17))
                           + "\n- * | W | a-end | wind | why |",
                           lines="\n".join(f"> {words(n)}. || Lời dẫn {n}. || 1" for n in range(4)), body=words(9))
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "s.src.md").write_text(src, "utf-8")
            r = subprocess.run([sys.executable, str(BUILD), str(Path(d) / "s.src.md"), str(Path(d) / "out"), "--wpm", "150"],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            ts = (Path(d) / "out" / "P_Timestamp_EN_VI.md").read_text("utf-8")
        return re.findall(r"^\[(\d\d:\d\d\.\d)\] w", ts, re.M)[:4], r.stdout

    def test_before_after_intro_gaps(self):
        old, _ = self.build(0)  # every hold weight 1: 68.6 s spare over 4.5 shares = 15.24 s gaps
        new, out = self.build(1)
        self.assertEqual(old, ["00:00.6", "00:21.0", "00:41.4", "01:01.9"])
        self.assertEqual(new, ["00:00.6", "00:09.8", "00:19.0", "00:28.2"])  # gaps capped at the intro's 4 s (user 2026-12-20)
        self.assertIn("REVIEW: intro gap", out)  # the leftover 53 s is one visible rest, not spread thin
        kept, out = self.build(1, "visual_only: the herd crossing tells it\n")
        self.assertEqual(kept, old)  # an approved visual-only scene keeps its weighted rests
        self.assertIn("APPROVED: the herd crossing tells it", out)


if __name__ == "__main__":
    unittest.main()
