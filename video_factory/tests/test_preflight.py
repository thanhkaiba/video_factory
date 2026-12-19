"""The words of every picture are read against the story before anything is drawn, and each rejected picture teaches
how to write them. The owner, Tập 4 (2026-12-08): "check and learn at once, so the next runs on a rented GPU do not
draw again and again - 7 $ for nothing"."""
from tests import isolate

isolate.data("vf_preflight_test_")

import unittest  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

from app import cast, jobs, learn, preflight, sets  # noqa: E402
from app.pipeline import script  # noqa: E402

CID = 7


def scenes():
    return [{"narration": "Mùa đông năm 1986, Huệ đi lấy chồng.", "image_prompt": "A courtyard dressed for a wedding.", "shot": "wide"},
            {"narration": "Thảo đong thóc.", "image_prompt": "Hands hold a wooden measure.", "shot": "hands"}]


class Review(unittest.TestCase):
    def setUp(self):
        learn._brief_file(CID).unlink(missing_ok=True)
        cast.save(CID, [{"name": "Huệ", "look": "A 26-year-old Vietnamese woman, tall"}])
        self.ch = {"id": CID, "config": {}}

    def test_a_faulty_brief_is_mended_before_drawing_and_not_read_twice(self):
        sb = {"scenes": scenes(), "setting": "a village, 1986"}
        ans = [{"scene": 1, "ok": False, "problem": "the winter sky is not said",
                "words": "A courtyard dressed for a wedding on a cold misty winter morning, grey sky."},
               {"scene": 2, "ok": True, "problem": "", "words": ""}]
        with mock.patch.object(script, "review_briefs", return_value=ans) as rv:
            got = preflight.review(self.ch, sb, [0, 1], lambda m: None)
            self.assertEqual(rv.call_count, 1)
            self.assertIn("Huệ: A 26-year-old", rv.call_args.args[1])   # the reviewer knows the characters
            self.assertEqual(rv.call_args.args[0][0]["after"], "Thảo đong thóc.")
        self.assertEqual(got["mended"], [(0, "the winter sky is not said")])
        self.assertIn("winter morning", sb["scenes"][0]["image_prompt"])
        self.assertEqual(sb["scenes"][0]["words_before_review"], "A courtyard dressed for a wedding.")
        self.assertEqual(sb["scenes"][1]["image_prompt"], "Hands hold a wooden measure.")
        # read once: the same words and lessons are not paid for again (a restart mid-video)
        with mock.patch.object(script, "review_briefs") as rv:
            self.assertEqual(preflight.review(self.ch, sb, [0, 1], lambda m: None)["read"], 0)
            rv.assert_not_called()
        # a new lesson: read again
        learn.add_brief_lessons(CID, ["State the season's sky in every outdoor picture."])
        with mock.patch.object(script, "review_briefs", return_value=[]) as rv:
            self.assertEqual(preflight.review(self.ch, sb, [0, 1], lambda m: None)["read"], 2)
            self.assertIn("State the season's sky", rv.call_args.args[2])

    def test_a_mend_stays_positive_and_keeps_the_people(self):
        # Tập 4's first review: "with no sun and no blue" written into 30 scenes; scene 90 moved to a kitchen without
        # Bà Nhung and Cường, who stayed placed in the courtyard
        cast.save(CID, [{"name": "Bà Nhung", "look": "a 74-year-old woman"}, {"name": "Cường", "look": "a man of 50"}])
        sb = {"scenes": [{"narration": "n", "image_prompt": "A yard; Bà Nhung sits, Cường frowns.", "shot": "wide"},
                         {"narration": "n", "image_prompt": "A yard at noon.", "shot": "wide"}]}
        ans = [{"scene": 1, "ok": False, "problem": "x", "words": "A dim kitchen; Lâm nods."},
               {"scene": 2, "ok": False, "problem": "winter", "words": "A yard under a low grey overcast sky with no sun and no blue, cold mist."}]
        with mock.patch.object(script, "review_briefs", return_value=ans):
            got = preflight.review(self.ch, sb, [0, 1], lambda m: None)
        self.assertEqual(sb["scenes"][0]["image_prompt"], "A yard; Bà Nhung sits, Cường frowns.")
        self.assertEqual(sb["scenes"][1]["image_prompt"], "A yard under a low grey overcast sky, cold mist.")
        self.assertEqual([i for i, _ in got["mended"]], [1])

    def test_the_words_the_drawing_reads_are_the_ones_mended(self):
        sc = {"image_prompt": "director's words", "staged": {"x": 1}, "staged_prompt": "staged words"}
        sc["staged_for"] = sets.blocking_key(sc)
        self.assertEqual(sets.words(sc), "staged words")
        preflight.set_words(sc, "mended")
        self.assertEqual((sets.words(sc), sc["image_prompt"]), ("mended", "director's words"))

    def test_a_failed_review_draws_as_written(self):
        sb = {"scenes": scenes()}
        with mock.patch.object(script, "review_briefs", side_effect=script.ScriptError("down")):
            got = preflight.review(self.ch, sb, [0, 1], lambda m: None)
        self.assertEqual(got["mended"], [])
        self.assertNotIn("brief_ok", sb["scenes"][0])   # read again next time


class Lessons(unittest.TestCase):
    def setUp(self):
        learn._brief_file(CID).unlink(missing_ok=True)

    def test_rejections_teach_the_writer_and_reach_the_director(self):
        ch = {"id": CID, "config": {}}
        sb = {"scenes": scenes()}
        lr = learn.Learner(ch, sb, lambda m: None)
        lesson = "State the season's sky and light in every outdoor picture of a winter moment."
        with mock.patch.object(script, "learn_brief_faults", return_value=[lesson]) as lb:
            lr._brief_lesson([(0, "a sunny blue sky in a winter scene")])
        self.assertEqual(lb.call_args.args[0][0]["words"], "A courtyard dressed for a wedding.")
        self.assertEqual(learn.brief_lessons(CID), [lesson])
        with mock.patch.object(learn, "load", return_value=[]):
            self.assertIn(lesson, script._learned_block(ch))
        # said again: kept once, first
        learn.add_brief_lessons(CID, ["Another.", lesson])
        self.assertEqual(learn.brief_lessons(CID), ["Another.", lesson])


class FirstTry(unittest.TestCase):
    def test_the_share_passed_at_the_first_try_is_told(self):
        import tempfile

        d = Path(tempfile.mkdtemp())
        answers = iter([(True, "", 9), (False, "wrong sky", 4), (True, "", 8)])
        logs = []

        def paint(prompt, refs, out):
            Path(out).write_bytes(b"png")

        from contextlib import contextmanager

        @contextmanager
        def lease(prefer_helper=False, cancel=None, who=None):
            yield None

        with mock.patch.object(jobs.images, "drawing_on", lease), mock.patch.object(jobs.images, "helpers", return_value=[]):
            jobs.draw_pipelined([0, 1], lambda i: d / f"{i:03d}.png", lambda i: ("p", []), paint,
                                lambda i, f: next(answers), 2, logs.append, lambda n: None, lambda: None, ahead=1)
        self.assertTrue(any("Ảnh đạt ngay lần đầu: 1/2 cảnh (50%), đạt sau khi vẽ lại: 1, giữ bản lỗi: 0." in m for m in logs), logs)


if __name__ == "__main__":
    unittest.main()
