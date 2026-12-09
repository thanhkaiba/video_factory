"""The bell: one notification per thing to act on, repeats folded together, routine news in the video's log."""
import sqlite3
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import isolate

isolate.data("vf_notes_")

from app import db, notes  # noqa: E402


class NotesTest(unittest.TestCase):
    def setUp(self):
        with db.conn() as c:
            c.execute("DELETE FROM notifications")
            c.execute("DELETE FROM logs")
        self.vid = db.create_video(1, "thử")

    def rows(self):
        return db.list_notifications(100)

    def test_retried_errors_fold_into_one(self):
        for k in range(5):   # the queue retries every 15 minutes
            db.notify(self.vid, "error", f"Video lỗi: Tập 4\nComfyUI không trả lời (lần {k})")
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["count"], 5)
        self.assertIn("lần 4", rows[0]["text"])          # the latest says what is wrong now
        self.assertEqual(rows[0]["link"], f"#/v/{self.vid}")
        self.assertEqual(rows[0]["read"], 0)

    def test_an_error_after_the_window_is_new(self):
        db.notify(self.vid, "error", "Video lỗi: a")
        with db.conn() as c:
            c.execute("UPDATE notifications SET ts=?", (time.time() - notes.WINDOW["error"] - 10,))
        db.notify(self.vid, "error", "Video lỗi: a")
        self.assertEqual(len(self.rows()), 2)

    def test_other_videos_are_not_folded(self):
        other = db.create_video(1, "khác")
        db.notify(self.vid, "error", "Video lỗi: a")
        db.notify(other, "error", "Video lỗi: b")
        self.assertEqual(len(self.rows()), 2)

    def test_routine_news_goes_to_the_log(self):
        got = [db.notify(self.vid, "warn", "Vẽ ảnh chậm hơn dự tính: 3 cảnh còn lại không vẽ lại nữa."),
               db.notify(self.vid, "error", "Ảnh bìa: Tập 4"),
               db.notify(self.vid, "error", "GPU thuê: Đã bấm trả máy trong lúc máy khởi động."),
               db.notify(self.vid, "review", "Câu chuyện được chia 3 phần: Phần 2–3 đã vào hàng đợi")]
        self.assertEqual(got, [None] * 4)
        self.assertEqual(self.rows(), [])
        msgs = [l["msg"] for l in db.get_logs(self.vid)]
        self.assertIn("Ảnh bìa: Tập 4", msgs)
        db.notify(self.vid, "review", "Câu chuyện được chia 3 phần: Phần 2–3 đã vào hàng đợi")
        self.assertEqual(len(db.get_logs(self.vid)), len(msgs))   # the same line is not written twice in a row

    def test_a_stop_links_to_its_review_page_and_pops_up_again(self):
        a = db.notify(self.vid, "review", "Đến lượt bạn duyệt: Ảnh các cảnh và lồng tiếng (20 mục). Máy GPU đang chờ.")
        b = db.notify(self.vid, "review", "Đến lượt bạn duyệt: Ảnh các cảnh và lồng tiếng (6 mục). Máy GPU đang chờ.")
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertGreater(b, a)   # a new id: the page shows it again
        self.assertEqual(rows[0]["count"], 2)
        self.assertEqual(rows[0]["link"], f"#/review/{self.vid}?step=images")
        db.notify(self.vid, "review", "Đến lượt bạn duyệt: Hai clip đầu (2 mục).")
        db.notify(self.vid, "review", "Đến lượt bạn duyệt: Kịch bản hình ảnh (40 cảnh).")
        links = {r["link"] for r in self.rows()}
        self.assertIn(f"#/review/{self.vid}?step=clips", links)
        self.assertIn(f"#/review/{self.vid}/board", links)

    def test_a_done_video_closes_its_errors(self):
        db.notify(self.vid, "error", "Video lỗi: a")
        db.notify(self.vid, "done", "Video đã dựng xong: a")
        rows = {r["kind"]: r for r in self.rows()}
        self.assertEqual(rows["error"]["read"], 1)
        self.assertEqual(rows["done"]["read"], 0)
        self.assertEqual(rows["done"]["link"], f"#/review/{self.vid}?step=final")

    def test_read_and_unread(self):
        a = db.notify(self.vid, "error", "Video lỗi: a")
        b = db.notify(None, "info", "Tắt máy khi xong video: hết việc.")
        self.assertEqual(db.unread_notifications(), 2)
        db.mark_notifications_read([a])
        self.assertEqual(db.unread_notifications(), 1)
        db.mark_notifications_read([a], read=False)
        self.assertEqual(db.unread_notifications(), 2)
        db.mark_notifications_read()
        self.assertEqual(db.unread_notifications(), 0)
        self.assertEqual({r["id"]: r["link"] for r in self.rows()}[b], "#/system")

    def test_an_explicit_link_is_kept(self):
        db.notify(self.vid, "review", "Đến lượt bạn duyệt: Giọng mới (3 mục).", link=f"#/review/{self.vid}?step=voice")
        self.assertEqual(self.rows()[0]["link"], f"#/review/{self.vid}?step=voice")

    def test_a_step_waiting_for_its_machine_is_its_own_kind(self):
        a = db.notify(self.vid, "step", "Xong bước Giọng đọc: chọn máy cho bước Ảnh rồi bấm chạy.")
        b = db.notify(self.vid, "step", "Xong bước Giọng đọc: chọn máy cho bước Ảnh rồi bấm chạy.")
        rows = self.rows()
        self.assertEqual((len(rows), rows[0]["kind"], rows[0]["count"]), (1, "step", 2))
        self.assertGreater(b, a)   # asked again: a new pop-up (and one voice)
        self.assertEqual(rows[0]["link"], f"#/v/{self.vid}")

    def test_rows_of_an_older_app_still_read(self):
        with db.conn() as c:   # written by the old notify: no link, no key, no count
            c.execute("INSERT INTO notifications(video_id, ts, kind, text) VALUES(?,?,?,?)", (self.vid, time.time(), "done", "Video đã dựng xong: x"))
            c.execute("UPDATE notifications SET count=NULL, link=''")
        r = self.rows()[0]
        self.assertEqual((r["count"], r["link"]), (1, f"#/review/{self.vid}?step=final"))

    def test_an_old_database_gets_the_new_columns(self):
        f = Path(db.DB_FILE).with_name("old.db")
        c = sqlite3.connect(f)
        c.execute("CREATE TABLE notifications (id INTEGER PRIMARY KEY AUTOINCREMENT, video_id INTEGER, ts REAL, kind TEXT, text TEXT, read INTEGER DEFAULT 0)")
        c.execute("INSERT INTO notifications(video_id, ts, kind, text) VALUES (1, 1, 'error', 'cũ')")
        c.commit()
        c.close()
        with mock.patch.object(db, "DB_FILE", f):
            db.init()
            db.notify(1, "error", "Video lỗi: mới")
            rows = db.list_notifications()
        self.assertEqual(len(rows), 2)   # the old row was older than the window: not folded
        self.assertEqual({r["text"] for r in rows}, {"cũ", "Video lỗi: mới"})


if __name__ == "__main__":
    unittest.main()


class AutoClear(unittest.TestCase):
    """A notification goes by itself once what it asked for is done (owner, 2026-12-09)."""

    def v(self, status, wait=None):
        return {"status": status, "meta": {"step_wait": wait} if wait else {}}

    def test_a_stop_goes_once_the_video_left_it(self):
        from app import notes
        n = {"id": 1, "video_id": 5, "kind": "step"}
        self.assertFalse(notes.resolved(n, self.v("gate", {"step": "script"})))
        self.assertTrue(notes.resolved(n, self.v("running")))
        self.assertTrue(notes.resolved({**n, "kind": "review"}, self.v("running")))
        self.assertFalse(notes.resolved({**n, "kind": "review"}, self.v("review")))

    def test_an_error_goes_once_the_video_got_past_it_and_done_once_published(self):
        from app import notes
        self.assertFalse(notes.resolved({"video_id": 5, "kind": "error"}, self.v("error")))
        self.assertTrue(notes.resolved({"video_id": 5, "kind": "error"}, self.v("queued")))
        self.assertFalse(notes.resolved({"video_id": 5, "kind": "done"}, self.v("review")))
        self.assertTrue(notes.resolved({"video_id": 5, "kind": "done"}, self.v("published")))
        self.assertFalse(notes.resolved({"video_id": 5, "kind": "published"}, self.v("published")))

    def test_a_deleted_video_takes_its_notes_and_a_note_without_video_stays(self):
        from app import notes
        self.assertTrue(notes.resolved({"video_id": 9, "kind": "published"}, None))
        self.assertFalse(notes.resolved({"video_id": None, "kind": "error"}, None))

    def test_only_the_newest_stop_of_a_video_stays(self):
        from app import notes
        rows = [{"id": 1, "video_id": 5, "kind": "step", "ts": 1}, {"id": 2, "video_id": 5, "kind": "review", "ts": 2},
                {"id": 3, "video_id": 5, "kind": "step", "ts": 3}, {"id": 4, "video_id": 6, "kind": "step", "ts": 1}]
        gate = self.v("gate", {"step": "voice"})
        self.assertEqual(sorted(notes.stale_ids(rows, lambda vid: gate)), [1, 2])
