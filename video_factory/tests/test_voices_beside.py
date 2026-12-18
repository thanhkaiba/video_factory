"""A video's voices are read beside its pictures, not before them (the owner, 2026-12-18: the rented 4090 and 5070 stood
idle while #129's 158 lines were read and paced)."""
import threading
import time
import unittest

from tests import isolate

isolate.data("vf_voicesbeside_")

from app import config, db, jobs  # noqa: E402


class VoicesBeside(unittest.TestCase):
    def test_the_voices_run_while_the_caller_goes_on(self):
        started, release = threading.Event(), threading.Event()
        seen = {}

        def read():
            started.set()
            seen["place"] = getattr(config._run, "vals", None) is not None
            release.wait(5)
            seen["done"] = True

        jobs._voices_beside(901, {}, read, log=lambda *_: None)
        self.assertTrue(started.wait(5))
        self.assertNotIn("done", seen)        # the caller is free: the pictures are drawn now
        release.set()
        jobs._join_voices(901)
        self.assertTrue(seen["done"])
        self.assertTrue(seen["place"])         # the voice step's place is set in the voices' own thread
        self.assertNotIn(901, jobs._voices_bg)

    def test_a_voices_failure_is_the_videos_where_it_waits(self):
        def read():
            raise RuntimeError("ElevenLabs quota")

        jobs._voices_beside(902, {}, read, log=lambda *_: None)
        with self.assertRaises(RuntimeError):
            jobs._join_voices(902)

    def test_a_run_that_ends_anyway_waits_quietly(self):
        def read():
            time.sleep(.2)
            raise RuntimeError("x")

        jobs._voices_beside(903, {}, read, log=lambda *_: None)
        jobs._join_voices(903, quiet=True)
        self.assertNotIn(903, jobs._voices_bg)

    def test_nothing_to_wait_for(self):
        jobs._join_voices(904)

    def test_two_threads_save_one_storyboard(self):
        vid = db.create_video(1, "Tập thử")
        sb = {"title": "t", "scenes": [{"narration": str(i)} for i in range(300)]}
        stop = threading.Event()

        def churn():
            k = 0
            while not stop.is_set():
                sb["scenes"][k % 300][f"x{k % 7}"] = k
                sb["scenes"][k % 300].pop(f"x{(k + 3) % 7}", None)
                k += 1

        t = threading.Thread(target=churn)
        t.start()
        try:
            for _ in range(30):
                jobs.save_storyboard(vid, sb)
        finally:
            stop.set()
            t.join()
        self.assertEqual(len(jobs.load_storyboard(vid)["scenes"]), 300)


class CancelHeardWhileTheDirectorWorks(unittest.TestCase):
    def test_a_cancel_stops_the_wait_for_the_director(self):
        go_on = threading.Event()
        box = {"thread": threading.Thread(target=lambda: go_on.wait(10), daemon=True)}
        box["thread"].start()
        jobs._cancel.add(905)
        try:
            t0 = time.time()
            with self.assertRaises(jobs.Cancelled):
                jobs._sets_take(box, {"scenes": []}, 905, log=lambda *_: None)
        finally:
            jobs._cancel.discard(905)
            go_on.set()
        self.assertLess(time.time() - t0, 40)


if __name__ == "__main__":
    unittest.main()
