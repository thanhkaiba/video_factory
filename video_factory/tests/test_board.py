"""The storyboard review before any picture (the owner, 2026-12-08: "báo tôi review kịch bản, làm một màn review kịch
bản như truyện tranh ... tôi duyệt thì mới tiếp đến bước gen ảnh"): the video stops at the board and waits, even on a
channel whose other stops pass by themselves; the owner's notes go back to the director and the board is shown again;
an approval with no notes lets the drawing start. And what the staging is known to get wrong is named on each panel."""
import unittest
from unittest import mock

from tests import isolate  # noqa: E402

isolate.data("vf_board_test_")

from app import db, gates, jobs, review, sets  # noqa: E402


def _video() -> tuple[int, dict]:
    db.init()
    cid = db.save_channel(None, "Kênh thử", {"gates_auto": True})
    return db.create_video(cid, "Tập thử"), db.get_channel(cid)


def _sb() -> dict:
    lay = [{"who": "Thảo", "x": .5, "feet": .9, "size": .6, "pose": "stand", "facing": "front"}]
    return {"scenes": [{"narration": "“Cái vườn này.”", "speakers": ["Thảo"], "cast": ["Thảo"], "place": "yard",
                        "staged": {"frame": "medium", "on": "Thảo", "time": "day"}, "layout": lay} for _ in range(3)]}


class BoardStop(unittest.TestCase):
    def setUp(self):
        self.vid, self.ch = _video()
        self.sb = _sb()
        jobs.save_storyboard(self.vid, self.sb)
        self.staged = []

        def stage(ch, sb, log, aspect=16 / 9, notes=None, keep_plans=False):
            self.staged.append(dict(notes or {}))
            for i in notes or {}:
                sb["scenes"][i]["staged"]["frame"] = "close"

        self.patches = [mock.patch.object(sets, "stage", stage), mock.patch.object(sets, "reword", lambda *a, **k: 0),
                        mock.patch.object(jobs.blockout, "scenes", lambda *a, **k: {}),
                        mock.patch.object(sets, "sketch", lambda *a, **k: None)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def run_gate(self):
        jobs._board_gate(self.vid, self.ch, self.sb, lambda m: None)

    def test_it_waits_even_when_the_other_stops_pass_by_themselves(self):
        with self.assertRaises(gates.GateStop):
            self.run_gate()
        g = db.get_video(self.vid)["meta"]["gate"]
        self.assertEqual((g["step"], g["stopped"], len(g["items"])), ("board", True, 3))
        with self.assertRaises(gates.GateStop):   # run again unanswered: still waits, the same stop
            self.run_gate()
        self.assertEqual(db.get_video(self.vid)["meta"]["gate"]["opened"], g["opened"])

    def test_notes_restage_those_scenes_and_the_board_is_shown_again_then_approved(self):
        with self.assertRaises(gates.GateStop):
            self.run_gate()
        opened = db.get_video(self.vid)["meta"]["gate"]["opened"]
        review.save(self.vid, 1, "Cho Thảo gần hơn", [{"tool": "rect", "color": "#ff3b30", "pts": [[.85, .05], [.99, .3]]}], of="sketch")
        notes = review.board_notes(self.vid)
        self.assertIn("Cho Thảo gần hơn", notes["1"])
        self.assertIn("top-right of the frame", notes["1"])
        self.assertTrue(gates.answer(self.vid, "go", notes, "board", opened)["resume"])
        with self.assertRaises(gates.GateStop):   # acted on, then shown again
            self.run_gate()
        self.assertEqual(list(self.staged[0]), [1])
        self.assertIn("THE OWNER", self.staged[0][1])
        self.assertEqual(self.sb["scenes"][1]["staged"]["frame"], "close")
        self.assertEqual(review.board_notes(self.vid), {})   # the note is history now, not sent again
        self.assertEqual(review.get(self.vid, 1)["sketch_done"][0]["comment"], "Cho Thảo gần hơn")
        g = db.get_video(self.vid)["meta"]["gate"]
        self.assertEqual([it["changed"] for it in g["items"]], [False, True, False])
        gates.answer(self.vid, "go", {}, "board", g["opened"])
        self.run_gate()   # approved as it is: the drawing starts
        self.assertEqual(len(self.staged), 1)
        self.run_gate()   # and is never asked again
        self.assertTrue(gates.done(self.vid, "board")["applied"])

    def test_a_video_already_drawing_is_not_stopped(self):
        f = jobs.scene_files(self.vid, 0)[1]
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
        self.run_gate()
        self.assertIsNone(db.get_video(self.vid)["meta"].get("gate"))

    def test_off_for_the_channel(self):
        jobs._board_gate(self.vid, {**self.ch, "config": {**self.ch["config"], "board_review": False}}, self.sb, lambda m: None)
        self.assertIsNone(db.get_video(self.vid)["meta"].get("gate"))


class Risks(unittest.TestCase):
    def test_what_comes_out_wrong_is_named(self):
        def p(who, size, facing="front"):
            return {"who": who, "x": .5, "feet": .9, "size": size, "pose": "sit", "facing": facing}
        sb = {"scenes": [
            {"cast": ["A"], "speakers": ["A"], "staged": {"frame": "insert", "on": "A", "present": [{"who": "A", "faces": "B"}]},
             "layout": [p("A", .5), p("B", .4), p("C", .4)]},
            {"cast": ["A"], "speakers": ["A"], "staged": {"frame": "medium", "on": "A"}, "layout": [p("A", .9), p("B", .3)]},
            {"cast": ["A", "B"], "speakers": ["A"], "staged": {"frame": "wide"}, "layout": [p("A", .2, "back")]},
        ]}
        self.assertEqual(sets.risks(sb, 0), ["cảnh cận tay mà vẫn có người phía sau"])   # C; B is whom she looks at
        self.assertEqual(sets.risks(sb, 1), ["A to gấp 3 lần B trong cùng khung"])
        self.assertEqual(sets.risks(sb, 2), ["người nói quay lưng: A", "không thấy trong khung: B"])


if __name__ == "__main__":
    unittest.main()
