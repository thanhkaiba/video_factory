"""The owner's review of scene pictures: notes and marks kept per scene, for whoever mends it."""
import base64
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import jobs, review

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"x" * 20).decode()


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.p = [mock.patch.object(jobs, "project_dir", return_value=self.d),
                  mock.patch.object(jobs, "load_storyboard", return_value={"scenes": [{"narration": "a"}, {"narration": "b"}]}),
                  mock.patch.object(jobs, "scene_files", side_effect=lambda vid, i: (self.d / f"{i}.wav", self.d / f"{i:03d}.png"))]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def test_notes_and_marks_are_kept(self):
        review.save(1, 1, "Thảo đứng sai chỗ", [{"tool": "ellipse", "color": "#ff0000", "pts": [[0.1, 0.2], [0.5, 1.7]]},
                                               {"tool": "text", "pts": [[0.3, 0.3]], "text": "đây"},
                                               {"tool": "bomb", "pts": [[0, 0]]}], PNG)
        r = review.get(1, 1)
        self.assertEqual(r["comment"], "Thảo đứng sai chỗ")
        self.assertEqual([s["tool"] for s in r["shapes"]], ["ellipse", "text"])
        self.assertEqual(r["shapes"][0]["pts"][1], [0.5, 1.0])   # kept inside the picture
        self.assertTrue((self.d / "review" / "001.png").exists())
        row = review.scenes(1)[1]
        self.assertEqual((row["comment"], row["marks"], row["drawn"]), ("Thảo đứng sai chỗ", 2, 0))

    def test_a_scene_that_is_not_there_is_refused(self):
        with self.assertRaises(IndexError):
            review.save(1, 5, "x", [])

    def test_a_file_that_is_not_a_png_is_not_written(self):
        review.save(1, 0, "x", [{"tool": "pen", "pts": [[0, 0]]}], "data:image/png;base64," + base64.b64encode(b"<script>").decode())
        self.assertFalse((self.d / "review" / "000.png").exists())


if __name__ == "__main__":
    unittest.main()
