"""The owner's review stops (gates.py) and the episode's reference sets (sets.py): a stop waits for the owner and
acts on their notes without asking twice, a stop left unanswered gives the GPU back, the scenes are drawn from two
faces at most with the place from the director's camera position."""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import isolate  # noqa: E402

isolate.data("vf_gates_test_")   # never the app's real data (tests/isolate.py)

from app import cast, db, gates, sets  # noqa: E402


def _video() -> int:
    db.init()
    cid = db.save_channel(None, "Kênh thử", {"owner_gates": True})
    return db.create_video(cid, "Tập thử")


class GateTest(unittest.TestCase):
    def setUp(self):
        db.init()
        self.vid = _video()

    def answer_soon(self, action, notes=None, delay=0.3):
        def go():
            time.sleep(delay)
            gates.answer(self.vid, action, notes or {})
        threading.Thread(target=go, daemon=True).start()

    def test_go_with_notes_is_acted_on_once_and_goes_on(self):
        fixed = []
        self.answer_soon("go", {"Thảo": "tóc phải bạc hơn"})
        with mock.patch.object(gates, "POLL", 0.05):
            with self.assertRaises(gates.Again):
                gates.stop(self.vid, "cast", [{"id": "Thảo"}], lambda m: None, lambda n: fixed.append(n) or "x")
        self.assertEqual(fixed, [{"Thảo": "tóc phải bạc hơn"}])
        # the run goes over the video again: the stop is passed, the remade set is not shown again
        gates.stop(self.vid, "cast", [{"id": "Thảo"}], lambda m: None, lambda n: self.fail("asked twice"))
        self.assertIsNone((db.get_video(self.vid)["meta"]).get("gate"))

    def test_go_without_notes_goes_on(self):
        self.answer_soon("go")
        with mock.patch.object(gates, "POLL", 0.05):
            gates.stop(self.vid, "places", [{"id": "a"}], lambda m: None, lambda n: self.fail("nothing to fix"))
        self.assertTrue(gates.done(self.vid, "places"))

    def test_stop_and_timeout_give_the_gpu_back(self):
        self.answer_soon("stop")
        with mock.patch.object(gates, "POLL", 0.05):
            with self.assertRaises(gates.GateStop):
                gates.stop(self.vid, "pictures", [{"id": "0"}], lambda m: None, lambda n: "")
        g = db.get_video(self.vid)["meta"]["gate"]
        self.assertTrue(g["stopped"])
        # answered later, while the video is stopped there: queued again, and the stop is passed at once
        got = gates.answer(self.vid, "go", {})
        self.assertTrue(got["resume"])
        gates.stop(self.vid, "pictures", [{"id": "0"}], lambda m: None, lambda n: self.fail("no notes"))

        with mock.patch.object(gates, "minutes", return_value=0.001), mock.patch.object(gates, "POLL", 0.05):
            with self.assertRaises(gates.GateStop):
                gates.stop(self.vid, "clips", [{"id": "1"}], lambda m: None, lambda n: "")
        self.assertIn("phút", db.get_video(self.vid)["meta"]["gate"]["why"])

    def test_a_stale_page_cannot_answer_the_next_stop(self):
        gates._save(self.vid, gate={"step": "places", "title": "x", "items": [{"id": "a"}], "opened": 200.0, "deadline": 9e9, "stopped": False})
        with self.assertRaises(LookupError):   # the page still showed the cast stop
            gates.answer(self.vid, "go", {"Khoát": "tóc bạc"}, "cast", 100.0)
        self.assertIsNone(db.get_video(self.vid)["meta"].get("gate_answer"))
        gates.answer(self.vid, "go", {}, "places", 200.0)

    def test_only_new_items_are_asked_after_a_stop_was_passed(self):
        asked = []
        self.answer_soon("go")
        with mock.patch.object(gates, "POLL", 0.05):
            gates.stop(self.vid, "cast", [{"id": "Thảo"}], lambda m: None, lambda n: "")
        self.assertEqual(gates.shown(self.vid, "cast"), {"Thảo"})

        def answer_new():
            while not (db.get_video(self.vid)["meta"].get("gate") or {}).get("items"):
                time.sleep(0.02)
            asked.append([it["id"] for it in db.get_video(self.vid)["meta"]["gate"]["items"]])
            gates.answer(self.vid, "go", {})
        threading.Thread(target=answer_new, daemon=True).start()
        with mock.patch.object(gates, "POLL", 0.05):
            gates.stop(self.vid, "cast", [{"id": "Thảo"}, {"id": "Khoát"}], lambda m: None, lambda n: "")
        self.assertEqual(asked, [["Khoát"]])
        self.assertEqual(gates.shown(self.vid, "cast"), {"Thảo", "Khoát"})

    def test_a_stop_pressed_while_the_app_restarted_is_kept(self):
        gates._save(self.vid, gate={"step": "pictures", "title": "x", "items": [{"id": "0"}], "opened": 1.0, "deadline": 9e9, "stopped": False})
        gates.answer(self.vid, "stop", {})
        with self.assertRaises(gates.GateStop):
            gates.stop(self.vid, "pictures", [{"id": "0"}], lambda m: None, lambda n: "")

    def test_nothing_to_show_is_no_stop(self):
        gates.stop(self.vid, "places", [], lambda m: None, lambda n: self.fail("no items"))
        self.assertIsNone(db.get_video(self.vid)["meta"].get("gate"))


class SetsTest(unittest.TestCase):
    def setUp(self):
        self.cid = 777
        cast.save(self.cid, [{"name": "Thảo", "look": "a thin woman of 40, brown top"}, {"name": "Huệ", "look": "a tall woman of 35, red top"},
                             {"name": "Cường", "look": "a big man of 45, green shirt"}])
        self.ch = {"id": self.cid, "config": {}}

    def test_marks_are_given_and_old_pictures_dropped(self):
        old = sets.pic(self.cid, "Thảo", "portrait")
        old.write_bytes(b"x")
        out = {"cast": [{"name": "Thảo", "face": "a thin woman, grey-streaked hair in a low bun", "look": "a thin woman of 40, grey-streaked hair in a low bun, brown patched top",
                         "marks_vi": ["gầy", "búi tóc thấp"]}]}
        with mock.patch("app.pipeline.script._ask", return_value=out), mock.patch("app.pipeline.script._system", return_value=""):
            changed = sets.give_marks(self.ch, {}, ["Thảo"], lambda m: None)
        self.assertEqual(changed, ["Thảo"])
        who = cast.find(self.cid, "Thảo")
        self.assertIn("low bun", who["look"])
        self.assertEqual(who["marks_vi"], ["gầy", "búi tóc thấp"])
        self.assertFalse(old.exists())
        with mock.patch("app.pipeline.script._ask", side_effect=AssertionError("asked again")):
            self.assertEqual(sets.give_marks(self.ch, {}, ["Thảo"], lambda m: None), [])

    def test_plan_keeps_main_places_only_and_marks_the_scenes(self):
        sb = {"scenes": [{"narration": f"s{i}", "image_prompt": "", "shot": "wide"} for i in range(5)], "places": []}
        out = {"places": [{"name": "the Do family yard", "look": "a packed-earth yard", "angles": [
            {"id": "from gate", "view": "from the gate", "view_vi": "từ cổng", "scenes": [0, 2]},
            {"id": "porch", "view": "from the porch", "view_vi": "từ hiên", "scenes": [3]}]},
            {"name": "the well", "look": "a stone well", "angles": [{"id": "side", "view": "side", "view_vi": "bên", "scenes": [4]}]}],
            "objects": [{"name": "boundary stake", "name_vi": "cái cọc", "look": "a bamboo stake", "scenes": [0, 3, 9]}]}
        with mock.patch("app.pipeline.script._ask", return_value=out), mock.patch("app.pipeline.script._system", return_value=""):
            got = sets.plan(self.ch, sb, lambda m: None)
        self.assertEqual([p["name"] for p in got["places"]], ["the Do family yard"])   # the well: one scene only
        self.assertEqual(sb["scenes"][0]["setup"], "the Do family yard|from_gate")
        self.assertEqual(sb["scenes"][3]["props"], ["boundary stake"])
        self.assertNotIn("setup", sb["scenes"][4])
        self.assertEqual(got["objects"][0]["scenes"], [0, 3])   # an index past the end is dropped

    def test_the_director_chooses_stills_clips_ages_and_faces(self):
        sb = {"scenes": [{"narration": "Khoát sang nhà Lân chơi, hai người bàn kế.", "image_prompt": "", "shot": "medium", "cast": ["Khoát", "Lân"]},
                         {"narration": "“Tao không tha!”", "image_prompt": "", "shot": "close", "cast": ["Khoát"], "speakers": ["Khoát"]},
                         {"narration": "Năm ấy Khoát mới hai mươi.", "image_prompt": "", "shot": "wide", "cast": ["Khoát"], "video_prompt": "old"}]}
        out = {"places": [], "objects": [], "fixes": [],
               "variants": [{"name": "Khoát", "label_vi": "lúc trẻ", "look": "a lean man of 20, thick black hair", "scenes": [2]}],
               "shots": [{"index": 0, "clip": "still", "camera": "pan_up", "video_prompt": "Lân pours tea, the camera steady.", "acting": []},
                         {"index": 1, "clip": "lipsync", "camera": "zoom_in", "video_prompt": "", "acting": [{"who": "Khoát", "face": "furious, jaw clenched"}]},
                         {"index": 2, "clip": "motion", "camera": "zoom_in", "video_prompt": "He swings a hoe into the dry earth.", "acting": []}]}
        with mock.patch("app.pipeline.script._ask", return_value=out), mock.patch("app.pipeline.script._system", return_value=""):
            got = sets.plan(self.ch, sb, lambda m: None)
        a, b, c = sb["scenes"]
        # every scene a clip (owner, 2026-12-10): an old "still" answer moves; its camera move is kept for a clip that fails
        self.assertEqual((a["clip"], a["motion"], a["video_prompt"]), ("motion", "pan_up", "Lân pours tea, the camera steady."))
        self.assertEqual(b["motion"], "zoom_in")
        self.assertEqual(b["acting"], {"Khoát": "furious, jaw clenched"})
        self.assertEqual(c["video_prompt"], "He swings a hoe into the dry earth.")
        self.assertEqual(c["cast_as"], {"Khoát": "Khoát (lúc trẻ)"})
        self.assertEqual(got["variants"][0]["name"], "Khoát (lúc trẻ)")
        self.assertIn("Khoát (lúc trẻ)", sets.cast_in(sb))
        # the young one is drawn from his own portrait; a face in the scene follows the scene, not the calm portrait
        cast.save(self.cid, cast.load(self.cid) + [{"name": "Khoát", "look": "a man of 58"}, {"name": "Khoát (lúc trẻ)", "look": "a lean man of 20"}])
        sets.pic(self.cid, "Khoát (lúc trẻ)", "portrait").write_bytes(b"x")
        sets.pic(self.cid, "Khoát", "portrait").write_bytes(b"x")
        refs, _ = sets.scene_refs(self.ch, sb, c)
        self.assertEqual(refs[0][1].name, sets.pic(self.cid, "Khoát (lúc trẻ)", "portrait").name)
        refs, lead = sets.scene_refs(self.ch, sb, b)
        self.assertIn("furious", refs[0][0])
        self.assertIn("Khoát appears exactly once", lead)
        self.assertIn("Expressions in this picture: Khoát: furious", lead)

    def test_a_person_described_by_age_gets_their_face(self):
        # Tập 4 scene 6: the scene listed Thảo only and described Huệ in other words; with one face given, the model drew
        # a second Thảo. The age in a look is unique in the episode: that person gets their face too.
        cast.save(self.cid, [{"name": "Thảo", "look": "A 32-year-old Vietnamese woman, short and thin"},
                             {"name": "Huệ", "look": "A 26-year-old Vietnamese woman, tall"},
                             {"name": "Lành", "look": "A 26-year-old woman from another episode"}])
        for n in ("Thảo", "Huệ"):
            sets.pic(self.cid, n, "portrait").write_bytes(b"x")
        sb = {"scenes": [{"cast": ["Thảo"]}, {"cast": ["Huệ"]}]}
        sc = {"cast": ["Thảo"], "shot": "close", "image_prompt": "Exactly two women. A 32-year-old woman in front; behind her a 26-year-old Vietnamese woman, tall and thin."}
        refs, lead = sets.scene_refs(self.ch, sb, sc)
        self.assertEqual([p.name for _, p in refs], [sets.pic(self.cid, "Thảo", "portrait").name, sets.pic(self.cid, "Huệ", "portrait").name])
        self.assertIn("Thảo and Huệ each appear exactly once", lead)
        # an age two of the episode's people share says nobody for sure
        sb2 = {"scenes": [{"cast": ["Huệ"]}, {"cast": ["Lành"]}, {"cast": ["Thảo"]}]}
        self.assertEqual(sets.described(self.cid, sb2, sc["image_prompt"]), ["Thảo"])

    def test_an_object_view_is_the_object_alone(self):
        # Tập 4 scene 28: a close view of the betel box with Bà Nhung sitting behind it facing the viewer. Given her
        # portrait it came out as her sitting behind the box, which the owner put among the inserts to redo (2026-12-08:
        # "nên tập trung vào đôi tay và thúng"); an object view now gets no face and its words lose the person
        look = "A 74-year-old Vietnamese woman, tiny and sharply hunched, her back bent forward at the shoulders"
        cast.save(self.cid, [{"name": "Bà Nhung", "look": look}])
        sets.pic(self.cid, "Bà Nhung", "portrait").write_bytes(b"x")
        sb = {"scenes": [{"cast": ["Bà Nhung"]}]}
        sc = {"cast": [], "shot": "object", "image_prompt": f"A betel box on a mat. Close behind it sits {look[0].lower() + look[1:]}, facing the camera."}
        refs, lead = sets.scene_refs(self.ch, sb, sc)
        self.assertEqual(refs, [])
        self.assertEqual(sets.drawn_words(sc, sb), "A betel box on a mat. " + sets.BLUR_BEHIND)
        # an object alone stays faceless
        refs, _ = sets.scene_refs(self.ch, sb, {**sc, "image_prompt": "A betel box on a mat."})
        self.assertEqual(refs, [])
        # FLUX 3 Klein's boxes give way to the faces too (the drawing that rejected scene 28 went this way)
        boxed = {**sc, "things": [{"what": "betel box", "x": .5, "y": .7, "w": .2, "h": .2}]}
        self.assertEqual(sets.scene_boxes(self.ch, sb, boxed, (672, 384)), ([], "", ""))
        self.assertNotEqual(sets.scene_boxes(self.ch, sb, {**boxed, "image_prompt": "A betel box on a mat."}, (672, 384))[2], "")

    def test_the_blocking_sketch_and_the_blocked_peoples_faces(self):
        # the director's blocking (sc["layout"]) names everyone the picture shows: each named one gets a face, and with
        # the channel's layout_sketch on, the stick figures come as one more picture, before the place and the object
        for n in ("Thảo", "Huệ", "Cường"):
            sets.pic(self.cid, n, "portrait").write_bytes(b"x")
        sb = {"scenes": [{"cast": ["Cường"]}]}
        sc = {"cast": ["Cường"], "shot": "medium", "image_prompt": "A man sits on a mat; a young woman stands beside him.",
              "layout": [{"who": "Cường", "x": .3, "feet": .9, "size": .8, "pose": "sit", "facing": "right"},
                         {"who": "Huệ", "x": .6, "feet": .85, "size": .8, "pose": "stand", "facing": "left"},
                         {"who": "extra", "x": .9, "feet": .6, "size": .3, "pose": "walk", "facing": "back"}]}
        refs, lead = sets.scene_refs(self.ch, sb, sc, (672, 384))
        self.assertEqual([p.name for _, p in refs][:2], [sets.pic(self.cid, "Cường", "portrait").name, sets.pic(self.cid, "Huệ", "portrait").name])
        self.assertEqual(len(refs), 2)   # the sketch only when the channel asks for it
        ch = {"id": self.cid, "config": {"layout_sketch": True}}
        refs, lead = sets.scene_refs(ch, sb, sc, (672, 384))
        self.assertEqual(len(refs), 3)
        self.assertTrue(refs[2][1].name.startswith("layout_") and refs[2][1].exists())
        self.assertIn("3 coloured stick figures", lead)
        self.assertIn("Cường and Huệ each appear exactly once", lead)
        from PIL import Image
        self.assertEqual(Image.open(refs[2][1]).size, (672, 384))
        # nobody blocked (a place, hands): no sketch
        refs, _ = sets.scene_refs(ch, sb, {**sc, "layout": [], "shot": "hands"}, (672, 384))
        self.assertFalse(any(p.name.startswith("layout_") for _, p in refs))

    def test_the_director_blocks_each_scene(self):
        sb = {"scenes": [{"narration": "s0", "image_prompt": "a man and a woman", "shot": "medium", "cast": ["Cường"]}], "places": []}
        out = {"places": [], "objects": [], "fixes": [], "variants": [], "shots": [{"index": 0, "clip": "still", "camera": list(sets.CAMERA)[0],
               "video_prompt": "", "acting": [], "people": [{"who": "Cường", "x": 2, "feet": .9, "size": .8, "pose": "fly", "facing": "front"},
                                                             {"who": "Huệ", "x": .6, "feet": .9, "size": .8, "pose": "stand", "facing": "back"}]}]}
        with mock.patch("app.pipeline.script._ask", return_value=out), mock.patch("app.pipeline.script._system", return_value=""):
            sets.plan(self.ch, sb, lambda m: None)
        lay = sb["scenes"][0]["layout"]
        self.assertEqual([f["who"] for f in lay], ["Cường", "Huệ"])
        self.assertEqual((lay[0]["x"], lay[0]["pose"]), (.97, "stand"))   # clamped, an unknown pose made standing

    def test_a_scene_takes_two_faces_the_place_and_one_object(self):
        for name in ("Thảo", "Huệ", "Cường"):
            sets.pic(self.cid, name, "portrait").write_bytes(b"x")
        sets.plate(self.cid, "the yard", "from_gate").write_bytes(b"x")
        sets.thing(self.cid, "stake").write_bytes(b"x")
        lib = {"places": {"the yard": {"look": "", "angles": {"from_gate": {"view": "from the gate", "ok": True}}}}, "objects": {}}
        sets.save_library(self.cid, lib)
        sc = {"cast": ["Thảo", "Huệ", "Cường"], "speakers": ["Cường"], "shot": "medium", "setup": "the yard|from_gate", "props": ["stake"]}
        refs, lead = sets.scene_refs(self.ch, {}, sc)
        self.assertEqual(len(refs), 4)
        self.assertIn("Cường", refs[0][0])          # who speaks comes first
        self.assertIn("Thảo", refs[1][0])
        self.assertIn("Huệ", refs[2][0])            # a third face: drawn from words alone, she came out as a copy of another
        self.assertIn("from the gate", refs[3][0])  # the place; no room left for the object (four pictures at most)
        self.assertIn("each appear exactly once", lead)
        self.assertNotIn("never", lead.lower())
        refs, _ = sets.scene_refs(self.ch, {}, {**sc, "shot": "close"})   # a close shot: no place behind
        self.assertTrue(all("place" not in t for t, _ in refs))


if __name__ == "__main__":
    unittest.main()
