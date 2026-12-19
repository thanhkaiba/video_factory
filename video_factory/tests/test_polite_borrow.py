"""Borrowing politely (the owner, 2026-12-07): a machine lent to this one is given no picture while it is under heavy
load - its memory nearly full, its graphics card out of memory or hot, its processor at full use - even though the
lease is granted. The picture waits for it (or goes to another)."""
import unittest
from unittest import mock

from app.pipeline import images

U = "http://100.1.1.1:8188"
GB = 1024 ** 3


def comfy(ram_free=40, vram_free=6):
    return {"system": {"ram_total": 64 * GB, "ram_free": ram_free * GB}, "devices": [{"vram_total": 16 * GB, "vram_free": vram_free * GB}]}


class PoliteTest(unittest.TestCase):
    def setUp(self):
        images._helper_idle.clear(), images._helper_load_at.clear(), images._helper_bad.clear(), images._drew_at.clear()

    def load(self, stats=None, history=None, **kw):
        def get(url, timeout=5):
            if "/history" in url:
                return history or {}
            return {"queue_running": [], "queue_pending": []} if url.endswith("/queue") else comfy(**kw)
        with mock.patch.object(images.http, "get_json", side_effect=get), mock.patch("app.peers.stats_of", return_value=stats):
            return images._helper_load(U), images._helper_free(U)

    def test_a_quiet_machine_is_given_work(self):
        self.assertEqual(self.load({"gpus": [{"temp": 60}], "cpu": 20}), ("", True))

    def test_memory_nearly_full(self):
        why, free = self.load(ram_free=3)
        self.assertIn("RAM", why)
        self.assertFalse(free)

    def test_graphics_memory_taken_by_another_program(self):
        why, free = self.load(vram_free=0.4)
        self.assertIn("VRAM", why)
        self.assertFalse(free)

    def test_graphics_memory_held_by_our_own_drawing(self):
        # ComfyUI there keeps the model it loaded for our last picture: that memory is ours, not another program's
        images._drew_at[U] = images.time.time() - 30
        self.assertEqual(self.load(vram_free=0.6), ("", True))

    def test_a_processor_busy_with_our_own_drawing_is_no_reason_to_wait(self):
        images._drew_at[U] = images.time.time() - 30
        self.assertEqual(self.load({"gpus": [{"temp": 60}], "cpu": 100}), ("", True))
        images._drew_at.clear(), images._helper_load_at.clear(), images._helper_idle.clear()
        self.assertIn("CPU", self.load({"gpus": [{"temp": 60}], "cpu": 100})[0])

    def test_our_drawing_long_ago_counts_no_more(self):
        images._drew_at[U] = images.time.time() - images.OUR_VRAM_S - 5
        why, free = self.load(vram_free=0.6)
        self.assertIn("VRAM", why)
        self.assertFalse(free)

    def test_after_a_restart_the_last_picture_there_was_ours(self):
        h = {"x": {"prompt": [0, "x", {}, {"client_id": f"vfhelp|{images._me()}||129", "create_time": images.time.time() * 1000 - 60000}]}}
        self.assertEqual(self.load(vram_free=0.6, history=h), ("", True))

    def test_the_last_picture_there_was_someone_elses(self):
        h = {"x": {"prompt": [0, "x", {}, {"client_id": "abc", "create_time": images.time.time() * 1000 - 60000}]}}
        self.assertIn("VRAM", self.load(vram_free=0.6, history=h)[0])

    def test_a_hot_card(self):
        why, free = self.load({"gpus": [{"temp": 88}], "cpu": 20})
        self.assertIn("°C", why)
        self.assertFalse(free)

    def test_a_busy_processor(self):
        why, free = self.load({"gpus": [{"temp": 60}], "cpu": 99})
        self.assertIn("CPU", why)
        self.assertFalse(free)

    def test_an_older_lender_without_numbers_is_judged_by_its_comfyui_alone(self):
        self.assertEqual(self.load(None), ("", True))


if __name__ == "__main__":
    unittest.main()
