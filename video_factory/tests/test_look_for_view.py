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

    def test_far_words(self):
        self.assertEqual(sets.far_words(2), "close to the camera")
        self.assertIn("about 5 m", sets.far_words(5))
        self.assertIn("far back", sets.far_words(14))


if __name__ == "__main__":
    unittest.main()
