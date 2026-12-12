"""The director's tests of each scene (owner, 2026-12-09: "đạo diễn nên viết tdd cho cảnh để Review check", "tối đa 3"):
written before drawing, answered one by one by the picture and clip checks; a failed must is a redraw."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import isolate

isolate.data("vf_scenetests_")

from PIL import Image  # noqa: E402

from app import llm, scenetests  # noqa: E402
from app.pipeline import script  # noqa: E402


def _sb():
    return {"setting": "a village", "scenes": [
        {"narration": "Hạnh nghe điện thoại.", "image_prompt": "Hạnh holds the receiver to her ear at the tea stall counter, night, oil lamp lit"},
        {"narration": "Cường dúi ống nghe.", "image_prompt": "Cường pushes the receiver into Thịnh's hand", "clip": "motion",
         "video_prompt": "Cường pushes the receiver into Thịnh's hand"}]}


def _written(system, prompt, schema, **kw):
    return {"scenes": [
        {"scene": 1, "tests": [{"what": f"test {k}", "vi": f"bài {k}", "on": "clip", "must": k == 0} for k in range(5)]},
        {"scene": 2, "tests": [{"what": "Cường's hand pushes the receiver", "vi": "tay Cường dúi ống nghe", "on": "clip", "must": True},
                               {"what": "Thịnh is on the right", "vi": "Thịnh bên phải", "on": "image", "must": True}]}]}


class WriteTest(unittest.TestCase):
    def test_the_director_is_told_a_thing_is_without_the_part_a_hand_holds(self):
        # 2026-12-12: Cuong held the receiver and the telephone on the counter kept one too, in five start pictures -
        # the painter copies the object's picture whole unless a test says the cradle is empty
        sb = _sb()
        seen = []
        with mock.patch.object(scenetests.cast, "load", return_value=[]), \
                mock.patch.object(llm, "ask", side_effect=lambda system, *a, **kw: seen.append(system) or _written(system, *a, **kw)):
            scenetests.write({"id": 1, "config": {}}, sb, [0, 1], log=lambda m: None)
        self.assertIn("part taken off a thing", seen[0])
        self.assertIn("cradle is empty", seen[0])

    def test_at_most_three_and_a_clip_test_only_for_a_clip(self):
        sb = _sb()
        with mock.patch.object(scenetests.cast, "load", return_value=[]), mock.patch.object(llm, "ask", side_effect=_written):
            self.assertEqual(scenetests.write({"id": 1, "config": {}}, sb, [0, 1], log=lambda m: None), 2)
        a, b = sb["scenes"]
        self.assertEqual(len(a["tests"]), 3)
        self.assertTrue(all(t["on"] == "image" for t in a["tests"]))   # a still has no clip to test
        self.assertEqual([t["what"] for t in scenetests.of(b, "clip")], ["Cường's hand pushes the receiver"])
        a["image_prompt"] = "something else now"   # re-staged: its tests were for other words
        self.assertEqual(scenetests.of(a, "image"), [])
        with mock.patch.object(llm, "ask") as again:   # written ones are not written again
            scenetests.write({"id": 1, "config": {}}, sb, [1], log=lambda m: None)
        again.assert_not_called()


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.pic = self.tmp / "p.png"
        Image.new("RGB", (64, 48), "gray").save(self.pic)
        self.tests = [{"id": "t1", "what": "Hạnh is on the left", "on": "image", "must": True},
                      {"id": "t2", "what": "the lamp is lit", "on": "image", "must": False}]

    def _scene(self):
        return {"image_prompt": "x", "narration": "y", "tests_image": self.tests}

    def _answer(self, t1, t2=True):
        def ask(system, prompt, schema, **kw):
            assert "THE DIRECTOR'S TESTS" in prompt and "t1 (must): Hạnh is on the left" in prompt
            assert "tests" in schema["required"]
            out = {k: False for k in schema["required"]}
            out.update(seen="a woman", small_flaws="", problem="", score=9,
                       tests=[{"id": "t1", "passed": t1, "seen": "she is on the right"}, {"id": "t2", "passed": t2, "seen": ""}])
            return out
        return ask

    def test_a_failed_must_alone_is_a_hint_with_its_words(self):
        # owner, 2026-12-09, after the Tập 4 trial: "luật xuống gợi ý" - drawn again once, the score kept to compare
        with mock.patch.object(script, "_ask", side_effect=self._answer(False)):
            ok, why, score = script.check_image_scored(self.pic, self._scene())
        self.assertFalse(ok)
        self.assertTrue(why.startswith(script.TEST_HINT))
        self.assertIn("Hạnh is on the left (seen: she is on the right)", why)
        self.assertEqual(score, 9)

    def test_a_hint_is_drawn_again_once_and_the_better_try_kept(self):
        from app import jobs
        img = self.tmp / "000.png"
        scores, drawn = iter([8, 6, 3]), []

        def paint(prompt, refs, out):
            drawn.append(out)
            Image.new("RGB", (64, 48), (len(drawn) * 60, 0, 0)).save(out)

        jobs.draw_pipelined([0], lambda i: img, lambda i: ("p", []), paint,
                            lambda i, f: (False, script.TEST_HINT + "Hạnh is on the left", next(scores)), 3,
                            lambda m: None, lambda n: None, lambda: None)
        self.assertEqual(len(drawn), 2)
        self.assertEqual(Image.open(img).getpixel((1, 1)), (60, 0, 0))   # the first try, scored 8

    def test_a_real_fault_still_rejects_with_the_failed_tests(self):
        def ask(system, prompt, schema, **kw):
            out = self._answer(False)(system, prompt, schema, **kw)
            out.update(story_wrong=True, problem="the lamp is missing", score=4)
            return out
        with mock.patch.object(script, "_ask", side_effect=ask):
            ok, why, score = script.check_image_scored(self.pic, self._scene())
        self.assertFalse(ok)
        self.assertFalse(why.startswith(script.TEST_HINT))
        self.assertIn("Director's tests failed: ", why)
        self.assertLessEqual(score, 5)

    def test_a_failed_test_that_is_not_a_must_passes(self):
        with mock.patch.object(script, "_ask", side_effect=self._answer(True, False)):
            ok, _why, _score = script.check_image_scored(self.pic, self._scene())
        self.assertTrue(ok)

    def test_the_clip_check_answers_the_motion_test(self):
        def ask(system, prompt, schema, **kw):
            assert "t1 (must): the receiver is handed over" in prompt
            return {"seen": "", "new_people": False, "things_move": False, "melts": False, "problem": "",
                    "tests": [{"id": "t1", "passed": False, "seen": "his hand stays still"}]}
        sc = {"video_prompt": "x", "tests_clip": [{"id": "t1", "what": "the receiver is handed over", "on": "clip", "must": True}]}
        with mock.patch.object(script, "_ask", side_effect=ask):
            ok, why = script.check_clip(self.pic, sc)
        self.assertFalse(ok)
        self.assertTrue(why.startswith(script.TEST_HINT))   # made again once, then kept (jobs: not a still)
        self.assertIn("the receiver is handed over", why)


class SetTestsTest(unittest.TestCase):
    """Characters, places and objects: tests written for their looks, checked on top of the usual list."""

    def test_written_for_a_look_and_dropped_when_it_changes(self):
        sb = {"setting": "a village"}
        def ask(system, prompt, schema, **kw):
            assert "[cast:Cường] Cường: a tall burly man" in prompt
            return {"items": [{"key": "cast:Cường", "tests": [{"what": f"t{k}", "vi": f"b{k}", "must": True} for k in range(5)]}]}
        with mock.patch.object(llm, "ask", side_effect=ask):
            self.assertEqual(scenetests.write_sets({"id": 1, "config": {}}, sb, [("cast:Cường", "Cường: a tall burly man")], log=lambda m: None), 1)
        self.assertEqual(len(scenetests.for_set(sb, "cast:Cường", "Cường: a tall burly man")), 3)
        self.assertEqual(scenetests.for_set(sb, "cast:Cường", "Cường: a short thin man"), [])

    def test_the_character_check_is_told_the_tests(self):
        from app import sets

        seen = {}
        def ask(system, prompt, schema, **kw):
            seen["prompt"] = prompt
            return {"views": [{"view": "front", "ok": False, "fault": "a white short-sleeved shirt"}]}
        with mock.patch.object(script, "_ask", side_effect=ask):
            faults = sets._check_set({"id": 1}, {"look": "a tall man"}, {"front": Path("f.png")},
                                     [{"id": "t1", "what": "a white short-sleeved shirt", "must": True}])
        self.assertIn("THE DIRECTOR'S TESTS", seen["prompt"])
        self.assertIn("a white short-sleeved shirt (must)", seen["prompt"])
        self.assertEqual(faults, {"front": "a white short-sleeved shirt"})


if __name__ == "__main__":
    unittest.main()
