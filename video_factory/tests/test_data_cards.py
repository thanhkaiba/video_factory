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


class MapTouchesTest(unittest.TestCase):
    STOPS = [{"name": "A", "lat": 26.6, "lon": 50.2, "hot": False}, {"name": "B", "lat": 26.6, "lon": 56.3, "hot": True}]

    def test_the_map_keeps_lit_countries_and_a_route_note_with_a_number(self):
        c = script._clean_graphic({"kind": "map_route_full", "title": "T", "stops": self.STOPS, "countries": ["Iran", " "], "route_note": "約12,000km"})
        self.assertEqual(c["hot_countries"], ["Iran"])
        self.assertEqual(c["note"], "約12,000km")
        c = script._clean_graphic({"kind": "map_route_full", "title": "T", "stops": self.STOPS, "countries": [], "route_note": "とても遠い"})
        self.assertNotIn("note", c)
        self.assertNotIn("hot_countries", c)

    def test_the_route_note_is_translated(self):
        c = {"kind": "map_route_full", "title": "T", "subtitle": "", "source": "", "stops": self.STOPS, "note": "20日"}
        texts = script._extract_graphic_texts(c)
        self.assertEqual(texts[-1], "20日")
        self.assertEqual(script._apply_graphic_texts(c, texts[:-1] + ["20 Tage"])["note"], "20 Tage")

    def test_country_names_match_the_atlas(self):
        from unittest import mock

        from app.pipeline import geomap

        topo = '{"objects": {"countries": {"geometries": [{"properties": {"name": "United States of America"}}, {"properties": {"name": "Iran"}}]}}}'
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "world-atlas" / "countries-10m.json"
            f.parent.mkdir()
            f.write_text(topo, encoding="utf-8")
            with mock.patch.object(geomap, "_mods", return_value=Path(d)):
                self.assertEqual(geomap.country_names(["usa", "IRAN", "Narnia"]), ["United States of America", "Iran"])

    def test_the_map_page_carries_the_note_and_callout_lines(self):
        from app.pipeline import geomap

        d = {"title": "T", "subtitle": "", "source": "", "stops": [{**s} for s in self.STOPS], "legs": [[[50.2, 26.6], [56.3, 26.6]]],
             "leg_stops": [(0, 1)], "lane_at": [0], "box": {}, "hot_countries": [], "note": "20日"}
        html = geomap._card_html(0, d)
        self.assertIn('class="note"', html)
        self.assertEqual(html.count('<line class="lead'), 2)
