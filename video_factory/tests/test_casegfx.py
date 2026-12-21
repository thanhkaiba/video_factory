"""True-crime graphics (owner, 2026-12-21): the investigation board kept from chapter to chapter, documents, timelines,
phones, statements; the case-file chapter card; the director's pass that places them."""
from app import jobs
from app.pipeline import casegfx, motion, script


def _board(people, links=()):
    return {"graphic": {"kind": "case_board", "people": [dict(p) for p in people], "links": [dict(x) for x in links]}}


def test_a_later_board_animates_only_what_is_new():
    a, b = {"name": "Ana", "role": "victim"}, {"name": "Ion", "role": "suspect"}
    scenes = [_board([a, b], [{"a": "Ana", "b": "Ion"}]), {"narration": "x"},
              _board([a, {**b, "crossed": True}, {"name": "Vecinul", "role": "witness"}], [{"a": "Ion", "b": "Ana"}, {"a": "Ion", "b": "Vecinul"}])]
    casegfx.continue_boards(scenes)
    first, last = scenes[0]["graphic"], scenes[2]["graphic"]
    assert all(p["is_new"] for p in first["people"]) and first["links"][0]["is_new"]
    assert [p["is_new"] for p in last["people"]] == [False, False, True]
    assert last["people"][1]["cross_now"] and not last["people"][0]["cross_now"]
    assert [x["is_new"] for x in last["links"]] == [False, True]   # the same two people, either way round, is the same string


def test_every_case_kind_draws_and_is_a_full_scene():
    assert set(casegfx.KINDS) <= set(motion.FULL_KINDS)
    assert motion.CHAPTER_KINDS["file"] == "chapter_file"
    specs = {
        "case_board": {"people": [{"name": "Ana", "role": "victim", "tag": "dispărută", "is_new": True},
                                  {"name": "Ion", "role": "suspect", "crossed": True, "cross_now": True, "stamp": "condamnat"}],
                       "links": [{"a": "Ana", "b": "Ion", "label": "soț", "is_new": True}], "focus": "Ion", "label": "Capitolul 2", "title": "Cine minte?"},
        "case_doc": {"doc_type": "verdict", "head": "Sentința", "lines": ["Ion este condamnat", "la 25 de ani"], "highlight": 1, "redact": ["Ion"], "stamp": "definitiv"},
        "case_timeline": {"title": "Ore", "events": [{"date": "22:00", "label": "a"}, {"date": "04:00", "label": "b"}], "now": 1, "counter": {"display": "6540", "label": "zile"}},
        "case_phone": {"mode": "sms", "items": [{"side": "in", "text": "Sunt bine", "time": "10:12"}]},
        "case_testimony": {"left": {"who": "A", "quote": "acasă"}, "right": {"who": "B", "quote": "a plecat"}, "clash": "nu"},
        "chapter_file": {"num": "02", "label": "Capitolul 2", "title": "Noaptea", "stamp": "Dosar"},
    }
    for kind, v in specs.items():
        html = motion._markup(kind, 0, v)
        assert html and "None" not in html, kind
        page, _ = motion._page(kind, 1920, 1080, [v])
        assert kind in motion.TWEENS and motion.FRAMES[kind] > 0
        assert "<" in page
    board = motion._markup("case_board", 0, specs["case_board"])
    assert 'class="x1 now"' in board and "str new" in board and "condamnat" in board and "sil" in board
    doc = motion._markup("case_doc", 0, specs["case_doc"])
    assert '<span class="rd">Ion<i></i></span>' in doc and 'class="ln hi"' in doc


def test_the_case_file_chapter_card():
    card = jobs._chapter_card({"chapter_styles": ["file"]}, "ro", 3, "Noaptea", ["a", "b", "Noaptea"])
    assert card["kind"] == "chapter_file" and card["vars"]["stamp"] == "Dosar" and card["vars"]["num"] == "03"


def test_crime_graphics_turn_on_the_graphic_drawing():
    assert jobs.graphics_on({"crime_graphics": True}) and jobs.graphics_on({"explainer_graphics": True}) and not jobs.graphics_on({})
    assert "crime" in jobs._owed_new_steps({"crime_graphics": True, "format": "long"}, {"scenes": [{}] * 8})
    assert "crime" not in jobs._owed_new_steps({"crime_graphics": True, "format": "long"}, {"scenes": [{}] * 8, "crime_planned": True})


def test_a_board_of_unknown_people_or_strings_is_cleaned():
    g = script._clean_case({"kind": "case_board", "people": [{"name": "Ana", "role": "victim"}, {"name": "Ion", "role": "boss"}],
                            "links": [{"a": "Ana", "b": "Ion", "label": "soț"}, {"a": "Ana", "b": "Nobody", "label": "x"}], "focus": "Nobody"})
    assert [p["role"] for p in g["people"]] == ["victim", "other"] and len(g["links"]) == 1 and g["focus"] == "Ana"
    assert script._clean_case({"kind": "case_board", "people": [{"name": "Ana"}], "links": []}) is None
    assert script._clean_case({"kind": "case_doc", "lines": ["one"]}) is None


def test_the_director_places_graphics_off_chapter_starts_and_keeps_the_board(monkeypatch):
    scenes = [{"narration": f"s{i}", "chapter": "1. A" if i < 6 else "2. B"} for i in range(12)]
    board = {"kind": "case_board", "title": "Cine?", "label": "Capitolul 1", "focus": "Ana", "links": [],
             "people": [{"name": "Ana", "role": "victim", "tag": "", "crossed": False, "stamp": ""},
                        {"name": "Ion", "role": "suspect", "tag": "", "crossed": False, "stamp": ""}]}
    ask = {"graphics": [{**board, "i": 0}, {**board, "i": 2}, {**board, "i": 3}, {**board, "i": 6},
                        {**board, "i": 8, "people": board["people"] + [{"name": "Vecinul", "role": "witness", "tag": "", "crossed": False, "stamp": ""}]}]}
    monkeypatch.setattr(script, "_ask", lambda *a, **k: ask)
    n = script.crime_pass({"config": {"language": "ro"}}, {"scenes": scenes, "title": "T"}, log=lambda *_: None)
    placed = [i for i, sc in enumerate(scenes) if sc.get("graphic")]
    assert placed == [2, 8] and n == 2   # not scene 0, not right after another, not a chapter's first scene
    assert [p["is_new"] for p in scenes[8]["graphic"]["people"]] == [False, False, True]


def test_an_explainer_gets_documents_and_dates_beside_its_maps_never_next_to_them(monkeypatch):
    scenes = [{"narration": f"s{i}", "chapter": "1. A"} for i in range(14)]
    scenes[5]["graphic"] = {"kind": "map_route_full", "title": "m"}
    doc = {"kind": "case_doc", "doc_type": "report", "head": "HORIBA", "date": "2026", "lines": ["a", "b"], "highlight": 0, "redact": [], "stamp": ""}
    board = {"kind": "case_board", "people": [{"name": "A", "role": "other"}, {"name": "B", "role": "other"}], "links": []}
    seen = {}

    def ask(system, content, *a, **k):
        seen["sys"], seen["content"] = system, content
        return {"graphics": [{**doc, "i": 4}, {**doc, "i": 9}, {**board, "i": 12}]}
    monkeypatch.setattr(script, "_ask", ask)
    n = script.crime_pass({"config": {"language": "ja"}}, {"scenes": scenes}, log=lambda *_: None, kinds=jobs.STORY_KINDS)
    assert n == 1 and scenes[9]["graphic"]["kind"] == "case_doc" and scenes[5]["graphic"]["kind"] == "map_route_full"
    assert "case_board" not in seen["sys"] and "[5] [graphic]" in seen["content"]
    assert not scenes[12].get("graphic")   # a kind the channel did not ask for
    # run again: its own graphics give way, the map stays
    monkeypatch.setattr(script, "_ask", lambda *a, **k: {"graphics": []})
    script.crime_pass({"config": {"language": "ja"}}, {"scenes": scenes}, log=lambda *_: None, kinds=jobs.STORY_KINDS)
    assert not scenes[9].get("graphic") and scenes[5]["graphic"]["kind"] == "map_route_full"
    assert jobs._story_gfx({"explainer_graphics": True, "story_graphics": True, "format": "long"})
