"""Lô ảnh (app/picbatch.py): several videos' pictures drawn on one rental, once every script is approved (owner,
2026-12-19)."""
from tests import isolate

isolate.data("vf_picbatch_test_")

import inspect  # noqa: E402
import unittest  # noqa: E402
from unittest import mock  # noqa: E402

from app import db, gates, jobs, picbatch, rent, steps  # noqa: E402


def _video(name: str) -> int:
    cid = db.save_channel(None, name, {"image_provider": "comfyui"})
    vid = db.create_video(cid, name)
    steps.begin(vid)
    return vid


class Batch(unittest.TestCase):
    def setUp(self):
        db.init()
        picbatch.STATE.unlink(missing_ok=True)
        self.vids = [_video(f"Kênh {k}") for k in range(3)]
        picbatch.create(self.vids)

    def test_the_videos_wait_for_each_other_then_all_are_prepared_and_marked(self):
        a, b, c = self.vids
        prepared = []
        for v in (a, b):
            with self.assertRaises(gates.GateStop):
                picbatch.arrive(v, prep=lambda x, log: prepared.append(x))
            db.update_video(v, status="gate")
        self.assertEqual(prepared, [])                       # nothing before the last one is in
        picbatch.arrive(c, prep=lambda x, log: prepared.append(x))   # the last: goes on, drawing first
        self.assertEqual(prepared, [c, a, b])                # every one prepared before any GPU
        for v in self.vids:
            m = db.get_video(v)["meta"]
            self.assertTrue(m["pictures_first"])
            self.assertTrue(m["refs_done"])
            self.assertEqual(m["steps"]["images"]["machine"], "rent")
            self.assertTrue(steps.confirmed(m, "images"))
            self.assertFalse(steps.confirmed(m, "voice"))   # the voices wait for the owner, later
        self.assertEqual([db.get_video(v)["status"] for v in (a, b)], ["queued", "queued"])
        self.assertTrue(picbatch.drawing_left())
        self.assertTrue(jobs._gpu_wanted())                  # the machine is kept between the videos

    def test_drawn_videos_wait_for_the_batch_then_all_go_on_to_voices_sound_and_music(self):
        for v in self.vids[:2]:
            with self.assertRaises(gates.GateStop):
                picbatch.arrive(v)
        picbatch.arrive(self.vids[2])
        for v in self.vids:
            db.update_video(v, status="running")
        for v in self.vids[:2]:
            with self.assertRaises(steps.StepStop):
                jobs._batch_pictures_stop(v, True)
            db.update_video(v, status="gate")
            m = db.get_video(v)["meta"]
            self.assertNotIn("pictures_first", m)
            self.assertEqual(m["step_wait"]["step"], "voice")       # waits for the rest of the batch
        self.assertTrue(picbatch.drawing_left())                     # the last one still draws: the machine is kept
        with self.assertRaises(steps.StepStop):
            jobs._batch_pictures_stop(self.vids[2], True)
        self.assertEqual(picbatch.load()["state"], "done")
        for v in self.vids:
            m = db.get_video(v)["meta"]
            self.assertNotIn("step_wait", m)
            for k in ("voice", "sound", "render"):
                self.assertTrue(steps.confirmed(m, k), k)
            self.assertEqual(m["steps"]["sound"]["machine"], "rent")
            self.assertFalse(steps.confirmed(m, "thumb"))
        self.assertEqual([db.get_video(v)["status"] for v in self.vids], ["queued", "queued", "running"])
        self.assertTrue(steps.waiting_confirmed(self.vids[2]))      # its run's stop queues it again
        self.assertFalse(picbatch.member(self.vids[0]))             # a later run goes on as usual

    def test_the_queue_runs_the_batch_videos_side_by_side_and_nothing_else(self):
        for v in self.vids[:2]:
            with self.assertRaises(gates.GateStop):
                picbatch.arrive(v)
        picbatch.arrive(self.vids[2])
        db.update_video(self.vids[2], status="queued")
        other = _video("Kênh khác")
        db.update_video(other, status="queued")
        ran = []
        with mock.patch.object(jobs, "_run_job", side_effect=lambda x, v, e: ran.append(x)):
            self.assertTrue(jobs._batch_turn())
            import time as _t
            _t.sleep(0.3)
        self.assertEqual(sorted(ran), sorted(self.vids))
        self.assertEqual(db.get_video(other)["status"], "queued")
        for v in self.vids:
            jobs._tails.pop(v, None)

    def test_videos_take_the_machine_in_turns_one_picture_each(self):
        from app.pipeline import images
        import threading
        import time as _t

        order, gate = [], threading.Lock()
        with mock.patch.object(images.config, "get", side_effect=lambda k, d=None: {"comfy_url": "http://own", "flow_images": False, "peer_only": False}.get(k, d)), \
                mock.patch.object(images, "helpers", return_value=[]):
            gate.acquire()

            def video(who, n):
                for _ in range(n):
                    with images.drawing_on(who=who):
                        order.append(who)
                        _t.sleep(0.05)

            with images.drawing_on(who="hold"):   # the machine busy while all three line up
                ts = [threading.Thread(target=video, args=(w, 3)) for w in ("a", "b", "c")]
                for t in ts:
                    t.start()
                _t.sleep(0.3)
            for t in ts:
                t.join(10)
        self.assertEqual(sorted(order), ["a"] * 3 + ["b"] * 3 + ["c"] * 3)
        for i in range(0, 9, 3):   # each round: one picture of every video
            self.assertEqual(sorted(order[i:i + 3]), ["a", "b", "c"], order)

    def test_videos_already_waiting_past_their_script_start_the_batch_at_once_on_the_chosen_machine(self):
        vids = [_video(f"Kênh chờ {k}") for k in range(2)]
        for v in vids:   # stopped before their voices, script approved
            steps._save(v, step_wait={"step": "voice", "at": 1})
            db.update_video(v, status="gate")
        prepared = []
        import threading
        done = threading.Event()
        real = picbatch._start

        def start(first, log=print, prep=None, going=False, again=False):
            real(first, log, lambda x, log: prepared.append(x), going, again)
            done.set()
        with mock.patch.object(picbatch, "_start", side_effect=start):
            picbatch.create(vids, "peer:may-4090")
            self.assertTrue(done.wait(5))
        self.assertEqual(prepared, vids)
        for v in vids:
            got = db.get_video(v)
            self.assertEqual(got["status"], "queued")
            self.assertEqual(got["meta"]["steps"]["images"]["machine"], "peer:may-4090")
            self.assertNotIn("step_wait", got["meta"])

    def test_a_video_past_its_pictures_is_left_out_and_said_why(self):
        v = _video("Kênh xong")
        db.update_video(v, status="review")
        with self.assertRaises(ValueError):
            picbatch.create([v])
        b = picbatch.create([v, self.vids[0]])
        self.assertEqual(b["videos"], [self.vids[0]])
        self.assertTrue(b["skipped"])

    def test_channels_that_need_voices_or_review_stops_first_are_left_out(self):
        for cfg, why in (({"rig3d": "cutout"}, "3D"), ({"picture_source": "footage"}, "không vẽ"), ({"content_type": "vietsub"}, "không vẽ")):
            cid = db.save_channel(None, f"Kênh {why} {len(cfg)}", cfg)
            v = db.create_video(cid, "x")
            steps.begin(v)
            with mock.patch.object(picbatch.gates, "on", return_value=False):
                self.assertIn(why, picbatch.candidate(db.get_video(v)), cfg)
        with mock.patch.object(picbatch.gates, "on", return_value=True):
            self.assertIn("duyệt", picbatch.candidate(db.get_video(self.vids[0])))

    def test_a_video_that_stopped_at_its_voices_on_its_own_counts_as_arrived(self):
        a, b, c = self.vids
        steps._save(b, step_wait={"step": "voice", "at": 1})
        db.update_video(b, status="gate")
        with self.assertRaises(gates.GateStop):
            picbatch.arrive(a, prep=lambda x, log: None)
        picbatch.arrive(c, prep=lambda x, log: None)
        self.assertEqual(sorted(picbatch.load()["order"]), sorted(self.vids))
        self.assertEqual(db.get_video(b)["status"], "queued")

    def test_pictures_only_gives_the_machine_back_and_leaves_the_voices_to_the_owner(self):
        picbatch.create(self.vids, "rent", music=[], then=False)
        for v in self.vids[:2]:
            with self.assertRaises(gates.GateStop):
                picbatch.arrive(v, prep=lambda x, log: None)
        picbatch.arrive(self.vids[2], prep=lambda x, log: None)
        for v in self.vids:
            db.update_video(v, status="running")
            with self.assertRaises(steps.StepStop):
                jobs._batch_pictures_stop(v, True)
            db.update_video(v, status="gate")
        self.assertEqual(picbatch.load()["state"], "done")
        self.assertFalse(picbatch.keeps_rental())
        for v in self.vids:
            m = db.get_video(v)["meta"]
            self.assertEqual(m["step_wait"]["step"], "voice")
            self.assertFalse(steps.confirmed(m, "voice"))
            self.assertFalse(steps.waiting_confirmed(v))       # not queued again: the owner chooses
            self.assertEqual(db.get_video(v)["status"], "gate")

    def test_a_failed_video_does_not_hold_the_batch(self):
        a, b, c = self.vids
        db.update_video(c, status="error")
        with self.assertRaises(gates.GateStop):
            picbatch.arrive(a, prep=lambda x, log: None)
        picbatch.arrive(b, prep=lambda x, log: None)       # c failed: not waited for
        self.assertEqual(picbatch.load()["order"], [b, a])
        db.update_video(a, status="running")
        with self.assertRaises(steps.StepStop):
            jobs._batch_pictures_stop(a, True)
        db.update_video(a, status="gate")
        db.update_video(b, status="error")                 # failed while drawing: the batch still ends
        with mock.patch.object(picbatch, "_finished", wraps=picbatch._finished):
            self.assertTrue(picbatch.drawn(a) or picbatch.load()["state"] == "done")
        self.assertEqual(picbatch.load()["state"], "done")
        self.assertNotIn("pictures_first", db.get_video(b)["meta"])   # run again later, it reads its voices as usual

    def test_a_video_waiting_for_its_batch_is_not_queued_again_and_cancel_lets_it_go_on(self):
        a = self.vids[0]
        with self.assertRaises(gates.GateStop):
            picbatch.arrive(a)
        db.update_video(a, status="gate")
        self.assertTrue(picbatch.holding(a))
        picbatch.cancel()
        self.assertFalse(picbatch.holding(a))
        self.assertEqual(db.get_video(a)["status"], "queued")
        self.assertFalse(picbatch.member(a))

    def test_the_rental_is_kept_only_for_a_batch_on_the_rented_machine(self):
        for v in self.vids[:2]:
            with self.assertRaises(gates.GateStop):
                picbatch.arrive(v)
        picbatch.arrive(self.vids[2])
        self.assertTrue(picbatch.keeps_rental())
        b = picbatch.load()
        picbatch._save({**b, "machine": "local"})
        self.assertTrue(picbatch.drawing_left())
        self.assertFalse(picbatch.keeps_rental())

    def test_a_batch_stopped_while_preparing_is_prepared_again(self):
        b = picbatch.load()
        picbatch._save({**b, "state": "preparing", "arrived": self.vids, "order": self.vids})
        a = self.vids[1]
        with self.assertRaises(gates.GateStop):   # run again after the restart: waits for the batch
            picbatch.arrive(a)
        picbatch._start(self.vids[0], prep=lambda x, log: None, again=True)
        self.assertEqual(picbatch.load()["state"], "drawing")
        self.assertTrue(all(db.get_video(v)["meta"].get("pictures_first") for v in self.vids))
        self.assertTrue(all(db.get_video(v)["status"] == "queued" for v in self.vids))

    def test_a_drawn_videos_music_is_made_again_after_the_pictures(self):
        m = _video("Kênh Đức")
        steps._save(m, steps={"images": {"machine": "local", "confirmed_at": 1, "done_at": 2},
                              "sound": {"machine": "local", "confirmed_at": 1, "done_at": 3},
                              "render": {"machine": "local", "confirmed_at": 1, "done_at": 4},
                              "thumb": {"machine": "peer:x", "confirmed_at": 1}}, step_wait={"step": "thumb"})
        db.update_video(m, status="gate", stage="check")
        proj = jobs.project_dir(m)
        (proj / "music.mp3").write_bytes(b"old")
        b = picbatch.create(self.vids, "rent", music=[m])
        self.assertEqual(b["music"], [m])
        for v in self.vids[:2]:
            with self.assertRaises(gates.GateStop):
                picbatch.arrive(v)
        picbatch.arrive(self.vids[2])
        for v in self.vids:
            db.update_video(v, status="running")
            with self.assertRaises(steps.StepStop):
                jobs._batch_pictures_stop(v, True)
            db.update_video(v, status="gate")
        got = db.get_video(m)
        self.assertEqual(got["status"], "queued")
        self.assertFalse((proj / "music.mp3").exists())
        self.assertTrue((proj / "music.before_batch.mp3").exists())
        st = got["meta"]["steps"]
        self.assertEqual(st["sound"]["machine"], "rent")
        self.assertFalse(st["sound"].get("done_at"))
        self.assertNotIn("thumb", st)
        self.assertNotIn("step_wait", got["meta"])

    def test_the_rental_is_asked_only_for_drawing(self):
        v = db.get_video(self.vids[0])
        with mock.patch.object(rent, "features_for", return_value={"images", "tts", "sfx", "music"}):
            self.assertEqual(rent.needed_features([{**v, "meta": {**v["meta"], "pictures_first": True}}]), {"images"})
            self.assertEqual(rent.needed_features([v]), {"images", "tts", "sfx", "music"})

    def test_the_pipeline_meets_the_batch_before_its_voices_and_stops_after_its_pictures(self):
        src = inspect.getsource(jobs._run_pipeline)
        self.assertLess(src.index("picbatch.arrive("), src.index('steps.before(vid, "voice"'))
        self.assertLess(src.index('steps.before(vid, "images"'), src.index("_batch_pictures_stop(vid"))
        self.assertLess(src.index("_batch_pictures_stop(vid"), src.index("_join_voices(vid)   # the clips"))


if __name__ == "__main__":
    unittest.main()
