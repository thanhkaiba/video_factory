"""2026-12-19: #133's chart pictures came back from the rented 4090 with garbled digits and were drawn again and again.
A scene written as an AI-drawn chart becomes a chart built in code, like the maps (real_maps)."""
import unittest
from unittest import mock

from app.pipeline import script

CH = {"name": "x", "config": {"language": "ja"}}


def scene(prompt, narration="十月の輸入は四・四パーセント増えました。"):
    return {"narration": narration, "image_prompt": prompt}


class RealCharts(unittest.TestCase):
    def test_chart_pictures_become_code_charts_and_others_stay(self):
        sb = {"title": "t", "scenes": [
            scene("A simple bar chart on a dark navy background: two thick vertical bars"),
            scene("A paper ocean navigation chart spread on the wooden chart table of a ship's bridge"),
            scene("A tanker at sea at dawn"),
            scene("A ring-shaped share chart glowing on a dark navy screen"),
        ]}
        seen = {}

        def ask(system, prompt, schema, max_tokens=0):
            seen["prompt"] = prompt
            return {"graphics": [
                {"i": 0, "kind": "chart_bar", "title": "原油輸入", "subtitle": "", "source": "資源エネルギー庁", "stops": [], "steps": [],
                 "items": [{"label": "前年10月", "value": 100, "display": "100", "highlight": False},
                           {"label": "10月", "value": 104.4, "display": "104.4", "highlight": True}],
                 "left": {"heading": "", "metric": "", "points": [], "tone": ""}, "right": {"heading": "", "metric": "", "points": [], "tone": ""}},
                {"i": 2, "kind": "chart_bar", "title": "x", "subtitle": "", "source": "", "stops": [], "steps": [],   # not asked: ignored
                 "items": [{"label": "a", "value": 1, "display": "1", "highlight": True}, {"label": "b", "value": 2, "display": "2", "highlight": False}],
                 "left": {"heading": "", "metric": "", "points": [], "tone": ""}, "right": {"heading": "", "metric": "", "points": [], "tone": ""}},
            ]}

        with mock.patch.object(script, "_ask", side_effect=ask):
            self.assertEqual(script.real_charts(CH, sb, "brief", lambda *_: None), 1)
        self.assertEqual(sb["scenes"][0]["graphic"]["kind"], "chart_bar")
        self.assertNotIn("graphic", sb["scenes"][2])
        self.assertIn("[0]", seen["prompt"])
        self.assertIn("[3]", seen["prompt"])
        self.assertNotIn("[1]", seen["prompt"])   # a nautical chart is a picture, not data
        self.assertNotIn("[2]", seen["prompt"])

    def test_nothing_asked_when_no_chart(self):
        with mock.patch.object(script, "_ask") as ask:
            self.assertEqual(script.real_charts(CH, {"scenes": [scene("A tanker at sea")]}, "", lambda *_: None), 0)
        ask.assert_not_called()


if __name__ == "__main__":
    unittest.main()
