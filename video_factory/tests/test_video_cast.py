import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import cast, jobs, main


class VideoCast(unittest.TestCase):
    """The video page's "Nhân vật của tập": the episode's characters, which sheet pictures each one has."""

    def test_each_character_with_the_pictures_it_has(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "a.jpg").write_bytes(b"x")
            (d / "a_body.jpg").write_bytes(b"x")
            people = [{"name": "Anh A", "look": "a man", "sheet_ok": True}]
            sb = {"scenes": [{"cast": ["Anh A", "Chị B"]}]}
            with mock.patch.object(main, "_video", return_value={"id": 5, "channel_id": 1}), \
                    mock.patch.object(jobs, "load_storyboard", return_value=sb), \
                    mock.patch.object(cast, "load", return_value=people), \
                    mock.patch.object(cast, "_dir", return_value=d), \
                    mock.patch.object(cast, "slug", side_effect=lambda n: {"Anh A": "a", "Chị B": "b"}.get(n, n)):
                got = main.video_cast(5)["cast"]
        self.assertEqual([c["name"] for c in got], ["Anh A", "Chị B"])
        a, b = got
        self.assertEqual(a["have"], {"portrait": True, "front": True, "left": False, "right": False, "back": False})
        self.assertTrue(a["ok"])
        self.assertEqual((b["slug"], b["have"]), ("", {}))   # not in the channel's cast yet


if __name__ == "__main__":
    unittest.main()
