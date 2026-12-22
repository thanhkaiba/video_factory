"""Exact animated maps (geomap.py): the sea lanes, the branches, the box, the page."""
import unittest
from unittest import mock

from app.pipeline import geomap

STOPS = [{"name": "ペルシャ湾", "lat": 26.5, "lon": 52.5, "hot": False}, {"name": "ホルムズ海峡", "lat": 26.57, "lon": 56.25, "hot": True},
         {"name": "紅海へ", "lat": 12.6, "lon": 43.3, "hot": False}, {"name": "アジアへ", "lat": 1.3, "lon": 103.8, "hot": False}]


class Geomap(unittest.TestCase):
    def test_a_flow_that_splits_branches_from_the_last_place_it_passes(self):
        self.assertEqual(geomap.legs_of(STOPS), [(0, 1), (1, 2), (1, 3)])
        self.assertEqual(geomap.legs_of(STOPS, fan=False), [(0, 1), (1, 2), (2, 3)])
        plain = [{"name": "Rotterdam"}, {"name": "Suez"}, {"name": "Singapore"}]
        self.assertEqual(geomap.legs_of(plain), [(0, 1), (1, 2)])

    def test_a_fan_without_destinations_splits_at_the_hot_place_or_gathers_into_it(self):
        st = lambda *hot: [{"name": n, "hot": n in hot} for n in ("A", "B", "C", "D")]
        self.assertEqual(geomap.legs_of(st("B"), fan=True), [(0, 1), (1, 2), (1, 3)])
        self.assertEqual(geomap.legs_of(st("A"), fan=True), [(1, 0), (2, 0), (3, 0)])

    def test_a_lane_never_runs_past_its_stops(self):
        class R:
            geometry = {"coordinates": [[0, 0], [1, 0], [2, 0], [3, 0], [4, 0], [5, 0]]}
        import types
        fake = types.SimpleNamespace(searoute=lambda a, b: R())
        with mock.patch.dict("sys.modules", {"searoute": fake}):
            got = geomap.sea_leg({"lon": 1.1, "lat": 0}, {"lon": 3.1, "lat": 0})
        self.assertEqual(got, [[1.1, 0.0], [2.0, 0.0], [3.0, 0.0], [3.1, 0.0]])

    def test_a_lane_whose_last_node_lies_past_the_stop_ends_at_the_stop(self):   # #133 scene 119: ran on to (59, 24)
        class R:
            geometry = {"coordinates": [[56.34, 26.44], [57.1, 25.5], [59.0, 24.0]]}
        import types
        with mock.patch.dict("sys.modules", {"searoute": types.SimpleNamespace(searoute=lambda a, b: R())}):
            got = geomap.sea_leg({"lon": 56.25, "lat": 26.57}, {"lon": 58.2, "lat": 24.8})
        self.assertEqual(got, [[56.25, 26.57], [57.1, 25.5], [58.2, 24.8]])

    def test_the_box_holds_every_stop_and_has_the_frames_shape(self):
        b = geomap.frame_box(STOPS, [[s["lon"], s["lat"]] for s in STOPS], 1920, 1080)
        self.assertAlmostEqual((b["lon1"] - b["lon0"]) / (b["lat1"] - b["lat0"]), 1920 / 1080, places=3)
        for s in STOPS:
            self.assertTrue(b["lon0"] < s["lon"] - b["clon"] < b["lon1"] and b["lat0"] < s["lat"] < b["lat1"])

    def test_a_lane_across_the_date_line_stays_in_one_piece(self):
        self.assertEqual(geomap._unwrap([[170, 0], [-175, 1], [-160, 2]]), [[170, 0], [185, 1], [200, 2]])

    def test_without_the_sea_lanes_a_leg_is_straight(self):
        with mock.patch.dict("sys.modules", {"searoute": None}):
            self.assertEqual(geomap.sea_leg(STOPS[0], STOPS[1]), [[52.5, 26.5], [56.25, 26.57]])

    def test_the_page_has_every_lane_stop_and_name(self):
        with mock.patch.object(geomap, "sea_leg", side_effect=lambda a, b: [[a["lon"], a["lat"]], [b["lon"], b["lat"]]]):
            d = geomap.card_data({"title": "石油", "stops": STOPS}, 1920, 1080)
        self.assertEqual(d["leg_stops"], [(0, 1), (1, 2), (1, 3)])
        self.assertEqual(d["lane_at"], [0, 1, 1])   # the two branches are drawn together
        html = geomap.page([d], 1920, 1080, still=False)
        for k in range(3):
            self.assertIn(f'class="rline l{k}"', html)
        self.assertIn("紅海へ", html)
        self.assertIn('window.__timelines["geomap"]', html)

    def test_a_pipeline_goes_straight_over_land(self):
        stops = [{"name": "Abqaiq", "lat": 25.94, "lon": 49.68}, {"name": "Yanbu", "lat": 24.09, "lon": 38.06}]
        with mock.patch.object(geomap, "sea_leg", side_effect=AssertionError("by sea")):
            d = geomap.card_data({"title": "x", "land": True, "stops": stops}, 1920, 1080)
        self.assertEqual(d["legs"], [[[49.68, 25.94], [38.06, 24.09]]])

    def test_a_black_frame_is_drawn_again_alone(self):   # #133: one black map wherever a render worker began
        import tempfile
        from pathlib import Path
        from PIL import Image

        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            calls = []

            def render(specs, work, *a, **k):
                calls.append(list(specs))
                work.mkdir(parents=True, exist_ok=True)
                shades = {1: [(9, 9, 9), (9, 9, 9), (0, 0, 0), (7, 7, 7)], 2: [(0, 0, 0), (8, 8, 8), (0, 0, 0), (8, 8, 8)]}[len(calls)]
                for n, c in enumerate(shades):
                    Image.new("RGB", (4, 4), c).save(work / f"frame_{n + 1:06d}.png")
                return work, list(range(len(specs)))

            outs = [t / "a.png", t / "b.png", t / "c.png"]
            with mock.patch.object(geomap, "_render", side_effect=render):
                self.assertEqual(geomap.stills(["A", "B", "C"], outs, 4, 4, "ja", t), 3)
            self.assertEqual(calls, [["A", "A", "B", "C"], ["B", "B", "B", "B"]])
            self.assertEqual([Image.open(o).getpixel((0, 0)) for o in outs], [(9, 9, 9), (8, 8, 8), (7, 7, 7)])

    def test_one_place_is_no_map(self):
        self.assertIsNone(geomap.card_data({"title": "x", "stops": STOPS[:1]}, 1920, 1080))


if __name__ == "__main__":
    unittest.main()


class GraphicsHere(unittest.TestCase):
    def test_maps_in_one_render_the_rest_one_by_one_and_a_failure_never_raises(self):
        import tempfile
        from pathlib import Path

        from app import jobs
        from app.pipeline import motion

        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            files = {i: t / f"{i}.png" for i in range(3)}
            scenes = [{"graphic": {"kind": "map_route_full"}}, {"graphic": {"kind": "chart_bar"}}, {"graphic": {"kind": "map_route_full"}}]

            def stills(specs, outs, *a, **k):
                for o in outs:
                    o.write_bytes(b"x")
                return len(outs)

            drawn = []
            with mock.patch.object(jobs, "scene_files", side_effect=lambda v, i: (None, files[i])), \
                    mock.patch.object(jobs, "project_dir", return_value=t), \
                    mock.patch.object(geomap, "ready", return_value=True), \
                    mock.patch.object(geomap, "stills", side_effect=stills) as st, \
                    mock.patch.object(motion, "render_still_preview", side_effect=lambda g, out, *a: (drawn.append(g["kind"]), out.write_bytes(b"x"))):
                jobs.graphics_here(1, scenes, [0, 1, 2], 1920, 1080, "ja", lambda m: None)
            self.assertEqual(len(st.call_args[0][0]), 2)
            self.assertEqual(drawn, ["chart_bar"])
            with mock.patch.object(jobs, "scene_files", side_effect=RuntimeError("disk")):
                jobs.graphics_here(1, scenes, [0], 1920, 1080, "ja", lambda m: None)   # said, not raised


def test_a_map_with_stops_round_the_world_stays_inside_the_world():
    """California, Holland and Tokyo (#138), or Kuwait, Japan and the US (#133): the frame was 870 degrees wide and
    400 tall, the world a small box at the bottom of the picture."""
    from app.pipeline import geomap

    for stops in ([{"name": "A", "lat": 37.35, "lon": -121.96}, {"name": "B", "lat": 37.55, "lon": -121.99},
                   {"name": "C", "lat": 51.42, "lon": 5.40}, {"name": "D", "lat": 35.67, "lon": 139.74}],
                  [{"name": "K", "lat": 29.3, "lon": 48.0}, {"name": "J", "lat": 35.6, "lon": 139.8}, {"name": "U", "lat": 29.7, "lon": -95.0}]):
        d = geomap.card_data({"stops": stops}, 1920, 1080)
        b = d["box"]
        assert -84.01 <= b["lat0"] < b["lat1"] <= 84.01
        assert b["lon1"] - b["lon0"] <= 300
        for s in d["stops"]:   # every place is in the picture
            assert b["lon0"] - 0.01 <= s["lon"] - b["clon"] <= b["lon1"] + 0.01


def test_a_long_map_scene_is_drawn_to_its_end(tmp_path, monkeypatch):
    """Owner 2026-12-20: a 9-second drawing held on its last frame stopped the ships after a short run."""
    from app.pipeline import geomap
    asked = {}
    monkeypatch.setattr(geomap, "_render", lambda specs, work, w, h, lang, still, log=print, frames=geomap.FRAMES: asked.setdefault("f", frames) and (None, []))
    geomap.clip({}, tmp_path, 1920, 1080, 30, 15 * 30, "ja", tmp_path / "m.mp4")
    assert asked["f"] == 15 * 30
    asked.clear()
    geomap.clip({}, tmp_path, 1920, 1080, 30, 4 * 30, "ja", tmp_path / "m.mp4")
    assert asked["f"] == geomap.FRAMES
    asked.clear()
    geomap.clip({}, tmp_path, 1920, 1080, 30, 90 * 30, "ja", tmp_path / "m.mp4")
    assert asked["f"] == geomap.MAX_FRAMES


def test_the_paper_look_dresses_only_the_maps_that_ask_for_it():
    from app.pipeline import geomap, papermap

    spec = {"title": "題", "subtitle": "副", "stops": [{"name": "A", "lat": 35, "lon": 139, "hot": True}, {"name": "B", "lat": 1, "lon": 103}], "note": "9,000 km"}
    plain = geomap.card_data(spec, 1280, 720)
    paper = geomap.card_data({**spec, "look": "paper", "fig": "図 01"}, 1280, 720)
    assert "look" not in plain and paper["look"] == "paper"
    a, b = geomap.page([plain], 1280, 720, True), geomap.page([paper, paper], 1280, 720, True)
    assert "stage paper" not in a and papermap.CSS not in a and 'class="globe"' in a
    assert "stage paper" in b and "図 01" in b and '<svg class="globe">' not in b
    assert 'id="seap0"' in b and "url(#seap1)" in b   # (each map its own patterns: those of a hidden card draw nothing)


def test_paper_is_put_on_every_graphic_of_the_channel_and_taken_off_again(tmp_path, monkeypatch):
    from PIL import Image

    from app import jobs
    from app.pipeline import motion, papermap

    cfg = {"language": "ja", "map_look": "paper"}
    monkeypatch.setattr(jobs.db, "get_video", lambda v: {"channel_id": 1})
    monkeypatch.setattr(jobs.db, "get_channel", lambda c: {"config": cfg})
    scenes = [{"graphic": {"kind": "donut", "title": "割合", "items": [{"label": "A", "value": 40, "display": "40%", "highlight": True}, {"label": "B", "value": 60, "display": "60%"}]}},
              {}, {"graphic": {"kind": "stat_big", "title": "数", "items": [{"label": "x", "display": "18か所"}]}}]
    dark = jobs._graphic_key(scenes[0]["graphic"])
    assert jobs._map_look(9, scenes) and [s["graphic"]["fig"] for s in scenes if s.get("graphic")] == ["図 01", "図 02"]
    assert jobs._graphic_key(scenes[0]["graphic"]) != dark
    html, _ = motion._page("donut", 1280, 720, [scenes[0]["graphic"]], hold=True)
    body = html[html.index("<body>"):]
    assert "図 01" in body and "#e63946" not in body and "tl.progress(1)" in body and papermap.CHART_CSS in html
    cfg["map_look"] = ""
    assert not jobs._map_look(9, scenes) and "look" not in scenes[0]["graphic"]
    plain, _ = motion._page("donut", 1280, 720, [scenes[0]["graphic"]])
    assert "#e63946" in plain and "VFBook" not in plain and "held" not in plain
    src = tmp_path / "001.png"
    Image.new("RGB", (32, 18), (20, 90, 200)).save(src)
    tl = [{"image": src}, {"image": src, "graphic": {"kind": "donut"}}]
    assert papermap.print_pictures(tl, tmp_path / "print") == 1 and tl[0]["image"].parent.name == "print" and tl[1]["image"] == src
