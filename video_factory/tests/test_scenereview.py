"""The review of a step's work, scene by scene: the list built from the storyboard and the project's files, the owner's
marks kept for the pipeline, and an open stop answered with them."""
import json
import os
import time
import unittest

from tests import isolate

isolate.data("vf_scenereview_")

from app import db, gates, jobs, scenereview  # noqa: E402

SCENES = [
    {"narration": "Sáng sớm, Thảo ra chuồng vịt.", "spoken": "Sáng sớm, Thảo ra chuồng vịt.", "speakers": [], "chapter": "Một",
     "video_prompt": "ducks move", "clip": "motion", "sfx": "ducks quacking", "sfx_at": 0.3},
    {"narration": "Bà Sửu: Mày định đi đâu?", "speakers": ["Bà Sửu"], "video_prompt": "x", "clip": "still"},
    {"narration": "Chị vun thóc lên.", "speakers": [], "image_fault": "Remove the drainpipe."},
]


def touch(f, data=b"x", at=None):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(data)
    if at:
        os.utime(f, (at, at))


class SceneReviewTest(unittest.TestCase):
    def setUp(self):
        self.vid = db.create_video(1, "Tập thử")
        self.root = jobs.project_dir(self.vid)
        jobs.save_storyboard(self.vid, {"title": "Tập thử", "scenes": [dict(s) for s in SCENES]})
        r = self.root
        old = time.time() - 3600
        touch(r / "audio" / "000.wav")
        touch(r / "audio" / "001.wav")
        touch(r / "audio_old_1209" / "000.wav", b"old")
        touch(r / "images" / "000.png", b"new picture")
        touch(r / "images" / "versions" / "000" / "1207-1_thay-bang-ban-moi.png", b"older picture", at=old)
        touch(r / "images" / "versions" / "000" / "1207-2_nhap.png", b"new picture", at=old)   # the same as in use: not "before"
        touch(r / "images" / "001.png", b"p1")
        touch(r / "alt_bad" / "001_too_big.png", b"rejected", at=old)
        touch(r / "alt_bad" / "001_b.png", b"second angle reject", at=old)
        touch(r / "images" / "002.png", b"p2", at=old)
        touch(r / "motion" / "000.mp4", b"clip")
        touch(r / "motion" / "_flagged" / "000.1209_101010.mp4", b"old clip")
        touch(r / "sfx" / "000.mp3", b"duck")
        (r / "scenes_at.json").write_text(json.dumps([[0, 3.5, 1], [3.5, 2.0, 0], [5.5, 4.0, 0]]), encoding="utf-8")
        touch(r / "final.mp4", b"video")
        db.log(self.vid, "Cảnh 3: ảnh bị loại (a drainpipe on the wall), sinh lại.")
        db.log(self.vid, "Cảnh 3: ảnh bị loại (still a drainpipe), giữ lần thử tốt nhất (6/10).")
        db.log(self.vid, "Cảnh 2: clip AI bị loại (a stranger walks in), tạo lại sau.")
        db.log(self.vid, "Cảnh 2: clip AI vẫn sai (a stranger walks in), dùng ảnh tĩnh có chuyển động máy.")

    def test_the_list_has_each_scene_s_words_and_files(self):
        d = scenereview.build(self.vid, "final")
        self.assertEqual((d["step"], d["step_title"], len(d["scenes"])), ("final", "Bản dựng cuối", 3))
        a, b, c = d["scenes"]
        self.assertEqual(a["text"], "Sáng sớm, Thảo ra chuồng vịt.")
        self.assertEqual(b["who"], ["Bà Sửu"])
        self.assertTrue(a["voice"]["url"].startswith(f"/files/{self.vid}/audio/000.wav?t="))
        self.assertIn("voice_before", a)
        self.assertTrue(a["picture"]["thumb"].startswith(f"/thumb/{self.vid}/images/000.png?w=480"))
        self.assertIn("1207-1_thay-bang-ban-moi", a["picture_before"]["url"])
        self.assertEqual(a["versions"], 1)
        self.assertIn("alt_bad/001_too_big.png", b["picture_before"]["url"])   # not the second angle's reject
        self.assertTrue(a["clip"]["url"].startswith(f"/files/{self.vid}/motion/000.mp4"))
        self.assertEqual(a["clip"]["poster"], a["picture"]["thumb"])
        self.assertIn("_flagged/000.1209_101010.mp4", a["clip_before"]["url"])
        self.assertTrue(a["clip_planned"])
        self.assertNotIn("clip_planned", b)                                     # a still by the director's choice
        self.assertEqual(a["sound"]["pos"], 0.3)
        self.assertNotIn("sound", b)
        self.assertEqual((a["at"], a["dur"]), (0, 3.5))
        self.assertTrue(d["final"]["url"].startswith(f"/files/{self.vid}/final.mp4"))

    def test_what_the_ai_checks_said(self):
        a, b, c = scenereview.build(self.vid, "images")["scenes"]
        self.assertEqual(c["check"], {"pic_rejects": 2, "kept": 6})
        self.assertEqual(b["check"], {"clip_rejects": 2, "clip_still": True})
        self.assertNotIn("check", a)
        # the checker's English words only under tech, never in what the owner reads first
        self.assertEqual(c["tech"]["pic_why"], "still a drainpipe")
        self.assertEqual(a["tech"]["sound_words"], "ducks quacking")
        # a picture drawn after the kept one is no longer "kept with a fault"
        touch(self.root / "images" / "002.png", b"p2 again", at=time.time() + 60)
        c = scenereview.build(self.vid, "images")["scenes"][2]
        self.assertNotIn("kept", c.get("check", {}))

    def test_marks_are_kept_for_the_pipeline(self):
        scenereview.mark(self.vid, "images", 2, "image", "  Thảo   phải cầm bát cháo ")
        scenereview.mark(self.vid, "images", 0, ["clip", "image"], "")   # a clip is not this step's: the picture
        self.assertEqual({k: v["what"] for k, v in scenereview.redo(self.vid, "images").items()}, {2: ["image"], 0: ["image"]})
        self.assertEqual(scenereview.redo(self.vid, "images")[2]["note"], "Thảo phải cầm bát cháo")
        meta = db.get_video(self.vid)["meta"]
        self.assertEqual(set(meta["redo"]["images"]), {"0", "2"})
        row = scenereview.build(self.vid, "images")["scenes"][2]
        self.assertEqual(row["redo"]["what"], ["image"])
        scenereview.mark(self.vid, "images", 0, "image", off=True)
        self.assertEqual(list(scenereview.redo(self.vid, "images")), [2])
        scenereview.taken(self.vid, "images", [2])
        self.assertEqual(scenereview.redo(self.vid, "images"), {})
        self.assertNotIn("redo", db.get_video(self.vid)["meta"])
        self.assertEqual(db.get_video(self.vid)["meta"]["redo_done"][-1]["step"], "images")
        with self.assertRaises(IndexError):
            scenereview.mark(self.vid, "images", 9, "image")
        with self.assertRaises(ValueError):
            scenereview.mark(self.vid, "nope", 0, "image")

    def test_the_final_review_takes_every_kind(self):
        scenereview.mark(self.vid, "final", 0, ["clip", "sound", "bogus"], "tiếng vịt to quá")
        self.assertEqual(scenereview.redo(self.vid, "final")[0]["what"], ["clip", "sound"])

    def test_approving_an_open_stop_hands_it_the_marks(self):
        with gates._lock:
            m = db.get_video(self.vid)["meta"]
            m["gate"] = {"step": "pictures", "title": gates.STEPS["pictures"], "items": [{"id": "0"}, {"id": "2"}],
                         "opened": 123.0, "deadline": time.time() + 600, "stopped": False}
            db.update_video(self.vid, meta=m)
        self.assertEqual(scenereview.build(self.vid, "images")["gate"]["step"], "pictures")
        self.assertIsNone(scenereview.build(self.vid, "clips")["gate"])
        scenereview.mark(self.vid, "images", 2, "image", "bỏ cái ống nước")
        scenereview.mark(self.vid, "voice", 0, "voice", "")
        got = scenereview.approve(self.vid, "images")
        self.assertEqual((got["gate"], got["notes"], got["left"]), ("pictures", 1, 0))
        ans = db.get_video(self.vid)["meta"]["gate_answer"]
        self.assertEqual((ans["action"], ans["notes"]), ("go", {"2/image": "bỏ cái ống nước"}))
        self.assertIn("images", db.get_video(self.vid)["meta"]["review_ok"])
        self.assertEqual(scenereview.redo(self.vid, "voice")[0]["what"], ["voice"])   # another step's marks stay

    def test_approving_with_no_stop_keeps_the_marks(self):
        scenereview.mark(self.vid, "sound", 0, "sound", "tiếng khác")
        got = scenereview.approve(self.vid, "sound")
        self.assertEqual((got["gate"], got["left"]), (None, 1))

    def test_marks_as_a_stop_s_notes(self):
        marks = {"1": {"what": ["clip"], "note": ""}, "2": {"what": ["image", "voice"], "note": "sai"}}
        self.assertEqual(scenereview.gate_notes("clips", marks), {"1": "Chủ kênh đánh dấu cảnh này sai: làm lại."})
        self.assertEqual(scenereview.gate_notes("pictures", marks), {"2/image": "sai", "2/voice": "sai"})
        self.assertEqual(scenereview.gate_notes("sound", {"3": {"what": ["sound"], "note": "x"}}), {"3/sound": "x"})


if __name__ == "__main__":
    unittest.main()
