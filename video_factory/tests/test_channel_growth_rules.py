"""Owner 2026-12-20 after the YouTube research: no gore in the packaging, a different shape for each video."""
from app.pipeline import script


def test_titles_never_lean_on_gore():
    assert "gore" in script.title_brief({}) and "respect" in script.title_brief({})


def test_each_new_video_takes_the_shape_used_longest_ago(tmp_path, monkeypatch):
    monkeypatch.setattr(script, "_structures_file", lambda cid: tmp_path / f"{cid}.json")
    ch = {"id": 7, "config": {"vary_structure": True}}
    seen = []
    for _ in range(len(script.STRUCTURES) + 2):
        k = script.next_structure(ch)
        seen.append(k)
        script.used_structure(ch, k)
    n = len(script.STRUCTURES)
    assert len(set(seen[:n])) == n           # every shape once before any comes back
    assert seen[n:] == seen[:2]               # then the oldest first


def test_a_channel_that_does_not_ask_keeps_its_way():
    assert script.next_structure({"id": 7, "config": {}}) == ""
