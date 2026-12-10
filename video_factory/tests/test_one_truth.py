"""One truth per picture: the words the drawing model reads say the same as the computed blocking.

Tập 4, 2026-12-07 (the owner: "review full luồng đi, tôi quá chán việc sửa đi sửa lại"): an audit of all 181 briefs found
the scene's words (written before the staging) painting other people, another view or another time than the boxes
computed from the floor plan in 23 + 14 scenes, 22 scenes of planned places never staged, and negative words in 39."""
import copy
import re
import unittest
from unittest import mock

YARD = {"size": 20, "indoor": False,
        "landmarks": [{"what": "low house", "x": 10, "y": 18, "w": 12, "d": 3, "h": 4.5, "z": 0},
                      {"what": "straw mats on the bricks", "x": 9, "y": 10, "w": 4, "d": 3, "h": .02, "z": 0}],
        "cams": {"from_gate": {"x": 10, "y": 1, "to_x": 10, "to_y": 16}, "from_porch": {"x": 10, "y": 15, "to_x": 10, "to_y": 1}}}
NEG = re.compile(r"\b(no|not|never|without|nobody)\b", re.I)


def staged_sb():
    from app import sets
    sb = {"sets": {"places": [{"name": "yard", "angles": [{"id": "from_gate", "scenes": []}, {"id": "from_porch", "scenes": []}]}],
                   "plans": {"yard": copy.deepcopy(YARD)}},
          "scenes": [
              {"place": "yard", "cast": ["Bà Nhung", "Huệ"], "shot": "wide", "narration": "n0",
               "image_prompt": "A 74-year-old woman sits on a mat; a 26-year-old woman stands before her."},
              {"place": "yard", "cast": ["Bà Nhung"], "shot": "hands", "narration": "n1",
               "image_prompt": "The wrinkled hands of an old woman turn a betel box."},
              {"place": "yard", "cast": [], "shot": "object", "props": ["the grain measure"], "narration": "n2",
               "image_prompt": "A wooden grain measure on the mat."},
              {"place": "yard", "cast": [], "shot": "establishing", "narration": "n3", "image_prompt": "The empty yard at dusk."},
              {"place": "yard", "cast": ["Huệ"], "shot": "close", "narration": "n4", "image_prompt": "Her face."},
              {"place": "far away", "cast": [], "shot": "wide", "narration": "n5", "image_prompt": "A river."}]}
    moves = [{"who": "Bà Nhung", "spot": "", "x": 9, "y": 10.5, "pose": "sit", "faces": "Huệ"},
             {"who": "Huệ", "spot": "", "x": 9.5, "y": 8.5, "pose": "stand", "faces": "Bà Nhung"}]
    measure = {"what": "wooden grain measure", "x": 9.4, "y": 10.2, "w": .3, "d": .3, "h": .2}
    staged = {0: {"angle": "from_gate", "time": "day 1", "restage": True, "frame": "wide", "on": "", "over": "",
                  "leaves": [], "put": [measure], "take": [], "moves": moves}}
    return sets, sb, staged


class EveryPlannedSceneIsStaged(unittest.TestCase):
    """A scene in a planned place the director left out is staged by code from where everyone already is: left to
    words alone, hands and things were drawn in another village (Tập 4: 22 such scenes)."""

    def test_the_left_out_scenes_get_a_staging_from_their_neighbour(self):
        sets, sb, staged = staged_sb()
        added = sets.fill_unstaged(sb, sb["sets"]["plans"], staged)
        self.assertEqual(sorted(added), [1, 2, 3, 4])
        self.assertEqual((staged[1]["frame"], staged[1]["on"]), ("insert", "Bà Nhung"))          # her hands
        self.assertEqual((staged[2]["frame"], staged[2]["on"]), ("insert", "wooden grain measure"))   # the thing, where it lies
        self.assertEqual(staged[3]["frame"], "wide")
        self.assertEqual((staged[4]["frame"], staged[4]["on"]), ("close", "Huệ"))
        self.assertNotIn(5, staged)   # a place with no plan stays as written
        issues = sets._apply_stage(sb, sb["sets"]["plans"], staged, 16 / 9)
        self.assertEqual([m for m in issues if "right behind" not in m], [])   # (the fixture's wide puts Bà Nhung behind Huệ)
        self.assertTrue(all(sb["scenes"][i].get("staged") for i in range(5)))
        self.assertEqual({p["who"] for p in sb["scenes"][3]["staged"]["present"]}, {"Bà Nhung", "Huệ"})   # nobody moved

    def test_what_the_director_staged_is_kept(self):
        sets, sb, staged = staged_sb()
        before = copy.deepcopy(staged[0])
        sets.fill_unstaged(sb, sb["sets"]["plans"], staged)
        self.assertEqual(staged[0], before)

    def test_a_thing_nobody_placed_lies_by_its_holder_or_the_scene_stays_as_written(self):
        # (a wide view of everyone instead of the thing would be a worse picture than the words alone)
        sets, sb, staged = staged_sb()
        sb["scenes"][2]["props"] = ["the red banner"]
        sb["scenes"].insert(3, {"place": "yard", "cast": ["Huệ"], "shot": "object", "props": ["a silver hair clip"], "narration": "n",
                                "image_prompt": "A silver hair clip in her palm."})
        sb["scenes"].insert(4, {"place": "yard", "cast": ["Huệ"], "shot": "pov", "narration": "n", "image_prompt": "What she sees."})
        sets.fill_unstaged(sb, sb["sets"]["plans"], staged)
        self.assertNotIn(2, staged)                       # nobody holds it, nowhere to put it: as written
        self.assertEqual((staged[3]["frame"], staged[3]["on"]), ("insert", "silver hair clip"))
        put = staged[3]["put"][-1]
        self.assertLess(abs(put["x"] - 9.5) + abs(put["y"] - 8.5), .8)   # by Huệ
        self.assertNotIn(4, staged)                       # through someone's eyes: as written


class TheWordsFitTheBlocking(unittest.TestCase):
    def setUp(self):
        self.sets, self.sb, staged = staged_sb()
        self.sets.fill_unstaged(self.sb, self.sb["sets"]["plans"], staged)
        self.sets._apply_stage(self.sb, self.sb["sets"]["plans"], staged, 16 / 9)

    def test_words_that_fit(self):
        sc = self.sb["scenes"][0]
        self.assertEqual(self.sets.words_off(sc, "Bà Nhung sits cross-legged on the straw mat, eyes lowered. Huệ stands before her, lips tight."), [])

    def test_a_person_of_the_picture_left_out_of_the_words(self):
        sc = self.sb["scenes"][0]
        self.assertTrue(any("Huệ" in m for m in self.sets.words_off(sc, "Bà Nhung sits on the straw mat.")))

    def test_a_person_in_the_words_who_is_not_in_the_picture(self):
        sc = self.sb["scenes"][0]
        off = self.sets.words_off(sc, "Bà Nhung sits on the mat, Huệ stands, and Lâm watches from the gate.", names=["Bà Nhung", "Huệ", "Lâm"])
        self.assertTrue(any("Lâm" in m for m in off))

    def test_negative_words(self):
        sc = self.sb["scenes"][0]
        self.assertTrue(any("negative" in m for m in self.sets.words_off(sc, "Bà Nhung sits on the mat, not looking at Huệ.")))

    def test_a_close_view_asked_of_a_wide_picture(self):
        sc = self.sb["scenes"][0]
        self.assertTrue(any("view" in m for m in self.sets.words_off(sc, "Tight close-up of Bà Nhung's face. Huệ beside her.")))

    def test_the_old_words_of_a_look_are_gone(self):
        # looks are in the box rows: said again in the words they doubled a 7-person brief to 8900 characters
        sc = self.sb["scenes"][0]
        self.assertTrue(any("look" in m for m in self.sets.words_off(sc, "Bà Nhung, a 74-year-old woman, sits on the mat. Huệ stands.")))

    def test_reword_writes_the_staged_scenes_and_keeps_only_words_that_fit(self):
        good = {0: "Bà Nhung sits cross-legged on the straw mat. Huệ stands before her.", 4: "Huệ, close: her jaw set, eyes wet."}
        bad = {3: "The empty yard at dusk, not a soul."}

        def ask(system, content, schema, **k):
            self.assertIn("Bà Nhung", content)
            self.assertIn("sit", content)
            return {"scenes": [{"index": i, "image_prompt": t} for i, t in {**good, **bad}.items()]}

        from app.pipeline import script
        with mock.patch.object(script, "_ask", side_effect=ask), mock.patch.object(script, "_system", return_value=""), \
                mock.patch.object(self.sets.cast, "load", return_value=[{"name": "Bà Nhung", "look": "old"}, {"name": "Huệ", "look": "young"}]):
            n = self.sets.reword({"id": 1}, self.sb, lambda m: None)
        S = self.sb["scenes"]
        self.assertEqual(S[0]["staged_prompt"], good[0])
        self.assertEqual(S[4]["staged_prompt"], good[4])
        self.assertNotIn("staged_prompt", S[3])        # words that do not fit are not taken
        self.assertNotIn("staged_prompt", S[5])        # not staged: its own words
        self.assertEqual(S[0]["image_prompt"][:4], "A 74")   # the director's words stay for every other use
        self.assertEqual(n, 2)

    def test_a_new_staging_drops_the_old_words(self):
        sc = self.sb["scenes"][0]
        sc["staged_prompt"], sc["staged_for"] = "old words", "something else"
        self.assertEqual(self.sets.words(sc), sc["image_prompt"])
        sc["staged_for"] = self.sets.blocking_key(sc)
        self.assertEqual(self.sets.words(sc), "old words")


class OnlyPositiveWords(unittest.TestCase):
    def test_the_box_rows_and_head_name_only_what_is_there(self):
        sets, sb, staged = staged_sb()
        sb["scenes"][4]["cast"] = ["Huệ"]
        sets.fill_unstaged(sb, sb["sets"]["plans"], staged)
        sets._apply_stage(sb, sb["sets"]["plans"], staged, 16 / 9)
        with mock.patch.object(sets.cast, "find", return_value=None):
            for i in (0, 4):
                _, head, table = sets.scene_boxes({"id": 1}, sb, sb["scenes"][i], (1216, 832))
                self.assertEqual(NEG.findall(head + " " + table), [], f"scene {i}")
        self.assertEqual(NEG.findall(sets.part_of({"landmarks": [{"what": "low house", "x": 10, "y": 18, "w": 12, "d": 3, "h": 4.5},
                                                                 {"what": "gable wall", "x": 4.2, "y": 18, "w": .3, "d": 3, "h": 4.5}]}, "gable wall")), [])


class TheDrawingAndTheCheckReadTheSameWords(unittest.TestCase):
    def setUp(self):
        self.sets, self.sb, staged = staged_sb()
        self.sets._apply_stage(self.sb, self.sb["sets"]["plans"], staged, 16 / 9)
        self.sc = self.sb["scenes"][0]
        self.sc["staged_prompt"], self.sc["staged_for"] = "Bà Nhung sits on the straw mat. Huệ stands before her.", self.sets.blocking_key(self.sc)

    def test_the_check_reads_the_staged_words_and_each_look(self):
        from app import jobs
        sb = {**self.sb, "_looks": {"Bà Nhung": "tiny, hunched, indigo blouse", "Huệ": "tall, maroon blouse"}}
        seen = jobs._seen_as(sb, self.sc)
        self.assertTrue(seen["image_prompt"].startswith("Bà Nhung sits on the straw mat."))
        self.assertIn("maroon blouse", seen["people"])
        self.assertIn("Bà Nhung sits", jobs._asks(sb, self.sc))

    def test_bodies_are_asked_whole_though_the_words_name_no_woman_or_man(self):
        from app import jobs
        cfg = {"style_prompt": "style"}
        self.assertIn(jobs.BODY_WORDS, jobs._full_prompt(cfg, self.sets.words(self.sc), {}, people=True, named=True))
        self.assertNotIn(jobs.BODY_WORDS, jobs._full_prompt(cfg, "A wooden measure on a mat.", {}, people=False, named=False))

    def test_the_staging_fields_travel_with_the_scene(self):
        from app import jobs
        self.assertIn("staged_prompt", jobs.SET_FIELDS)
        self.assertIn("staged_for", jobs.SET_FIELDS)


class TheDataFollowsTheFrame(unittest.TestCase):
    def test_someone_behind_the_near_shoulder_is_left_out(self):
        # the owner on Tập 4 scene 14: Lâm squeezed at the left edge beside Huệ's back, "ai đưa cho ai"
        from app import floorplan
        people = [{"who": "Bà Nhung", "x": 7.7, "y": 11.6, "pose": "sit", "faces": "Huệ"},
                  {"who": "Lâm", "x": 6.4, "y": 11.0, "pose": "sit", "faces": "Bà Nhung"},
                  {"who": "Huệ", "x": 10.0, "y": 10.9, "pose": "stand", "faces": "Bà Nhung"}]
        cam = {"x": 10, "y": 15, "to_x": 10, "to_y": 1}
        base = floorplan.frame(YARD, cam, {"frame": "over_shoulder", "on": "Bà Nhung", "over": "Huệ"}, people, [], 16 / 9)
        got = {f["who"]: f for f in base["people"]}
        self.assertIn("Bà Nhung", got)
        self.assertIn("Huệ", got)
        near = got["Huệ"]
        for f in base["people"]:
            if f["who"] not in ("Bà Nhung", "Huệ"):
                self.assertGreaterEqual(abs(f["x"] - near["x"]), .16, f)

    def test_a_scene_framed_as_people_is_drawn_as_people(self):
        # a "hands" scene the director framed over a shoulder, a "wide" one framed close: the shot follows the frame
        # (drawn as hands, scene 4 got no portraits and a stranger's face)
        sets, sb, staged = staged_sb()
        sb["scenes"][0]["shot"] = "hands"
        staged[0].update(frame="over_shoulder", on="Bà Nhung", over="Huệ")
        staged[1] = {"angle": "from_gate", "time": "day 1", "restage": False, "frame": "close", "on": "Huệ", "over": "", "moves": [],
                     "leaves": [], "put": [], "take": []}
        sb["scenes"][1]["shot"] = "wide"
        sets._apply_stage(sb, sb["sets"]["plans"], staged, 16 / 9)
        self.assertEqual(sb["scenes"][0]["shot"], "over_shoulder")
        self.assertEqual(sb["scenes"][1]["shot"], "close")

    def test_acting_words_reach_the_model_without_their_negative_clauses(self):
        sets, _, _ = staged_sb()
        self.assertEqual(sets.positive_only("stern, curt, brows low, not looking up from the food"), "stern, curt, brows low")
        self.assertEqual(sets.positive_only("quiet, steady, eyes lowered, no tears"), "quiet, steady, eyes lowered")
        self.assertEqual(sets.positive_only("a half-smile that does not reach the eyes"), "")

    def test_a_lamp_lit_scene_takes_its_own_light(self):
        sets, _, _ = staged_sb()
        self.assertIn("lamp", sets.lit_by({"image_prompt": "She sits by the bed.", "staged": {"time": "day 1 lamp-lighting#156"}}))
        self.assertEqual(sets.lit_by({"image_prompt": "She sits by the bed.", "staged": {"time": "day 1 noon"}}), "")


class WhoGetsAReferencePicture(unittest.TestCase):
    """Tập 4 trial, 2026-12-07 (the owner: "mặt người không đồng bộ giữa các ảnh"): the three face references went to
    the three leftmost people, so Ông Khoát, speaking on the right of scenes 97 and 107, was drawn from words alone."""

    def setUp(self):
        from pathlib import Path
        from app import sets
        self.sets, self.here = sets, Path(__file__)
        fig = lambda who, x, facing="front", size=.6: {"who": who, "x": x, "feet": .9, "size": size, "pose": "stand", "facing": facing}   # noqa: E731
        self.sc = {"cast": ["Khoát"], "speakers": ["Khoát"], "shot": "wide", "staged": {"frame": "wide", "on": "", "over": ""},
                   "layout": [fig("An", .1), fig("Bình", .3), fig("Chi", .5, "left"), fig("Dung", .7, "back"), fig("Khoát", .9)]}
        self.sb = {"sets": {"plans": {}}}

    def refs(self, **cfg):
        from app import config
        with mock.patch.object(self.sets.cast, "find", side_effect=lambda cid, n: {"name": n, "look": f"{n}, a person"}),                 mock.patch.object(self.sets, "pic", side_effect=lambda cid, n, v: self.here.with_name(f"{n}|{v}")),                 mock.patch("pathlib.Path.exists", return_value=True),                 mock.patch.object(config, "get", side_effect=lambda k, d=None: cfg.get(k, d)):
            got, head, table = self.sets.scene_boxes({"id": 1}, self.sb, self.sc, (1216, 832))
        return [f.name for _, f in got if "|" in f.name], head, table

    def test_the_one_who_speaks_comes_first(self):
        names, head, table = self.refs()
        self.assertEqual(names[0], "Khoát|portrait")
        self.assertEqual(len(names), 3)
        self.assertIn("Khoát, the person of reference image 1", table)

    def test_each_person_by_the_view_the_camera_sees(self):
        names, head, table = self.refs(ref_views="turn", scene_people_refs=5)
        self.assertEqual(set(names), {"Khoát|front", "An|front", "Bình|front", "Chi|left", "Dung|back"})
        self.assertIn("full length", head)

    def test_a_face_that_fills_the_frame_keeps_its_portrait(self):
        self.sc["layout"][4]["size"] = 1.6
        names, _, _ = self.refs(ref_views="turn", scene_people_refs=5)
        self.assertIn("Khoát|portrait", names)


if __name__ == "__main__":
    unittest.main()
