"""A picture film on Google Flow (owner, 2026-12-18: the Wattenbüll trial): every scene drawn on Flow, a chapter per
batch, each scene drawn over its place picture (Flow's Edit keeps the shape of the picture it edits)."""
from pathlib import Path

from PIL import Image

from app import config, flowdraw, jobs
from app.pipeline import images


def _pic(path: Path, w: int, h: int) -> Path:
    Image.new("RGB", (w, h), (200, 200, 200)).save(path)
    return path


def test_flow_batch_is_the_rest_of_one_chapter():
    scenes = [{"chapter": "A"}] * 3 + [{"chapter": "B"}] * 4
    assert jobs.flow_batch(scenes, [1, 2, 3, 4, 5, 6]) == [1, 2]
    assert jobs.flow_batch(scenes, [3, 4, 5, 6]) == [3, 4, 5, 6]
    assert jobs.flow_batch(scenes, [3, 4, 5, 6], most=2) == [3, 4]
    assert jobs.flow_batch([{}] * 5, [0, 1, 2, 3, 4], most=3) == [0, 1, 2]
    assert jobs.flow_batch(scenes, []) == []


def test_scene_drawn_over_its_place_with_the_numbers_following(tmp_path):
    face = _pic(tmp_path / "face.png", 600, 800)
    place = _pic(tmp_path / "place.png", 1600, 900)
    order = flowdraw.scene_order([face, place], 16 / 9)
    assert order == [1, 0]
    prompt = ("Hilde: speaks. The reference images show, in order, (1) who an old woman (Hilde) is - their face; "
              "(2) the church, the place where this scene happens, seen from the door. Paint ONE single full-frame illustration.")
    out = flowdraw.renumber(prompt, order)
    assert "(1) the church, the place" in out and "(2) who an old woman (Hilde) is - their face. Paint ONE" in out
    assert out.startswith("Hilde: speaks. The reference images show, in order, ")


def test_no_wide_reference_puts_the_style_place_first(tmp_path):
    face = _pic(tmp_path / "face.png", 600, 800)
    assert flowdraw.scene_order([face], 16 / 9) == [-1, 0]
    out = flowdraw.renumber("The reference images show, in order, (1) who A is. Paint ONE picture.", [-1, 0])
    assert out.startswith("The reference images show, in order, (1) " + flowdraw.STYLE_ONLY + "; (2) who A is. Paint ONE")


def test_renumber_leaves_other_words_alone():
    assert flowdraw.renumber("A barn at dusk.", [0]) == "A barn at dusk."


def test_a_flow_channel_leases_no_comfyui():
    with config.for_channel({"image_provider": "flow"}):
        with images.drawing_on() as on:
            assert on is None
