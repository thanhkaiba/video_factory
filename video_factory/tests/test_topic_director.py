"""The director proposes the next topic from how the earlier videos did (the owner, 2026-12-09): one AI call, kept a few
hours per channel, the YouTube Analytics numbers used when the sign-in allows them and done without when not, the
series' used machinery told, and the chosen proposal's reasons put into the new video's notes for the writer."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import config, db, topic_director as td
from app.pipeline import script, youtube

ANSWER = {"assessment": "Tập 3 giữ người xem 41%, Tập 2 31%: mở đầu bằng xung đột giữ tốt hơn.",
          "keep": ["mở bằng xung đột"], "change": ["bớt cảnh giải thích"],
          "proposals": [{"topic": "Thảo đi chợ phiên", "title": "Tập 5: Chợ phiên", "why": "khán giả hỏi về chợ"},
                        {"topic": "Lâm sửa mái nhà", "title": "Tập 5: Mái nhà", "why": "xung đột trong nhà giữ người xem"},
                        {"topic": "Bà Nhung ốm", "title": "Tập 5: Bà ốm", "why": "tình thân"}]}


class TopicDirector(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(config, "DATA", self.tmp), mock.patch.object(db, "DB_FILE", self.tmp / "f.db"),
                  mock.patch.object(script, "has_key", return_value=True)):
            p.start()
            self.addCleanup(p.stop)
        db.init()
        self.cid = db.save_channel(None, "Rơm Vàng", {"content_type": "story", "niche": "chuyện làng", "topics": "Nhà chồng"})
        for ep, yt, views in ((2, "YT2", 30), (3, "YT3", 50)):
            vid = db.create_video(self.cid, f"topic {ep}", f"ghi chú tập {ep}")
            db.update_video(vid, status="published", youtube_id=yt, title=f"Tập {ep}",
                            meta={"episode": ep, "published_at": 1796542786, "duration": 600, "teaser_id": f"SH{ep}",
                                  "stats": {"viewCount": str(views), "likeCount": "2", "commentCount": "1"},
                                  "cost": {"ai_cost_usd": 10.0, "steps": {"images": {"api_usd": 1.5}}}})
        db.create_video(self.cid, "Tập 5 đang làm", "")
        d = self.tmp / "cast" / str(self.cid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "devices.json").write_text(json.dumps(["cuốn sổ nợ làm bằng chứng"], ensure_ascii=False), encoding="utf-8")
        (self.tmp / "comments").mkdir(exist_ok=True)
        vid3 = [v for v in db.list_videos(self.cid) if v.get("youtube_id") == "YT3"][0]["id"]
        (self.tmp / "comments" / f"{vid3}.json").write_text(json.dumps({"items": {
            "a": {"text": "Ra tập về chợ phiên đi", "likes": 5}, "b": {"text": "kênh tự trả lời", "own": True}}},
            ensure_ascii=False), encoding="utf-8")

    def ch(self):
        return db.get_channel(self.cid)

    def test_one_call_with_numbers_series_and_comments(self):
        report = {"YT3": {"views": 50, "min": 300, "avd": 246, "avp": 41.0, "subs": 3},
                  "YT2": {"views": 30, "min": 90, "avd": 186, "avp": 31.0, "subs": 0}}
        with mock.patch.object(youtube, "video_report", return_value=report), \
                mock.patch.object(script, "_ask", return_value=ANSWER) as ask:
            got = td.propose(self.ch())
        self.assertEqual(ask.call_count, 1)
        brief = ask.call_args[0][1]
        self.assertIn("watched 41.0% on average", brief)
        self.assertIn("watched 31.0% on average", brief)
        self.assertIn("cuốn sổ nợ làm bằng chứng", brief)          # the series' used machinery: not again
        self.assertIn("Ra tập về chợ phiên đi", brief)             # what the viewers asked for
        self.assertNotIn("kênh tự trả lời", brief)                 # the channel's own replies are not the viewers
        self.assertIn("Tập 5 đang làm", brief)                     # already queued: not proposed again
        self.assertIn("cost 11.5 USD", brief)
        self.assertTrue(got["analytics"])
        self.assertEqual(got["based_on"], 2)
        self.assertEqual(len(got["proposals"]), 3)
        self.assertEqual(got["proposals"][0]["title"], "Tập 5: Chợ phiên")

    def test_kept_a_few_hours_then_asked_again(self):
        with mock.patch.object(youtube, "video_report", return_value={}), \
                mock.patch.object(script, "_ask", return_value=ANSWER) as ask:
            td.propose(self.ch())
            again = td.propose(self.ch())
            self.assertTrue(again["cached"])
            self.assertEqual(ask.call_count, 1)
            td.propose(self.ch(), fresh=True)                  # "Đề xuất lại"
            self.assertEqual(ask.call_count, 2)
            db.create_video(self.cid, "một video mới", "")      # the channel changed: the old proposal is stale
            td.propose(self.ch())
            self.assertEqual(ask.call_count, 3)
            f = td._cache_file(self.cid)
            data = json.loads(f.read_text(encoding="utf-8"))
            data["at"] -= td.CACHE_SEC + 1
            f.write_text(json.dumps(data), encoding="utf-8")
            td.propose(self.ch())
            self.assertEqual(ask.call_count, 4)

    def test_no_analytics_permission_is_said_and_views_are_used(self):
        with mock.patch.object(youtube, "video_report", side_effect=youtube.YouTubeError("chưa có quyền xem Analytics")), \
                mock.patch.object(script, "_ask", return_value=ANSWER) as ask:
            got = td.propose(self.ch())
        self.assertFalse(got["analytics"])
        self.assertIn("Analytics", got["analytics_note"])
        brief = ask.call_args[0][1]
        self.assertIn("no YouTube Analytics", brief)
        self.assertIn("50 views", brief)                           # the views the app already has (meta.stats)

    def test_no_ai_no_call(self):
        with mock.patch.object(script, "has_key", return_value=False), mock.patch.object(script, "_ask") as ask:
            got = td.propose(self.ch())
        ask.assert_not_called()
        self.assertEqual(got["proposals"], [])
        self.assertIn("Cài đặt", got["error"])

    def test_the_chosen_proposal_reasons_go_into_the_notes(self):
        from app import jobs, license, main

        with mock.patch.object(license, "status", return_value={"valid": True}), mock.patch.object(jobs, "enqueue"), \
                mock.patch.object(jobs, "_not_handed_over"):
            ids = main.create_videos(main.VideosIn(channel_id=self.cid, topics=["Thảo đi chợ phiên", "tự gõ"], notes="ngắn thôi",
                                                   reasons={"Thảo đi chợ phiên": "khán giả hỏi về chợ"},
                                                   advice="Mở bằng xung đột."))["ids"]
        a, b = (db.get_video(i)["notes"] for i in ids)
        self.assertIn("ngắn thôi", a)
        self.assertIn("Đạo diễn đề xuất chủ đề này vì: khán giả hỏi về chợ", a)
        self.assertIn("Mở bằng xung đột.", a)
        self.assertEqual(b, "ngắn thôi")                           # a topic of the owner's own: no director's words

    def test_video_report_without_the_permission_raises_for_the_caller(self):
        with mock.patch.object(youtube, "_own_token", return_value=(json.dumps({"scopes": []}), False)):
            with self.assertRaises(youtube.YouTubeError):
                youtube.video_report(self.cid, ["YT3"])
        self.assertEqual(youtube.video_report(self.cid, []), {})


if __name__ == "__main__":
    unittest.main()
