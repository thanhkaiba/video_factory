"""Scenes written as AI-drawn maps become exact maps from real geography (owner, 2026-12-19)."""
import unittest
from unittest import mock

from app.pipeline import script


class RealMaps(unittest.TestCase):
    def test_map_pictures_become_real_maps_and_others_stay_pictures(self):
        sb = {"title": "Hormuz", "scenes": [
            {"narration": "a", "image_prompt": "A tanker crew on deck at dawn"},
            {"narration": "b", "image_prompt": "A glowing red line on a dark navy world map through the Strait of Hormuz"},
            {"narration": "c", "image_prompt": "Dark map of the Gulf", "graphic": {"kind": "chart_bar"}},
            {"narration": "d", "image_prompt": "Three dots on a digital map of the strait"},
        ]}
        answer = {"maps": [{"i": 1, "title": "ホルムズ海峡", "subtitle": "", "stops": [
            {"name": "ラス・タヌラ", "lat": 26.6, "lon": 50.2, "hot": False}, {"name": "ホルムズ海峡", "lat": 26.5, "lon": 56.3, "hot": True}]},
            {"i": 3, "title": "海峡", "subtitle": "", "stops": [{"name": "x", "lat": 26.0, "lon": 56.0, "hot": True}]}]}
        with mock.patch.object(script, "_ask", return_value=answer):
            n = script.real_maps({"config": {"language": "ja"}}, sb, log=lambda m: None)
        self.assertEqual(n, 1)
        self.assertEqual(sb["scenes"][1]["graphic"]["kind"], "map_route_full")
        self.assertNotIn("graphic", sb["scenes"][0])
        self.assertEqual(sb["scenes"][2]["graphic"]["kind"], "chart_bar")   # kept
        self.assertNotIn("graphic", sb["scenes"][3])   # one place only: no map, the picture stays

    def test_a_picture_kept_is_not_asked(self):
        sb = {"scenes": [{"narration": "b", "image_prompt": "a map"}]}
        with mock.patch.object(script, "_ask") as ask:
            self.assertEqual(script.real_maps({"config": {}}, sb, log=lambda m: None, skip=lambda i: True), 0)
        ask.assert_not_called()


if __name__ == "__main__":
    unittest.main()
