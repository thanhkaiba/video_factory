"""Tập 4, 2026-12-09: every pause or restart redrew scene 107's rejected second angle (and used it), gave each rejected
clip a fresh pair of tries, and an error lost the owner's clip flags held only in memory."""
import inspect
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import jobs, sets


class AltRejected(unittest.TestCase):
    def test_a_rejected_second_angle_is_not_drawn_again(self):
        sc = {"alt_prompt": "Close on Thảo's face, 32-year-old."}
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(jobs, "project_dir", lambda vid: Path(d)), \
             mock.patch.object(jobs, "scene_files", lambda vid, i: (Path(d) / "a.wav", Path(d) / "a.png")), \
             mock.patch.object(jobs, "media_duration", lambda f: 30.0):
            (Path(d) / "a.wav").write_bytes(b"x")
            (Path(d) / "images").mkdir()
            self.assertEqual(jobs.alt_scenes(1, [sc]), [0])
            sc["alt_rejected"] = jobs._alt_key(sc)
            self.assertEqual(jobs.alt_scenes(1, [sc]), [])
            sc["alt_prompt"] = "Close on Bà Mận, 70-year-old."   # new words: drawn again
            self.assertEqual(jobs.alt_scenes(1, [sc]), [0])

    def test_the_drawing_loop_reports_a_kept_faulty_picture(self):
        self.assertIn("kept=None", str(inspect.signature(jobs.draw_pipelined)))
        src = inspect.getsource(jobs._run_pipeline)
        self.assertIn("kept=failed.add", src)
        self.assertIn('scenes[i]["alt_rejected"] = _alt_key(scenes[i])', src)


class ClipTriesAndFlags(unittest.TestCase):
    def test_try_count_survives_a_restart(self):
        src = inspect.getsource(jobs._run_pipeline)
        self.assertIn('min(1, int(scenes[i].get("clip_tries") or 0))', src)
        self.assertIn('scenes[i]["clip_tries"] = 1', src)

    def test_flags_are_kept_on_disk_and_read_back(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(jobs, "project_dir", lambda vid: Path(d)):
            jobs._clips_open.add(99)
            try:
                self.assertTrue(jobs.flag_clip(99, 31, "jumps to a close-up"))
                self.assertEqual(json.loads((Path(d) / "clip_flags.json").read_text(encoding="utf-8")), {"31": "jumps to a close-up"})
                jobs._clip_flags.pop(99, None)   # the job died: memory is gone
                self.assertEqual(jobs._load_flags(99), {31: "jumps to a close-up"})
                self.assertTrue(jobs.flag_clip(99, 31, "", off=True))
                self.assertFalse((Path(d) / "clip_flags.json").exists())
            finally:
                jobs._clips_open.discard(99)
                jobs._clip_flags.pop(99, None)

    def test_time_left_is_measured_on_the_machine(self):
        self.assertIn("Đo trên máy:", inspect.getsource(jobs._run_pipeline))


class DirectorClipRules(unittest.TestCase):
    def test_motion_clips_framed_tight_and_ground_objects_stay_still(self):
        self.assertIn("with a closed background", sets.SHOT_RULES)
        self.assertIn("A thing lying on the ground", sets.SHOT_RULES)
        self.assertIn("stays exactly where it lies", sets.SHOT_RULES)

    def test_every_scene_a_short_clip_with_a_still_camera_and_conversation_cutting(self):
        # the owner's choice 2026-12-10 (Hiên Nhà 199x): no stills, one small action, camera still, cut a conversation
        self.assertIn("EVERY scene is a short moving clip", sets.SHOT_RULES)
        self.assertIn("The camera stands STILL", sets.SHOT_RULES)
        self.assertIn("CUTTING A CONVERSATION", sets.SHOT_RULES)
        self.assertEqual(sets.SETS_SCHEMA["properties"]["shots"]["items"]["properties"]["clip"]["enum"], ["lipsync", "motion"])
        self.assertIn("one outfit", sets.VARIANT_RULES.lower())
        self.assertIn("l) the light is the story's hour", sets.SCENE_RULES)


class ShotProblems(unittest.TestCase):
    def test_shot_reverse_shot_is_not_a_repeat(self):
        from app.pipeline import script

        sc = lambda shot, cast, place="yard": {"shot": shot, "cast": cast, "place": place, "image_prompt": "x"}   # noqa: E731
        scenes = [sc("wide", ["A", "B"]), sc("medium", ["A", "B"]), sc("close", ["A"], ""), sc("close", ["B"], ""),
                  sc("medium", ["A", "B"]), sc("close", ["A"], ""), sc("close", ["A"], "")]
        got = script.shot_problems(scenes)
        self.assertNotIn(3, got)   # close on A, then close on B
        self.assertNotIn(4, got)   # back to the two-shot in the same conversation
        self.assertIn(6, got)      # the same person in the same framing twice

    def test_back_in_a_place_from_the_same_position_is_still_flagged(self):
        from app.pipeline import script

        sc = lambda shot, place: {"shot": shot, "cast": ["A"], "place": place, "image_prompt": "x"}   # noqa: E731
        got = script.shot_problems([sc("wide", "yard"), sc("medium", "kitchen"), sc("wide", "yard")])
        self.assertIn(2, got)


class CutsByDefault(unittest.TestCase):
    def test_new_channels_cut_straight(self):
        from app import db

        self.assertEqual(db.CHANNEL_DEFAULTS["transition"], "cut")


if __name__ == "__main__":
    unittest.main()
