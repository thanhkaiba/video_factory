"""One truth per scene: the director's spec, checked and compiled by code (#129, 2026-12-18)."""
import unittest
from unittest import mock

from tests import isolate

isolate.data("vf_scenespec_")

from app import jobs, scenespec, sets  # noqa: E402

CAST = [{"name": "Hilde Janssen", "look": "71-year-old German woman, small, short white hair. Always a warm caramel-brown "
                                          "knitted cardigan, buttoned, over a cream blouse and a grey wool skirt."},
        {"name": "Jonas Janssen", "look": "26-year-old German man, tall, dark-blond hair. Always a navy police uniform jacket."},
        {"name": "Knut Ohlsen", "look": "36-year-old fisherman, reddish stubble, charcoal beanie. Always a bright yellow oilskin jacket."},
        {"name": "Merle Ohlsen", "look": "35-year-old woman, long light-brown ponytail. Always a burgundy-red wool coat."}]
OBJS = {"objects": {"Hilde's red thermos": {"look": "A bright red steel thermos flask about thirty centimetres tall."}}}


def person(who, **k):
    return {"who": who, "pose": "stand", "on": "", "side": "center", "depth": "middle", "facing": "viewer", "doing": "",
            "holding": "", "expression": "calm", **k}


def spec(frame="medium", people=None, props=None, **k):
    return {"point": "she sees it", "carrier": "her face", "frame": frame, "people": people or [], "props": props or [],
            "background": "the old stove", "light": "warm lamp light at night", **k}


SB = {"cast": CAST, "scenes": [{"narration": "x", "place": "Hilde's kitchen"}], "places": [{"name": "Hilde's kitchen", "look": "a kitchen"}]}
SIZED = {"spec_sizes": {"Hilde's red thermos": "as tall as a forearm, held in one hand"}}   # the book's sizes, decided


class Base(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(scenespec.cast, "load", return_value=CAST), mock.patch.object(sets, "library", return_value=OBJS)):
            p.start()
            self.addCleanup(p.stop)

    def lint(self, s):
        return scenespec.lint(1, SB, SB["scenes"][0], s)


class Lint(Base):
    def test_a_good_spec_passes(self):
        self.assertEqual(self.lint(spec(people=[person("Hilde Janssen", pose="sit", on="a wooden chair at the kitchen table")])), [])

    def test_a_sitter_needs_a_seat(self):
        self.assertTrue(any("on nothing" in x for x in self.lint(spec(people=[person("Hilde Janssen", pose="sit")]))))

    def test_a_close_view_has_no_hand_gesture(self):
        got = self.lint(spec("close", [person("Knut Ohlsen", doing="one open hand lifted at chest height")]))
        self.assertTrue(any("face and shoulders" in x for x in got))

    def test_a_back_outside_over_shoulder_is_refused(self):
        got = self.lint(spec(people=[person("Merle Ohlsen"), person("Hilde Janssen", facing="away")]))
        self.assertTrue(any("back to the camera" in x for x in got))

    def test_each_thing_once_and_held_by_one(self):
        props = [{"what": "Hilde's red thermos", "where": "on the table"}, {"what": "red thermos", "where": "by the cup"}]
        self.assertTrue(any("listed twice" in x for x in self.lint(spec(people=[person("Hilde Janssen")], props=props))))
        got = self.lint(spec(people=[person("Hilde Janssen", holding="a cup")]))
        self.assertTrue(any("not in props" in x for x in got))

    def test_names_count_negatives_clothes_and_writing(self):
        got = self.lint(spec(people=[person(n) for n in ("Hilde Janssen", "Jonas Janssen", "Knut Ohlsen", "Merle Ohlsen")]))
        self.assertTrue(any("at most 3" in x for x in got))
        self.assertTrue(any("not a character" in x for x in self.lint(spec(people=[person("Hilde")]))))
        self.assertTrue(any("negative" in x for x in self.lint(spec(people=[person("Hilde Janssen", doing="not smiling")]))))
        self.assertTrue(any("clothes" in x for x in self.lint(spec(people=[person("Hilde Janssen", doing="buttons her blue cardigan")]))))
        got = self.lint(spec("object", [], [{"what": "notebook open at the 22 Uhr entry", "where": "on the table"}], carrier="the entry"))
        self.assertTrue(any("double quotes" in x for x in got))
        got = self.lint(spec("object", [], [{"what": 'notebook open at the line "22 Uhr - stimmt"', "where": "on the table"}], carrier="the line"))
        self.assertEqual(got, [])

    def test_hands_view_carrier(self):
        got = self.lint(spec("hands", [person("Hilde Janssen")], carrier="the clock tower"))
        self.assertTrue(any("carrier" in x for x in got))


class Compile(Base):
    def test_each_person_once_with_the_whole_look_and_the_held_thing_once(self):
        s = spec(people=[person("Hilde Janssen", pose="sit", on="a wooden chair at the kitchen table", holding="Hilde's red thermos")],
                 props=[{"what": "Hilde's red thermos", "where": "in Hilde's right hand"}])
        w = scenespec.words(1, SB, s)
        self.assertEqual(w.count("caramel-brown"), 1)
        self.assertEqual(w.count("thirty centimetres"), 1)
        self.assertIn("sitting on a wooden chair at the kitchen table", w)
        self.assertNotRegex(w, r"\b(?:no|not|never|without)\b")

    def test_a_hands_view_says_the_sleeves(self):
        w = scenespec.words(1, SB, spec("hands", [person("Hilde Janssen", doing="lifting a tea cup")], carrier="her hands"))
        self.assertIn("caramel-brown knitted cardigan", w)
        self.assertIn("a 71-year-old German woman", w)   # whose hands: their age and sex, not the whole look
        self.assertNotIn("short white hair", w)

    def test_no_body_words_in_a_close_view_and_one_truth_for_everyone(self):
        sc = {"narration": "x", "place": "Hilde's kitchen", "setup": "", "image_prompt": "old words"}
        scenespec.apply(1, SB, sc, spec("close", [person("Knut Ohlsen", expression="worried")], carrier="Knut's face"))
        self.assertEqual(sets.words(sc), sc["spec"]["words"])
        self.assertEqual((sc["shot"], sc["cast"]), ("close", ["Knut Ohlsen"]))
        prompt, refs = jobs._set_brief({"id": 1, "config": {}}, {}, SB, sc, (1344, 768), True)
        self.assertNotIn("two hands", prompt)
        self.assertIn("charcoal beanie", prompt)
        self.assertNotIn("old words", prompt)


class Round2(Base):
    """What the review of 2026-12-18 found in the compiled briefs of #129."""

    def test_someone_not_in_people_is_refused(self):
        got = self.lint(spec("close", [person("Knut Ohlsen", doing="looking up at someone standing beside him")]))
        self.assertTrue(any("'someone'" in x for x in got))
        got = self.lint(spec(people=[person("Knut Ohlsen", doing="looking up at Jonas")]))
        self.assertTrue(any("names Jonas Janssen" in x for x in got))
        got = self.lint(spec(people=[person("Knut Ohlsen")], background="guests at the bar"))
        self.assertTrue(any("'guests'" in x for x in got))
        # their own name, another person of the picture, and a thing that is a possession are fine
        ok = spec(people=[person("Knut Ohlsen", doing="looking at Hilde Janssen"), person("Hilde Janssen", doing="looking at Knut")],
                  props=[{"what": "Hilde's red thermos", "where": "on the table between Knut and Hilde"}])
        self.assertEqual(self.lint(ok), [])

    def test_a_close_view_holds_nothing_and_names_no_seat(self):
        s = spec("close", [person("Hilde Janssen", holding="Hilde's red thermos")], [{"what": "Hilde's red thermos", "where": "in her hand"}])
        self.assertTrue(any("nothing held" in x for x in self.lint(s)))
        w = scenespec.words(1, SB, spec("close", [person("Hilde Janssen", pose="sit", on="a wooden chair at the kitchen table")]))
        self.assertNotIn("chair", w)
        self.assertNotIn("skirt", w)

    def test_unknown_enum_values_are_faults_not_crashes(self):
        self.assertTrue(self.lint(spec("portrait", [person("Hilde Janssen")])))
        self.assertTrue(any("pose" in x for x in self.lint(spec(people=[person("Hilde Janssen", pose="squat")]))))

    def test_over_shoulder_the_back_has_clothes_and_hair_and_the_other_is_the_subject(self):
        s = spec("over_shoulder", [person("Knut Ohlsen", facing="away", side="left", depth="near"),
                                    person("Hilde Janssen", side="right", depth="far")])
        self.assertEqual(self.lint(s), [])
        w = scenespec.words(1, SB, s)
        self.assertIn("close behind Knut Ohlsen", w)
        self.assertIn("left edge", w)
        self.assertIn("Knut Ohlsen: a bright yellow oilskin jacket", w)   # his back's clothes, not only the beanie
        self.assertNotIn("reddish stubble", w.split("Hilde Janssen:")[0])   # no face words for a back
        self.assertNotIn("in the background", w)   # the one beyond is the subject, large
        self.assertNotIn("skirt", w)   # from the waist up
        self.assertEqual(w.count("caramel-brown"), 1)

    def test_a_thing_held_under_a_shorter_name_is_said_once(self):
        s = spec(people=[person("Hilde Janssen", holding="the thermos")], props=[{"what": "Hilde's red thermos", "where": "in Hilde's right hand"}])
        self.assertEqual(self.lint(s), [])
        w = scenespec.words(1, SB, s)
        self.assertEqual(w.count("thermos flask"), 1)
        self.assertEqual(w.count("Hilde's red thermos"), 1)

    def test_a_coat_s_length_is_not_legs(self):
        look = "35-year-old woman, slim. Always a knee-length burgundy-red wool coat, buttoned; dark blue jeans; black ankle boots."
        got = scenespec.upper(look, build=True)
        self.assertIn("burgundy-red wool coat", got)
        self.assertIn("slim", got)
        self.assertNotIn("jeans", got)
        self.assertNotIn("slim", scenespec.upper(look))

    def test_the_clothes_sentence_not_the_hair_s(self):
        look = ("36-year-old fisherman. Short hair showing under a charcoal-grey knitted beanie that is always on. Always a "
                "bright yellow oilskin rain jacket, open over a grey sweater; dark trousers.")
        self.assertTrue(scenespec.sleeves(look).startswith("a bright yellow oilskin rain jacket"))

    def test_things_named_like_bodies_stay_in_a_picture_with_nobody(self):
        sc = {"narration": "x", "place": "the tower", "setup": "", "image_prompt": "old"}
        scenespec.apply(1, SB, sc, spec("object", [], [{"what": "chalk marks", "where": "on the cobbles at the tower foot"}],
                                        carrier="the round clock face with its two iron hands.", background="the tower door"))
        prompt, _ = jobs._set_brief({"id": 1, "config": {}}, {"style_prompt": "painting, natural hands, realistic faces"}, SB, sc, (1344, 768), True)
        self.assertIn("clock face with its two iron hands, filling", prompt)
        self.assertIn("tower foot", prompt)
        self.assertNotIn("natural hands", prompt)   # the style's body words still go
        self.assertNotIn("two legs", prompt)

    def test_a_room_is_said_to_be_a_room(self):
        sb = {**SB, "sets": {"plans": {"Hilde's kitchen": {"indoor": True}}}}
        sc = {"narration": "x", "place": "Hilde's kitchen", "setup": ""}
        scenespec.apply(1, sb, sc, spec(people=[person("Hilde Janssen")]))
        self.assertIn("Indoors, inside Hilde's kitchen", sets.words(sc))
        self.assertIn("two hands", sets.words(sc))      # a waist-up view's own body words
        prompt, _ = jobs._set_brief({"id": 1, "config": {}}, {}, sb, sc, (1344, 768), True)
        self.assertNotIn("two legs", prompt)

    def test_the_old_blocking_no_longer_speaks_for_a_spec_scene(self):
        old = [{"who": n, "x": .2 * k, "y": .5, "size": .5, "feet": .9, "pose": "stand", "facing": "front"}
               for k, n in enumerate(("Hilde Janssen", "Jonas Janssen", "Merle Ohlsen", "Knut Ohlsen"), 1)]
        sc = {"narration": "x", "place": "Hilde's kitchen", "setup": "", "layout": old, "staged": {"present": [], "frame": "wide"},
              "cast": [f["who"] for f in old], "image_prompt": "four people"}
        scenespec.apply(1, SB, sc, spec(people=[person("Knut Ohlsen", side="left"), person("Hilde Janssen", side="right", facing="left")]))
        self.assertEqual(jobs._visible_cast(sc), ["Knut Ohlsen", "Hilde Janssen"])
        self.assertEqual(jobs._cast_note(sc), "")
        looks = {c["name"]: c["look"] for c in CAST}
        b = sets.blocking_words(sc, looks)
        self.assertIn("Knut Ohlsen", b)
        self.assertNotIn("Merle", b)
        self.assertLess(b.index("Knut"), b.index("Hilde"))
        self.assertNotIn("Jonas", jobs.people_words(sc, looks))
        self.assertEqual(jobs.zoom_views(sc, (1344, 768)), [])
        self.assertEqual(sets.drawn_words(sc, SB), sc["spec"]["words"])
        hands = dict(sc)
        scenespec.apply(1, SB, hands, spec("hands", [person("Hilde Janssen", doing="folding a letter")], carrier="her hands"))
        self.assertEqual(jobs._visible_cast(hands), [])
        self.assertEqual(sets.drawn_words(hands, SB), hands["spec"]["words"])

    def test_a_room_s_camera_outside_it_is_never_the_place_picture(self):
        plan = {"indoor": True, "size": 10.0, "landmarks": [], "cams": {"quay": {"x": 5, "y": -2, "view": "from the quay"},
                                                                       "bar": {"x": 5, "y": 5, "view": "facing the bar"},
                                                                       "table": {"x": 4, "y": 4, "view": "at the table"}}}
        sb = {**SB, "sets": {"plans": {"the pub": plan}}, "places": [{"name": "the pub", "look": "a pub"}],
              "scenes": [{"place": "the pub", "setup": "the pub|quay"}, {"place": "the pub", "setup": "the pub|bar"}, {"place": "the pub", "setup": "the pub|bar"}]}
        sc = sb["scenes"][0]
        with mock.patch.object(sets, "plate", side_effect=lambda cid, place, a, *k: mock.Mock(exists=lambda: True, name_=a)):
            self.assertEqual(sorted(scenespec.cameras(1, sb, "the pub")), ["bar", "table"])
            self.assertEqual(scenespec.camera_of(1, sb, sc, {}), "bar")                       # the place's most used inside camera
            self.assertEqual(scenespec.camera_of(1, sb, sc, {"camera": "table"}), "table")    # the director's choice
            self.assertEqual(scenespec.camera_of(1, sb, sb["scenes"][1], {"camera": "quay"}), "bar")   # the staging's, inside
            got = scenespec.lint(1, sb, sc, spec(people=[person("Hilde Janssen")], camera="quay"))
            self.assertTrue(any("not a camera" in x for x in got))
            self.assertIn("its cameras: bar = facing the bar; table = at the table", scenespec.book(1, sb))


class Round3(Base):
    def test_the_hour_is_the_spec_s_light_not_a_candle_among_the_things(self):
        sc = {"narration": "x", "place": "the nave", "setup": "", "image_prompt": "old words, by candlelight at night",
              "staged": {"time": "day 1 afternoon"}}
        scenespec.apply(1, SB, sc, spec(people=[person("Hilde Janssen")], background="the iron candle stand with white candles",
                                        light="afternoon, pale daylight from the arched window, warm candle glow"))
        self.assertEqual(sets.hour_of(sc), "")
        self.assertNotIn("night", sets.lit_by(sc))
        night = dict(sc)
        scenespec.apply(1, SB, night, spec(people=[person("Hilde Janssen")], light="late night, warm lamp light"))
        self.assertEqual(sets.hour_of(night), "night")
        self.assertIn("night light", sets.lit_by(night))
        lamp = {"narration": "x", "place": "p", "setup": "", "staged": {"time": "day 1 lamp-lighting"}}
        scenespec.apply(1, SB, lamp, spec(people=[person("Hilde Janssen")], light="the oil lamp on the table"))
        self.assertEqual(sets.hour_of(lamp), "night")   # the staged moment, when the light names no hour

    def test_night_rules_go_by_the_hour_of_a_spec_scene(self):
        from app import rules

        data = {"style_swaps": [{"when": r"\b(night|candle)\b", "drop": "daylight", "add": "a dark night scene"}],
                "after_scene": [{"when": r"\b(night|candle)\b[^.]*\broom\b", "add": "black windows"}]}
        with mock.patch.object(rules, "load", return_value=data):
            words_ = "Behind: the iron candle stand in the room."
            self.assertIn("dark night", rules.style_for("painting, daylight", words_))          # as before, by the words
            self.assertEqual(rules.style_for("painting, daylight", words_, ""), "painting, daylight")
            self.assertIn("dark night", rules.style_for("painting, daylight", "a table", "night"))
            self.assertEqual(rules.after_scene(words_, ""), "")
            self.assertEqual(rules.after_scene("Indoors, in the room. A table.", "night"), "black windows")
            self.assertEqual(rules.after_scene("Behind: the pub's lit window across the lane.", "night"), "")   # no room: its lit window stays

    def test_the_set_a_scene_is_staged_in_gives_its_look_and_its_book(self):
        sb = {**SB, "places": [{"name": "the shipyard", "look": "a slipway, puddles and mud flats"}],
              "sets": {"places": [{"name": "the shipyard", "look": "a slipway"}, {"name": "the office", "look": "a small office with plank walls"},
                                  {"name": "the belfry", "look": "a bronze bell in a wooden frame"}],
                       "plans": {"the office": {"indoor": True, "landmarks": [{"what": "scarred wooden desk"}]}}}}
        sc = {"place": "the shipyard", "setup": "the office|desk", "shot": "medium"}
        self.assertEqual(sets.place_look(sb, sc), "a small office with plank walls")
        self.assertEqual(sets.place_look(sb, {"place": "the belfry", "setup": "the belfry|bell"}), "a bronze bell in a wooden frame")
        self.assertEqual(sets.place_look(sb, {"place": "the shipyard", "setup": "the shipyard|a"}), "a slipway, puddles and mud flats")
        self.assertEqual(sets.place_look(sb, {"place": "the shipyard"}), "a slipway, puddles and mud flats")
        book = scenespec.book(1, sb)
        self.assertIn("- the office: scarred wooden desk", book)
        self.assertIn("- the belfry:", book)
        self.assertTrue(scenespec.indoor(sb, sc))
        self.assertIn("place: the office", scenespec._row({**sb, "scenes": [sc]}, 0, ""))

    def test_a_thing_the_act_already_has_in_the_hand_is_not_held_again(self):
        s = spec(people=[person("Hilde Janssen", doing="lifting the thermos to pour", holding="Hilde's red thermos")],
                 props=[{"what": "Hilde's red thermos", "where": "in her right hand"}])
        w = scenespec.words(1, SB, s)
        self.assertNotIn("holding", w)
        self.assertIn("The thermos in Hilde's hand is Hilde's red thermos (A bright red steel thermos flask about thirty centimetres tall)", w)
        self.assertEqual(scenespec._head("an old cream-coloured telephone receiver, the size of a hand, on a coiled cord"), "receiver")
        self.assertEqual(scenespec._head('Hinrich\'s clock notebook, open at the line "22 Uhr - stimmt"'), "notebook")

    def test_a_wide_view_leaves_the_face_s_fine_words_to_the_picture(self):
        look = ("36-year-old fisherman, stocky. Broad square weathered face, tired brown eyes, heavy reddish brows. Short "
                "reddish-brown hair under a beanie. Always a bright yellow oilskin jacket; black rubber boots.")
        got = scenespec.far(look)
        self.assertNotIn("brown eyes", got)
        for kept in ("36-year-old fisherman", "reddish-brown hair", "yellow oilskin", "rubber boots"):
            self.assertIn(kept, got)

    def test_a_close_view_has_no_props_and_a_spoken_line_shows_its_speaker(self):
        s = spec("close", [person("Hilde Janssen")], [{"what": "Hilde's red thermos", "where": "on the table"}])
        self.assertTrue(any("no props" in x for x in self.lint(s)))
        sc = {"narration": "x", "place": "Hilde's kitchen", "speakers": ["Jonas Janssen"], "clip": "lipsync"}
        got = scenespec.lint(1, SB, sc, spec("close", [person("Hilde Janssen")]))
        self.assertTrue(any("Jonas Janssen speaks" in x for x in got))
        back = spec("over_shoulder", [person("Jonas Janssen", facing="away"), person("Hilde Janssen")])
        self.assertTrue(any("Jonas Janssen speaks" in x for x in scenespec.lint(1, SB, sc, back)))
        self.assertEqual(scenespec.lint(1, SB, sc, spec("close", [person("Jonas Janssen")])), [])
        self.assertEqual(scenespec.lint(1, SB, {**sc, "clip": "motion"}, spec("close", [person("Hilde Janssen")])), [])

    def test_a_refused_spec_is_shown_with_its_faults_when_asked_again(self):
        sb = {**SB, **SIZED, "scenes": [{"narration": "Hilde sat down.", "place": "Hilde's kitchen", "image_prompt": "x"}]}
        bad = {"seating": [], "scenes": [{"scene": 0, **spec(people=[person("Hilde Janssen", pose="sit", doing="a very particular act")])}]}
        asked = []
        with mock.patch("app.pipeline.script._ask", side_effect=lambda *a, **k: asked.append(a[1]) or bad), \
                mock.patch("app.pipeline.script._system", return_value=""):
            scenespec.write({"id": 1, "config": {}}, sb, [0], log=lambda m: None)
        self.assertEqual(len(asked), 2)   # once, and once again: never a loop
        self.assertIn("a very particular act", asked[1].split("SCENES")[1])
        self.assertIn("REFUSED", asked[1])


class Director(Base):
    def test_no_quota_is_not_the_old_path(self):
        from app import llm

        sb = {**SB, "scenes": [{"narration": "x", "place": "Hilde's kitchen", "image_prompt": "x"}]}
        with mock.patch("app.pipeline.script._ask", side_effect=llm.QuotaError("hết hạn mức")), mock.patch("app.pipeline.script._system", return_value=""):
            with self.assertRaises(llm.QuotaError):
                scenespec.write({"id": 1, "config": {}}, sb, [0], log=lambda m: None)

    def test_a_note_whose_spec_cannot_be_written_goes_the_old_way(self):
        from app.pipeline import script

        sb = {**SB, "scenes": [{"narration": "x", "place": "Hilde's kitchen", "image_prompt": "old words"}]}
        asked = []
        with mock.patch.object(scenespec, "write", return_value={"done": [], "failed": {0: ["x"]}}), \
                mock.patch.object(script, "_ask", side_effect=lambda *a, **k: asked.append(a[1]) or {"scenes": []}), \
                mock.patch.object(script, "_system", return_value=""):
            script.apply_owner_fixes({"id": 1, "config": {"scene_specs": True}}, sb, {0: {"image": "two thermos flasks"}}, log=lambda m: None)
        self.assertTrue(asked and "two thermos flasks" in asked[0])

    def test_the_row_shows_the_sides_so_far_and_the_last_spec(self):
        last = spec(people=[person("Knut Ohlsen", side="left", pose="sit", on="a chair"), person("Hilde Janssen", side="right")], camera="table")
        sb = {**SB, "scenes": [{"narration": "a", "place": "the pub", "spec": last, "setup": "the pub|table"},
                               {"narration": "b", "place": "the pub", "image_prompt": "old idea", "setup": "the pub|quay"}]}
        row = scenespec._row(sb, 1, "")
        self.assertIn("SIDES SO FAR in this place: Knut Ohlsen left, sit on a chair; Hilde Janssen right (camera table)", row)
        self.assertIn("the staging's camera: quay", row)
        self.assertIn("the old picture idea: old idea", row)
        self.assertIn("your last spec of this scene", scenespec._row(sb, 0, "wrong"))


    def test_a_faulty_spec_goes_back_once_and_the_good_one_is_applied(self):
        sb = {**SB, **SIZED, "scenes": [{"narration": "Hilde sat down.", "place": "Hilde's kitchen", "image_prompt": "x"}]}
        bad = {"seating": [], "scenes": [{"scene": 0, **spec(people=[person("Hilde Janssen", pose="sit")])}]}
        good = {"seating": [{"place": "Hilde's kitchen", "who": "Hilde Janssen", "on": "a wooden chair at the table"}],
                "scenes": [{"scene": 0, **spec(people=[person("Hilde Janssen", pose="sit", on="a wooden chair at the table")])}]}
        asked = []
        with mock.patch("app.pipeline.script._ask", side_effect=lambda *a, **k: asked.append(a[1]) or (bad if len(asked) == 1 else good)), \
                mock.patch("app.pipeline.script._system", return_value=""):
            got = scenespec.write({"id": 1, "config": {}}, sb, [0], log=lambda m: None)
        self.assertEqual(got["done"], [0])
        self.assertIn("on nothing", asked[1])
        self.assertEqual(sb["spec_seating"]["Hilde's kitchen"]["Hilde Janssen"], "a wooden chair at the table")
        self.assertIn("wooden chair", sets.words(sb["scenes"][0]))

    def test_still_wrong_keeps_the_old_path(self):
        sb = {**SB, "scenes": [{"narration": "x", "place": "Hilde's kitchen", "image_prompt": "x"}]}
        bad = {"seating": [], "scenes": [{"scene": 0, **spec(people=[person("Hilde Janssen", pose="sit")])}]}
        with mock.patch("app.pipeline.script._ask", return_value=bad), mock.patch("app.pipeline.script._system", return_value=""):
            got = scenespec.write({"id": 1, "config": {}}, sb, [0], log=lambda m: None)
        self.assertEqual(got["done"], [])
        self.assertIn(0, got["failed"])
        self.assertNotIn("spec", sb["scenes"][0])

    def test_owner_notes_on_a_spec_scene_rewrite_the_spec(self):
        from app.pipeline import script

        sb = {**SB, "scenes": [{"narration": "x", "place": "Hilde's kitchen", "image_prompt": "x", "spec": {"words": "w"}}]}
        with mock.patch.object(scenespec, "write", return_value={"done": [0], "failed": {}}) as w:
            n = script.apply_owner_fixes({"id": 1, "config": {}}, sb, {0: {"image": "two thermos flasks"}}, log=lambda m: None)
        self.assertEqual(n, 1)
        self.assertEqual(w.call_args[0][3], {0: "two thermos flasks"})


class Scale(Base):
    """#129: 17 pictures with a scale fault - a thermos bigger than a head, beer glasses bigger than faces, two people
    side by side with one of them tiny. Sizes are said against the body, once; people together share a depth; the
    finished picture is measured."""

    def test_a_book_object_s_size_is_copied_into_every_scene_that_shows_it_with_a_body(self):
        sb = {**SB, **SIZED}
        s = spec(people=[person("Hilde Janssen", holding="Hilde's red thermos")], props=[{"what": "Hilde's red thermos", "where": "in her hands", "size": ""}])
        # (the size only: "held in one hand" copied into a scene where it stands on a table is a hand drawn on it)
        self.assertIn("; its size: as tall as a forearm)", scenespec.words(1, sb, s))
        self.assertIn("Size: as tall as a forearm", scenespec.book(1, sb))
        # no body in the picture: no body named for a size (a hand named is a hand drawn)
        alone = spec("object", props=[{"what": "Hilde's red thermos", "where": "on the table", "size": ""}], carrier="Hilde's red thermos")
        self.assertNotIn("forearm", scenespec.words(1, sb, alone))
        # the library's own size (sets.plan) is the book's too
        with mock.patch.object(sets, "library", return_value={"objects": {"Hilde's red thermos": {"look": "A red flask.", "size": "as tall as a hand"}}}):
            self.assertEqual(scenespec.sizes(1, SB), {"Hilde's red thermos": "as tall as a hand"})

    def test_a_thing_not_in_the_book_gives_its_own_size_against_the_body(self):
        glass = {"what": "a beer glass", "where": "in his right hand", "size": ""}
        got = self.lint(spec(people=[person("Knut Ohlsen", holding="a beer glass")], props=[glass]))
        self.assertTrue(any("give its `size`" in x for x in got))
        # ...also standing on the table before him (#129 207: the glass bigger than Knut's head)
        got = self.lint(spec(people=[person("Knut Ohlsen")], props=[{"what": "a beer glass", "where": "on the table before him", "size": ""}]))
        self.assertTrue(any("give its `size`" in x for x in got))
        got = self.lint(spec(people=[person("Knut Ohlsen", holding="a beer glass")], props=[{**glass, "size": "about 15 cm tall"}]))
        self.assertTrue(any("in numbers" in x for x in got))
        ok = spec(people=[person("Knut Ohlsen", holding="a beer glass")], props=[{**glass, "size": "as tall as a hand"}])
        self.assertEqual(self.lint(ok), [])
        self.assertIn("a beer glass (its size: as tall as a hand)", scenespec.words(1, SB, ok))
        self.assertIn("Each thing is drawn at its true size beside the people.", scenespec.words(1, SB, ok))
        # a picture with nobody in it needs none; the book's objects have theirs
        self.assertEqual(self.lint(spec("object", props=[{"what": "an iron stove", "where": "by the wall", "size": ""}], carrier="an iron stove")), [])
        self.assertEqual(self.lint(spec(people=[person("Hilde Janssen", holding="Hilde's red thermos")],
                                        props=[{"what": "Hilde's red thermos", "where": "in her hands", "size": ""}])), [])

    def test_people_together_share_a_depth(self):
        two = [person("Hilde Janssen", side="left"), person("Jonas Janssen", side="right", depth="far")]
        self.assertTrue(any("same depth" in x for x in self.lint(spec("medium", two))))
        # a wide view: only those the scene has together
        self.assertEqual(self.lint(spec("wide", two)), [])
        talk = [person("Hilde Janssen", side="left", doing="talking to Jonas"), person("Jonas Janssen", side="right", depth="far")]
        self.assertTrue(any("same depth" in x for x in self.lint(spec("wide", talk))))
        seat = "a wooden chair at the kitchen table"
        sat = [person("Hilde Janssen", side="left", pose="sit", on=seat), person("Jonas Janssen", side="right", depth="near", pose="sit", on=seat)]
        self.assertTrue(any("same depth" in x for x in self.lint(spec("wide", sat))))
        # the near person of an over-the-shoulder view is near by design
        over = [person("Jonas Janssen", facing="away", depth="near", side="left"), person("Hilde Janssen", side="right")]
        self.assertEqual(self.lint(spec("over_shoulder", over)), [])
        # and the words say the one scale
        same = spec("medium", [person("Hilde Janssen", side="left"), person("Jonas Janssen", side="right")])
        self.assertEqual(self.lint(same), [])
        self.assertIn("Hilde Janssen and Jonas Janssen are at the same distance from the camera, drawn at one scale", scenespec.words(1, SB, same))

    def test_writing_is_judged_where_it_is_drawn(self):
        # the carrier of a face is the director's note, not drawn: "the letter K" in it is no writing in the picture
        s = spec("close", [person("Hilde Janssen")], carrier="Hilde's face as she says the letter K meant him")
        self.assertEqual(self.lint(s), [])
        got = self.lint(spec("object", props=[{"what": "a notebook open at an entry", "where": "on the table", "size": ""}], carrier="the notebook"))
        self.assertTrue(any("prop 'a notebook open at an entry' speaks of writing ('entry')" in x for x in got))

    def test_an_object_view_is_the_thing_alone(self):
        s = spec("object", [person("Hilde Janssen")], [{"what": "Hilde's red thermos", "where": "on the table", "size": ""}], carrier="Hilde's red thermos")
        self.assertTrue(any("thing alone" in x for x in self.lint(s)))
        self.assertNotIn("Hilde Janssen:", scenespec.words(1, SB, s))

    def test_a_thing_an_act_names_is_not_a_second_thing(self):
        s = spec(people=[person("Hilde Janssen", doing="her right hand resting flat on the notebook")],
                 props=[{"what": "a black notebook", "where": "closed on the table", "size": "fits in one palm"}])
        got = scenespec.words(1, SB, s)
        self.assertIn("The notebook is a black notebook (its size: fits in one palm), closed on the table.", got)

    def test_the_object_s_picture_gives_look_and_colour_and_the_words_its_size(self):
        import tempfile
        from pathlib import Path

        pic = Path(tempfile.mkdtemp()) / "t.png"
        pic.write_bytes(b"x")
        s = spec(people=[person("Hilde Janssen")], props=[{"what": "Hilde's red thermos", "where": "on the table", "size": ""}])
        with mock.patch.object(sets, "thing", return_value=pic), mock.patch.object(scenespec.cast, "portrait", return_value=Path("none.jpg")):
            got, lead = scenespec.refs(1, SB, {"narration": "x"}, s)
        self.assertEqual([t for t, _ in got], ["Hilde's red thermos: its look and colour; its size in this picture is the one the scene's words give"])
        self.assertNotRegex(lead, r"\b(?:no|not|never|without)\b")

    def test_a_small_thing_s_size_from_the_plan_by_its_own_side_and_against_the_body(self):
        plan = {"landmarks": [{"what": "thermos", "w": .09, "d": .09, "h": .3}, {"what": "plate", "w": .25, "d": .25, "h": .03}]}
        self.assertIn("about 30 cm tall, about as tall as a forearm", sets.sized({}, plan, "thermos"))   # was "30 cm across"
        self.assertIn("about 25 cm across, about as long as a forearm", sets.sized({}, plan, "plate"))
        self.assertEqual(sets.body_size(8), "about the size of a fist")

    def test_faces_at_one_depth_are_measured(self):
        from app import facesize

        face = lambda x, h: (x, 100.0, h * .8, h, .9)   # noqa: E731
        same = spec("medium", [person("Hilde Janssen", side="left"), person("Jonas Janssen", side="right")])
        self.assertIn("one scale", facesize.fault(same, None, [face(200, 160), face(900, 68)], 768))
        self.assertEqual(facesize.fault(same, None, [face(200, 110), face(900, 90)], 768), "")
        self.assertEqual(facesize.fault(same, None, [face(200, 160)], 768), "")   # someone not found: not this check's to say
        # depths that differ are not compared; those that agree are, each face told by its side
        deep = spec("wide", [person("Hilde Janssen", side="left"), person("Jonas Janssen", side="center"), person("Knut Ohlsen", side="right", depth="far")])
        self.assertEqual(facesize.fault(deep, None, [face(100, 100), face(600, 95), face(1100, 30)], 768), "")
        self.assertIn("Hilde Janssen and Jonas Janssen", facesize.fault(deep, None, [face(100, 100), face(600, 40), face(1100, 30)], 768))
        over = spec("over_shoulder", [person("Jonas Janssen", facing="away", depth="near"), person("Hilde Janssen")])
        self.assertEqual(facesize.fault(over, None, [face(100, 300), face(600, 40)], 768), "")

    def test_more_faces_than_people_is_a_person_too_many(self):
        from app import facesize

        face = lambda x, h, s=.9: (x, 100.0, h * .8, h, s)   # noqa: E731
        close = spec("close", [person("Knut Ohlsen")])
        self.assertIn("2 faces are in the picture for 1 person", facesize.fault(close, None, [face(300, 300), face(900, 120)], 768))
        self.assertEqual(facesize.fault(close, None, [face(300, 300)], 768), "")
        # a faint or tiny face (a photo on the wall) is nobody
        self.assertEqual(facesize.fault(close, None, [face(300, 300), face(900, 120, .65), face(1000, 20)], 768), "")
        over = spec("over_shoulder", [person("Jonas Janssen", facing="away", depth="near"), person("Hilde Janssen")])
        self.assertEqual(facesize.fault(over, None, [face(100, 300), face(600, 140)], 768), "")   # the near one's profile may show
        self.assertIn("5 faces", facesize.fault(over, None, [face(100 + 200 * k, 70) for k in range(5)], 768))
        self.assertEqual(facesize.fault(spec("hands", [person("Hilde Janssen")]), None, [face(300, 300)], 768), "")

    def test_a_scale_fault_draws_the_picture_again_once(self):
        from pathlib import Path

        from app import facesize

        same = spec("medium", [person("Hilde Janssen", side="left"), person("Jonas Janssen", side="right")])
        scenes = [{"spec": same}, {"spec": spec("close", [person("Hilde Janssen")])}, {"image_prompt": "old"}]
        looked = []
        wrong = lambda s, f: "heads differ" if s["frame"] == "medium" else ""   # noqa: E731
        with mock.patch.object(facesize, "available", return_value=True), mock.patch.object(facesize, "fault", side_effect=wrong):
            check = jobs.scale_check(scenes, [0, 1, 2], lambda i, f: looked.append(i) or (True, "", 9), print)
            self.assertEqual(check(0, Path("a.png")), (False, "heads differ", 2))   # drawn again
            self.assertEqual(check(0, Path("a.png")), (True, "", 9))                # once: then the usual check, and said
            self.assertEqual(check.left, {0: "heads differ"})
            self.assertEqual(check(1, Path("b.png")), (True, "", 9))                # nothing wrong with it
            self.assertEqual(check(2, Path("c.png")), (True, "", 9))
            # with the AI check off the measuring still works
            alone = jobs.scale_check(scenes, [0], None, print)
            self.assertFalse(alone(0, Path("a.png"))[0])
            self.assertEqual(alone(0, Path("a.png")), (True, "", 7))
            self.assertIsNone(jobs.scale_check(scenes, [2], None, print))           # no spec scene: nothing to measure
        with mock.patch.object(facesize, "available", return_value=False):
            self.assertIsNone(jobs.scale_check(scenes, [0], None, print))

    def test_the_drawing_redraws_a_scale_fault_once_with_the_ai_check_off(self):
        import tempfile
        from pathlib import Path

        from app import facesize
        from app.pipeline import images

        d = Path(tempfile.mkdtemp())
        same = spec("medium", [person("Hilde Janssen", side="left"), person("Jonas Janssen", side="right")])
        scenes = [{"spec": same}, {"spec": same}]
        drawn, logs = [], []

        def paint(prompt, refs, out):
            drawn.append(prompt)
            out.write_bytes(f"{prompt} {len(drawn)}".encode())

        # scene 0: wrong at first, right when drawn again; scene 1: wrong both times - kept, and said
        bad = lambda s, f, found=None: "heads differ" if f.name.startswith("001") or f.name.endswith("try0.png") else ""   # noqa: E731
        with mock.patch.object(facesize, "available", return_value=True), mock.patch.object(facesize, "fault", side_effect=bad), \
                mock.patch.object(images, "helpers", return_value=[]):
            measure = jobs.scale_check(scenes, [0, 1], None, logs.append)
            jobs.draw_pipelined([0, 1], lambda i: d / f"{i:03d}.png", lambda i: (f"p{i}", []), paint, measure, 2, logs.append,
                                lambda k: None, lambda: None, repair=lambda *a: self.fail("a scale fault is drawn anew, not mended"))
        self.assertEqual(sorted(drawn), ["p0", "p0", "p1", "p1"])   # each drawn again once, never a third time
        self.assertEqual(measure.left, {1: "heads differ"})
        self.assertTrue((d / "000.png").exists() and (d / "001.png").exists())
        self.assertTrue(any("heads differ" in m and "sinh lại" in m for m in logs))

    def test_the_picture_check_asks_about_scale(self):
        from app.pipeline import script

        self.assertIn("scale_wrong", script.CHECK_SCHEMA["required"])
        out = {"seen": "x", "story_wrong": False, "anatomy_broken": False, "wrong_period": False, "writing": False, "sides_wrong": False,
               "people_wrong": False, "space_wrong": False, "logic_wrong": False, "scale_wrong": True, "small_flaws": "",
               "problem": "make the flask smaller than her head", "score": 6}
        with mock.patch.object(script, "_ask", return_value=out) as ask:
            ok, problem, score = script._check_image_scored(None, {"image_prompt": "x", "narration": "y"}, "", [])
        self.assertEqual((ok, problem, score), (False, "make the flask smaller than her head", 5))
        self.assertIn("bigger than the head of the one who holds it", ask.call_args[0][0])


class Motion(Base):
    def test_the_clip_s_motion_line_follows_the_spec(self):
        sb = {**SB, "scenes": [{"narration": "x", "place": "Hilde's kitchen", "clip": "lipsync", "alt_prompt": "a",
                                "video_prompt": "The young man tilts his head towards the old woman, her back still in the foreground, the camera steady."},
                               {"narration": "y", "place": "Hilde's kitchen", "clip": "still", "video_prompt": ""}]}
        s = spec("close", [person("Jonas Janssen", doing="leaning a little forward, looking off to the left")])
        scenespec.apply(1, sb, sb["scenes"][0], s)
        got = sb["scenes"][0]["video_prompt"]
        self.assertEqual(got, "The 26-year-old German man: leaning a little forward, looking off to the left; only the 26-year-old German man "
                              "is in the picture, the camera steady.")
        self.assertNotIn("old woman", got)
        self.assertNotRegex(got, r"\b(?:no|not|nobody|never|without)\b")
        scenespec.apply(1, sb, sb["scenes"][1], s)   # the director gave it no clip: it stays a still
        self.assertEqual(sb["scenes"][1]["video_prompt"], "")
        over = spec("over_shoulder", [person("Knut Ohlsen", facing="away"), person("Hilde Janssen", doing="looking across the table at Knut, not blinking")])
        self.assertEqual(scenespec.motion(1, sb, over),
                         "The 36-year-old fisherman, seen from behind, holds still; the 71-year-old German woman: looking across the table at "
                         "the 36-year-old fisherman; only the 36-year-old fisherman and the 71-year-old German woman are in the picture, the camera steady.")
        self.assertIn("The two hands: turning a key", scenespec.motion(1, sb, spec("hands", [person("Hilde Janssen", doing="turning a key")])))

    def test_a_face_alone_is_checked_without_the_place_s_things(self):
        s = spec("close", [person("Hilde Janssen")])
        sc = {"narration": "x", "place": "Hilde's kitchen", "spec": {**s, "words": scenespec.words(1, SB, s)}, "shot": "close"}
        sb = {**SB, "scenes": [sc], "places": [{"name": "Hilde's kitchen", "look": "a kitchen with a big iron stove"}]}
        self.assertNotIn("iron stove", jobs._seen_as(sb, sc)["image_prompt"])
        wide = {**sc, "spec": {**s, "frame": "wide", "words": "w"}, "shot": "wide"}
        self.assertIn("iron stove", jobs._seen_as({**sb, "scenes": [wide]}, wide)["image_prompt"])

    def test_the_clip_checks_read_the_spec_s_words(self):
        from app.pipeline import script

        self.assertEqual(script.picture_words({"image_prompt": "old idea", "spec": {"words": "the spec's words"}}), "the spec's words")
        self.assertEqual(script.picture_words({"image_prompt": "old idea"}), "old idea")


class Parallel(Base):
    def _sb(self, n=20):
        places = ["Hilde's kitchen", "the pub"]
        return {**SB, **SIZED, "scenes": [{"narration": f"line {i}", "place": places[i * 2 // n], "image_prompt": "x"} for i in range(n)]}

    def test_chains_keep_one_talk_in_turn_and_let_places_go_side_by_side(self):
        sb = self._sb()
        got = scenespec.chains(sb, list(range(20)), batch=4)
        self.assertEqual(got, [[[0, 1, 2, 3], [4, 5, 6, 7], [8, 9]], [[10, 11, 12, 13], [14, 15, 16, 17], [18, 19]]])
        # far apart in one place: no sides to carry - short runs share one call
        self.assertEqual(scenespec.chains(sb, [0, 9, 19], batch=4), [[[0, 9, 19]]])
        self.assertEqual(sorted(i for c in scenespec.chains(sb, list(range(20)), batch=8) for part in c for i in part), list(range(20)))

    def test_batches_are_written_side_by_side_and_the_seats_are_decided_first(self):
        import threading
        import time

        sb = self._sb()
        for i in (0, 1, 12):
            sb["scenes"][i]["staged"] = {"present": [{"who": "Hilde Janssen", "pose": "sit"}]}
        seen, live, most, lock = [], [0], [0], threading.Lock()

        def answer(system, content, schema, **k):
            with lock:
                live[0] += 1
                most[0] = max(most[0], live[0])
                seen.append(content)
            time.sleep(.05)
            with lock:
                live[0] -= 1
            if schema is scenespec.BOOK_SCHEMA:
                place = content.split("PLACE: ")[1].split("\n")[0]
                return {"seating": [{"place": place, "who": "Hilde Janssen", "on": f"the chair of {place}"}], "sizes": []}
            idxs = [int(x.split("\n")[0]) for x in content.split("SCENES\n")[1].split("SCENE ")[1:]]
            self.assertIn("the chair of Hilde's kitchen", content)   # every batch reads the seats decided first
            return {"seating": [{"place": "Hilde's kitchen", "who": "Hilde Janssen", "on": "another seat"}],
                    "scenes": [{"scene": i, **spec(people=[person("Hilde Janssen")])} for i in idxs]}

        with mock.patch("app.pipeline.script._ask", side_effect=answer), mock.patch("app.pipeline.script._system", return_value=""):
            got = scenespec.write({"id": 1, "config": {}}, sb, list(range(20)), log=lambda m: None, batch=4, workers=3)
        self.assertEqual(got["done"], list(range(20)))
        self.assertEqual(got["failed"], {})
        self.assertGreater(most[0], 1)   # side by side
        self.assertLessEqual(most[0], 3)
        self.assertEqual(sum("PLACE: " in c for c in seen), 2)   # one small call per place someone sits in
        self.assertEqual(sb["spec_seating"]["Hilde's kitchen"]["Hilde Janssen"], "the chair of Hilde's kitchen")   # decided once
        self.assertTrue(all(sc.get("spec") for sc in sb["scenes"]))

    def test_the_objects_sizes_are_asked_once_and_kept(self):
        sb = {**SB, "scenes": [{"narration": "x", "place": "Hilde's kitchen", "image_prompt": "x"}]}
        asked = []

        def answer(system, content, schema, **k):
            asked.append(schema)
            if schema is scenespec.BOOK_SCHEMA:
                return {"seating": [], "sizes": [{"object": "Hilde's red thermos", "size": "as tall as a forearm"},
                                                 {"object": "a thing nobody has", "size": "big"}]}
            return {"seating": [], "scenes": [{"scene": 0, **spec(people=[person("Hilde Janssen", holding="Hilde's red thermos")],
                                                                    props=[{"what": "Hilde's red thermos", "where": "in her hands", "size": ""}])}]}

        with mock.patch("app.pipeline.script._ask", side_effect=answer), mock.patch("app.pipeline.script._system", return_value=""):
            scenespec.write({"id": 1, "config": {}}, sb, [0], log=lambda m: None)
            scenespec.write({"id": 1, "config": {}}, sb, [0], log=lambda m: None)
        self.assertEqual(sb["spec_sizes"], {"Hilde's red thermos": "as tall as a forearm"})
        self.assertEqual(sum(s is scenespec.BOOK_SCHEMA for s in asked), 1)
        self.assertIn("its size: as tall as a forearm", sets.words(sb["scenes"][0]))

    def test_a_scale_fault_left_in_is_settled_by_code_not_the_old_path(self):
        sb = {**SB, **SIZED, "scenes": [{"narration": "x", "place": "Hilde's kitchen", "image_prompt": "x"}]}
        two = [person("Hilde Janssen", side="left"), person("Jonas Janssen", side="right", depth="far")]
        bad = {"seating": [], "scenes": [{"scene": 0, **spec("medium", two, [{"what": "a tea cup", "where": "on the table", "size": "8 cm tall"}])}]}
        with mock.patch("app.pipeline.script._ask", return_value=bad) as ask, mock.patch("app.pipeline.script._system", return_value=""):
            got = scenespec.write({"id": 1, "config": {}}, sb, [0], log=lambda m: None)
        self.assertEqual(ask.call_count, 2)   # asked again once, as for any fault
        self.assertEqual(got["done"], [0])
        s = sb["scenes"][0]["spec"]
        self.assertEqual({p["depth"] for p in s["people"]}, {"middle"})
        self.assertIn("drawn at one scale", s["words"])
        self.assertNotIn("8 cm", s["words"])

    def test_the_quota_running_out_in_one_batch_stops_them_all(self):
        from app import llm

        sb = self._sb()
        calls = []

        def answer(system, content, schema, **k):
            calls.append(1)
            raise llm.QuotaError("out of quota")

        with mock.patch("app.pipeline.script._ask", side_effect=answer), mock.patch("app.pipeline.script._system", return_value=""):
            with self.assertRaises(llm.QuotaError):
                scenespec.write({"id": 1, "config": {}}, sb, list(range(20)), log=lambda m: None, batch=4, workers=2)
        self.assertLessEqual(len(calls), 2)   # the batches still waiting were never asked
        self.assertFalse(any(sc.get("spec") for sc in sb["scenes"]))


if __name__ == "__main__":
    unittest.main()


class ChannelSetting(unittest.TestCase):
    def test_a_channel_keeps_scene_specs(self):
        from app import db

        cid = db.save_channel(None, "spec channel", {"scene_specs": True, "layout_boxes": False})
        cfg = db.get_channel(cid)["config"]
        self.assertTrue(cfg["scene_specs"])
        self.assertFalse(cfg["layout_boxes"])


def test_a_picture_held_through_a_passage_is_written_for_the_passage():
    """#141 (2026-12-21): picture 201 was written for its first line (Inken alone) and held through 15 lines of her
    quarrel with her father - 20 of 24 held pictures left out people who talk in their passage."""
    from app import scenespec

    scenes = [{"narration": "Inken stands at the board.", "place": "classroom", "speakers": ["Inken"], "cast": ["Inken"]},
              {"narration": "Mats will nach Föhr.", "place": "classroom", "speakers": ["Inken"],
               "reuse": {"from": 0, "view": "wide", "focus": "center", "hold": True}},
              {"narration": "Das hat er nie gesagt.", "place": "classroom", "speakers": ["Thees"],
               "reuse": {"from": 0, "view": "wide", "focus": "center", "hold": True}},
              {"narration": "Elsewhere.", "place": "jetty", "speakers": ["Jonas"]}]
    row = scenespec._row({"scenes": scenes}, 0, "")
    assert "STAYS ON SCREEN through 3 sentences" in row and "Inken, Thees" in row and "Das hat er nie gesagt." in row
    assert "STAYS ON SCREEN" not in scenespec._row({"scenes": scenes}, 3, "")
