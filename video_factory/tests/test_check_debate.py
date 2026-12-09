"""A rejected picture gets an advocate; the reviewer must hold its rejection by what it sees, or withdraw it and learn.
The owner, Tập 4 (2026-12-08): the check threw out good pictures for gutters, glass windows and roof tiles of its own
idea of 1990s Vietnam - "a reviewer who drops a picture must argue back or learn"."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import config, learn
from app.pipeline import script

SCENE = {"image_prompt": "Thảo at the veranda of a low tiled house", "narration": "Thảo đứng ở hiên.", "channel": 9}
CHECK = {"seen": "a woman at a house with a gutter", "story_wrong": False, "anatomy_broken": False, "wrong_period": True,
         "writing": False, "sides_wrong": False, "people_wrong": False, "small_flaws": "", "problem": "remove the gutter", "score": 4}


class Debate(unittest.TestCase):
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

    def test_a_rejection_argued_down_keeps_the_picture_and_is_learned(self):
        got, calls = self.run_check(CHECK, {"concede": False, "rebuttal": "Gutters existed on 1990s village houses."},
                                    {"uphold": False, "reason": "", "lesson": "gutters on 1990s village houses are right"})
        self.assertTrue(got[0])
        self.assertEqual(calls, 3)
        self.assertEqual(learn.lessons(9), ["gutters on 1990s village houses are right"])
        # and told to the later checks
        with mock.patch.object(script, "_ask", side_effect=[{**CHECK, "wrong_period": False}]) as ask:
            script._check_image_scored(Path("x.png"), {**SCENE, "lessons": learn.lessons(9)}, "", [])
        self.assertIn("gutters on 1990s village houses are right", ask.call_args[0][1])

    def test_a_held_rejection_stands(self):
        got, _ = self.run_check(CHECK, {"concede": False, "rebuttal": "It is fine."},
                                {"uphold": True, "reason": "a metal gutter the brief does not have", "lesson": ""})
        self.assertFalse(got[0])
        self.assertEqual(learn.lessons(9), [])

    def test_a_conceded_rejection_stands(self):
        got, calls = self.run_check(CHECK, {"concede": True, "rebuttal": ""})
        self.assertFalse(got[0])
        self.assertEqual(calls, 2)

    def test_the_advocate_sees_the_character_pictures(self):
        # Tập 4: Bà Nhung's picture shows white hair under her scarf; her words said none, every scene of her was rejected
        face = self.d / "ba_nhung.jpg"
        face.write_bytes(b"x")
        people = {**CHECK, "wrong_period": False, "people_wrong": True, "face_wrong": False, "problem": "hide her white hair"}
        with mock.patch.object(script, "_ask", side_effect=[people, {"concede": False, "rebuttal": "as her picture"},
                                                            {"uphold": False, "reason": "", "lesson": "follow the character pictures"}]) as ask:
            got = script._check_image_scored(Path("x.png"), {**SCENE, "people": "Bà Nhung: white hair wound inside",
                                                             "faces": [("Bà Nhung", str(face))]}, "", [])
        self.assertTrue(got[0])
        self.assertIn(face, ask.call_args_list[1].kwargs["images"])
        self.assertIn("character pictures", ask.call_args_list[1].args[0])

    def test_space_and_logic_are_hard_faults_and_the_moment_around_is_told(self):
        # the owner, Tập 4: "review space, the story's context, the logic of people and things - not a grey bun"
        bad = {**CHECK, "wrong_period": False, "logic_wrong": True, "problem": "put the carrying pole on her shoulder"}
        with mock.patch.object(script, "_ask", side_effect=[bad, {"concede": True, "rebuttal": ""}]) as ask:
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
