"""The number cards of 2026-12-21 (stat_big, before_after, donut, unit_grid, line_chart): what the director may
write, what is worked out from it, and what is drawn."""
import tempfile
import unittest
from pathlib import Path

from app.pipeline import motion, script


def g(kind, items, **kw):
    return {"kind": kind, "title": "T", "subtitle": "", "source": "", "items": items, **kw}


def it(label, value, display, hot=False):
    return {"label": label, "value": value, "display": display, "highlight": hot}


class CleanTest(unittest.TestCase):
    def test_every_card_is_a_kind_the_director_may_pick(self):
        enum = script.EXPLAINER_SCHEMA["properties"]["graphics"]["items"]["properties"]["kind"]["enum"]
        for k in script.DATA_CARDS:
            self.assertIn(k, enum)
            self.assertIn(k, motion.FULL_KINDS)
            self.assertIn(k, script.SHOT_HOLD)

    def test_stat_big_keeps_one_number(self):
        c = script._clean_graphic(g("stat_big", [it("売上", 250, "月250万円"), it("x", 1, "1")]))
        self.assertEqual(len(c["items"]), 1)
        self.assertIsNone(script._clean_graphic(g("stat_big", [it("売上", 250, "とても多い")])))   # no number on it

    def test_before_after_needs_a_change(self):
        self.assertIsNotNone(script._clean_graphic(g("before_after", [it("前", 400, "400円"), it("後", 500, "500円")])))
        self.assertIsNone(script._clean_graphic(g("before_after", [it("前", 400, "400円"), it("後", 400, "400円")])))
        self.assertIsNone(script._clean_graphic(g("before_after", [it("前", 400, "400円")])))

    def test_donut_shares_fit_in_a_whole(self):
        ok = script._clean_graphic(g("donut", [it("A", 60, "60%", True), it("B", 20, "20%"), it("C", 20, "20%")]))
        self.assertEqual(len(ok["items"]), 3)
        self.assertIsNone(script._clean_graphic(g("donut", [it("A", 80, "80%"), it("B", 40, "40%")])))

    def test_unit_grid_is_a_percent(self):
        self.assertIsNotNone(script._clean_graphic(g("unit_grid", [it("世界の6割", 60, "6割")])))
        self.assertIsNone(script._clean_graphic(g("unit_grid", [it("x", 250, "250%")])))

    def test_line_chart_keeps_one_turning_point(self):
        c = script._clean_graphic(g("line_chart", [it("2019", 100, "100", True), it("2020", 42, "42", True), it("2021", 55, "55")]))
        self.assertEqual([x["highlight"] for x in c["items"]], [True, False, False])
        self.assertIsNone(script._clean_graphic(g("line_chart", [it("2019", 1, "1"), it("2020", 2, "2")])))

    def test_card_texts_are_translated_numbers_kept(self):
        c = g("before_after", [it("前", 400, "400円"), it("後", 500, "500円")])
        texts = script._extract_graphic_texts(c)
        self.assertEqual(texts[3:], ["前", "400円", "後", "500円"])
        out = script._apply_graphic_texts(c, ["T", "", "", "vorher", "400 Yen", "nachher", "500 Yen"])
        self.assertEqual([x["label"] for x in out["items"]], ["vorher", "nachher"])
        self.assertEqual([x["value"] for x in out["items"]], [400, 500])


class DrawTest(unittest.TestCase):
    def test_badge_and_lit_squares_come_from_the_values(self):
        _, v, _ = motion._prepare_full_spec(g("before_after", [it("前", 400, "400円"), it("後", 500, "500円")]), 1280, 720, None)
        self.assertEqual(v["badge"], "+25%")
        _, v, _ = motion._prepare_full_spec(g("before_after", [it("前", 200, "200"), it("後", 190, "190")]), 1280, 720, None)
        self.assertEqual(v["badge"], "−5.0%")
        _, v, _ = motion._prepare_full_spec(g("unit_grid", [it("x", 60, "6割")]), 1280, 720, None)
        self.assertEqual(v["on"], 6)

    def test_odometer_rolls_digits_only(self):
        html = motion._odo("1,250万")
        self.assertEqual(html.count('class="strip"'), 4)   # 1 2 5 0
        self.assertIn('data-i="12"', html)                  # the 2: one turn then 2
        self.assertIn(">,<", html)
        self.assertEqual(motion._split_num("約250万円"), ("約", "250", "万円"))

    def test_line_axis_does_not_magnify_a_small_change(self):
        _, lo, _ = motion._line_points([it("a", 100, "100"), it("b", 42, "42"), it("c", 90, "90")])
        self.assertEqual(lo, 0.0)   # a big swing: the axis starts at zero
        _, lo, _ = motion._line_points([it("a", 100, "100"), it("b", 98, "98"), it("c", 103, "103")])
        self.assertGreater(lo, 0.0)

    def test_every_card_has_markup_and_a_still(self):
        cards = [g("stat_big", [it("売上", 250, "月250万円")]), g("before_after", [it("前", 400, "400円"), it("後", 500, "500円")]),
                 g("donut", [it("A", 60, "60%", True), it("B", 40, "40%")]), g("unit_grid", [it("x", 60, "6割")]),
                 g("line_chart", [it("2019", 100, "100"), it("2020", 42, "42", True), it("2021", 55, "55")])]
        with tempfile.TemporaryDirectory() as d:
            for c in cards:
                kind, v, _ = motion._prepare_full_spec(c, 1280, 720, None)
                html, _ = motion._page(kind, 1280, 720, [v])
                self.assertIn("gsap", html)
                out = Path(d) / f"{kind}.png"
                self.assertTrue(motion.render_still_preview(c, out, 640, 360, "ja"))
                self.assertGreater(out.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
