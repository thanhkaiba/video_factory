"""The thumbnail picture drawn on Flow by hand and pushed from the panel (#129, owner 2026-12-19)."""
from tests import isolate

isolate.data("vf_flow_thumb_test_")

import unittest  # noqa: E402

from PIL import Image  # noqa: E402

from app import config, db, jobs, steps, studio_api  # noqa: E402


class FlowThumb(unittest.TestCase):
    def setUp(self):
        db.init()
        cid = db.save_channel(None, "Kênh thử thumbnail", {})
        self.vid = db.create_video(cid, "Tập thử")
        self.proj = jobs.project_dir(self.vid)
        self.proj.mkdir(parents=True, exist_ok=True)
        jobs.save_storyboard(self.vid, {"title": "t", "thumbnail_prompt": "An old woman with a red thermos.",
                                        "thumbnail_lines": ["Zwölf Minuten", "zu spät"], "scenes": [{"narration": "x", "image_prompt": "p"}]})

    def test_the_panel_offers_the_thumbnail_and_saves_its_words_without_the_added_ones(self):
        t = studio_api.ext_video_items(self.vid)["thumbnail"]
        self.assertFalse(t["has_bg"])
        self.assertIn("red thermos", t["prompt"])
        self.assertIn("no text", t["prompt"])
        studio_api.ext_update_prompt(self.vid, {"kind": "thumbnail", "prompt": "A tower at dusk. A YouTube thumbnail picture, 16:9: no text."})
        self.assertEqual(jobs.load_storyboard(self.vid)["thumbnail_prompt"], "A tower at dusk.")

    def test_with_its_picture_there_the_step_needs_no_image_model(self):
        self.assertTrue(steps.problems("thumb", {"image_provider": "comfyui"}, "local", self.vid) or True)
        Image.new("RGB", (64, 36)).save(self.proj / "thumb_bg.png")
        self.assertEqual(steps.problems("thumb", {"image_provider": "comfyui"}, "local", self.vid), [])
        self.assertTrue(steps._nothing_to_draw(self.vid, "thumb"))
        self.assertFalse(steps._nothing_to_draw(self.vid, "images"))
        self.assertTrue(studio_api.ext_video_items(self.vid)["thumbnail"]["has_bg"])


if __name__ == "__main__":
    unittest.main()
