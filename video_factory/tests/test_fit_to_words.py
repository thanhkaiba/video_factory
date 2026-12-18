"""The words a scene is drawn from are the one truth: the blocking (figures, things, shot) is made to agree with them
(#129, 2026-12-18: 13 pictures drawn wrong from a stale blocking after the words were mended)."""
import unittest
from unittest import mock

from tests import isolate

isolate.data("vf_fitwords_")

from app import sets  # noqa: E402

CAST = [{"name": "Hilde Janssen", "look": "71-year-old German woman, small. Always a warm caramel-brown knitted cardigan over a cream blouse"},
        {"name": "Merle Ohlsen", "look": "35-year-old German woman"},
        {"name": "Knut Ohlsen", "look": "36-year-old German fisherman"}]


def fig(who, pose="stand"):
    return {"who": who, "x": .3, "feet": .9, "size": .6, "pose": pose, "facing": "front"}


class Fit(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(sets.cast, "load", return_value=CAST)
        p.start()
        self.addCleanup(p.stop)

    def fit(self, sc):
        return sets.fit_to_words(1, {"scenes": [sc]}, sc)

    def test_negative_clauses_go(self):
        t = sets.without_negatives("Cobbles at the door. Nothing else lies on the ground: no cap, no hat. Only these two people, no one else.")
        self.assertNotIn("cap", t)
        self.assertIn("Only these two people", t)
        self.assertIn("Cobbles at the door", t)

    def test_a_figure_the_words_dropped_leaves_and_the_cast_is_drawn_from_faces(self):
        sc = {"cast": ["Knut Ohlsen", "Merle Ohlsen"], "image_prompt": "Knut speaks to Merle by the tower.",
              "layout": [fig("Hilde Janssen"), fig("Knut Ohlsen")]}
        out, holds = self.fit(sc)
        self.assertEqual([f["who"] for f in out["layout"]], ["Knut Ohlsen"])
        self.assertFalse(holds)            # Merle has no box: drawn with faces, not boxes
        self.assertEqual(len(sc["layout"]), 2)   # the scene itself untouched

    def test_a_hands_shot_whose_words_show_the_person_is_a_medium_view(self):
        sc = {"cast": ["Knut Ohlsen"], "shot": "hands",
              "image_prompt": "Medium view of Knut Ohlsen alone on the jetty, seen from the waist up, gripping the rail."}
        out, holds = self.fit(sc)
        self.assertEqual(out["shot"], "medium")
        self.assertFalse(holds)            # no figure: his face comes from scene_refs

    def test_real_hands_shot_stays(self):
        sc = {"cast": ["Knut Ohlsen"], "shot": "hands", "image_prompt": "Two rough hands grip the wet rail, seen from just behind them."}
        out, holds = self.fit(sc)
        self.assertEqual(out["shot"], "hands")
        self.assertTrue(holds)

    def test_pose_follows_the_words(self):
        sc = {"cast": ["Knut Ohlsen"], "image_prompt": "Knut Ohlsen sits at the table.", "layout": [fig("Knut Ohlsen", "stand")]}
        out, _ = self.fit(sc)
        self.assertEqual(out["layout"][0]["pose"], "sit")

    def test_a_lying_thing_the_words_do_not_name_leaves(self):
        cap = {"what": "black sailor's cap", "x": .3, "y": .6, "w": .3, "h": .3}
        door = {"what": "heavy arched wooden door", "x": 0, "y": 0, "w": .9, "h": .7}
        sc = {"cast": [], "shot": "object", "image_prompt": "Wet cobbles before the heavy arched door. No cap, no hat.",
              "things": [door, cap], "staged": {"lying": [dict(cap)]}}
        out, _ = self.fit(sc)
        self.assertEqual([t["what"] for t in out["things"]], ["heavy arched wooden door"])
        self.assertNotIn("cap", out["image_prompt"])

    def test_staged_words_stay_the_drawn_words(self):
        sc = {"cast": ["Knut Ohlsen"], "image_prompt": "old", "layout": [fig("Hilde Janssen"), fig("Knut Ohlsen")],
              "staged": {"frame": "medium"}}
        sc["staged_prompt"] = "Knut Ohlsen stands alone."
        sc["staged_for"] = sets.blocking_key(sc)
        out, _ = self.fit(sc)
        self.assertEqual(sets.words(out), "Knut Ohlsen stands alone.")

    def test_a_costume_colour_follows_the_look(self):
        t = sets.keep_costume(1, {"scenes": []}, "Hilde Janssen wears a dark blue knitted cardigan and a grey skirt.")
        self.assertIn("warm caramel-brown knitted cardigan", t)
        self.assertNotIn("blue", t)
        same = "Hilde Janssen wears a brown knitted cardigan."
        self.assertEqual(sets.keep_costume(1, {"scenes": []}, same), same)


class Seats(unittest.TestCase):
    """Where someone sits is the director's to say (`on`), never a code default (#129: ~50 scenes in the pub and the
    kitchen drawn with people on the floor; owner 2026-12-18: "ngồi ở đâu là phải tác giả sắp xếp")."""
    PLAN = {"landmarks": [{"what": "small square table by the window", "x": 2.0, "y": 2.0, "w": .8, "d": .8, "h": .75}]}

    def test_the_directors_seat_is_the_seat(self):
        from app import floorplan
        figs = [{"who": "Knut", "pose": "sit"}, {"who": "Thao", "pose": "sit"}, {"who": "Merle", "pose": "sit"}]
        people = [{"who": "Knut", "x": 2.0, "y": 2.8, "on": "a wooden chair at the small square table"},
                  {"who": "Thao", "x": 9, "y": 9, "on": "the bare ground"}, {"who": "Merle", "x": 2.0, "y": 1.2}]
        floorplan.seats(figs, people, self.PLAN)
        self.assertEqual(figs[0]["seat"], "a wooden chair at the small square table")
        self.assertEqual(figs[1]["seat"], "the bare ground")
        self.assertNotIn("seat", figs[2])      # nothing said, nothing guessed

    def test_the_blockout_seats_them_at_the_directors_height(self):
        from app import blockout
        self.assertEqual(blockout._seat_height({"pose": "sit", "x": 2, "y": 2.8, "on": "a wooden chair"}, self.PLAN), .45)
        self.assertEqual(blockout._seat_height({"pose": "sit", "x": 2, "y": 2.8, "on": "the bare ground"}, self.PLAN), 0.0)
        self.assertEqual(blockout._seat_height({"pose": "sit", "x": 2, "y": 2.8}, self.PLAN), 0.0)

    def test_no_seat_means_the_words_or_plain_sitting(self):
        sc = {"image_prompt": "Beyond her sits Knut Ohlsen at a small square table, his beer before him."}
        self.assertEqual(sets.pose_words(sc, {"who": "Knut Ohlsen", "pose": "sit"}), "sitting at a small square table")
        self.assertEqual(sets.pose_words({"image_prompt": "Knut Ohlsen sits, tired."}, {"who": "Knut Ohlsen", "pose": "sit"}), "sitting")


class HeldInWords(unittest.TestCase):
    def test_the_thing_the_words_put_in_a_hand(self):
        glass = {"what": "half-empty glass of beer", "x": .45, "y": 0, "w": .1, "h": .3}
        mug = {"what": "glass mug of hot grog", "x": .1, "y": .2, "w": .1, "h": .1}
        sc = {"image_prompt": "His right hand grips a half-empty glass of beer hard, his left lies flat beside a mug of grog."}
        heads = {id(glass): "half-empty glass", id(mug): "glass mug"}
        self.assertIs(sets.held_in_words(sc, [mug, glass], heads), glass)
