"""Work done for the rented card while the owner reviews: it runs beside the wait, stops once the owner answers (before
the answer is acted on), and a sound found then is used again later instead of being looked for twice."""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import isolate  # noqa: E402

isolate.data("vf_idle_test_")   # never the app's real data (tests/isolate.py)

from app import db, gates, jobs  # noqa: E402


class IdleTest(unittest.TestCase):
    def setUp(self):
        db.init()
        cid = db.save_channel(None, "Kênh thử", {"owner_gates": True})
        self.vid = db.create_video(cid, "Tập thử")

    def test_idle_runs_while_waiting_and_ends_before_the_answer_is_used(self):
        pieces, running = [], threading.Event()

        def idle(ev):
            running.set()
            while not ev.is_set():
                pieces.append(1)
                time.sleep(0.05)
            time.sleep(0.2)   # the piece in hand is finished first
            pieces.append("end")

        def answer():
            running.wait(5)
            time.sleep(0.3)
            gates.answer(self.vid, "go", {})
        threading.Thread(target=answer, daemon=True).start()
        with mock.patch.object(gates, "POLL", 0.05):
            gates.stop(self.vid, "cast", [{"id": "Thảo"}], lambda m: None, lambda n: self.fail("no notes"), idle=idle)
        self.assertEqual(pieces[-1], "end")   # done before stop() returned
        self.assertGreater(len(pieces), 2)

    def test_a_failing_idle_does_not_stop_the_review(self):
        def idle(ev):
            raise RuntimeError("boom")
        threading.Timer(0.3, lambda: gates.answer(self.vid, "go", {})).start()
        with mock.patch.object(gates, "POLL", 0.05):
            gates.stop(self.vid, "places", [{"id": "a"}], lambda m: None, lambda n: "", idle=idle)
        self.assertTrue(gates.done(self.vid, "places"))

    def test_a_sound_found_while_waiting_is_used_again(self):
        proj = jobs.project_dir(self.vid)
        (proj / "images").mkdir(parents=True, exist_ok=True)
        (proj / "images" / "000.png").write_bytes(b"x")
        (proj / "images" / "001.png").write_bytes(b"x")
        scenes = [{"narration": "a", "sfx": "door creak", "clip": "still"}, {"narration": "b", "sfx": "rooster", "clip": "still"}]
        calls = []

        def find(cues, log, heard):
            calls.append([c["want"] for c in cues])
            p = Path(cues[0]["out"]); p.parent.mkdir(exist_ok=True); p.write_bytes(b"s")
            heard[0] = {"p": 0.9}
            return {0: p}
        with mock.patch.object(jobs.sfx, "find", side_effect=find), mock.patch.object(jobs.sfx, "enabled", return_value=True):
            jobs._sound_effects(proj, scenes, lambda m: None, only={0})
            out, sure = jobs._sound_effects(proj, scenes, lambda m: None)
        self.assertEqual(calls, [["door creak"], ["rooster"]])   # scene 1 only looked for once, scene 2 later
        self.assertIn(0, out)
        self.assertIn(0, sure)
        (proj / "images" / "000.png").write_bytes(b"new picture")
        os.utime(proj / "images" / "000.png", (time.time() + 5, time.time() + 5))
        with mock.patch.object(jobs.sfx, "find", side_effect=find):
            jobs._sound_effects(proj, scenes, lambda m: None)
        self.assertEqual(calls[-1], ["door creak"])   # a new picture: looked for again (its sound comes from it)


if __name__ == "__main__":
    unittest.main()
