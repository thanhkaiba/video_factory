"""Lô (app/picbatch.py): several videos, the steps chosen for all of them, one machine taken once (owner, 2026-12-19)."""
from tests import isolate

isolate.data("vf_picbatch_test_")

import inspect  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from unittest import mock  # noqa: E402

from app import db, gates, jobs, picbatch, rent, steps  # noqa: E402


def _video(name: str, cfg: dict | None = None) -> int:
    cid = db.save_channel(None, name, {"image_provider": "comfyui", **(cfg or {})})
    vid = db.create_video(cid, name)
    steps.begin(vid)
    jobs.save_storyboard(vid, {"title": name, "scenes": [{"narration": "x"}, {"narration": "y"}]})   # no voices read yet
    return vid


def _stop_at(vid: int, step: str) -> None:
    steps._save(vid, step_wait={"step": step, "at": 1})
    db.update_video(vid, status="gate")


NOPREP = lambda x, log: None  # noqa: E731


class Pictures(unittest.TestCase):
    def setUp(self):
        db.init()
        picbatch.STATE.unlink(missing_ok=True)
        self.vids = [_video(f"Kênh {k}") for k in range(3)]
        picbatch.create(self.vids, "rent", ["images"])

    def tearDown(self):
        for v in self.vids:
            jobs._tails.pop(v, None)

    def test_the_first_video_draws_at_once_and_the_others_join_when_they_come(self):
        a, b, c = self.vids
        db.update_video(a, status="running")
        picbatch.arrive(a)   # no wait for b and c
        m = db.get_video(a)["meta"]
        self.assertTrue(m["pictures_first"])
        self.assertEqual(m["steps"]["images"]["machine"], "rent")
        self.assertFalse(steps.confirmed(m, "voice"))   # the voice is a step of its own, not chosen
        self.assertEqual(picbatch.load()["state"], "drawing")
        self.assertTrue(picbatch.keeps_rental())
        self.assertTrue(jobs._gpu_wanted())
        _stop_at(b, "voice")   # b stopped where its pictures begin meanwhile
        db.update_video(c, status="running")
        picbatch.arrive(c)     # c joins, and b with it
        self.assertEqual(picbatch.load()["order"], [a, c, b])
        self.assertEqual(db.get_video(b)["status"], "queued")
        self.assertTrue(db.get_video(b)["meta"]["pictures_first"])

    def test_pictures_only_each_waits_at_its_voices_and_the_machine_goes_back(self):
        for v in self.vids:
            db.update_video(v, status="running")
            picbatch.arrive(v)
        for v in self.vids[:2]:
            with self.assertRaises(steps.StepStop):
                jobs._batch_pictures_stop(v, True)
            db.update_video(v, status="gate")
            self.assertEqual(db.get_video(v)["meta"]["step_wait"]["step"], "voice")
        self.assertTrue(picbatch.keeps_rental())   # the last one still draws
        with self.assertRaises(steps.StepStop):
            jobs._batch_pictures_stop(self.vids[2], True)
        self.assertEqual(picbatch.load()["state"], "done")
        self.assertFalse(picbatch.keeps_rental())
        for v in self.vids:
            self.assertFalse(steps.waiting_confirmed(v))   # nobody queued again: the owner chooses the voices
            self.assertNotIn("pictures_first", db.get_video(v)["meta"])

    def test_the_batch_is_not_over_while_a_video_is_still_to_come(self):
        a, b, c = self.vids
        db.update_video(c, status="cancelled")
        db.update_video(a, status="running")
        picbatch.arrive(a)
        with self.assertRaises(steps.StepStop):
            jobs._batch_pictures_stop(a, True)
        self.assertEqual(picbatch.load()["state"], "drawing")   # b is writing its script: it draws when it comes
        db.update_video(b, status="error")
        picbatch._seen["at"] = 0
        picbatch.recheck()
        self.assertEqual(picbatch.load()["state"], "done")

    def test_the_queue_runs_the_batch_videos_side_by_side_and_writes_other_scripts_meanwhile(self):
        for v in self.vids:
            _stop_at(v, "voice")
        picbatch.arrive(self.vids[0])
        db.update_video(self.vids[0], status="queued")
        other = _video("Kênh khác")
        db.update_video(other, status="queued")
        ran = []
        with mock.patch.object(jobs, "_run_job", side_effect=lambda x, v, e: ran.append(x)):
            self.assertFalse(jobs._batch_turn())   # the queue goes on with the others
            time.sleep(0.3)
        self.assertEqual(sorted(ran), sorted(self.vids))
        self.assertEqual(db.get_video(other)["status"], "queued")

    def test_a_video_joining_in_the_queues_worker_goes_on_in_a_batch_thread(self):
        a = self.vids[0]
        db.update_video(a, status="running")
        picbatch.arrive(a)
        with mock.patch.dict(jobs._worker, {"vid": a}):
            with self.assertRaises(gates.GateStop):
                jobs._batch_thread(a)
        self.assertTrue(jobs._to_batch.pop(a))

    def test_videos_take_the_machine_in_turns_one_picture_each(self):
        from app.pipeline import images

        order = []
        with mock.patch.object(images.config, "get", side_effect=lambda k, d=None: {"comfy_url": "http://own", "flow_images": False, "peer_only": False}.get(k, d)), \
                mock.patch.object(images, "helpers", return_value=[]):
            def video(who, n):
                for _ in range(n):
                    with images.drawing_on(who=who):
                        order.append(who)
                        time.sleep(0.05)

            with images.drawing_on(who="hold"):
                ts = [threading.Thread(target=video, args=(w, 3)) for w in ("a", "b", "c")]
                for t in ts:
                    t.start()
                time.sleep(0.3)
            for t in ts:
                t.join(10)
        for i in range(0, 9, 3):
            self.assertEqual(sorted(order[i:i + 3]), ["a", "b", "c"], order)

    def test_cancel_lets_a_waiting_video_go_on(self):
        a = self.vids[0]
        db.update_video(a, status="running")
        picbatch.arrive(a)
        db.update_video(a, status="queued")
        picbatch.cancel()
        self.assertFalse(picbatch.member(a))
        self.assertFalse(steps.confirmed(db.get_video(a)["meta"], "images"))

    def test_a_batch_left_waiting_by_an_earlier_build_starts_at_start(self):
        for v in self.vids:
            _stop_at(v, "voice")
        picbatch.resume()
        self.assertEqual(picbatch.load()["state"], "drawing")
        self.assertTrue(all(db.get_video(v)["status"] == "queued" for v in self.vids))
        self.assertTrue(all(db.get_video(v)["meta"].get("pictures_first") for v in self.vids))

    def test_the_rental_is_kept_only_for_a_batch_on_the_rented_machine(self):
        db.update_video(self.vids[0], status="running")
        picbatch.arrive(self.vids[0])
        b = picbatch.load()
        picbatch._save({**b, "machine": "peer:may-4090"})
        self.assertTrue(picbatch.drawing_left())
        self.assertFalse(picbatch.keeps_rental())

    def test_the_rental_is_asked_only_for_drawing(self):
        v = db.get_video(self.vids[0])
        with mock.patch.object(rent, "features_for", return_value={"images", "tts", "sfx", "music"}):
            self.assertEqual(rent.needed_features([{**v, "meta": {**v["meta"], "pictures_first": True}}]), {"images"})
            self.assertEqual(rent.needed_features([v]), {"images", "tts", "sfx", "music"})


class Choosing(unittest.TestCase):
    def setUp(self):
        db.init()
        picbatch.STATE.unlink(missing_ok=True)

    def test_videos_already_waiting_start_at_once_on_the_chosen_machine(self):
        vids = [_video(f"Kênh chờ {k}") for k in range(2)]
        for v in vids:
            _stop_at(v, "voice")
        picbatch.create(vids, "peer:may-4090", ["images"])
        for v in vids:
            got = db.get_video(v)
            self.assertEqual(got["status"], "queued")
            self.assertEqual(got["meta"]["steps"]["images"]["machine"], "peer:may-4090")

    def test_channels_that_need_voices_or_review_stops_first_are_left_out_of_the_pictures(self):
        for cfg, why in (({"rig3d": "cutout"}, "3D"), ({"picture_source": "footage"}, "không vẽ"), ({"content_type": "vietsub"}, "không vẽ")):
            v = _video(f"Kênh {why} {list(cfg)[0]}", cfg)
            with mock.patch.object(picbatch.gates, "on", return_value=False):
                self.assertIn(why, picbatch.fits(db.get_video(v), "images"), cfg)
        v = _video("Kênh duyệt")
        with mock.patch.object(picbatch.gates, "on", return_value=True):
            self.assertIn("duyệt", picbatch.fits(db.get_video(v), "images"))
            self.assertEqual(picbatch.fits(db.get_video(v), "voice"), "")   # its voices may still run in a batch
        done = _video("Kênh xong")
        db.update_video(done, status="published")
        with self.assertRaises(ValueError):
            picbatch.create([done], "rent", ["images"])

    def test_voices_chosen_with_pictures_are_read_first_on_their_api_and_the_pictures_wait_for_them(self):
        a, b = _video("Kênh A"), _video("Kênh B")
        _stop_at(a, "voice")
        with mock.patch.object(picbatch, "_voice_machine", return_value="api:elevenlabs"):
            picbatch.create([a, b], "rent", ["images", "voice"])
        m = db.get_video(a)["meta"]
        self.assertEqual(m["steps"]["voice"]["machine"], "api:elevenlabs")
        self.assertNotIn("step_wait", m)
        self.assertEqual(db.get_video(a)["status"], "queued")   # on to read its voices
        self.assertEqual(picbatch.load()["arrived"], [])        # not there for the pictures before its voices
        self.assertFalse(picbatch.pictures_before_voice(a))

    def test_the_sound_half_waits_for_every_video_and_none_holds_a_gpu_meanwhile(self):
        for x in db.list_videos():   # (the other tests' videos left queued)
            db.update_video(x["id"], status="cancelled")
        a, b = _video("Kênh A"), _video("Kênh B")
        _stop_at(a, "sfx")
        picbatch.create([a, b], "rent", ["sfx", "sound"])
        for v in (a, b):
            m = db.get_video(v)["meta"]
            self.assertEqual(m["steps"]["sfx"]["machine"], "rent")
            self.assertEqual(m["steps"]["sound"]["machine"], "rent")
        self.assertEqual(db.get_video(a)["status"], "gate")      # held: b is not there yet
        self.assertTrue(picbatch.holding(a))
        self.assertTrue(picbatch.audio_pending(b))
        db.update_video(b, status="queued")
        with mock.patch.object(jobs, "_rent_ahead", return_value=True), mock.patch.object(jobs, "load_storyboard", return_value={"scenes": []}):
            self.assertFalse(jobs._gpu_wanted())                  # b reads its voices: no rented GPU waits for it
        picbatch.audio_arrive(a, "sound")                          # (not its first sound step: no hold there)
        db.update_video(b, status="running")
        picbatch.audio_arrive(b, "sfx")                            # the last one: goes on, the others queued
        self.assertEqual(picbatch.load()["audio"]["state"], "running")
        self.assertEqual(db.get_video(a)["status"], "queued")
        self.assertFalse(picbatch.audio_pending(a))

    def test_music_made_already_is_made_again_with_the_old_one_kept(self):
        m = _video("Kênh Đức")
        steps._save(m, steps={"images": {"machine": "local", "confirmed_at": 1, "done_at": 2},
                              "sound": {"machine": "local", "confirmed_at": 1, "done_at": 3},
                              "render": {"machine": "local", "confirmed_at": 1, "done_at": 4},
                              "thumb": {"machine": "peer:x", "confirmed_at": 1}}, step_wait={"step": "thumb"})
        db.update_video(m, status="gate", stage="check")
        proj = jobs.project_dir(m)
        (proj / "music.mp3").write_bytes(b"old")
        picbatch.create([m], "peer:may-4090", ["sound", "render"])
        got = db.get_video(m)
        self.assertEqual(got["status"], "queued")
        self.assertFalse((proj / "music.mp3").exists())
        self.assertTrue((proj / "music.before_batch.mp3").exists())
        st = got["meta"]["steps"]
        self.assertEqual(st["sound"]["machine"], "peer:may-4090")
        self.assertFalse(st["sound"].get("done_at"))
        self.assertNotIn("thumb", st)


class ReviewFixes(unittest.TestCase):
    def setUp(self):
        db.init()
        picbatch.STATE.unlink(missing_ok=True)
        for x in db.list_videos():
            db.update_video(x["id"], status="cancelled")

    def test_a_finished_film_whose_music_is_made_again_is_queued(self):
        m = _video("Kênh phim xong")
        steps._save(m, steps={"sound": {"machine": "local", "confirmed_at": 1, "done_at": 3}})
        db.update_video(m, status="review")
        picbatch.create([m], "peer:may-4090", ["sound"])
        self.assertEqual(db.get_video(m)["status"], "queued")

    def test_flow_channels_are_not_drawn_in_a_batch(self):
        v = _video("Kênh Flow")
        with mock.patch("app.flowdraw.on", return_value=True), mock.patch.object(picbatch.gates, "on", return_value=False):
            self.assertIn("Flow", picbatch.fits(db.get_video(v), "images"))

    def test_the_batchs_music_go_does_not_run_the_sound_effects(self):
        v = _video("Kênh chỉ nhạc")
        steps._save(v, steps={**db.get_video(v)["meta"]["steps"], "sound": {"machine": "rent", "confirmed_at": 5, "auto": False, "by": "lô"}})
        with mock.patch.object(steps, "problems", return_value=[]):
            with self.assertRaises(steps.StepStop):
                steps.before(v, "sfx", {})

    def test_a_drawing_video_stopped_on_the_way_ends_the_drawing(self):
        a, b = _video("Kênh A"), _video("Kênh B")
        picbatch.create([a, b], "rent", ["images"])
        db.update_video(a, status="running")
        picbatch.arrive(a)
        db.update_video(b, status="error")
        db.update_video(a, status="gate")   # stopped on the way (its pictures' checks)
        picbatch._seen["at"] = 0
        picbatch.recheck()
        self.assertEqual(picbatch.load()["state"], "done")
        self.assertNotIn("pictures_first", db.get_video(a)["meta"])

    def test_cancel_takes_back_the_batchs_go_for_steps_not_begun(self):
        a, b = _video("Kênh A"), _video("Kênh B")
        picbatch.create([a, b], "rent", ["images", "sfx", "sound"])
        self.assertTrue(steps.confirmed(db.get_video(a)["meta"], "sfx"))
        picbatch.cancel()
        self.assertFalse(steps.confirmed(db.get_video(a)["meta"], "sfx"))
        self.assertFalse(steps.confirmed(db.get_video(a)["meta"], "sound"))

    def test_a_manual_pause_gives_back_the_rented_machine_of_a_drawing_batch(self):
        with mock.patch.object(picbatch, "keeps_rental", return_value=True), mock.patch.dict(jobs._pause, {"manual": True, "until": time.time() + 60}):
            self.assertFalse(jobs._gpu_wanted())

    def test_a_video_stopped_at_the_old_sound_stop_arrives_for_its_sound_effects(self):
        a = _video("Kênh cũ A")
        _stop_at(a, "sound")
        picbatch.create([a], "rent", ["sfx"])
        self.assertIn(a, picbatch.load()["audio"]["arrived"])
        self.assertEqual(picbatch.load()["audio"]["state"], "running")

    def test_music_from_the_library_keeps_its_own_machine(self):
        v = _video("Kênh nhạc thư viện", {"music_provider": "library"})
        _stop_at(v, "sound")
        with mock.patch.object(steps, "needs", return_value={"kinds": ["local"], "api": ""}):
            picbatch.create([v], "rent", ["sound"])
        self.assertEqual(db.get_video(v)["meta"]["steps"]["sound"]["machine"], "local")


class ScriptsSideBySide(unittest.TestCase):
    def setUp(self):
        db.init()
        for x in db.list_videos():
            db.update_video(x["id"], status="cancelled")

    def test_videos_waiting_for_a_script_get_it_written_beside_the_queues_video(self):
        busy = db.create_video(db.save_channel(None, "Kênh bận", {}), "bận")
        cid = db.save_channel(None, "Kênh viết", {})
        a, b, c = (db.create_video(cid, f"chờ {k}") for k in range(3))
        started = []
        with mock.patch.dict(jobs._worker, {"vid": busy}), mock.patch.object(jobs, "_ahead_job", side_effect=lambda v, w: started.append((v, w))), \
                mock.patch.object(jobs.threading, "Thread", side_effect=lambda target, args, **k: mock.Mock(start=lambda: target(*args))):
            for _ in range(4):
                jobs._writers_once()
        self.assertEqual(started, [(a, True), (b, True)])   # two beside the queue's own (script_parallel)
        self.assertEqual(db.get_video(c)["status"], "queued")
        jobs._writers.clear()


class SplitSteps(unittest.TestCase):
    def setUp(self):
        db.init()

    def test_sound_effects_and_music_are_steps_of_their_own(self):
        self.assertLess(steps.ORDER.index("sfx"), steps.ORDER.index("sound"))
        self.assertEqual(steps.TITLE["sfx"], "Tiếng động")
        self.assertEqual(steps.TITLE["sound"], "Nhạc nền")
        self.assertFalse(steps.applies("sfx", {"sfx": False}, {}))

    def test_a_sound_step_let_run_before_the_split_lets_the_sound_effects_run_too(self):
        v = _video("Kênh cũ")
        steps._save(v, steps={**db.get_video(v)["meta"]["steps"], "sound": {"machine": "peer:may", "confirmed_at": 5, "auto": False}})
        with mock.patch.object(steps, "problems", return_value=[]):
            got = steps.before(v, "sfx", {})
        self.assertEqual(got, "peer:may")

    def test_the_pipeline_holds_the_batch_at_the_right_places(self):
        src = inspect.getsource(jobs._run_pipeline)
        self.assertLess(src.index("picbatch.pictures_before_voice(vid)"), src.index('steps.before(vid, "voice"'))
        self.assertLess(src.index('steps.before(vid, "voice"'), src.index("_join_voices(vid)   # (read beside"))
        self.assertLess(src.index('steps.before(vid, "images"'), src.index("_batch_pictures_stop(vid"))
        self.assertLess(src.index('picbatch.audio_arrive(vid, "sfx"'), src.index('steps.before(vid, "sfx"'))
        self.assertLess(src.index('steps.before(vid, "sfx"'), src.index('steps.before(vid, "sound"'))


if __name__ == "__main__":
    unittest.main()
