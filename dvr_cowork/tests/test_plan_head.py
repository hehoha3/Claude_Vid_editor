import json
import tempfile
import unittest
from pathlib import Path

from dvr_cowork.jobs import plan_head


class PlanHead(unittest.TestCase):
    def test_header_without_slots(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "plan.json"
            p.write_text(json.dumps({"video": "v", "video_dir": "D:/Chann_2_x/v", "region": "africa", "end": 1.5,
                                     "intro": 90.0, "slots": [{"n": i} for i in range(5000)]}, indent=1), "utf-8")
            self.assertEqual(plan_head(p), {"video": "v", "video_dir": "D:/Chann_2_x/v", "region": "africa",
                                            "end": 1.5, "intro": 90.0})

    def test_slots_first_or_missing_falls_back(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "plan.json"
            p.write_text(json.dumps({"slots": [], "intro": 94.0}), "utf-8")
            self.assertEqual(plan_head(p), {"intro": 94.0})
            p.write_text(json.dumps({"video_dir": "D:/x"}), "utf-8")
            self.assertEqual(plan_head(p), {"video_dir": "D:/x"})
            self.assertEqual(plan_head(Path(d) / "none.json"), {})


if __name__ == "__main__":
    unittest.main()
