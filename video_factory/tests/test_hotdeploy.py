"""New code from source goes in by itself at a safe moment, never under a video being drawn or uploaded (the owner,
2026-12-18: "tại sao toàn phải restart app trong khi code bằng python")."""
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import isolate

isolate.data("vf_hotdeploy_")

from app import db, hotdeploy  # noqa: E402


class HotDeploy(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.src = Path(tempfile.mkdtemp())
        (self.root / "app").mkdir()
        (self.root / "app" / "x.py").write_text("A = 1\n", encoding="utf-8")
        (self.src / "app").mkdir()
        (self.src / "app" / "x.py").write_text("A = 2\n", encoding="utf-8")
        self.p = [mock.patch.object(hotdeploy, "ROOT", self.root), mock.patch.object(hotdeploy, "PENDING", self.root / "_pending_update")]
        for x in self.p:
            x.start()
        hotdeploy._state.update(applying=False, note="")

    def tearDown(self):
        for x in self.p:
            x.stop()
        for v in db.list_videos():
            db.update_video(v["id"], status="done")

    def test_staged_files_go_in_when_nothing_runs(self):
        hotdeploy.stage(self.src, ["app/x.py"], "test")
        self.assertEqual(hotdeploy.pending(), ["app/x.py"])
        self.assertTrue(hotdeploy.apply(log=lambda *_: None, relaunch=False))
        self.assertEqual((self.root / "app" / "x.py").read_text(encoding="utf-8"), "A = 2\n")
        kept = list(self.root.glob("_deploy_backup_*/app/x.py"))
        self.assertEqual(kept[0].read_text(encoding="utf-8"), "A = 1\n")
        self.assertEqual(hotdeploy.pending(), [])

    def test_a_file_changed_after_staging_is_kept(self):
        # 2026-12-20: staged at 20:44, put in at 02:20 over later fixes (the old voice pacing came back)
        (self.root / "app" / "y.py").write_text("B = 1\n", encoding="utf-8")
        (self.src / "app" / "y.py").write_text("B = 0\n", encoding="utf-8")
        hotdeploy.stage(self.src, ["app/x.py", "app/y.py"], "test")
        later = time.time() + 60
        (self.root / "app" / "y.py").write_text("B = 2\n", encoding="utf-8")   # a direct deploy after the staging
        import os
        os.utime(self.root / "app" / "y.py", (later, later))
        self.assertTrue(hotdeploy.apply(log=lambda *_: None, relaunch=False))
        self.assertEqual((self.root / "app" / "x.py").read_text(encoding="utf-8"), "A = 2\n")
        self.assertEqual((self.root / "app" / "y.py").read_text(encoding="utf-8"), "B = 2\n")

    def test_nothing_left_to_put_in(self):
        hotdeploy.stage(self.src, ["app/x.py"], "test")
        later = time.time() + 60
        import os
        os.utime(self.root / "app" / "x.py", (later, later))
        self.assertFalse(hotdeploy.apply(log=lambda *_: None, relaunch=False))
        self.assertEqual((self.root / "app" / "x.py").read_text(encoding="utf-8"), "A = 1\n")
        self.assertEqual(hotdeploy.pending(), [])

    def test_never_under_a_video_being_made(self):
        vid = db.create_video(1, "Tập thử")
        db.update_video(vid, status="running")
        hotdeploy.stage(self.src, ["app/x.py"])
        self.assertFalse(hotdeploy.apply(log=lambda *_: None, relaunch=False))
        self.assertEqual((self.root / "app" / "x.py").read_text(encoding="utf-8"), "A = 1\n")
        self.assertIn(f"#{vid}", hotdeploy.status()["note"])

    def test_nor_while_one_uploads(self):
        vid = db.create_video(1, "Tập thử")
        db.update_video(vid, status="uploading")
        self.assertIn("tải lên", hotdeploy.busy())

    def test_a_video_waiting_for_the_owner_is_no_obstacle(self):
        vid = db.create_video(1, "Tập thử")
        db.update_video(vid, status="running", meta={"gate": {"step": "pictures", "stopped": False, "deadline": time.time() + 300}})
        self.assertEqual(hotdeploy.busy(), "")

    def test_a_stop_past_its_wait_is_a_video_still_working(self):
        vid = db.create_video(1, "Tập thử")
        db.update_video(vid, status="running", meta={"gate": {"step": "pictures", "stopped": False, "deadline": time.time() - 5}})
        self.assertIn(f"#{vid}", hotdeploy.busy())

    def test_work_beside_a_stop_holds_it(self):
        go = threading.Event()
        t = threading.Thread(target=go.wait, name="voices-77", daemon=True)
        t.start()
        try:
            self.assertIn("nền", hotdeploy.busy())
        finally:
            go.set()
            t.join()

    def test_code_that_does_not_compile_never_goes_in(self):
        (self.src / "app" / "x.py").write_text("def broken(:\n", encoding="utf-8")
        hotdeploy.stage(self.src, ["app/x.py"])
        self.assertFalse(hotdeploy.apply(log=lambda *_: None, relaunch=False))
        self.assertEqual((self.root / "app" / "x.py").read_text(encoding="utf-8"), "A = 1\n")
        self.assertIn("lỗi code", hotdeploy.status()["note"])


if __name__ == "__main__":
    unittest.main()
