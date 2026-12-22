"""The explainers' cutaway, papers on a desk, and one map that grows (owner, 2026-12-22)."""
from app.pipeline import explgfx, geomap, motion, script

CUT = {"kind": "cross_section", "title": "T", "section": "coast", "line": "cable", "broken": True,
       "parts": [{"at": "station", "label": "陸揚局", "display": "", "hot": True}, {"at": "deep", "label": "外国へ", "display": "80m", "hot": False},
                 {"at": "moon", "label": "x", "display": "", "hot": False}]}
PAPERS = {"kind": "collage", "title": "T", "pieces": [{"who": "A", "date": "2025", "text": "課題は集中", "mark": "集中"}, {"who": "B", "date": "", "text": "分散へ", "mark": "nowhere"}]}


def test_only_what_can_be_drawn_is_kept():
    c = script._clean_graphic(CUT)
    assert [p["at"] for p in c["parts"]] == ["station", "deep"] and c["broken"]
    assert script._clean_graphic({**CUT, "section": "space"}) is None
    assert script._clean_graphic({**CUT, "parts": CUT["parts"][:1]}) is None
    p = script._clean_graphic(PAPERS)
    assert [x["mark"] for x in p["pieces"]] == ["集中", ""]
    assert script._clean_graphic({**PAPERS, "pieces": PAPERS["pieces"][:1]}) is None


def test_every_section_and_line_draws_and_its_words_translate():
    for sec in explgfx.SECTIONS:
        for line in explgfx.LINES:
            g = script._clean_graphic({**CUT, "section": sec, "line": line, "parts": [{"at": a, "label": a, "display": "", "hot": False} for a in explgfx.ANCHORS[sec]]})
            html = motion._markup("cross_section", 0, g)
            assert html.count('class="lb ') == 5 and ("brk" in html) == (line != "none")
    g = script._clean_graphic(PAPERS)
    words = script._extract_graphic_texts(g)
    back = script._apply_graphic_texts(g, [w and w + "!" for w in words])
    assert back["pieces"][0]["who"] == "A!" and script._apply_graphic_texts(g, words) == g
    assert "<script" not in motion._markup("collage", 0, {**g, "pieces": [{"who": "<script>", "date": "", "text": "x", "mark": ""}] * 2})


def _m(*stops, **k):
    return {"graphic": {"kind": "map_route_full", "title": "t", "stops": [{"name": n, "lat": a, "lon": o, "hot": False} for n, a, o in stops], **k}, "narration": ""}


B, S, US = ("Boso", 34.97, 139.95), ("Shima", 34.3, 136.8), ("Oregon", 45.2, -123.9)


def test_a_map_starts_where_the_last_one_ended():
    own = _m(S, US)["graphic"]
    tl = [_m(B, S), {"narration": ""}, {"graphic": own}, _m(("Hamburg", 53.5, 9.9), ("Gdansk", 54.4, 18.6))]
    assert geomap.continue_maps(tl, 1920, 1080) == 1
    assert "from_map" not in tl[0]["graphic"] and "from_map" not in own        # the first from the globe; the storyboard's own untouched
    assert "from_map" not in tl[3]["graphic"]                                  # half the world away: the globe again
    d = geomap.card_data(tl[2]["graphic"], 1920, 1080)
    at, box = d["from"]["at"], d["box"]
    assert at["lon0"] + box["clon"] < 139.95 < at["lon1"] + box["clon"] and at["lat0"] < 34.97 < at["lat1"]
    assert [p["name"] for p in d["past"]] == ["Boso"]                           # Shima is on this map already
    again = [dict(x) for x in tl]
    geomap.continue_maps(again, 1920, 1080)
    assert again == tl                                                         # the same video, the same keys


def test_the_flight_crosses_the_date_line_the_short_way():
    tl = [_m(("Fiji", -18.1, 178.4), ("Tonga", -21.1, -175.2)), _m(B, S)]
    assert geomap.continue_maps(tl, 1920, 1080) == 1
    d = geomap.card_data(tl[1]["graphic"], 1920, 1080)
    assert 20 < d["from"]["at"]["lon0"] < 60


def test_places_only_draws_no_lane():
    d = geomap.card_data(_m(B, S, traffic="none")["graphic"], 1920, 1080)
    html = geomap._card_html(0, d)
    assert 'class="flat places"' in html and 'class="ship"' not in html
    assert 'class="sig"' in geomap._card_html(0, geomap.card_data(_m(B, S, traffic="signal")["graphic"], 1920, 1080))
