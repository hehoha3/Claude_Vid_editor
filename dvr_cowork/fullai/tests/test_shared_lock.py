"""Two sessions, two timelines (audit 2026-12-11): one Resolve lock per process tree, and no write can land on a
timeline other than the one the run names."""
import os, subprocess, sys, tempfile, unittest
from pathlib import Path

from dvr_cowork import jobs
from dvr_cowork.resolve_ops import OpsError, TIMELINE_ENV, append, place_exact
from dvr_cowork.fullai.tests.fake_resolve import Clip, Project, Timeline

ROOT = Path(__file__).resolve().parents[3]
HOLD = "from dvr_cowork import jobs; import os, sys; jobs.resolve_lock(); print(os.getpid(), flush=True); sys.stdin.read()"
TAKE = "from dvr_cowork import jobs; jobs.resolve_lock(); print('took')"


class TwoSessions(unittest.TestCase):
    def setUp(self):
        self.env = {k: v for k, v in os.environ.items() if k != jobs.OWNER}
        self.env["DVR_JOBS_DB"] = str(Path(tempfile.mkdtemp()) / "jobs.sqlite3")  # never the real lock

    def test_second_session_waits_then_stops_untouched(self):
        a = subprocess.Popen([sys.executable, "-c", HOLD], cwd=ROOT, env=self.env, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True)
        try:
            pid = a.stdout.readline().strip()  # the interpreter's pid (the venv launcher is its parent)
            self.assertTrue(pid.isdigit())
            b = subprocess.run([sys.executable, "-c", TAKE], cwd=ROOT, env=self.env | {"DVR_LOCK_WAIT": "1"},
                               capture_output=True, text=True)
            self.assertNotEqual(b.returncode, 0)
            self.assertIn("Resolve is busy", b.stderr)
            child = self.env | {"DVR_LOCK_WAIT": "0", jobs.OWNER: pid}  # a's own child: inside a's transaction
            self.assertEqual(subprocess.run([sys.executable, "-c", TAKE], cwd=ROOT, env=child).returncode, 0)
        finally:
            a.stdin.close(); a.wait(10)
        b = subprocess.run([sys.executable, "-c", TAKE], cwd=ROOT, env=self.env | {"DVR_LOCK_WAIT": "0"},
                           capture_output=True, text=True)
        self.assertEqual(b.stdout.strip(), "took", b.stderr)  # the OS freed it when a ended: no stale lock


class TimelineGuard(unittest.TestCase):
    def setUp(self):
        self.p = Project("vid_111226")
        self.a, self.b = Timeline(self.p, "chann1_vid1"), Timeline(self.p, "chann2_vid1")
        self.p.timelines += [self.a, self.b]
        self.clip = Clip("D:/x/clip30.mp4")  # 30 fps on a 24 fps timeline: conform rounding
        os.environ.pop(TIMELINE_ENV, None)

    def info(self, rec):
        return {"mediaPoolItem": self.clip, "startFrame": 0, "endFrame": 30, "mediaType": 1, "trackIndex": 1, "recordFrame": rec}

    def test_write_refused_when_another_timeline_is_current(self):
        self.p.current = self.b  # the user / MCP / another session switched timeline mid-run
        with self.assertRaises(OpsError):
            append(self.p, self.a, [self.info(86400)])
        with self.assertRaises(OpsError):
            place_exact(self.p, self.a, [(self.clip, 1, 1, 86400, 24, 0.0)], 24.0)
        self.assertEqual(self.a.items, {})
        self.assertEqual(self.b.items, {})

    def test_video_identity(self):
        self.p.current = self.a
        os.environ[TIMELINE_ENV] = "chann2_vid1"  # the run belongs to another video
        try:
            with self.assertRaises(OpsError):
                append(self.p, self.a, [self.info(86400)])
        finally:
            os.environ.pop(TIMELINE_ENV)
        self.assertEqual(self.a.items, {})

    def test_batched_exact_length_and_order(self):
        self.p.current = self.a
        reqs = [(self.clip, 1, 1, 86400 + 100 * k, n, 0.5) for k, n in enumerate((24, 37, 49, 61, 13))]
        got = place_exact(self.p, self.a, reqs, 24.0, chunk=2)
        self.assertEqual([g.GetEnd() - g.GetStart() for g in got], [24, 37, 49, 61, 13])
        self.assertEqual([g.GetStart() for g in got], [r[3] for r in reqs])
        self.assertEqual(len(self.a.items[("video", 1)]), 5)  # wrong lengths were replaced, never duplicated
        self.assertEqual(self.b.items, {})

    def test_short_result_reconciled_not_retried(self):
        self.p.current = self.a
        real = self.p.mp.AppendToTimeline
        self.p.mp.AppendToTimeline = lambda ops: real(ops[:1]) and []  # placed 1 of 2, answered nothing
        got = append(self.p, self.a, [self.info(86400), self.info(86500)])
        self.assertIsNotNone(got[0])
        self.assertIsNone(got[1])
        self.assertEqual(len(self.a.items[("video", 1)]), 1)


class FramesBreaker(unittest.TestCase):
    def test_first_failed_still_stops_the_run(self):
        from unittest import mock
        from dvr_cowork.resolve_ops import export_frames
        tl, at = mock.MagicMock(), {}
        tl.GetName.return_value, tl.GetSetting.return_value, tl.GetStartFrame.return_value = "chann1_vid1", "24", 86400
        tl.SetCurrentTimecode.side_effect = lambda tc: at.update(tc=tc)
        tl.GetCurrentTimecode.side_effect = lambda: at.get("tc")
        p = mock.MagicMock()
        p.GetCurrentTimeline.return_value, p.ExportCurrentFrameAsStill.return_value = tl, False  # NAS stuck: no still
        r = mock.MagicMock()
        r.GetProjectManager.return_value.GetCurrentProject.return_value = p
        res = export_frames(r, {}, ["00:01", "00:02", "00:03"], tempfile.mkdtemp())
        self.assertEqual(p.ExportCurrentFrameAsStill.call_count, 1)  # no request piled on, no Color-page retry
        self.assertFalse(any(x["ok"] for x in res))
        self.assertIn("circuit open", res[2]["skipped"])
        r.OpenPage.assert_not_called()


class SourceFrame(unittest.TestCase):
    def test_top_track_and_retime(self):
        from unittest import mock
        from dvr_cowork.resolve_ops import source_at
        def item(a, b, s0, s1, path):
            it = mock.MagicMock()
            it.GetStart.return_value, it.GetEnd.return_value = a, b
            it.GetSourceStartFrame.return_value, it.GetSourceEndFrame.return_value = s0 * 25, s1 * 25
            it.GetMediaPoolItem.return_value.GetClipProperty.side_effect = {"File Path": path, "FPS": "25"}.get
            return it
        tl = mock.MagicMock()
        tl.GetTrackCount.return_value = 2
        tl.GetItemListInTrack.side_effect = lambda k, n: {1: [item(0, 100, 10.0, 18.0, "v1.mp4")],
                                                          2: [item(50, 74, 2.0, 4.0, "v2.mp4")]}[n]  # 2x retime
        self.assertEqual(source_at(tl, 62), ("v2.mp4", 3.0))  # V2 covers V1
        self.assertEqual(source_at(tl, 25), ("v1.mp4", 12.0))
        self.assertIsNone(source_at(tl, 100))


if __name__ == "__main__":
    unittest.main()
