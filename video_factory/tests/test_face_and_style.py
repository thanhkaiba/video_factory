"""Tập 4 scene 6 (the owner, 2026-12-07): Thảo drawn young, round and smiling in a softer painted style. A close view
had only her face to go by, and the picture check never saw her character picture."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import jobs
from app.pipeline import script


def scene(facing_thao="front"):
    return {"cast": ["Thảo", "Huệ"], "layout": [{"who": "Thảo", "x": .4, "feet": .9, "size": .6, "facing": facing_thao},
                                                {"who": "Huệ", "x": .85, "feet": 1.2, "size": .9, "facing": "back"}]}


class FacesSeen(unittest.TestCase):
    def test_only_the_faces_turned_to_the_viewer(self):
        sb = {"_faces": {"Thảo": "thao.jpg", "Huệ": "hue.jpg"}}
        self.assertEqual(jobs.faces_seen(sb, scene()), [("Thảo", "thao.jpg")])
        self.assertEqual(jobs.faces_seen(sb, scene("back")), [])

    def test_a_look_for_another_moment_uses_that_picture(self):
        sb = {"_faces": {"Huệ (ngày cưới)": "hue_wed.jpg"}}
        sc = {"layout": [{"who": "Huệ", "x": .5, "feet": .9, "size": .6, "facing": "front"}], "cast_as": {"Huệ": "Huệ (ngày cưới)"}}
        self.assertEqual(jobs.faces_seen(sb, sc), [("Huệ (ngày cưới)", "hue_wed.jpg")])


class FaceCheck(unittest.TestCase):
    def check(self, answer, faces):
        asked = {}

        def ask(system, user, schema, max_tokens=0, images=()):
            asked.update(user=user, schema=schema, images=list(images))
            return {"seen": "", "story_wrong": False, "anatomy_broken": False, "wrong_period": False, "writing": False,
                    "sides_wrong": False, "people_wrong": False, "small_flaws": "", "problem": "", "score": 8, **answer}

        with mock.patch.object(script, "_ask", side_effect=ask):
            got = script._check_image_scored(Path("pic.png"), {"image_prompt": "x", "narration": "y", "faces": faces}, "", [])
        return got, asked

    def test_the_face_picture_is_shown_and_a_wrong_face_fails(self):
        with tempfile.TemporaryDirectory() as d:
            face = Path(d) / "thao.jpg"
            face.write_bytes(b"x")
            (ok, problem, _), asked = self.check({"face_wrong": True, "problem": "draw Thảo's own face"}, [("Thảo", str(face))])
            self.assertFalse(ok)
            self.assertIn(face, asked["images"])
            self.assertIn("face_wrong", asked["schema"]["required"])
            self.assertIn("Thảo", asked["user"])

    def test_without_faces_the_check_is_as_before(self):
        (ok, _, _), asked = self.check({}, [])
        self.assertTrue(ok)
        self.assertIs(asked["schema"], script.CHECK_SCHEMA)


if __name__ == "__main__":
    unittest.main()
