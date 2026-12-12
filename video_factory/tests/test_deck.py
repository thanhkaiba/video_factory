"""The swipe review ("Duyệt nhanh", app/deck.py): cards from a Flow episode's H3 redos and Flow clips and from the app's
open stop, decisions and undo, files served only from the video's own folders, and a redone picture asked again at
the pictures' stop (its id carries its version) with the old picture kept for before/after."""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import isolate

isolate.data("vf_deck_")

from app import accounts, cast, config, db, deck, gates, jobs, learn, scenereview  # noqa: E402

SCENES = [
    {"narration": "“A lô! Tôi Cường đây!”", "spoken": "“A lô! Tôi Cường đây!”", "speakers": ["Cường"],
     "staged": {"time": "day 1 Sunday afternoon", "want": ["Cường (áo trắng)", "Bà Tư"]},
     "tests": [{"id": "t1", "vi": "Ông Cường cầm ống nghe", "on": "image"}, {"id": "t2", "vi": "Không ai nói", "on": "clip"}]},
    {"narration": "Bà Tư lau quầy.", "speakers": [], "staged": {"time": "day 1 Sunday evening", "want": ["Bà Tư"]},
     "tests": [{"id": "t1", "vi": "Bà Tư sau quầy", "on": "image"}]},
    {"narration": "Trời tối dần.", "speakers": [], "staged": {"want": ["Bà Tư", "người lạ"]},
     "tests": [{"id": "t1", "vi": "Đèn dầu đã thắp", "on": "image"}]},
    {"narration": "Cường gác máy.", "speakers": [], "tests": [{"id": "t1", "vi": "Cường đặt ống nghe", "on": "image"}]},
]


def touch(f: Path, data: bytes = b"x", at: float | None = None) -> Path:
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(data)
    if at:
        os.utime(f, (at, at))
    return f


class DeckFlowTest(unittest.TestCase):
    def setUp(self):
        self.cid = db.save_channel(None, "Kênh thử", {"owner_gates": True})
        self.vid = db.create_video(self.cid, "Tập thử")
        jobs.save_storyboard(self.vid, {"scenes": [dict(s) for s in SCENES]})
        cast.save(self.cid, [{"name": "Cường (áo trắng)", "look": "x"}, {"name": "Bà Tư", "look": "y"}])
        cdir = config.DATA / "cast" / str(self.cid)
        for sl in ("cuong_ao_trang", "ba_tu"):
            for x in ("", "_left", "_body"):
                touch(cdir / f"{sl}{x}.jpg")
        touch(cdir / "sets" / "stall.png")
        self.fd = Path(tempfile.mkdtemp(prefix="vf_flow_"))
        fd, old = self.fd, time.time() - 3600
        (fd / "clips.json").write_text(json.dumps([
            {"clip": "s001", "file": "clips/s001.mp4", "scenes": [1, 1], "lines": [{"who": "Cường (áo trắng)", "text": "A lô! Tôi Cường đây!"}]},
            {"clip": "s002", "file": "clips/s002.mp4", "scenes": [2, 4], "lines": [{"who": "narrator", "text": "Bà Tư lau quầy."}]},
            {"clip": "s005", "file": "clips/s005.mp4", "scenes": [4, 4], "lines": []},
        ], ensure_ascii=False), encoding="utf-8")
        (fd / "final").mkdir()
        (fd / "final" / "timeline.json").write_text(json.dumps({"pieces": [{"id": "s001"}, {"id": "s002"}, {"id": "s005"}]}), encoding="utf-8")
        for c in ("s001", "s002", "s005"):
            touch(fd / "clips" / f"{c}.mp4", c.encode(), old)
        (fd / "review.json").write_text(json.dumps({"s001": {"note": "tóc đen", "at": "x"},
                                                    "s005": {"pending": True, "verdict": "check", "why": "Máy quay hơi lệch."}}, ensure_ascii=False), encoding="utf-8")
        h3 = fd / "h3v2"
        (h3).mkdir()
        (h3 / "plan.json").write_text(json.dumps([
            {"id": "s002_1", "clip": "s002", "plate": str(cdir / "sets" / "stall.png"),
             "people": [{"name": "Ba Tu", "sheet": str(cdir / "ba_tu_body.jpg")}]},
            {"id": "s001_1", "clip": "s001", "people": []},
        ]), encoding="utf-8")
        touch(h3 / "s002_1.cho_duyet.png", b"new picture")
        touch(h3 / "s002_1.ok.png", b"approved before", old)
        touch(h3 / "s002_1.s49.png", b"candidate")
        touch(h3 / "s001_1.mp4", b"h3 clip")
        (h3 / "pending.json").write_text(json.dumps([{"id": "s002_1", "file": "s002_1.s49.png", "verdict": "bad", "why": "Ống nghe áp sát tai."},
                                                     {"id": "s002_1", "file": "../../secret.png", "verdict": "ok"}], ensure_ascii=False), encoding="utf-8")
        deck.set_flow_dir(self.vid, str(fd))

    def tearDown(self):
        shutil.rmtree(self.fd, ignore_errors=True)

    def cards(self):
        return {c["key"].split("|")[1].split("@")[0]: c for c in deck.build(self.vid)["cards"]}

    def test_cards_from_the_h3_folder_and_flow_review(self):
        d = deck.build(self.vid)
        names = [c["key"].split("|")[1].split("@")[0] for c in d["cards"]]
        # start pictures first, then the H3 clip, then the Flow clip; the pending entry outside the folder is ignored
        self.assertEqual(names, ["s002_1.cho_duyet.png", "s002_1.s49.png", "s001_1.mp4", "s005.mp4"])
        c = self.cards()
        pic = c["s002_1.cho_duyet.png"]
        self.assertEqual((pic["src"], pic["kind"], pic["scenes"]), ("h3", "image", [2, 4]))
        # a clip's scenes are a [first, last] range: scene 3 in the middle is not lost
        self.assertEqual(pic["tests"], ["Bà Tư sau quầy", "Đèn dầu đã thắp", "Cường đặt ống nghe"])
        self.assertEqual(pic["lines"], [{"who": "Người dẫn chuyện", "text": "Bà Tư lau quầy."}])
        self.assertEqual(pic["narr"], ["Trời tối dần.", "Cường gác máy."])   # the line already said is not repeated
        self.assertEqual(pic["time"], "Ngày 1 · Chủ nhật · buổi tối")
        self.assertEqual(pic["people"], ["ba_tu"])                          # who the H3 plan puts in this shot
        self.assertEqual([m["label"] for m in d["people"]["ba_tu"]["pics"]], ["Chính diện", "Bên trái", "Toàn thân"])
        self.assertEqual(pic["before"]["label"], "Ảnh đang dùng")
        self.assertIn("ok.png", pic["before"]["url"])
        self.assertIn("clips/s001.mp4", pic["prev"]["url"])
        self.assertIn("clips/s005.mp4", pic["next"]["url"])
        self.assertIn("cast/sets/stall.png", pic["plate"]["url"])
        self.assertEqual(c["s002_1.s49.png"]["verdict"], "bad")
        clip = c["s001_1.mp4"]
        self.assertEqual((clip["kind"], clip["tests"]), ("clip", ["Ông Cường cầm ống nghe", "Không ai nói"]))
        self.assertEqual(clip["owner_note"], "tóc đen")
        self.assertEqual(clip["people"], ["cuong_ao_trang", "ba_tu"])           # nobody in the plan: the scenes' wanted people
        self.assertIn("Bản Flow cũ", clip["orig"]["label"])
        fl = c["s005.mp4"]
        self.assertEqual((fl["src"], fl["verdict"], fl["why"]), ("flow", "check", "Máy quay hơi lệch."))
        self.assertTrue(all(m.startswith(f"/api/videos/{self.vid}/deck/file?path=") for m in (pic["media"]["url"], fl["media"]["url"])))

    def test_decide_undo_and_a_remade_file_is_a_new_card_beside_the_old(self):
        key = self.cards()["s001_1.mp4"]["key"]
        with self.assertRaises(ValueError):   # a flag says what is wrong
            deck.decide(self.vid, key, {"d": "loi"})
        rec = deck.decide(self.vid, key, {"d": "loi", "chips": ["Có chữ / phụ đề"], "who": ["Cường (áo trắng)"], "t": 1.25, "t2": 2,
                                          "pins": [{"x": 0.9, "y": 0.1}], "note": "chữ ở dưới"})
        self.assertEqual(rec["summary"], "Có chữ / phụ đề (Cường (áo trắng)). Chỗ sai: phía trên bên phải. Từ giây 1.2 đến 2.0. chữ ở dưới")
        self.assertFalse(rec["learn"])
        self.assertTrue(Path(rec["kept"]).is_file())
        self.assertEqual(self.cards()["s001_1.mp4"]["decided"]["d"], "loi")
        self.assertEqual(deck.undo(self.vid)["key"], key)
        self.assertNotIn("decided", self.cards()["s001_1.mp4"])
        deck.decide(self.vid, key, {"d": "ok"})
        self.assertEqual(self.cards()["s001_1.mp4"]["decided"]["d"], "ok")
        # the clip is made again: a new card, the decided version beside it
        f = self.fd / "h3v2" / "s001_1.mp4"
        f.write_bytes(b"h3 clip, run again")
        os.utime(f, (time.time() + 5, time.time() + 5))
        c = self.cards()["s001_1.mp4"]
        self.assertNotEqual(c["key"], key)
        self.assertNotIn("decided", c)
        self.assertEqual(c["before"]["label"], "Bản trước (bạn đã duyệt)")
        self.assertIn("deck_kept", c["before"]["url"])
        with self.assertRaises(LookupError):   # a page still showing the old version cannot decide the new one
            deck.decide(self.vid, key, {"d": "ok"})
        lines = (jobs.project_dir(self.vid) / "review" / "deck.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertTrue(any('"undo"' in ln for ln in lines))   # append only

    def test_files_only_from_the_video_s_own_folders(self):
        ok = deck.file_of(self.vid, "flow/h3v2/s002_1.cho_duyet.png")
        self.assertEqual(ok.name, "s002_1.cho_duyet.png")
        self.assertTrue(deck.file_of(self.vid, "cast/ba_tu.jpg").is_file())
        touch(self.fd / "notes.txt")
        touch(self.fd / "_thumbs" / "x.png")
        for bad in ("flow/../secret.png", "flow/h3v2/../../x.png", "flow/C:/Windows/win.ini", "flow/h3v2/s002_1.ok.png::$DATA",
                    "flow/notes.txt", "flow/_thumbs/x.png", "other/x.png", "/etc/passwd", "flow/", "proj/../../factory.db"):
            with self.assertRaises((ValueError, FileNotFoundError), msg=bad):
                deck.file_of(self.vid, bad)
        other = db.create_video(self.cid, "Tập khác")
        with self.assertRaises(ValueError):   # another video has no Flow folder: its address does not reach this one's
            deck.file_of(other, "flow/h3v2/s002_1.cho_duyet.png")
        # thumbnails of a Flow file are kept under the app's data, never written into the Flow folder
        with mock.patch("app.thumbs.source", return_value=self.fd / "h3v2" / "s002_1.cho_duyet.png"):
            with mock.patch("PIL.Image.open", side_effect=OSError("not a real picture")):
                with self.assertRaises(OSError):
                    deck.thumb_of(self.vid, "flow/h3v2/s002_1.cho_duyet.png", 480)
        self.assertFalse((self.fd / "_thumbs").joinpath("h3v2__s002_1.cho_duyet.png.w480.webp").exists())
        # the routes live under /api/videos/<id>/: an admin of another channel is refused, like for the video itself
        admin = {"role": "admin", "channels": [self.cid + 1000]}
        self.assertFalse(accounts.allowed(admin, "GET", f"/api/videos/{self.vid}/deck/file", lambda v: db.get_video(v)["channel_id"]))
        self.assertFalse(accounts.allowed(admin, "POST", f"/api/videos/{self.vid}/deck/decide", lambda v: db.get_video(v)["channel_id"]))

    def test_the_route_refuses_a_path_outside(self):
        from fastapi.testclient import TestClient

        from app import main

        c = TestClient(main.app, base_url="http://127.0.0.1")
        self.assertEqual(c.get(f"/api/videos/{self.vid}/deck/file", params={"path": "flow/h3v2/s002_1.cho_duyet.png"}).content, b"new picture")
        self.assertEqual(c.get(f"/api/videos/{self.vid}/deck/file", params={"path": "flow/../../x.png"}).status_code, 404)
        self.assertEqual(c.get(f"/api/videos/{self.vid}/deck").json()["flow_dir"], str(self.fd.resolve()))
        r = c.post(f"/api/videos/{self.vid}/deck/flow", json={"dir": str(config.DATA)})   # not a Flow folder
        self.assertEqual(r.status_code, 400)

    def test_time_in_the_owner_s_words(self):
        self.assertEqual(deck.time_vi("day 2 Monday early morning"), "Ngày 2 · thứ Hai · sáng sớm")
        self.assertEqual(deck.time_vi("night"), "Ban đêm")
        self.assertEqual(deck.time_vi(""), "")


class DeckAppStopTest(unittest.TestCase):
    def setUp(self):
        self.cid = db.save_channel(None, "Kênh thử", {"owner_gates": True})
        self.ch = db.get_channel(self.cid)
        self.vid = db.create_video(self.cid, "Tập thử")
        self.sb = {"scenes": [dict(s) for s in SCENES[:3]]}
        jobs.save_storyboard(self.vid, self.sb)
        old = time.time() - 3600
        for i in range(3):
            touch(jobs.scene_files(self.vid, i)[1], f"picture {i}".encode(), old)

    def open_gate(self):
        items = [{"id": gates.item_id(i, jobs.scene_files(self.vid, i)[1])} for i in range(3)]
        gates._save(self.vid, gate={"step": "pictures", "title": "Ảnh", "items": items, "opened": 5.0, "deadline": time.time() + 600, "stopped": False})
        return items

    def mark(self, step, i, what, note, off, learn_):
        scenereview.mark(self.vid, step, i, what, note, off, learn=learn_)

    def test_app_stop_cards_flag_as_scene_marks_and_send_answers_the_stop(self):
        self.open_gate()
        d = deck.build(self.vid)
        self.assertEqual([c["title"] for c in d["cards"]], ["Cảnh 1", "Cảnh 2", "Cảnh 3"])
        self.assertEqual(d["send"], {"step": "images", "total": 3, "left": 3, "flagged": 0})
        a, b, c = d["cards"]
        deck.decide(self.vid, a["key"], {"d": "loi", "chips": ["Thừa người"], "note": "bỏ người lạ"}, self.mark)
        deck.decide(self.vid, b["key"], {"d": "loi", "chips": ["Sai ánh sáng / giờ"], "learn": True}, self.mark)
        self.assertEqual(set(scenereview.redo(self.vid, "images")), {0, 1})   # the scene page sees the same marks
        deck.decide(self.vid, b["key"], {"d": "ok"}, self.mark)              # changed its mind: the mark taken back
        self.assertEqual(set(scenereview.redo(self.vid, "images")), {0})
        deck.undo(self.vid, self.mark)                                        # ... and undone: the mark is back
        self.assertTrue(scenereview.redo(self.vid, "images")[1].get("learn"))
        scenereview.mark(self.vid, "images", 2, "image", "trên trang cũ")    # marked on the scene page: decided there
        d = deck.build(self.vid)
        self.assertEqual(d["cards"][2]["decided"]["from"], "scenes")
        self.assertEqual(d["send"], {"step": "images", "total": 3, "left": 0, "flagged": 3})
        got = scenereview.approve(self.vid, "images")
        self.assertEqual(got["notes"], 3)
        ans = db.get_video(self.vid)["meta"]["gate_answer"]
        self.assertEqual(sorted(ans["notes"]), ["0/image", "1/image", "2/image"])
        self.assertEqual(ans["learn"], ["1/image"])                           # only the one ticked "Học thành luật chung"
        self.assertEqual(deck.build(self.vid)["cards"], [])                   # sent: nothing left to decide here

    def run_gate(self, answer):
        """jobs._pictures_gate with the owner's answer given from another thread; returns the items the stop showed."""
        shown, over = [], threading.Event()

        def owner():
            while not over.wait(0.02):
                g = db.get_video(self.vid)["meta"].get("gate") or {}
                if g.get("items") and not g.get("stopped"):
                    shown.append([it["id"] for it in g["items"]])
                    answer(g)
                    return
        t = threading.Thread(target=owner, daemon=True)
        t.start()
        with mock.patch.object(gates, "POLL", 0.02), mock.patch.object(gates, "auto", return_value=False):
            try:
                jobs._pictures_gate(self.vid, self.ch, self.sb, lambda m: None)
                again = False
            except gates.Again:
                again = True
        over.set()
        t.join(2)
        return shown, again

    def test_a_redrawn_picture_is_asked_again_and_the_old_one_kept(self):
        img0 = jobs.scene_files(self.vid, 0)[1]
        first = gates.item_id(0, img0)
        shown, again = self.run_gate(lambda g: gates.answer(self.vid, "go", {f"{first}/image": "bỏ người lạ"}, "pictures", g["opened"]))
        self.assertTrue(again)
        self.assertEqual(len(shown[0]), 3)
        self.assertFalse(img0.exists())
        kept = list((img0.parent / "versions" / "000").glob("*.png"))
        self.assertEqual([k.read_bytes() for k in kept], [b"picture 0"])     # the "before" of the before/after
        self.assertEqual(self.sb["scenes"][0]["owner_fix"], {"image": "bỏ người lạ"})   # no "learn": not ticked
        self.assertEqual(learn.owner_faults(self.ch), [])                     # nothing learned for the channel
        # the run draws it again: the new picture is asked about, the two untouched ones are not
        touch(img0, b"picture 0, drawn again")
        shown, again = self.run_gate(lambda g: gates.answer(self.vid, "go", {}, "pictures", g["opened"]))
        self.assertFalse(again)
        self.assertEqual(shown, [[gates.item_id(0, img0)]])
        self.assertTrue(gates.item_id(0, img0).startswith("0@"))
        # asked and approved: the run goes on without asking again
        shown, again = self.run_gate(lambda g: self.fail("asked twice"))
        self.assertEqual((shown, again), ([], False))

    def test_a_note_ticked_to_learn_is_learned(self):
        img1 = jobs.scene_files(self.vid, 1)[1]
        k = f"{gates.item_id(1, img1)}/image"
        self.run_gate(lambda g: gates.answer(self.vid, "go", {k: "đèn dầu phải thắp"}, "pictures", g["opened"], learn=[k]))
        self.assertEqual(learn.owner_faults(self.ch), ["đèn dầu phải thắp"])
        self.assertTrue(self.sb["scenes"][1]["owner_fix"]["learn"])

    def test_a_stop_answered_before_versions_still_counts_for_untouched_pictures(self):
        # gates_seen from an older app: bare scene numbers, answered after the pictures were drawn
        gates._save(self.vid, gates_seen={"pictures": ["0", "1", "2"]},
                    gates_done={"pictures": {"notes": {}, "ids": ["0", "1", "2"], "applied": True, "at": time.time() - 60}})
        shown, again = self.run_gate(lambda g: self.fail("untouched pictures asked again"))
        self.assertEqual(shown, [])
        img2 = jobs.scene_files(self.vid, 2)[1]
        touch(img2, b"redrawn after the answer")
        shown, again = self.run_gate(lambda g: gates.answer(self.vid, "go", {}, "pictures", g["opened"]))
        self.assertEqual(shown, [[gates.item_id(2, img2)]])


if __name__ == "__main__":
    unittest.main()
