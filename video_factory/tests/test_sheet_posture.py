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


if __name__ == "__main__":
    unittest.main()
