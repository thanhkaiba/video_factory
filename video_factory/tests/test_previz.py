"""The director's board before the drawing (the owner, 2026-12-09): how sure each scene is to come out right the first
time, the characters' own pictures in the 3D try-out (the view the camera sees), the place picture of the scene's own
state, the hands and feet of close views drawn before them, and the sizes the picture check is told."""
import unittest

from tests import isolate

isolate.data("vf_previz_")

from PIL import Image  # noqa: E402

from app import blockout, cast, confidence, sets  # noqa: E402

CID = 7


def _pic(path, size=(64, 128)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (200, 120, 90)).save(path)


def _scene(**kw):
    sc = {"narration": "x", "shot": "medium", "cast": ["Huệ"], "image_prompt": "Huệ in the yard",
          "staged": {"camera": {"x": 0, "y": 0, "dir": [0, 1]}, "on": "Huệ"},
          "layout": [{"who": "Huệ", "x": .5, "feet": .9, "size": .6, "pose": "stand", "facing": "left"},
                     {"who": "Bà Nhung", "x": .7, "feet": .8, "size": .5, "pose": "sit", "facing": "back"}]}
    sc.update(kw)
    return sc


class PrevizTest(unittest.TestCase):
    def setUp(self):
        cast.save(CID, [{"name": "Huệ", "look": "a young woman, brown blouse"}, {"name": "Bà Nhung", "look": "an old woman, black blouse"}])
        for name in ("Huệ", "Bà Nhung"):
            for v in sets.VIEWS:
                _pic(sets.pic(CID, name, v))

    def test_the_try_out_takes_the_view_the_camera_sees(self):
        views = {w: v for w, _n, v, _f in sets.ref_views(CID, _scene(), turn=True)}
        self.assertEqual(views, {"Huệ": "left", "Bà Nhung": "back"})

    def test_the_drawing_keeps_its_own_setting(self):
        views = {w: v for w, _n, v, _f in sets.ref_views(CID, _scene())}   # ref_views not "turn": faces only, no back
        self.assertEqual(views, {"Huệ": "portrait"})

    def test_a_hands_view_needs_its_characters_hands(self):
        sc = _scene(shot="hands", image_prompt="close on Huệ's hands sorting rice grains", layout=[])
        self.assertEqual(sets.parts_of(CID, sc), [("Huệ", "hands")])
        self.assertEqual(sets.part_refs(CID, sc), [])   # not drawn yet
        _pic(sets.pic(CID, "Huệ", "hands"))
        self.assertEqual(len(sets.part_refs(CID, sc)), 1)
        feet = _scene(shot="hands", image_prompt="her bare feet step onto the boat", layout=[])
        self.assertEqual(sets.parts_needed(CID, {"scenes": [sc, feet]}), {"Huệ": ["hands", "feet"]})
        self.assertEqual(sets.parts_of(CID, _scene()), [])   # a medium shot shows the person, not a part

    def test_the_night_place_picture_or_a_warning(self):
        sc = _scene(setup="yard|a1", image_prompt="the yard at night, lamplight")
        _pic(sets.plate(CID, "yard", "a1"))
        st = sets.plate_state(CID, sc)
        self.assertFalse(st["exact"])                    # only the day picture is drawn: it stands in, and says so
        self.assertIn("ban đêm", st["want"])
        _pic(sets.plate(CID, "yard", "a1", hour="night"))
        self.assertTrue(sets.plate_state(CID, sc)["exact"])

    def test_the_place_after_a_landmark_is_torn_down(self):
        sc = _scene(setup="garden|a1", image_prompt="the garden")
        sc["staged"]["torn"] = ["duck pen"]
        _pic(sets.plate(CID, "garden", "a1"))
        self.assertFalse(sets.plate_state(CID, sc)["exact"])
        _pic(sets.plate(CID, "garden", "a1", gone=("duck pen",)))
        st = sets.plate_state(CID, sc)
        self.assertTrue(st["exact"])
        self.assertIn("đã dỡ duck pen", st["want"])

    def test_the_check_is_told_the_sizes(self):
        sc = _scene(horizon=.4)
        words = sets.blocking_words(sc, {})
        self.assertIn("Sizes in the frame", words)
        self.assertIn("times as tall as Bà Nhung", words)   # standing and nearer vs sitting
        self.assertIn("eye level", words)

    def test_a_card_of_a_seated_person_is_cut_at_the_seat(self):
        src = sets.pic(CID, "Huệ", "front")
        _pic(src, (100, 200))
        full, seated = blockout.card(src, "front", "stand"), blockout.card(src, "front", "sit")
        with Image.open(full) as a, Image.open(seated) as b:
            self.assertGreater(a.height, b.height)

    def test_confidence_counts_and_checks(self):
        sets.pic(CID, "Huệ", "hands").unlink(missing_ok=True)   # (another test draws them)
        sb = {"scenes": [_scene(), _scene(shot="hands", image_prompt="close on Huệ's hands by the oil lamp at night", layout=[], clip="still")]}
        a, b = confidence.scene(sb, 0, CID, [], []), confidence.scene(sb, 1, CID, [], [])
        self.assertTrue(0 <= b["pct"] < a["pct"] <= 100)   # hands by lamplight came back far more often (Tập 4)
        self.assertTrue(any("bàn tay" in c["what"] and not c["ok"] for c in b["checks"]))

    def test_a_clip_that_moves_the_camera_while_lips_move(self):
        sb = {"scenes": [_scene(clip="lipsync", motion="static"), _scene(clip="lipsync", motion="push_in")]}
        still, moving = confidence.scene(sb, 0, CID), confidence.scene(sb, 1, CID)
        self.assertGreater(still["clip"], moving["clip"])


if __name__ == "__main__":
    unittest.main()
