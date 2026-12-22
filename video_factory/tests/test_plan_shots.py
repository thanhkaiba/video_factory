"""Calm pace (owner 2026-12-20, JP #133): scenes of one idea grouped into shots that hold one picture long enough."""
from app.pipeline import render, script


def _sb(kinds, chapters=None):
    sc = []
    for i, k in enumerate(kinds):
        s = {"narration": f"line {i}", "image_prompt": "a port", "chapter": (chapters or ["A"] * len(kinds))[i]}
        if k != "photo":
            s["graphic"] = {"kind": k, "title": f"g{i}", "stops": [{"name": "x"}, {"name": "y"}]}
        sc.append(s)
    return {"title": "t", "scenes": sc}


def _tl(durs, extra=None):
    return [{"dur": d, **((extra or {}).get(i) or {})} for i, d in enumerate(durs)]


def test_calm_pace_only_news_and_explainers():
    assert script.calm_pace({"content_type": "news"})
    assert script.calm_pace({"explainer_graphics": True})
    assert not script.calm_pace({"content_type": "story"})
    assert not script.calm_pace({"explainer_graphics": True, "format": "short"})


def test_editor_shots_checked(monkeypatch):
    sb = _sb(["photo", "map_route_full", "photo", "chart_bar", "photo", "photo"], ["A", "A", "A", "A", "B", "B"])
    # the editor tries to run a shot across the chapter start at 4: cut there
    monkeypatch.setattr(script, "_ask", lambda *a, **k: {"shots": [{"first": 0, "last": 0, "show": 0},
                                                                   {"first": 1, "last": 2, "show": 1},
                                                                   {"first": 3, "last": 5, "show": 3}]})
    joined = script.plan_shots({"config": {}}, sb, _tl([5, 6, 6, 5, 7, 7]))
    s = sb["scenes"]
    assert s[1]["span"] == {"to": 2, "show": 1} and s[2]["in_span"] == 1
    assert s[3].get("span") is None or s[3]["span"]["to"] == 3
    assert s[4].get("in_span") is None   # a new chapter opens its own shot
    assert joined >= 1


def test_short_map_holds_through_next_photos_without_editor(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no AI")
    monkeypatch.setattr(script, "_ask", boom)
    sb = _sb(["photo", "map_route_full", "photo", "photo", "chart_bar", "photo"])
    script.plan_shots({"config": {}}, sb, _tl([5, 4, 4, 4, 5, 5]))
    s = sb["scenes"]
    assert s[1]["span"]["to"] == 3 and s[2]["in_span"] == 1 and s[3]["in_span"] == 1   # 4+4+4 = 12 s >= 11 s
    assert s[4].get("in_span") is None   # never over a chart


def test_mark_scene_starts_its_own_shot(monkeypatch):
    monkeypatch.setattr(script, "_ask", lambda *a, **k: {"shots": [{"first": 0, "last": 3, "show": 0}]})
    sb = _sb(["photo"] * 4)
    script.plan_shots({"config": {}}, sb, _tl([4, 4, 4, 4], {2: {"mark": {"when": "1990"}}}))
    s = sb["scenes"]
    assert s[0]["span"]["to"] == 1 and s[2].get("in_span") is None


def test_too_long_shot_split(monkeypatch):
    monkeypatch.setattr(script, "_ask", lambda *a, **k: {"shots": [{"first": 0, "last": 5, "show": 4}]})
    sb = _sb(["photo"] * 6)
    script.plan_shots({"config": {}}, sb, _tl([8] * 6))
    s = sb["scenes"]
    assert s[0]["span"]["to"] < 5 and any(x.get("span") for x in s[1:])


def test_render_shots_of_stops_at_stale_plan():
    scenes = [{"span": {"to": 3, "show": 1}}, {"in_span": 0}, {}, {"in_span": 0}]
    assert render.shots_of(scenes) == {0: (1, 1)}


def test_the_few_pictures_of_a_chart_video_stay_on_screen(monkeypatch):
    """JP #144 (2026-12-22): the engineer's scenes were kept under the chart beside them and never seen."""
    kinds = ["photo", "cross_section", "stat_big", "photo", "map_route_full", "chart_bar", "map_route_full", "photo", "stat_big", "photo"]
    sb = _sb(kinds)
    monkeypatch.setattr(script, "_ask", lambda *a, **k: {"shots": [{"first": 0, "last": 1, "show": 1}, {"first": 2, "last": 3, "show": 2},
                                                                   {"first": 4, "last": 4, "show": 4}, {"first": 5, "last": 5, "show": 5},
                                                                   {"first": 6, "last": 7, "show": 6}, {"first": 8, "last": 9, "show": 8}]})
    script.plan_shots({"config": {}}, sb, _tl([7, 12, 15, 9, 14, 12, 9, 7, 10, 4]))
    s = sb["scenes"]
    assert all("in_span" not in s[k] and "span" not in s[k] for k in (0, 1, 2, 3))
    assert s[7]["in_span"] == 6                     # the map needs its line's time as well
    assert s[9]["in_span"] == 8                     # a picture of 4 s is still held under the number


def test_a_script_never_rents(monkeypatch):
    import pytest

    from app import rent
    monkeypatch.setattr(rent, "THE_APP", False)
    monkeypatch.delenv("VF_MAY_RENT", raising=False)
    monkeypatch.setattr(rent, "provider", lambda name=None: (_ for _ in ()).throw(AssertionError("asked for a machine")))
    with pytest.raises(rent.RentError):
        rent._rent("vast", {"align"}, lambda m: None)
