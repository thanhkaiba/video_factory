"""A place's picture gets the place's look less what its camera does not see, and how far back each box stands.
Tập 4 (the owner, 2026-12-07): the view from the veranda out to the gate drew the house; the yard's hedge 14 m away
was drawn against the house, and its gate at the kitchen door."""
import unittest

from app import sets

LOOK = ("An uneven worn red-brick courtyard, mossy at the edges, in front of a low single-storey house. The house has a "
        "plain straight two-slope roof of small flat mossy clay tiles, damp-stained yellow lime-washed walls, square brick "
        "veranda pillars and dark plank doors. Straw mats lie on the bricks, with a tall round haystack, a thick column of "
        "tightly packed golden rice straw taller than a man, rounded on top, only the tip of its bamboo pole at the very "
        "top and a woven-bamboo gate in a bamboo hedge. A separate thatched kitchen stands at one side.")
PLAN = {"landmarks": [
    {"what": "low single-storey house with mossy tile roof", "x": 10, "y": 19.5, "w": 14, "d": 5, "h": 4.5},
    {"what": "low brick veranda", "x": 10, "y": 16.2, "w": 14, "d": 1.6, "h": .4},
    {"what": "square brick veranda pillar", "x": 4, "y": 15.6, "w": .35, "d": .35, "h": 3},
    {"what": "dark plank front doors", "x": 10, "y": 17, "w": 2, "d": .2, "h": 2.2},
    {"what": "worn red-brick courtyard", "x": 10, "y": 9, "w": 18, "d": 12, "h": .05},
    {"what": "straw mats on the bricks", "x": 9, "y": 11, "w": 4.5, "d": 3, "h": .02},
    {"what": "tall round haystack of packed straw, rounded top", "x": 15, "y": 8, "w": 2.6, "d": 2.6, "h": 3.5},
    {"what": "bamboo pole of the haystack", "x": 15, "y": 8, "w": .15, "d": .15, "h": 5},
    {"what": "woven-bamboo gate", "x": 11, "y": 1, "w": 2, "d": .3, "h": 2},
    {"what": "bamboo hedge east of gate", "x": 17, "y": 1, "w": 10, "d": .7, "h": 3.5},
    {"what": "thatched kitchen hut", "x": 19.2, "y": 12.5, "w": 4, "d": 4, "h": 3}]}


class LookForView(unittest.TestCase):
    def test_looking_out_to_the_gate_the_house_is_not_named(self):
        seen = ["straw mats on the bricks", "tall round haystack of packed straw, rounded top", "bamboo hedge east of gate",
                "woven-bamboo gate"]
        got = sets.look_for_view(LOOK, PLAN, seen)
        self.assertNotIn("house", got)
        self.assertNotIn("kitchen", got)
        self.assertIn("haystack", got)
        self.assertIn("gate", got)

    def test_the_hedge_alone_brings_no_gate_and_no_haystack_words(self):
        seen = ["square brick veranda pillar", "thatched kitchen hut", "bamboo hedge east of gate"]
        got = sets.look_for_view(LOOK, PLAN, seen)
        self.assertNotIn("gate", got)
        self.assertNotIn("straw taller", got)   # the haystack's describing words go with it
        self.assertIn("kitchen", got)

    def test_everything_in_view_keeps_the_whole_look(self):
        seen = [m["what"] for m in PLAN["landmarks"] if m["what"] not in ("worn red-brick courtyard", "bamboo pole of the haystack")]
        self.assertEqual(sets.look_for_view(LOOK, PLAN, seen), LOOK)

    def test_where_a_thing_lies_is_not_what_it_is(self):
        # Tập 4 garden from the back door: "mustard rows near the house" counted the house (and "the") as in view, the
        # sentence on the house's back wall stayed, and a house was drawn in the garden
        garden = {"landmarks": [{"what": "damp-stained back wall of the house", "x": 7, "y": .6, "w": 15, "d": 1.2, "h": 3.4},
                                {"what": "mustard rows near the house", "x": 7, "y": 5, "w": 12, "d": 3.5, "h": .3},
                                {"what": "bamboo duck pen with straw nests", "x": 10, "y": 10, "w": 5, "d": 4, "h": .9}]}
        look = ("The garden behind the house: straight rows of mustard greens, with a duck pen in the middle. "
                "The back wall of the house is damp-stained lime-wash.")
        got = sets.look_for_view(look, garden, ["mustard rows near the house", "bamboo duck pen with straw nests"])
        self.assertNotIn("back wall", got)
        self.assertIn("duck pen", got)
        self.assertEqual(sets._heads("mustard rows near the house"), {"mustard", "row"})
        # and "behind the house" itself: the garden looking north at its hedge got the house drawn in (Tập 4)
        self.assertNotIn("house", got)
        self.assertTrue(got.startswith("The garden: straight rows"), got)
        # where the house is in view, it stays
        both = sets.look_for_view(look, garden, ["damp-stained back wall of the house", "mustard rows near the house"])
        self.assertIn("behind the house", both)

    def test_a_wall_shelf_is_a_shelf(self):
        # Tập 4, Bà Nhung's room toward the door: the lamp shelf (by the bed, behind the camera) stayed in the look
        # because "wall" of "wall shelf" was read as the wall in view, and the lamp was drawn by the door
        room = {"landmarks": [{"what": "south plain wall", "x": 2, "y": .1, "w": 4, "d": .1, "h": 2.6},
                              {"what": "plank door with wooden latch", "x": 2, "y": .15, "w": .9, "d": .1, "h": 1.9},
                              {"what": "narrow wall shelf with kerosene lamp", "x": 3.8, "y": 3.5, "w": .2, "d": .8, "h": .1, "z": 1.4}]}
        look = ("A small dim room with a damp-stained yellow lime-washed wall. A narrow wall shelf holds a small glass "
                "kerosene lamp with a bulbous glass chimney. A weathered plank door with a wooden latch.")
        got = sets.look_for_view(look, room, ["south plain wall", "plank door with wooden latch"])
        self.assertNotIn("shelf", got)
        self.assertNotIn("lamp", got)
        self.assertIn("door", got)

    def test_a_clause_after_a_semicolon_about_what_is_behind_goes(self):
        kitchen = {"landmarks": [{"what": "clay hearth with three fire-blackened supports", "x": 1, "y": 3, "w": 1, "d": 1, "h": .4},
                                 {"what": "bright bamboo-framed doorway", "x": 2, "y": .1, "w": 1, "d": .1, "h": 1.8}]}
        look = ("A clay hearth of three blackened supports holds dented pots; a low bright doorway with a bamboo frame "
                "looks out onto the courtyard.")
        got = sets.look_for_view(look, kitchen, ["clay hearth with three fire-blackened supports"])
        self.assertIn("hearth", got)
        self.assertNotIn("doorway", got)

    def test_a_kind_word_of_an_unseen_thing_does_not_take_what_is_seen(self):
        # the kitchen's rice bin behind the camera took "rice straw ... heaped in a corner" out of the hearth's view
        kitchen = {"landmarks": [{"what": "heap of rice straw", "x": 1, "y": 3, "w": 1, "d": 1, "h": .8},
                                 {"what": "rice bin", "x": 2, "y": .3, "w": .6, "d": .6, "h": .7}]}
        got = sets.look_for_view("Rice straw and firewood are heaped in a corner. A rice bin stands by the door.",
                                 kitchen, ["heap of rice straw"])
        self.assertIn("firewood", got)
        self.assertNotIn("bin", got)

    def test_a_big_tree_behind_the_camera_leaves_the_words(self):
        # Tập 5's tea stall looking west: "under a huge old banyan tree" drew the banyan huge into the view
        stall = {"landmarks": [{"what": "packed-earth road", "x": 2.5, "y": 7, "w": 5, "d": 14, "h": .2},
                               {"what": "huge old banyan trunk", "x": 1.6, "y": 11.8, "w": 2.2, "d": 2.2, "h": 14},
                               {"what": "banyan canopy", "x": 3, "y": 11, "w": 9, "d": 6, "h": 5, "z": 6},
                               {"what": "palm-thatch roof", "x": 9, "y": 7, "w": 7.4, "d": 9, "h": .7, "z": 2.4}]}
        look = "Thick palm-leaf thatch on thin bamboo posts, beside a packed-earth road under a huge old banyan tree."
        got = sets.look_for_view(look, stall, ["palm-thatch roof", "packed-earth road"])
        self.assertNotIn("banyan", got)
        self.assertIn("packed-earth road", got)
        self.assertIn("banyan", sets.look_for_view(look, stall, ["palm-thatch roof", "packed-earth road", "huge old banyan trunk", "banyan canopy"]))

    def test_far_words(self):
        self.assertEqual(sets.far_words(2), "close to the camera")
        self.assertIn("about 5 m", sets.far_words(5))
        self.assertIn("far back", sets.far_words(14))


if __name__ == "__main__":
    unittest.main()
