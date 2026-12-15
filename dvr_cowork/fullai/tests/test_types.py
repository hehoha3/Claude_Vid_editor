"""Video types v3 (user 2026-11-12): f_ / fa_ / a_ prefix, frozen region, >= 25 min, stories from the runtime."""
from __future__ import annotations

import copy
from pathlib import Path
import tempfile
import unittest

from dvr_cowork import profile as dvr_profile, vtypes
from dvr_cowork.fullai import core, story


def scene(j, phase, seconds, k_story):
    shots = [] if phase == "hook" else [
        {"duration_s": 5, "title": f"Shot {j}/{k}", "characters": ["M", "K"], "action": f"Action {j}/{k}",
         "camera": f"camera {k}", "direction": "left to right", "start_state": f"ledge {j}-{k}",
         "end_state": f"ledge {j}-{k + 1}", "beats": [f"Leap {j}/{k}/a", f"Sprint {j}/{k}/b"],
         "hook_role": "none", "intensity": min(k, 5)} for k in range(seconds // 5)]
    voice = [{"en": " ".join([f"line{j}_{i}"] * 32), "vi": f"Lời dẫn thử {j} phần {i}, chỉ để kiểm tra thời gian."}
             for i in range(seconds // 15)]
    sc = {"id": f"S{j}", "title": f"Scene {j}", "phase": phase, "change": f"Change {j}", "voice": voice, "story": k_story}
    if shots:
        sc["shots"] = shots
    return sc


def two_story_source():
    """25 min: 90 s hook, story 1 (30 s setup + 11 x 60 + 60 ending), story 2 (60 setup + 9 x 60 + 60 ending)."""
    plan = [("hook", 90, 1), ("setup", 30, 1)] + [("story", 60, 1)] * 11 + [("ending", 60, 1)] \
        + [("setup", 60, 2)] + [("story", 60, 2)] * 9 + [("ending", 60, 2)]
    return {"schema": 2, "title": "Two stories", "target_minutes": 25, "fps": 24, "wpm": 145,
            "premise": "p", "central_question": "q", "payoff": "a",
            "characters": [{"id": "M", "species": "ibex", "count": 1, "terms": ["mother"], "lock": "One adult female",
                            "details": ["leads"]},
                           {"id": "K", "species": "ibex", "count": 1, "terms": ["kid"], "lock": "One small kid",
                            "details": ["follows"]}],
            "environment": "Neutral daylight, white snow.", "geography": "One cliff.",
            "synthetic_disclosure": "AI-generated dramatization.", "count_lock": ["2 ibex"], "zones": ["shelf"],
            "terrain_lock": ["rock"], "light_lock": ["daylight"],
            "scenes": [scene(j, ph, sec, k) for j, (ph, sec, k) in enumerate(plan)]}


class TypeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_prefix_detection_and_pin_resolves_long_intro(self):
        a = self.root / "Chann_3_x" / "a_frozen_121126_1"
        a.mkdir(parents=True)
        info = dvr_profile.detect(a)
        self.assertEqual((info["source"], info["type"], info["profile"], info["region"]), ("name", "full_ai", "full_ai", "frozen"))
        dvr_profile.create(a, "full_ai", minutes=30)
        d, p = dvr_profile.pinned(a)
        intro = p["intro"]  # v2 (user 2026-12-13): 30-75 s from the hook voice, no fixed cut count
        self.assertEqual((d["region_id"], intro["min_s"], intro["max_s"], "preferred_cut_count" in intro, "intro_long" in p),
                         ("frozen", 30, 75, False, False))
        self.assertEqual(dvr_profile.detect(a)["source"], "descriptor")
        f = self.root / "Chann_1_y" / "f_africa_121126_1"
        f.mkdir(parents=True)
        self.assertEqual(dvr_profile.detect(f)["type"], "footage")
        self.assertEqual(dvr_profile.context(f, "edit")["ai_max"], 0.0)
        with self.assertRaisesRegex(core.Stop, "is a footage film"):
            dvr_profile.create(f, "full_ai", minutes=30)

    def test_two_story_film_compiles_and_counts_are_checked(self):
        p = dvr_profile.for_runtime(dvr_profile.load("full_ai", 1), 25)  # a v1 pin keeps 90 s ± 20 % (no min_s / max_s)
        plan = story.compile_story(two_story_source(), None, p)
        self.assertTrue(25 * 60 * 24 < plan["runtime_f"] <= 25 * 60 * 24 + 9 * 24)  # off a :00 end
        self.assertEqual(plan["slots"][0]["end_f"], 90 * 24)
        self.assertEqual(sorted({sc["story"] for sc in plan["scenes"]}), [1, 2])
        self.assertIn("## Story 2 · ", story.documents(plan)["screenplay.md"])
        one = two_story_source()
        for sc in one["scenes"]:
            sc["story"] = 1
        one["scenes"][14]["phase"] = "story"  # story 2's setup becomes a story scene of story 1
        one["scenes"][13]["phase"] = "story"  # ... and story 1's ending a plain scene
        with self.assertRaisesRegex(core.Stop, "1 stories in 25 min"):
            story.compile_story(copy.deepcopy(one), None, p)
        one["stories_reason"] = "user asked for one long story"
        story.compile_story(one, None, p)
        bad = two_story_source()
        bad["scenes"][15]["phase"] = "setup"  # a setup inside story 2, not its first scene
        with self.assertRaisesRegex(core.Stop, "setup only as scene 2"):
            story.compile_story(bad, None, p)

    def test_v2_hook_length_from_its_voice_30_to_75(self):
        p = dvr_profile.for_runtime(dvr_profile.load("full_ai", 2), 25)
        for want_s, blocks in ((31, [26.5]), (50, [9] * 5), (75, [12.3] * 6), (76, [12.5] * 6)):
            src = two_story_source()
            src["scenes"].insert(-1, scene(99, "story", 60, 2))  # one more story-2 minute: a 30 s hook still makes 25 min
            hook = src["scenes"][0]
            hook["voice"] = [dict(hook["voice"][0], en=f"hook line {i}") for i in range(len(blocks))]
            ds = list(blocks) + [len(v["en"].split()) * 60 / src["wpm"] for sc in src["scenes"][1:] for v in sc["voice"]]
            if want_s > 75:
                with self.assertRaisesRegex(core.Stop, r"hook voice needs 76\.00s; the intro is 30–75s"):
                    story.compile_story(src, ds, p)
                continue
            plan = story.compile_story(src, ds, p)
            self.assertEqual(plan["slots"][0]["end_f"], want_s * 24, want_s)
            self.assertEqual(plan["scenes"][1]["start_f"], want_s * 24)  # story 1 starts right after the hook + black
            self.assertEqual(plan["scenes"][1]["end_f"], (want_s + 30) * 24)
            self.assertIn("cuts along Story 1", story.documents(plan)["visual_plan.md"])

    def test_v2_hook_cuts_story1_arc_and_motif_cap(self):
        from dvr_cowork.fullai import pipeline
        self.assertTrue(vtypes.intro_mix([1] * 18 + [2] * 2)["ok"])
        self.assertFalse(vtypes.intro_mix([1] * 17 + [2] * 3)["ok"])
        video = self.root / "a_frozen_131226_1"; core.prod(video).mkdir(parents=True)
        roles = ["threat", "vulnerability", "pursuit", "obstacle", "unanswered"]
        def run(n1):
            body = [{"prompt_id": i, "phase": "story", "scene": "A", "characters": ["M"], "hook_role": roles[i % 5],
                     "intensity": 3, "spoiler": False} for i in range(1, n1 + 1)]
            body += [{"prompt_id": 100 + i, "phase": "story", "scene": "B", "characters": ["M"] if i < 3 else ["L"],
                      "hook_role": "threat", "intensity": 5, "spoiler": False} for i in range(6)]  # 3 ibex, 3 leopard
            plan = {"fps": 24, "slots": [{"id": "HOOK", "phase": "hook", "prompt_id": None, "start_f": 0, "end_f": 70 * 24}] + body,
                    "scenes": [{"id": "A", "story": 1}, {"id": "B", "story": 2}],
                    "source": {"characters": [{"id": "M", "species": "ibex"}, {"id": "L", "species": "leopard"}]}}
            media = {str(s["prompt_id"]): {"duration": 10, "fps": 24, "sha256": "x"} for s in body}
            qc = {"shots": {k: {"notes": "n", "hook_start_s": 0} for k in media}}
            intro = {"cut_min_s": 2, "cut_max_s": 4, "min_s": 45, "max_s": 90}
            return pipeline._hook_cuts(video, plan, media, qc, body, intro)
        out = run(20)
        cuts = core.read_json(core.prod(video) / "hook.json")["cuts"]
        self.assertEqual((out["cuts"], out["mix"]), (22, "Story 1: 20/22, Other: 2/22 (need >= 20)"))
        self.assertEqual(sum(c["end_f"] - c["start_f"] for c in cuts), 70 * 24 - pipeline.intro_gap_f({"fps": 24}))
        self.assertEqual(cuts[0]["source_prompt"], 5)  # opener as before: Story 1's first threat
        self.assertEqual(cuts[-1]["role"], "unanswered")  # the question lands last
        s1 = [c["source_prompt"] for c in cuts if c["story"] == 1][1:]
        self.assertEqual(s1, sorted(s1, key=lambda i: (i % 5 == 4, i)))  # Story 1's own order after the opener
        other = [c for c in cuts if c["story"] != 1]
        self.assertTrue(all(c["source_prompt"] < 103 and c["review"] for c in other))  # ibex motifs only, flagged
        with self.assertRaisesRegex(core.Stop, "THIẾU Story 1: 5 usable"):
            run(5)  # never filled from Story 2+

    def test_region_alias_and_story_math(self):
        self.assertEqual(story.region_locks("himalaya"), story.region_locks("frozen"))
        self.assertEqual(vtypes.stories(30, exact=True)["options"][1]["story_min"], [9.5, 6.5, 6.5, 6.5])
        self.assertEqual(vtypes.check_dir("himalaya").parts[-2:], ("_frozen", "_check"))


if __name__ == "__main__":
    unittest.main()
