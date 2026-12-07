"""The home page's machines board (the owner, 2026-12-07: "phần banner to này thay bằng thông số máy và nhiệt độ máy"):
each of the owner's machines with its card's load and temperature, its memory and disk, read without counting power."""
import unittest
from unittest import mock

from app import peers, remote


class BoardTest(unittest.TestCase):
    def test_a_snapshot_counts_no_energy(self):
        with mock.patch.object(remote, "_gpus", return_value=[{"name": "RTX 4090", "temp": 61, "util": 90}]), \
                mock.patch.object(remote, "energy") as en:
            s = remote.snapshot()
        en.assert_not_called()
        self.assertEqual(s["gpus"][0]["temp"], 61)
        self.assertIn("ram_total_gb", s)

    def test_every_machine_with_its_numbers(self):
        around = [{"name": "clawride", "url": "https://clawride:8765", "version": "v", "working": 0, "lent_to": "", "lend": True, "free": True, "why": ""}]
        with mock.patch.object(peers, "scan", return_value=around), mock.patch.object(peers, "card", return_value={"name": "JUMP", "version": "dev"}), \
                mock.patch.object(remote, "snapshot", return_value={"gpus": []}), \
                mock.patch.object(peers, "_get", return_value={"stats": {"gpus": [{"name": "RTX 5070", "temp": 70}]}}):
            got = peers.board()
        self.assertEqual([m["name"] for m in got], ["JUMP", "clawride"])
        self.assertTrue(got[0]["me"])
        self.assertEqual(got[1]["stats"]["gpus"][0]["temp"], 70)
        self.assertEqual(got[1]["url"], "https://clawride:8765")

    def test_a_machine_that_does_not_answer_is_shown_without_numbers(self):
        around = [{"name": "clawride", "url": "https://clawride:8765", "version": "v", "working": 0, "lent_to": "", "lend": True, "free": True, "why": ""}]
        with mock.patch.object(peers, "scan", return_value=around), mock.patch.object(peers, "card", return_value={"name": "JUMP"}), \
                mock.patch.object(remote, "snapshot", return_value={}), mock.patch.object(peers, "_get", side_effect=OSError("down")):
            got = peers.board()
        self.assertIsNone(got[1]["stats"])


class DoingTest(unittest.TestCase):
    """The owner, 2026-12-07: "hiện luôn máy đang làm gì và làm được bao nhiêu %"."""

    def setUp(self):
        import tempfile
        from pathlib import Path

        from app import activity, config
        self.d = Path(tempfile.mkdtemp())
        self.p = mock.patch.object(config, "DATA", self.d)
        self.p.start()
        activity._mine.clear()

    def tearDown(self):
        self.p.stop()

    def test_work_with_a_total_has_a_percentage(self):
        from app import activity
        activity.begin("s", "Vẽ ảnh mẫu Bà Nhung", total=4)
        activity.step("s", 1)
        got = activity.now()
        self.assertEqual((got[0]["what"], got[0]["pct"]), ("Vẽ ảnh mẫu Bà Nhung", 25))
        activity.end("s")
        self.assertEqual(activity.now(), [])

    def test_another_process_s_work_is_shown_and_a_dead_one_s_is_not(self):
        import json
        import time

        from app import activity
        (self.d / "activity").mkdir(exist_ok=True)
        row = {"x": {"what": "Vẽ ảnh mẫu Thảo", "done": 1, "total": 5, "on": "", "at": time.time(), "seen": time.time()}}
        (self.d / "activity" / "111.json").write_text(json.dumps(row), encoding="utf-8")
        (self.d / "activity" / "222.json").write_text(json.dumps(row), encoding="utf-8")
        with mock.patch.object(activity, "_alive", side_effect=lambda pid: pid == 111):
            got = activity.now()
        self.assertEqual(len(got), 1)
        self.assertFalse((self.d / "activity" / "222.json").exists())

    def test_a_picture_drawn_on_a_lent_machine_shows_on_that_machine(self):
        from app import activity
        activity.begin("d", "Ảnh mẫu Bà Nhung · toàn thân trước", on="http://100.1.1.1:8188")
        activity.begin("s", "Vẽ ảnh mẫu Bà Nhung", total=4)
        around = [{"name": "clawride", "url": "https://clawride:8765", "comfy_url": "http://100.1.1.1:8188", "working": 0, "lent_to": "JUMP"}]
        with mock.patch.object(peers, "scan", return_value=around), mock.patch.object(peers, "card", return_value={"name": "JUMP"}),                 mock.patch.object(remote, "snapshot", return_value={}), mock.patch.object(peers, "_get", return_value={}),                 mock.patch("app.jobs.working", return_value=0), mock.patch("app.pipeline.images.serving", return_value=None):
            me, other = peers.board()
        self.assertEqual([d["what"] for d in me["doing"]], ["Vẽ ảnh mẫu Bà Nhung"])
        self.assertIn("Bà Nhung · toàn thân trước", other["doing"][0]["what"])

    def test_a_picture_drawn_on_a_helper_is_an_entry_while_it_is_drawn(self):
        from app import activity
        from app.pipeline import images
        seen = []
        images._tls.base, images._tls.label = "http://100.1.1.1:8188", "Ảnh mẫu Thảo · chân dung"
        try:
            with mock.patch.object(images, "on_helper", return_value=True),                     mock.patch.object(images, "_comfy_run_once", side_effect=lambda *a, **k: seen.append(activity.now()) or b"png"):
                images._comfy_run({})
        finally:
            images._tls.base = images._tls.label = None
        self.assertEqual(seen[0][0]["what"], "Ảnh mẫu Thảo · chân dung")
        self.assertEqual(seen[0][0]["on"], "http://100.1.1.1:8188")
        self.assertEqual(activity.now(), [])


if __name__ == "__main__":
    unittest.main()
