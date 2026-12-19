"""Rơm Vàng on the 1660 (the owner, 2026-12-07): character sheets, places and props are drawn by the owner's other
machines (the peers), never on the 1660 itself nor on the rented GPU; clips, voice, music and lip sync on the rented
GPU; the video put together here. A step's place may now be "peer"."""
import unittest
from unittest import mock

from app import config
from app.pipeline import images


class PeerStepTest(unittest.TestCase):
    def test_a_step_may_run_on_the_peers(self):
        cfg = {"factory": "rent", "where": {"image": "peer"}}
        self.assertEqual(config.step_where(cfg, "image"), "peer")
        self.assertEqual(config.step_where(cfg, "clip"), "rent")
        o = config.channel_overrides(cfg, "image")
        self.assertFalse(o["gpu_rent"])
        self.assertTrue(o["peer_only"] and o["helpers_on"] and o["help_images"])
        self.assertEqual(o["image_workflow"], "flux3_klein_int8.json")
        self.assertTrue(config.channel_overrides(cfg, "clip")["gpu_rent"])
        self.assertNotIn("peer_only", config.channel_overrides(cfg, "clip"))

    def test_music_and_sound_effects_on_a_borrowed_machine(self):
        # the owner, 2026-12-19: "option chế độ gen nhạc vs fx bằng máy mượn": the tick sends the sound step there
        from app import db, steps

        self.assertIn("sound_on_peer", db.CHANNEL_DEFAULTS)
        cfg = {"factory": "local", "where": {"image": "peer", "music": "local"}, "sound_on_peer": True}
        self.assertEqual(config.step_where(cfg, "music"), "peer")
        self.assertEqual(config.step_where(cfg, "voice"), "local")
        o = config.channel_overrides(cfg, "music")
        self.assertTrue(o["peer_step"])
        self.assertFalse(o["gpu_rent"])
        self.assertEqual(steps.default_machine(cfg, "sound"), "peer:*")
        self.assertEqual(config.step_where({**cfg, "sound_on_peer": False}, "music"), "local")

    def test_the_middle_clip_quality(self):
        # the owner, 2026-12-08: clips on the rented GPU "đổi cấu hình sang trung gian": 720p, Wan 2.2's first steps
        # without the 4-step LoRA at real CFG, then the LoRA; the fast 480p 4-step clip stays the default
        cfg = {"factory": "rent", "where": {"image": "peer"}, "clip_quality": "mid"}
        o = config.channel_overrides(cfg, "clip")
        self.assertEqual((o["clip_quality"], o["clip_height"]), ("mid", 720))
        prev = getattr(config._run, "vals", {})
        try:
            config._run.vals = o
            self.assertEqual(config.get("video_workflow"), "video_wan2_2_i2v_hybrid.json")
            wf = images._clip_workflow("x.png", "She lifts the basket.", "long", 7)
            self.assertEqual((wf["12"]["inputs"]["width"], wf["12"]["inputs"]["height"]), (1280, 720))
            steps = sorted((n["inputs"]["start_at_step"], n["inputs"]["end_at_step"], n["inputs"]["cfg"], n["inputs"]["model"][0])
                           for n in wf.values() if n["class_type"] == "KSamplerAdvanced")
            self.assertEqual(steps, [(0, 2, 3.5, "18"), (2, 4, 1.0, "5"), (4, 10000, 1.0, "6")])
            self.assertEqual(wf["18"]["inputs"]["model"], ["1", 0])            # the high-noise model, no LoRA
            self.assertEqual(wf["5"]["inputs"]["model"], ["3", 0])             # then with it
            self.assertEqual(wf["13"]["inputs"]["noise_seed"], 7)
            config._run.vals = config.channel_overrides({**cfg, "clip_quality": ""}, "clip")
            self.assertEqual(config.get("video_workflow"), "video_wan2_2_i2v.json")
        finally:
            config._run.vals = prev

    def test_a_picture_for_the_peers_is_never_drawn_here(self):
        vals = {"peer_only": True, "comfy_url": "http://127.0.0.1:8188", "gpu_rent": False}
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))), \
                mock.patch.object(images, "helpers", return_value=["http://100.1.1.1:8188"]), \
                mock.patch.object(images, "_helper_free", return_value=True):
            with images.drawing_on() as pick:
                self.assertEqual(pick, "http://100.1.1.1:8188")

    def test_no_peer_on_says_so_instead_of_drawing_here(self):
        vals = {"peer_only": True, "comfy_url": "http://127.0.0.1:8188", "gpu_rent": False}
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))), \
                mock.patch.object(images, "helpers", return_value=[]), mock.patch.object(images, "PEER_WAIT", 0.01):
            with self.assertRaises(RuntimeError) as e:
                with images.drawing_on():
                    pass
        self.assertIn("máy", str(e.exception))

    def test_a_peer_busy_with_our_own_pictures_is_waited_for_not_given_up(self):   # #133 2026-12-19
        import threading
        import time as _t

        peer = "http://100.1.1.1:8188"
        vals = {"peer_only": True, "comfy_url": "http://127.0.0.1:8188", "gpu_rent": False}
        got, err = [], []
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))), \
                mock.patch.object(images, "helpers", return_value=[peer]), \
                mock.patch.object(images, "_helper_free", return_value=True), mock.patch.object(images, "PEER_WAIT", 0.3):
            with images.drawing_on(who=136):   # another video of the batch holds the one peer for longer than PEER_WAIT

                def second():
                    try:
                        with images.drawing_on(who=133) as pick:
                            got.append(pick)
                    except RuntimeError as e:
                        err.append(e)

                t = threading.Thread(target=second)
                t.start()
                _t.sleep(0.8)
            t.join(5)
        self.assertEqual(err, [])
        self.assertEqual(got, [peer])

    def test_the_character_sheets_go_to_a_free_peer_too(self):
        """sets._gen drew on this machine's own ComfyUI: on the 1660 (none) every sheet would have failed."""
        from contextlib import contextmanager
        from pathlib import Path
        import tempfile

        from app import jobs, sets
        seen = []

        @contextmanager
        def lease(prefer_helper=False, cancel=None, who=None):
            seen.append("leased")
            yield "http://100.1.1.1:8188"

        def gen(*a, **k):
            seen.append("drawn")
            Path(a[4]).write_bytes(b"png")

        out = Path(tempfile.mkdtemp()) / "x.png"
        with mock.patch.object(images, "drawing_on", lease), mock.patch.object(images, "generate", side_effect=gen),                 mock.patch.object(jobs, "_negative", return_value=""), mock.patch.object(jobs, "_full_prompt", return_value="p"):
            sets._gen({"config": {}}, {"scenes": []}, "a man", 64, 64, out)
        self.assertEqual(seen, ["leased", "drawn"])

    def test_a_peer_that_fails_is_not_replaced_by_this_machine(self):
        vals = {"peer_only": True, "comfy_url": "http://127.0.0.1:8188", "gpu_rent": False}
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))),                 mock.patch.object(images, "_comfy_generate", side_effect=RuntimeError("gone")) as draw:
            images._tls.base = "http://100.1.1.1:8188"
            try:
                with self.assertRaises(Exception):
                    images.generate("a man", "", 64, 64, __import__("pathlib").Path("x.png"), backend="comfyui")
            finally:
                images._tls.base = None
        self.assertEqual(draw.call_count, 1)   # never tried on 127.0.0.1


if __name__ == "__main__":
    unittest.main()


class ApiVoiceNeverRents(unittest.TestCase):
    """2026-12-19: on a machine that rents its GPU work, RO/PL's ElevenLabs voices defaulted to "GPU thuê"."""

    def test_an_api_voice_defaults_to_this_machine(self):
        from unittest import mock

        from app import config, steps
        from app.pipeline import tts

        with mock.patch.object(config, "step_rented", return_value=True), mock.patch.object(config, "step_where", return_value=""):
            with mock.patch.object(tts, "_provider", return_value={"kind": "voice", "driver": "elevenlabs"}):
                self.assertEqual(steps.default_machine({"language": "ro", "tts_engine": "elevenlabs"}, "voice"), "local")
            with mock.patch.object(tts, "_provider", return_value=None):   # a voice model on the GPU: rented as before
                self.assertEqual(steps.default_machine({"language": "ja", "tts_engine": "aivis"}, "voice"), "rent")


class VoiceMustBeChosen(unittest.TestCase):
    """2026-12-19: three channels read by an engine's default voice nobody chose."""

    def test_an_unchosen_voice_stops_the_step(self):
        from app import steps
        from app.pipeline import tts

        with mock.patch.object(tts, "_provider", return_value={"kind": "voice"}):
            self.assertTrue(steps.voice_unchosen({"language": "ro", "tts_engine": "elevenlabs", "tts_voice": ""}))
            self.assertEqual(steps.voice_unchosen({"language": "ro", "tts_engine": "elevenlabs", "tts_voice": "abc"}), "")
            self.assertEqual(steps.voice_unchosen({"language": "ro", "tts_engine": "elevenlabs", "voice_api": True}), "")
        with mock.patch.object(tts, "_provider", return_value=None):
            self.assertTrue(steps.voice_unchosen({"language": "ja", "tts_engine": "aivis", "tts_voice": ""}))
            self.assertEqual(steps.voice_unchosen({"language": "vi", "tts_engine": "vieneu", "tts_voice": ""}), "")
