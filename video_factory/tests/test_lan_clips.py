"""AI clips made by a helper on this network (comfy_helpers), reached directly by its address: no hub, no Storage.

Two fake ComfyUIs over real HTTP (gpubox/tests/fake_comfy.py): this machine's, without the clip model (Wan), and the
helper's, with it.

    python -m pytest tests/test_lan_clips.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (HERE.parent, HERE.parent.parent / "gpubox" / "tests"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from tests import isolate  # noqa: E402

isolate.data("vf_lanclip_test_")   # never the real data folder (tests/isolate.py)

from fake_comfy import FakeComfy  # noqa: E402

from app import config  # noqa: E402
from app.pipeline import images  # noqa: E402


class TestLanClips(unittest.TestCase):
    def setUp(self):
        # never the real machine's settings (VF_DATA_DIR may point at them: a run wrote comfy_helpers "" and
        # gpu_rent off into the 1660's own settings) nor the owner's real machines around (the 4090 on the tailnet)
        from unittest import mock
        from app import helper, peers

        tmp = Path(tempfile.mkdtemp(prefix="vf_lanclip_settings_"))
        for patch in (mock.patch.object(config, "SETTINGS_FILE", tmp / "settings.json"),
                      mock.patch.object(peers, "helpers", lambda: []), mock.patch.object(helper, "machines", lambda kind="images": [])):
            patch.start()
            self.addCleanup(patch.stop)
        self.here, self.helper = FakeComfy(), FakeComfy()
        unet = self.here.models["UNETLoader"]["input"]["required"]["unet_name"][0]
        self.here.models["UNETLoader"]["input"]["required"]["unet_name"][0] = [u for u in unet if not u.startswith("wan2.2")]
        config.save_settings({"comfy_url": self.here.url, "comfy_helpers": self.helper.url, "helpers_on": True, "help_clips": True,
                              "video_workflow": "video_wan2_2_i2v.json", "gpu_rent": False, "cloud_enabled": False})
        # the helper's ComfyUI has every model file the clip workflow names; this machine's has none of Wan's
        wf = images._clip_workflow("x.png", "x", "long", 1)
        for node in wf.values():
            for k, v in (node.get("inputs") or {}).items():
                if isinstance(v, str) and images._MODEL_FILE.search(v):
                    req = self.helper.models.setdefault(node["class_type"], {"input": {"required": {}}})["input"]["required"]
                    req.setdefault(k, [[]])[0].append(v)
                    if not v.startswith("wan2.2"):
                        self.here.models.setdefault(node["class_type"], {"input": {"required": {}}})["input"]["required"].setdefault(k, [[]])[0].append(v)
        for d in (images._helper_bad, images._helper_idle, images._fits):
            d.clear()
        images._leased.clear()

    def tearDown(self):
        self.here.close()
        self.helper.close()

    def picture(self) -> Path:
        from PIL import Image

        d = Path(tempfile.mkdtemp()) / "v1" / "images"
        d.mkdir(parents=True)
        p = d / "scene_003.png"
        Image.new("RGB", (64, 36), (120, 90, 60)).save(p)
        return p

    def test_the_helper_with_the_clip_model_is_found_and_this_machine_is_not(self):
        self.assertFalse(images.clips_here())
        self.assertEqual(images.lan_clip_helpers(), [self.helper.url])

    def test_the_clip_is_made_on_the_helper_and_comes_back(self):
        pic, out = self.picture(), Path(tempfile.mkdtemp()) / "clip.mp4"
        images.animate(pic, "the wind moves the rice", "long", out, seed=4, base=self.helper.url)
        self.assertIn(b"ftyp", out.read_bytes())
        self.assertEqual(len(self.helper.prompts), 1)
        self.assertEqual(self.here.prompts, [])                       # nothing drawn here
        self.assertEqual(self.helper.uploads, ["vf_v1_scene_003.png"])  # the picture went to the helper
        cid = self.helper.prompts[0]["client_id"]
        self.assertTrue(cid.startswith("vfhelp|"))                    # the helper sees it draws for another machine
        self.assertNotIn(self.helper.url, images._leased)             # given back
        self.assertIsNone(getattr(images._tls, "base", None))

    def test_a_busy_or_unreachable_helper_is_not_used(self):
        import json

        # its own work queued (not sent by this machine): busy
        orig = self.helper.server.RequestHandlerClass.do_GET

        def busy(handler):
            if handler.path.startswith("/queue"):
                body = json.dumps({"queue_running": [[1, "theirs", {}, {}, []]], "queue_pending": []}).encode()
                handler.send_response(200)
                handler.send_header("Content-Length", str(len(body)))
                handler.end_headers()
                handler.wfile.write(body)
                return None
            return orig(handler)

        self.helper.server.RequestHandlerClass.do_GET = busy
        try:
            self.assertEqual(images.lan_clip_helpers(), [])
        finally:
            self.helper.server.RequestHandlerClass.do_GET = orig
        images._helper_idle.clear()
        config.save_settings({"comfy_helpers": "http://127.0.0.1:9"})   # nothing there
        self.assertEqual(images.lan_clip_helpers(), [])

    def test_a_helper_without_the_clip_model_is_not_used(self):
        unet = self.helper.models["UNETLoader"]["input"]["required"]["unet_name"][0]
        self.helper.models["UNETLoader"]["input"]["required"]["unet_name"][0] = [u for u in unet if not u.startswith("wan2.2")]
        self.assertEqual(images.lan_clip_helpers(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
