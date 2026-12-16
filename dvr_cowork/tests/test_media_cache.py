"""media_cache: a staged copy is read instead of the NAS file, but every comparison still sees the NAS path."""
import os, tempfile, unittest
from pathlib import Path

from dvr_cowork import media_cache as mc
from dvr_cowork.resolve_ops import _norm


class MediaCache(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        self.nas, root = t / "nas", t / "cache"
        (self.nas / "bear").mkdir(parents=True)
        self.src = self.nas / "bear" / "walk.mp4"
        self.src.write_bytes(os.urandom(3000))
        drive = self.src.drive  # the temp folder's drive plays the NAS
        self.cfg, mc.cfg = mc.cfg, lambda: {"root": str(root), "nas": [drive], "quota_gb": 1, "reserve_free_gb": 0, "readers": 2}
        self.env = os.environ.get("DVR_JOBS_DB")
        os.environ["DVR_JOBS_DB"] = str(t / "jobs.sqlite3")
        self.plan, mc.plan_paths = mc.plan_paths, lambda video: [str(self.src)]

    def tearDown(self):
        mc.cfg, mc.plan_paths = self.cfg, self.plan
        os.environ.pop("DVR_JOBS_DB") if self.env is None else os.environ.update(DVR_JOBS_DB=self.env)

    def test_stage_then_read_local_compare_as_nas(self):
        self.assertIsNone(mc.local(str(self.src)))
        mc.stage("v1")  # dry run copies nothing
        self.assertIsNone(mc.local(str(self.src)))
        mc.stage("v1", apply=True, verify=True)
        copy = mc.local(str(self.src))
        self.assertTrue(copy and Path(copy).read_bytes() == self.src.read_bytes())
        self.assertFalse(list(Path(copy).parent.glob("*.part")))  # atomic: no partial file left
        self.assertEqual(mc.source(copy), str(self.src))
        self.assertEqual(_norm(copy), _norm(str(self.src)))  # plans, ledgers, anti-repeat see the NAS file
        self.assertTrue(self.src.exists())  # never moved
        mc.stage("v1", apply=True)  # resume: already there, nothing copied again
        with mc.db() as c:
            self.assertEqual(c.execute("select count(*) from media_cache").fetchone()[0], 1)
            self.assertEqual(c.execute("select video from media_pins").fetchall(), [("v1",)])

    def test_quota_refuses_before_copying(self):
        mc.cfg = lambda: {"root": str(self.nas.parent / "cache"), "nas": [self.src.drive], "quota_gb": 0,
                          "reserve_free_gb": 0, "readers": 1}
        with self.assertRaises(SystemExit):
            mc.stage("v1", apply=True)
        self.assertIsNone(mc.local(str(self.src)))

    def test_other_paths_untouched(self):
        self.assertEqual(mc.source(r"Q:\x\y.mp4"), r"Q:\x\y.mp4")


if __name__ == "__main__":
    unittest.main()
