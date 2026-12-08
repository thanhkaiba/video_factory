"""A scene's picture keeps its versions (the owner, 2026-12-08: "trang review có hiện được các version của một cảnh,
bấm vào sẽ hiện ra nhiều phiên bản, tôi có thể chọn lại version cũ được nếu thích")."""
import unittest

from tests import isolate  # noqa: E402

isolate.data("vf_versions_test_")

from app import db, jobs, review  # noqa: E402


class Versions(unittest.TestCase):
    def setUp(self):
        db.init()
        cid = db.save_channel(None, "Kênh thử", {})
        self.vid = db.create_video(cid, "Tập thử")
        jobs.save_storyboard(self.vid, {"scenes": [{"narration": "a"}, {"narration": "b"}]})
        self.img = jobs.scene_files(self.vid, 0)[1]
        self.img.parent.mkdir(parents=True, exist_ok=True)

    def test_kept_when_drawn_again_listed_and_chosen_back(self):
        self.img.write_bytes(b"first")
        jobs.keep_version(self.img, "thay-bang-ban-moi")
        jobs.keep_version(self.img, "thay-bang-ban-moi")   # the same picture is kept once
        self.img.write_bytes(b"second")
        (self.img.parent / "old").mkdir()
        (self.img.parent / "old" / self.img.name).write_bytes(b"put aside")
        got = review.versions(self.vid, 0)
        self.assertEqual([x["current"] for x in got], [True, False, False])
        self.assertEqual(got[1]["label"], "trước khi vẽ lại")
        self.assertEqual(review.count(self.vid, 0), 2)
        out = review.choose(self.vid, 0, got[1]["name"])
        self.assertEqual(self.img.read_bytes(), b"first")
        self.assertIn(b"second", [f.read_bytes() for f in (self.img.parent / "versions" / "000").glob("*.png")])
        self.assertEqual(len(out["versions"]), 3)   # first (in use), second, put aside

    def test_only_its_own_versions_and_not_while_it_is_drawn(self):
        with self.assertRaises(ValueError):
            review.choose(self.vid, 0, "../storyboard.json")
        self.img.write_bytes(b"x")
        jobs.keep_version(self.img, "cat-di-ve-lai")
        name = review.versions(self.vid, 0)[0]["name"] or ""
        self.img.unlink()
        name = review.versions(self.vid, 0)[0]["name"]
        with self.assertRaises(ValueError):
            review.choose(self.vid, 0, name, running=True)
        review.choose(self.vid, 0, name)
        self.assertEqual(self.img.read_bytes(), b"x")


if __name__ == "__main__":
    unittest.main()
