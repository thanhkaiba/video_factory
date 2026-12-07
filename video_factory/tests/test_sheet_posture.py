"""A hunched character's sheet (Bà Nhung, Tập 4, 2026-12-07): every view's prompt said "standing straight", so the front
view stood upright three times while the side views were bent; the check faulted it each round."""
import unittest
from pathlib import Path
from unittest import mock

from app import sets


class PostureTest(unittest.TestCase):
    def test_no_view_tells_a_hunched_woman_to_stand_straight(self):
        who = {"name": "Bà Nhung", "look": "A 74-year-old woman, tiny and sharply hunched, her back bent forward at the shoulders."}
        seen = []
        with mock.patch.object(sets, "_gen", side_effect=lambda ch, sb, prompt, *a, **k: seen.append(prompt)), \
                mock.patch.object(sets, "pic", return_value=Path("x.png")):
            for v in sets.VIEWS:
                sets._draw_view({"id": 1}, {}, who, v)
        self.assertEqual(len(seen), len(sets.VIEWS))
        for p in seen:
            self.assertNotIn("standing straight", p)
        self.assertIn("posture", seen[1])

    def test_a_hunch_is_described_as_each_view_shows_it(self):
        """'Sharply hunched' alone gave an upright front view four times: from the front a hunch only shows as the head
        low and forward and the shoulders rounded, from behind as a hump with the head dropped below it."""
        who = {"name": "Bà Nhung", "look": "A 74-year-old woman, tiny and sharply hunched, her back bent forward at the shoulders."}
        seen = {}
        with mock.patch.object(sets, "_gen", side_effect=lambda ch, sb, prompt, out, *a, **k: None),                 mock.patch.object(sets, "pic", return_value=Path("x.png")):
            for v in sets.VIEWS:
                with mock.patch.object(sets, "_gen", side_effect=lambda ch, sb, prompt, *a, **k: seen.__setitem__(v, prompt)):
                    sets._draw_view({"id": 1}, {}, who, v)
        self.assertIn("head", sets.posture(who["look"], "front"))
        self.assertIn(sets.posture(who["look"], "front"), seen["front"])
        self.assertIn(sets.posture(who["look"], "back"), seen["back"])
        self.assertIn(sets.posture(who["look"], "left"), seen["left"])
        self.assertEqual(sets.posture("A 30-year-old man, tall and straight-backed.", "front"), "")


class FaultWordsTest(unittest.TestCase):
    def test_a_fault_is_written_as_what_to_show(self):
        """Thảo, Tập 4, 2026-12-07: the check wrote 'reduce the deep forehead wrinkles, the heavy lines from nose to
        mouth'; the fault goes into the next prompt and the model (CFG 1) draws every word it reads, so three rounds
        drew her older each time. The check is told to say what the picture must show, never what to take away."""
        seen = {}
        from app.pipeline import script
        with mock.patch.object(script, "_ask", side_effect=lambda sys_, user, *a, **k: seen.setdefault("u", user) and {"views": []}):
            sets._check_set({"id": 1}, {"name": "x", "look": "a woman"}, {"portrait": Path("p.png")})
        self.assertIn("never name what to remove", seen["u"])


if __name__ == "__main__":
    unittest.main()
