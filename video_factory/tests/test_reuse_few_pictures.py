"""A video carried by its maps keeps its few pictures as written (JP #144, 2026-12-22)."""
from app import reuse


def _sb(pictures, graphics):
    return {"scenes": [{"narration": f"n{i}", "image_prompt": f"p{i}", "chapter": "a", "place": "x"} for i in range(pictures)]
            + [{"narration": "m", "image_prompt": "map", "chapter": "a", "place": "", "graphic": {"kind": "stat_big"}} for _ in range(graphics)]}


def test_few_pictures_are_drawn_as_written():
    asked = []
    sb = _sb(12, 27)
    assert reuse.plan_chapters({"config": {}}, sb, ask=lambda *a: asked.append(1) or [], log=lambda m: None) == 0
    assert not asked and sb["reuse_planned"] and all("reuse" not in s for s in sb["scenes"]) and sb["scenes"][3]["image_prompt"] == "p3"


def test_a_picture_video_is_still_held():
    sb = _sb(40, 5)
    assert reuse.plan_chapters({"config": {}}, sb, ask=lambda *a: [], log=lambda m: None) > 0
