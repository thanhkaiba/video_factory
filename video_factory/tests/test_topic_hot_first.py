"""2026-12-19: the JP channel's researcher picked a story ten months old that many channels had covered as "timely".
An auto-picked topic is now chosen hot first: rising in the last 14 days, checked against the videos that already explain
it, with the reason logged for the owner."""
import unittest
from unittest import mock

from app import llm
from app.pipeline import script

CH = {"name": "世界経済マップ解説", "config": {"language": "ja", "content_type": "facts", "format": "long", "duration_min": 15,
                                       "niche": "地図で読み解く世界経済", "topics": "海上輸送\n半導体"}}
ANSWER = """TOPIC: 【地図で見る】新しい航路
ANGLE: 地図で比べる
WHY: Tin mới từ 12/12, mới có 2 video tiếng Nhật giải thích.
BRIEF:
- fact (https://example.org)
UNCERTAIN: none"""


class HotFirst(unittest.TestCase):
    def test_an_auto_pick_looks_for_rising_topics_and_their_competition_and_logs_why(self):
        seen, said = {}, []
        with mock.patch.object(llm, "research", side_effect=lambda s, p: (seen.update(p=p) or (ANSWER, True))), \
                mock.patch.object(llm, "describe", return_value="ai"):
            topic, brief = script.research(CH, "", "", [], said.append)
        self.assertIn("LAST 14 DAYS", seen["p"])
        self.assertIn("how many videos", seen["p"])
        self.assertIn("WHY:", seen["p"])
        self.assertEqual(topic, "【地図で見る】新しい航路")
        self.assertIn("WHY: Tin mới", brief)
        self.assertTrue(any("Lý do chọn chủ đề: Tin mới" in x for x in said))

    def test_a_given_topic_asks_no_why(self):
        seen = {}
        with mock.patch.object(llm, "research", side_effect=lambda s, p: (seen.update(p=p) or (ANSWER, True))), \
                mock.patch.object(llm, "describe", return_value="ai"):
            script.research(CH, "半導体", "", [], lambda *_: None)
        self.assertNotIn("WHY:", seen["p"])
        self.assertNotIn("LAST 14 DAYS", seen["p"])


if __name__ == "__main__":
    unittest.main()
