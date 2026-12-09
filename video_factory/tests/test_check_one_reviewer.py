"""One reviewer checks a picture; a rejected picture is rejected (the owner, 2026-12-09: no advocate, no debate). The
lessons the debate saved on Tập 4 (gutters, glass windows of 1990s village houses) are still told to the check."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import config, learn
from app.pipeline import script

SCENE = {"image_prompt": "Thảo at the veranda of a low tiled house", "narration": "Thảo đứng ở hiên.", "channel": 9}
CHECK = {"seen": "a woman at a house with a gutter", "story_wrong": False, "anatomy_broken": False, "wrong_period": True,
         "writing": False, "sides_wrong": False, "people_wrong": False, "small_flaws": "", "problem": "remove the gutter", "score": 4}


class OneReviewer(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.p = mock.patch.object(config, "DATA", self.d)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def run_check(self, *answers, scene=SCENE):
        with mock.patch.object(script, "_ask", side_effect=list(answers)) as ask:
            got = script._check_image_scored(Path("x.png"), dict(scene), "Wrong for this period: motorbike\n", [])
        return got, ask.call_count

    def test_a_rejection_is_one_call_and_stands(self):
        # the owner, 2026-12-09: one reviewer - no advocate, no answer to it
        got, calls = self.run_check(CHECK)
        self.assertFalse(got[0])
        self.assertEqual(got[1], "remove the gutter")
        self.assertEqual(calls, 1)
        self.assertEqual(learn.lessons(9), [])

    def test_no_advocate_left(self):
        for name in ("_debate", "ADVOCATE_SCHEMA", "REPLY_SCHEMA"):
            self.assertFalse(hasattr(script, name), name)

    def test_lessons_saved_earlier_are_still_told_to_the_check(self):
        learn.add_lesson(9, "gutters on 1990s village houses are right")
        with mock.patch.object(script, "_ask", side_effect=[{**CHECK, "wrong_period": False}]) as ask:
            got = script._check_image_scored(Path("x.png"), {**SCENE, "lessons": learn.lessons(9)}, "", [])
        self.assertTrue(got[0])
        self.assertIn("gutters on 1990s village houses are right", ask.call_args[0][1])

    def test_a_passed_picture_is_one_call(self):
        got, calls = self.run_check({**CHECK, "wrong_period": False})
        self.assertTrue(got[0])
        self.assertEqual(calls, 1)

    def test_space_and_logic_are_hard_faults_and_the_moment_around_is_told(self):
        # the owner, Tập 4: "review space, the story's context, the logic of people and things - not a grey bun"
        bad = {**CHECK, "wrong_period": False, "logic_wrong": True, "problem": "put the carrying pole on her shoulder"}
        with mock.patch.object(script, "_ask", side_effect=[bad]) as ask:
            got = script._check_image_scored(Path("x.png"), {**SCENE, "before": "Thảo gánh nước về.", "after": "Bà ngồi xuống."}, "", [])
        self.assertFalse(got[0])
        first = ask.call_args_list[0]
        self.assertIn("space_wrong", first.args[0])
        self.assertIn("NOT people_wrong: how their hair, headscarf", first.args[0])
        self.assertIn("The narration just before (the story's moment): Thảo gánh nước về.", first.args[1])
        self.assertIn("space_wrong", script.CHECK_SCHEMA["required"])

    def test_the_check_is_told_the_scenes_around_it(self):
        from app import jobs

        sb = {"scenes": [{"narration": "một", "image_prompt": "a"}, {"narration": "hai", "image_prompt": "b"},
                         {"narration": "ba", "image_prompt": "c"}]}
        with mock.patch.object(jobs.sets, "blocking_words", return_value=""), mock.patch.object(jobs, "people_words", return_value=""), \
                mock.patch.object(jobs, "faces_seen", return_value=[]), mock.patch.object(jobs.sets, "words", side_effect=lambda sc: sc["image_prompt"]):
            got = jobs._seen_as(sb, sb["scenes"][1])
        self.assertEqual((got["before"], got["after"]), ("một", "ba"))

    def test_a_broken_body_is_not_argued(self):
        got, calls = self.run_check({**CHECK, "wrong_period": False, "anatomy_broken": True, "problem": "a third arm"})
        self.assertFalse(got[0])
        self.assertEqual(calls, 1)


if __name__ == "__main__":
    unittest.main()
