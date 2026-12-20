"""A video stops before each of its steps (the owner, 2026-12-09) and runs each on the machine he picks; its auto switch
runs the rest without stopping. A restart never asks again for a step already let run, and never makes its finished
work again; the channel's gates_auto never skips these stops."""
import time
import unittest
from unittest import mock

from tests import isolate  # noqa: E402

isolate.data("vf_steps_test_")   # never the app's real data (tests/isolate.py)

from app import config, db, gates, jobs, steps  # noqa: E402

_real_problems = steps.problems
_no_problems = mock.patch.object(steps, "problems", return_value=[])   # the machines here lack nothing (and no peer is asked)


def setUpModule():
    _no_problems.start()


def tearDownModule():
    _no_problems.stop()


def _video(cfg: dict | None = None, begin: bool = True, auto: bool = False) -> int:
    db.init()
    cid = db.save_channel(None, "Kênh thử bước", cfg or {})
    vid = db.create_video(cid, "Tập thử")
    if begin:
        steps.begin(vid, auto=auto)
    return vid


def _meta(vid: int) -> dict:
    return db.get_video(vid)["meta"]


class Order(unittest.TestCase):
    def test_the_owners_order(self):
        self.assertEqual([steps.TITLE[s] for s in steps.ORDER],
                         ["Chủ đề", "Kịch bản", "Dựng khung", "Ảnh", "Giọng", "Clip", "Tiếng động", "Nhạc nền", "Ghép video",
                          "Thumbnail+Short", "Đăng"])

    def test_the_pipeline_meets_its_stops_in_that_order(self):
        """run_pipeline calls steps.before for each step in the owner's order (the thumbnail after the render)."""
        import inspect

        src = inspect.getsource(jobs._run_pipeline)
        at = [src.index(f'steps.before(vid, "{s}"') for s in ("topic", "script", "voice", "frame", "images", "clips", "sfx", "sound", "render", "thumb")]
        self.assertEqual(at, sorted(at))
        self.assertLess(src.index('steps.before(vid, "render"'), src.index("render.assemble("))
        self.assertLess(src.index("render.assemble("), src.index('steps.before(vid, "thumb"'))


class Stops(unittest.TestCase):
    def setUp(self):
        self.vid = _video()

    def test_creating_the_video_lets_its_first_step_run(self):
        self.assertTrue(steps.stepwise(_meta(self.vid)))
        cfg = {}
        self.assertEqual(steps.before(self.vid, "topic", cfg), "local")
        self.assertEqual(steps.before(self.vid, "script", cfg), "local")   # and the script (owner, 2026-12-09)

    def test_a_step_not_let_run_stops_the_video_and_says_so(self):
        with mock.patch.object(db, "notify") as bell:
            with self.assertRaises(steps.StepStop):
                steps.before(self.vid, "voice", {})
            with self.assertRaises(steps.StepStop):   # the run comes again (a restart): one bell, not two
                steps.before(self.vid, "voice", {})
        self.assertEqual(bell.call_count, 1)
        self.assertEqual(_meta(self.vid)["step_wait"]["step"], "voice")
        self.assertTrue(isinstance(steps.StepStop("x"), gates.GateStop))   # the run stops as at a review stop: GPU given back

    def test_run_this_step_on_the_chosen_machine(self):
        with self.assertRaises(steps.StepStop):
            steps.before(self.vid, "voice", {})
        got = steps.confirm(self.vid, "voice", "peer:may-4090")
        self.assertFalse(got["resume"])   # (the video is not marked "gate" in this test)
        cfg = {"where": {"voice": "local", "image": "rent"}}
        self.assertEqual(steps.before(self.vid, "voice", cfg), "peer:may-4090")
        self.assertEqual(cfg["where"], {"voice": "peer", "image": "rent"})
        self.assertEqual(cfg["where_peer"], {"voice": "may-4090"})
        o = config.channel_overrides(cfg, "voice")
        self.assertTrue(o["peer_step"])
        self.assertEqual(o["peer_pick"], "may-4090")
        self.assertFalse(o["gpu_rent"])
        self.assertNotIn("peer_step", config.channel_overrides(cfg, "image"))   # the pictures' step is not sent as jobs
        self.assertIsNone(_meta(self.vid).get("step_wait"))

    def test_a_stale_page_cannot_run_another_step(self):
        with self.assertRaises(steps.StepStop):
            steps.before(self.vid, "voice", {})
        with self.assertRaises(LookupError):
            steps.confirm(self.vid, "images", "rent")
        with self.assertRaises(ValueError):
            steps.confirm(self.vid, "voice", "peer:")

    def test_a_confirmed_stop_resumes_a_stopped_video(self):
        with self.assertRaises(steps.StepStop):
            steps.before(self.vid, "sound", {})
        db.update_video(self.vid, status="gate")
        self.assertTrue(steps.confirm(self.vid, "sound", "rent")["resume"])
        self.assertTrue(steps.waiting_confirmed(self.vid))   # the run's stop handler queues it if it was mid-stop
        steps.before(self.vid, "sound", {})
        self.assertFalse(steps.waiting_confirmed(self.vid))

    def test_a_step_that_failed_can_be_run_again_on_another_machine(self):
        # #129, 2026-12-19: its sound step failed on the 4090, which then went off; the page could not move it here
        with self.assertRaises(steps.StepStop):
            steps.before(self.vid, "sound", {})
        steps.confirm(self.vid, "sound", "peer:may-4090")
        steps.before(self.vid, "sound", {})   # started there
        db.update_video(self.vid, status="error", error="Máy may-4090 tắt")
        view = steps.view(self.vid, with_options=False)
        self.assertEqual(view["waiting"]["step"], "sound")
        self.assertTrue(view["waiting"]["failed"])
        got = steps.confirm(self.vid, "sound", "local")
        self.assertTrue(got["resume"])   # (the endpoint queues it again)
        self.assertEqual(_meta(self.vid)["steps"]["sound"]["machine"], "local")
        with self.assertRaises(LookupError):   # but never a step it did not fail at
            db.update_video(self.vid, status="error")
            steps.confirm(self.vid, "images", "local")

    def test_steps_confirmed_ahead_do_not_requeue_a_video_waiting_at_the_storyboard(self):
        m = _meta(self.vid)   # every step confirmed ahead (as a trial is set up), none started
        st = {**m["steps"], **{s: {"machine": "local", "confirmed_at": 1.0} for s in ("voice", "frame", "images")}}
        db.update_video(self.vid, meta={**m, "steps": st, "step_wait": None, "gate": {"step": "board", "stopped": True, "opened": 1.0}})
        self.assertFalse(steps.waiting_confirmed(self.vid))
        m = _meta(self.vid)
        db.update_video(self.vid, meta={**m, "gate_answer": {"step": "board", "action": "go"}})
        self.assertTrue(steps.waiting_confirmed(self.vid))

    def test_the_channels_gates_auto_never_skips_these_stops(self):
        vid = _video({"gates_auto": True, "owner_gates": True})
        self.assertTrue(gates.auto(vid))   # (its review stops inside a step pass, as before)
        with self.assertRaises(steps.StepStop):
            steps.before(vid, "images", {})

    def test_a_video_begun_before_the_stops_runs_as_before(self):
        vid = _video(begin=False)
        self.assertEqual(steps.before(vid, "voice", {}), "")
        self.assertTrue(steps.passes(vid, "publish"))
        # it is adopted only when it has begun nothing yet
        self.assertFalse(steps.stepwise(steps.adopt(vid, fresh=False)))
        self.assertTrue(steps.stepwise(steps.adopt(vid, fresh=True)))

    def test_the_previous_step_is_marked_done_at_the_next_stop(self):
        steps.before(self.vid, "script", {})
        with self.assertRaises(steps.StepStop):
            steps.before(self.vid, "voice", {})
        self.assertTrue(_meta(self.vid)["steps"]["script"].get("done_at"))


class Auto(unittest.TestCase):
    def test_auto_mode_runs_every_step_on_its_machine_without_stopping(self):
        vid = _video({"where": {"voice": "rent", "image": "local"}}, auto=True)
        cfg = dict(db.get_video(vid) and db.get_channel(db.get_video(vid)["channel_id"])["config"])
        self.assertEqual(steps.before(vid, "voice", cfg), "rent")   # the channel's Xưởng by default
        self.assertEqual(steps.before(vid, "images", cfg), "local")
        st = _meta(vid)["steps"]
        self.assertTrue(st["voice"]["auto"])
        self.assertTrue(steps.passes(vid, "publish"))

    def test_auto_mode_passes_the_review_stops_too_even_the_storyboard(self):
        vid = _video(auto=True)
        self.assertTrue(gates.auto(vid))
        got = gates.ask(vid, "board", [{"id": "0"}], lambda m: None, hold=True)
        self.assertTrue(got["auto"])

    def test_without_auto_the_storyboard_still_waits(self):
        vid = _video()
        with mock.patch.object(db, "notify"):
            with self.assertRaises(gates.GateStop):
                gates.ask(vid, "board", [{"id": "0"}], lambda m: None, hold=True)

    def test_turning_auto_on_at_a_stop_runs_that_step_now(self):
        vid = _video({"where": {"image": "rent"}})
        with self.assertRaises(steps.StepStop):
            steps.before(vid, "images", {})
        db.update_video(vid, status="gate")
        got = steps.set_auto(vid, True, {"images": "peer:may-5070"})
        self.assertTrue(got["resume"])
        cfg = {}
        self.assertEqual(steps.before(vid, "images", cfg), "peer:may-5070")
        steps.set_auto(vid, False)
        with self.assertRaises(steps.StepStop):
            steps.before(vid, "clips", {})

    def test_the_warning_says_what_the_rest_costs(self):
        vid = _video({"where": {"voice": "rent"}, "tts_engine": "voxcpm"})
        ctx = ({"scenes": 10, "voice_s": 90, "chars": 1300, "motion": 0, "lipsync": 0, "lipsync_windows": 0, "tracks": 1,
                "cast": 2, "places": 2, "source": "target"}, {"rent": [], "videos": [], "cid": None}, {}, {})
        cfg = db.get_channel(db.get_video(vid)["channel_id"])["config"]
        with mock.patch("app.pipeline.tts.engine_for", return_value="voxcpm"):
            r = steps.remaining(vid, cfg, _meta(vid), ctx, False, {})
        self.assertIn("không ai duyệt", r["warning"])
        self.assertIn("Giọng", r["warning"])
        self.assertGreater(r["gpu_usd"], 0)   # the voice on the rented GPU, its boot included


class Restart(unittest.TestCase):
    def test_a_restart_resumes_without_asking_again(self):
        vid = _video()
        with self.assertRaises(steps.StepStop):
            steps.before(vid, "voice", {})
        steps.confirm(vid, "voice", "local")
        steps.before(vid, "voice", {})
        db.update_video(vid, status="running", stage="voice")
        jobs.requeue_interrupted()   # the app restarted mid-step
        self.assertEqual(db.get_video(vid)["status"], "queued")
        self.assertEqual(steps.before(vid, "voice", {}), "local")   # not asked again
        with self.assertRaises(steps.StepStop):   # the next one is
            steps.before(vid, "frame", {})

    def test_a_video_waiting_at_a_stop_stays_there_after_a_restart(self):
        vid = _video()
        with self.assertRaises(steps.StepStop):
            steps.before(vid, "images", {})
        db.update_video(vid, status="gate")
        jobs.requeue_interrupted()
        self.assertEqual(db.get_video(vid)["status"], "gate")

    def test_the_render_is_not_made_again_at_the_thumbnails_stop(self):
        vid = _video()
        proj = jobs.project_dir(vid)
        proj.mkdir(parents=True, exist_ok=True)
        (proj / "final.mp4").write_bytes(b"x")
        jobs._keep_rendered(vid, proj, {"duration": 61.0, "scenes": 9, "chapters": ""}, [])
        got = jobs._rendered(vid, proj)
        self.assertEqual(got["meta"]["duration"], 61.0)
        # the owner asked for the pictures again: the kept render no longer counts
        db.update_video(vid, meta={**_meta(vid), "redrawn": 1})
        self.assertIsNone(jobs._rendered(vid, proj))
        jobs._keep_rendered(vid, proj, {"duration": 61.0}, [])
        time.sleep(0.01)
        (proj / "final.mp4").write_bytes(b"made again")   # another render since
        import os
        os.utime(proj / "final.mp4", (time.time() + 5, time.time() + 5))
        self.assertIsNone(jobs._rendered(vid, proj))


class Preflight(unittest.TestCase):
    """What a step needs is checked at its stop on the machine chosen for it (app/preflight_steps.py), a peer's on the
    peer: Rơm Vàng's voice and sounds are meant for the 4090/5070, so this PC's lack of VoxCPM2 or CLAP never stops them."""

    def test_the_chosen_machine_is_checked_not_this_one(self):
        from app import peerjob, preflight_steps

        seen = []

        def check(step, cfg, where=None):
            seen.append((step, where, (cfg.get("where") or {}).get("voice")))
            return ["VoxCPM2 chưa cài trên máy"] if where == "local" else []

        with mock.patch.object(preflight_steps, "check", side_effect=check), \
                mock.patch.object(peerjob, "preflight", return_value=[]) as remote:
            self.assertEqual(_real_problems("voice", {}, "peer:may-4090"), [])
            self.assertEqual(_real_problems("voice", {}, "local"), ["VoxCPM2 chưa cài trên máy"])
            self.assertEqual(_real_problems("topic", {}, "local"), [])
        self.assertEqual(seen[0], ("voice", "peer", "peer"))
        remote.assert_called_once()
        self.assertEqual(remote.call_args[0][:2], ("may-4090", "voice"))

    def test_a_machine_that_lacks_something_stops_the_video_at_the_step(self):
        vid = _video()
        with self.assertRaises(steps.StepStop):
            steps.before(vid, "sound", {})
        steps.confirm(vid, "sound", "local")
        with mock.patch.object(steps, "problems", return_value=["chưa có CLAP"]), mock.patch.object(db, "notify") as bell:
            with self.assertRaises(steps.StepStop) as e:
                steps.before(vid, "sound", {})
        self.assertIn("chưa có CLAP", str(e.exception))
        bell.assert_called_once()
        w = _meta(vid)["step_wait"]
        self.assertEqual((w["step"], w["machine"], w["problems"]), ("sound", "local", ["chưa có CLAP"]))
        self.assertFalse(steps.confirmed(_meta(vid), "sound"))
        steps.confirm(vid, "sound", "peer:may-5070")   # another machine: it runs there
        self.assertEqual(steps.before(vid, "sound", {}), "peer:may-5070")
        # taken up again after a restart: not checked again
        with mock.patch.object(steps, "problems", return_value=["chưa có CLAP"]) as again:
            self.assertEqual(steps.before(vid, "sound", {}), "peer:may-5070")
        again.assert_not_called()

    def test_auto_mode_stops_too_when_the_machine_lacks_something(self):
        vid = _video(auto=True)
        with mock.patch.object(steps, "problems", return_value=["thiếu ACE-Step"]), mock.patch.object(db, "notify"):
            with self.assertRaises(steps.StepStop):
                steps.before(vid, "sound", {})
        self.assertEqual(_meta(vid)["step_wait"]["step"], "sound")

    def test_the_chooser_shows_what_each_machine_lacks(self):
        rows = steps.options("images", {}, {}, {"comfy": True}, [{"name": "may-4090", "free": True, "jobs": 1, "can": {"comfy": True}}],
                             {"enabled": True, "live": False}, pre=lambda mid: ["thiếu model Klein"] if mid == "local" else [])
        by = {r["id"]: r for r in rows}
        self.assertFalse(by["local"]["ok"])
        self.assertEqual(by["local"]["problems"], ["thiếu model Klein"])
        self.assertTrue(by["peer:may-4090"]["ok"])

    def test_a_peer_is_asked_on_the_peer(self):
        from app import peerjob, peers

        p = {"name": "may-4090", "url": "https://may-4090.example:8765", "free": True, "jobs": 1, "can": {"voxcpm": True}}
        with mock.patch.object(peers, "scan", return_value=[p]), \
                mock.patch.object(peers, "_get", return_value={"problems": ["VoxCPM2 chưa cài trên máy"]}) as get:
            peerjob._PRE.clear()
            got = peerjob.preflight("may-4090", "voice", {"tts_engine": "voxcpm", "big": "x" * 5000})
            peerjob.preflight("may-4090", "voice", {"tts_engine": "voxcpm", "big": "x" * 5000})   # kept a minute
        self.assertEqual(got, ["máy may-4090: VoxCPM2 chưa cài trên máy"])
        self.assertEqual(get.call_count, 1)
        self.assertIn("/api/peer/preflight?step=voice", get.call_args[0][0])
        self.assertNotIn("xxxxx", get.call_args[0][0])   # only the small settings travel
        old = {**p, "jobs": 0}
        with mock.patch.object(peers, "scan", return_value=[old]):
            self.assertEqual(peerjob.preflight("may-4090", "image", {}), [])   # its ComfyUI draws; nothing to ask
            self.assertTrue(peerjob.preflight("may-4090", "voice", {}))       # but it cannot take the voice


class SceneReview(unittest.TestCase):
    """The scene-by-scene page (scenereview.py) at a step's stop: its link, its bell, its approve, its marks."""

    def test_the_stop_after_the_voices_links_their_scene_page_and_rings(self):
        vid = _video()
        steps.before(vid, "topic", {})
        st = dict(_meta(vid)["steps"])
        st["voice"] = {"machine": "local", "confirmed_at": time.time()}
        db.update_video(vid, title="Tập 5", meta={**_meta(vid), "steps": st})
        with mock.patch.object(db, "notify") as bell:
            with self.assertRaises(steps.StepStop):
                steps.before(vid, "clips", {})   # (the voices come after the pictures: owner, 2026-12-20)
        kind, text = bell.call_args[0][1:3]
        self.assertEqual(kind, "review")   # the voices wait for the owner's ears
        self.assertEqual(text, "Tập 5: xong Giọng — chọn máy cho bước Clip")
        self.assertEqual(bell.call_args[1]["link"], f"#/v/{vid}")
        with mock.patch.object(steps, "here_can", return_value={}), mock.patch.object(steps, "_rent_info", return_value={"enabled": False, "live": False}), \
                mock.patch("app.peers.scan", return_value=[]), mock.patch.object(steps, "_context", side_effect=RuntimeError):
            w = steps.view(vid)["waiting"]
        self.assertEqual(w["prev"]["review"]["href"], f"#/review/{vid}?step=voice")
        # approved there: the next stop only says "chọn máy"
        db.update_video(vid, meta={**_meta(vid), "review_ok": {"voice": time.time()}, "step_wait": None})
        with mock.patch.object(db, "notify") as bell:
            with self.assertRaises(steps.StepStop):
                steps.before(vid, "clips", {})
        self.assertEqual(bell.call_args[0][1], "step")

    def test_approving_the_scene_page_lets_the_next_step_run(self):
        vid = _video({"where": {"clip": "rent"}})
        st = {"topic": {"machine": "local", "confirmed_at": 1}, "voice": {"machine": "local", "confirmed_at": 2}}
        db.update_video(vid, meta={**_meta(vid), "steps": st})
        with mock.patch.object(db, "notify"), self.assertRaises(steps.StepStop):
            steps.before(vid, "clips", {})   # (the stop after the voices: the clips')
        db.update_video(vid, status="gate")
        self.assertEqual(steps.approved(vid, "images"), {})   # another step's page: not this stop
        got = steps.approved(vid, "voice")
        self.assertEqual(got, {"step": "clips", "resume": True})
        self.assertEqual(_meta(vid)["steps"]["clips"]["machine"], "rent")   # the channel's machine for it

    def test_marked_scenes_are_set_aside_to_be_made_again(self):
        from app import scenereview

        vid = _video()
        proj = jobs.project_dir(vid)
        sb = {"title": "t", "scenes": [{"narration": "a"}, {"narration": "b", "sfx": "door"}]}
        jobs.save_storyboard(vid, sb)
        for i in range(2):
            audio, img = jobs.scene_files(vid, i)
            audio.parent.mkdir(parents=True, exist_ok=True)
            img.parent.mkdir(parents=True, exist_ok=True)
            audio.write_bytes(b"RIFF")
            img.write_bytes(b"PNG")
        (proj / "sfx").mkdir(exist_ok=True)
        (proj / "sfx" / "001.mp3").write_bytes(b"ID3")
        (proj / "final.mp4").write_bytes(b"x")
        db.update_video(vid, meta={**_meta(vid), "rendered": {"at": 1}})
        scenereview.mark(vid, "voice", 0, ["voice"], "đọc chậm lại")
        scenereview.mark(vid, "images", 1, ["image"], "thiếu con chó")
        scenereview.mark(vid, "sound", 1, ["sound"], "tiếng cửa gỗ")
        sb = jobs.load_storyboard(vid)
        lines = []
        self.assertEqual(jobs._take_marks(vid, sb, lines.append), 3)
        self.assertFalse(jobs.scene_files(vid, 0)[0].exists())
        self.assertTrue(jobs.scene_files(vid, 1)[0].exists())
        self.assertFalse(jobs.scene_files(vid, 1)[1].exists())
        self.assertFalse((proj / "sfx" / "001.mp3").exists())
        self.assertFalse((proj / "final.mp4").exists())
        sb = jobs.load_storyboard(vid)
        self.assertEqual(sb["scenes"][1]["owner_fix"], {"image": "thiếu con chó"})
        self.assertEqual(sb["scenes"][1]["sfx_fault"], "tiếng cửa gỗ")
        self.assertNotIn("rendered", _meta(vid))
        self.assertEqual(scenereview.redo(vid, "voice"), {})
        self.assertIn("Làm lại 3 cảnh", lines[0])
        self.assertEqual(jobs._take_marks(vid, sb, lines.append), 0)   # taken once


class Machines(unittest.TestCase):
    peer_new = {"name": "may-4090", "free": True, "lend": True, "jobs": 1, "can": {"voxcpm": True, "mmaudio": True, "comfy": True}}
    peer_old = {"name": "may-5070", "free": True, "lend": True}   # an app from before the job API

    def test_voice_machines(self):
        cfg = {"tts_engine": "voxcpm"}
        with mock.patch("app.pipeline.tts.engine_for", return_value="voxcpm"):
            rows = steps.options("voice", cfg, {}, {"voxcpm": False}, [self.peer_new, self.peer_old], {"enabled": True, "live": False},
                                 est=lambda w: {"hours": {"local": 9.0, "peer": 0.3, "rent": 0.5}[w], "usd": {"local": 0, "peer": 0, "rent": 0.2}[w]})
        by = {r["id"]: r for r in rows}
        self.assertFalse(by["local"]["ok"])
        self.assertIn("chưa cài", by["local"]["why"])
        self.assertTrue(by["peer:may-4090"]["ok"])
        self.assertEqual(by["peer:may-4090"]["hours"], 0.3)
        self.assertFalse(by["peer:may-5070"]["ok"])
        self.assertIn("cập nhật", by["peer:may-5070"]["why"])
        self.assertTrue(by["rent"]["ok"])
        self.assertEqual(by["rent"]["usd"], 0.2)

    def test_an_api_voice_runs_at_its_api_only(self):
        with mock.patch("app.pipeline.tts.engine_for", return_value="elevenlabs"), \
                mock.patch("app.pipeline.tts._provider", return_value={"id": "elevenlabs", "kind": "voice"}):
            rows = steps.options("voice", {}, {}, {}, [self.peer_new], {"enabled": True, "live": False})
        self.assertEqual([r["id"] for r in rows], ["api:elevenlabs"])

    def test_a_busy_peer_and_no_rent_keys(self):
        busy = {**self.peer_new, "free": False, "why": "đang làm video của nó"}
        rows = steps.options("images", {}, {}, {"comfy": True}, [busy], {"enabled": False, "live": False})
        by = {r["id"]: r for r in rows}
        self.assertTrue(by["local"]["ok"])
        self.assertIn("video của nó", by["peer:may-4090"]["why"])
        self.assertFalse(by["rent"]["ok"])

    def test_the_render_runs_here(self):
        self.assertEqual([r["id"] for r in steps.options("render", {}, {}, {}, [self.peer_new], {"enabled": True})], ["local"])

    def test_nothing_is_rented_for_a_step_not_let_run(self):
        from app import rent

        cfg = {"where": {"voice": "rent", "image": "rent", "music": "rent"}, "image_provider": "comfyui", "tts_engine": "voxcpm"}
        meta = {"steps": {"topic": {"machine": "local", "confirmed_at": 1}, "images": {"machine": "rent", "confirmed_at": 2}}}
        with mock.patch("app.pipeline.tts.engine_for", return_value="voxcpm"):
            feats = rent.features_for(steps.effective(cfg, meta))
            self.assertEqual(feats, {"images"})
            self.assertIn("tts", rent.features_for(steps.effective(cfg, {})))   # a video from before the stops: as before

    def test_the_peer_named_for_the_pictures_is_the_only_one_drawn_on(self):
        from app import peers

        around = [{"name": "may-4090", "url": "https://a", "free": True, "comfy_url": "http://a:8188", "lent_to": ""},
                  {"name": "may-5070", "url": "https://b", "free": True, "comfy_url": "http://b:8188", "lent_to": ""}]
        vals = {"helpers_on": True, "help_images": True, "peer_pick": "may-5070"}
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))), \
                mock.patch.object(peers, "scan", return_value=around), \
                mock.patch.object(peers, "_post", return_value={"until": time.time() + 3600}) as post:
            peers._mine.clear()
            peers._refused.clear()
            got = peers.helpers()
        self.assertEqual(got, ["http://b:8188"])
        self.assertEqual(post.call_count, 1)


if __name__ == "__main__":
    unittest.main()
