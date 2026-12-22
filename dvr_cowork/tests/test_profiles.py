"""Profile routing (user 2026-12-15: two types, f_ footage and fa_ footage+AI; full-AI removed)."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from dvr_cowork import profile as dvr_profile, vtypes
from dvr_cowork.core import Stop
from dvr_cowork.videokey import day_project


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_prefix_detection_and_context(self):
        f = self.root / "Chann_1_y" / "f_africa_121126_1"; f.mkdir(parents=True)
        info = dvr_profile.detect(f)
        self.assertEqual((info["source"], info["type"], info["profile"], info["region"], info["channel"]),
                         ("name", "footage", "footage", "africa", "Chann_1"))
        pack = dvr_profile.context(f, "edit")
        self.assertEqual((pack["ai_max"], pack["refs"]), (0.0, [".claude/skills/doc-edit/SKILL.md"]))
        self.assertLess(len(json.dumps(pack)), 600)
        fa = self.root / "Chann_1_y" / "fa_en_frozen_121126_2"; fa.mkdir(parents=True)
        self.assertEqual(dvr_profile.context(fa, "author")["ai_max"], 0.20)
        self.assertEqual((info["style"], pack["gens"]), (1, []))
        # source x style (user 2026-12-16): the digit picks the craft file and what each generator does
        for name, craft, on in (("f2_en_africa_161226_3", "docs-craft", []), ("fa1_en_africa_161226_4", "storycraft", ["seedance", "muse"]),
                                ("fa2_en_africa_161226_5", "docs-craft", ["seedance", "muse"])):
            v = self.root / "Chann_1_y" / name; v.mkdir(parents=True)
            c = dvr_profile.context(v, "author")
            self.assertTrue(craft in c["craft"] and c["gens"] == on, c)

    def test_full_ai_folder_is_no_type(self):
        a = self.root / "Chann_3_x" / "a_frozen_121126_1"; a.mkdir(parents=True)
        info = dvr_profile.detect(a)
        self.assertIsNone(info["type"])
        self.assertIn("footage / footage+AI", info["ask"])
        self.assertNotIn("full", info["ask"].lower())
        with self.assertRaisesRegex(Stop, "footage"):
            dvr_profile.context(a, "edit")
        self.assertNotIn("full_ai", dvr_profile.known())

    def test_aliases_versions_and_disabled_ocean(self):
        self.assertEqual(dvr_profile.load("footage_ai_long")["engine_id"], "footage_long")
        self.assertEqual(dvr_profile.load("footage+AI")["profile_id"], "footage_ai")
        with self.assertRaisesRegex(Stop, "disabled"): dvr_profile.load("ocean")
        with self.assertRaisesRegex(Stop, "Unknown profile"): dvr_profile.load("full AI ocean")

    def test_legacy_detection(self):
        l = self.root / "Chann_1_a" / "africa_1"; (l / "audios").mkdir(parents=True)
        (l / "audios/X_Timestamp_EN_VI.md").write_text("x")
        self.assertEqual(dvr_profile.detect(l)["profile"], "footage_ai_long")
        self.assertEqual(dvr_profile.detect(l / "audios")["video"], str(l.resolve()))
        e = self.root / "Chann_1_a" / "vid_empty"; e.mkdir()
        self.assertIsNone(dvr_profile.detect(e)["profile"])  # never guessed

    def test_day_project_from_folder_name(self):
        self.assertEqual(day_project("himalaya_051126_1"), "vid_051126")
        self.assertEqual(day_project("africa_051126"), "vid_051126")
        self.assertEqual(day_project("vid_021126_1"), "vid_021126_1")
        self.assertEqual(day_project("my film"), "my film")

    def test_region_alias_and_story_math(self):
        self.assertEqual(vtypes.stories(30, exact=True)["body_min"], 28.7)  # story count free (user 2026-12-20)
        self.assertEqual(vtypes.check_dir("himalaya").parts[-2:], ("_frozen", "_check"))


if __name__ == "__main__":
    unittest.main()
