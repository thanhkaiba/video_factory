"""The image director in parts (Tập 5, 2026-12-09): an answer for 70 scenes came back cut off twice and the whole
direction - each scene's feeling, pace and who reads it - was skipped. A part cut off is halved, never skipped."""
import unittest
from unittest import mock

from tests import isolate

isolate.data("vf_directparts_")

from app.pipeline import script  # noqa: E402


def _answer(system, prompt, schema, max_tokens=32000, **kw):
    import re

    a, b = map(int, re.search(r"indexes from (\d+) to (\d+)", prompt).groups())
    if b - a + 1 > 6:   # too long an answer: cut off
        raise script.ScriptError("Claude Code không trả về JSON hợp lệ: , medium height and lean")
    return {"setting": "a village", "cast": [{"name": f"P{a}", "look": "x"}], "places": [], "factions": [], "anachronisms": [],
            "prompts": [{"index": i, "image_prompt": f"scene {i} drawn as directed here", "cast": [], "pace": "slow",
                         "delivery": "sad"} for i in range(a, b + 1)]}


class DirectPartsTest(unittest.TestCase):
    def test_a_cut_off_part_is_halved_and_every_scene_directed(self):
        ch = {"id": 1, "name": "k", "config": {"language": "vi", "content_type": "story"}}
        sb = {"title": "t", "scenes": [{"narration": f"câu {i}", "image_prompt": f"old {i}"} for i in range(80)]}
        said = []
        with mock.patch.object(script, "_ask", side_effect=_answer):
            script.direct_images(ch, sb, log=said.append)
        self.assertTrue(all(sc.get("delivery") == "sad" and sc.get("pace") == "slow" for sc in sb["scenes"]))
        self.assertTrue(any("chia đôi" in s for s in said))
        self.assertTrue(any("(80/80 cảnh)" in s for s in said))
        self.assertEqual(sorted(int(s.split("cảnh ")[1].split("–")[0]) for s in said if s.startswith("Đạo diễn hình ảnh: xong")),
                         list(range(1, 81, 5)))
        self.assertEqual({c["name"] for c in sb.get("cast") or []} >= {"P0"}, True)


if __name__ == "__main__":
    unittest.main()
