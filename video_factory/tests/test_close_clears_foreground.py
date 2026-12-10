"""The shot's person is never hidden behind a nearer one (Tập 5 demo scenes 15 and 19, 2026-12-10: Bà Sửu close, a
villager of the queue between her and the camera; only her hair bun showed). Whoever covers them steps out of that
shot, as a crew clears the foreground for a close-up - in the drawing's boxes and in the cut-out's 3D alike."""
import copy

from tests.test_one_truth import YARD


def _sb(frame: str, cast: list[str]):
    from app import sets

    sb = {"sets": {"places": [{"name": "yard", "angles": [{"id": "from_gate", "scenes": []}, {"id": "from_porch", "scenes": []}]}],
                   "plans": {"yard": copy.deepcopy(YARD)}},
          "scenes": [{"place": "yard", "cast": cast, "shot": frame, "narration": "n0", "image_prompt": "x"}]}
    sb["cutout"] = True   # the cut-out way: the camera stays where the plate was drawn from (here the porch, 10, 15)
    # Bà Sửu at 10, 9 facing the porch; a villager of the queue right between, at 10.1, 12
    moves = [{"who": "Bà Sửu", "spot": "", "x": 10, "y": 9, "pose": "stand", "faces": "x"},
             {"who": "village man in the queue", "spot": "", "x": 10.1, "y": 12, "pose": "stand", "faces": "Bà Sửu"}]
    staged = {0: {"angle": "from_gate", "time": "day 1", "restage": True, "frame": frame, "on": "Bà Sửu", "over": "",
                  "leaves": [], "put": [], "take": [], "moves": moves}}
    return sets, sb, staged


def test_a_close_up_clears_who_stands_in_front():
    sets, sb, staged = _sb("close", ["Bà Sửu"])
    sets._apply_stage(sb, sb["sets"]["plans"], staged, 16 / 9)
    st = sb["scenes"][0]["staged"]
    assert st["cleared"] == ["village man in the queue"]
    assert [f["who"] for f in sb["scenes"][0]["layout"]] == ["Bà Sửu"]
    assert any(p["who"] == "village man in the queue" for p in st["present"])   # still in the place for the next shot


def test_a_close_up_clears_a_stranger_right_behind_its_person():
    # (Tập 5 demo scenes 15 and 19, 2026-12-11: the queue's old villager right behind Bà Sửu, his head standing up out of hers)
    sets, sb, staged = _sb("close", ["Bà Sửu"])
    staged[0]["moves"][1].update(x=10.05, y=6.5)
    sets._apply_stage(sb, sb["sets"]["plans"], staged, 16 / 9)
    assert sb["scenes"][0]["staged"]["cleared"] == ["village man in the queue"]


def test_a_medium_keeps_who_the_scene_needs():
    sets, sb, staged = _sb("medium", ["Bà Sửu", "village man in the queue"])
    sets._apply_stage(sb, sb["sets"]["plans"], staged, 16 / 9)
    assert not sb["scenes"][0]["staged"].get("cleared")


def test_the_cut_out_leaves_the_cleared_out(monkeypatch, tmp_path):
    from app import blockout, cutout_scene

    sb = {"cast": [], "scenes": [{"place": "yard", "setup": "yard|from_gate", "speakers": [],
                                  "staged": {"cleared": ["village man in the queue"]}}]}
    monkeypatch.setattr(blockout, "scene_job", lambda *a: {"people": [{"who": "Bà Sửu"}, {"who": "village man in the queue"}]})
    monkeypatch.setattr(cutout_scene, "extras", lambda cid: [])
    monkeypatch.setattr(cutout_scene, "named", lambda cid, who, people: True)
    monkeypatch.setattr(cutout_scene.cast, "body", lambda cid, who: tmp_path / "missing.jpg")
    import app.sets as sets_mod

    monkeypatch.setattr(sets_mod, "scene_plate", lambda cid, sc: None)
    j = cutout_scene.jobs(sb, 1, {0: 10}, tmp_path, 64, 36)[0]
    assert j["missing"] == ["Bà Sửu"]   # (no sheets here) - the villager is not even asked for


def test_a_close_up_is_framed_on_the_persons_own_eyes():
    from app import floorplan

    assert floorplan.eye_height({"pose": "stand"}) == 1.5
    assert abs(floorplan.eye_height({"pose": "stand", "height": 1.48}) - 1.3875) < 1e-9
    assert abs(floorplan.eye_height({"pose": "sit", "height": 1.48}) - .69375) < 1e-9


def test_a_figure_the_frame_cuts():
    from app import floorplan

    a = 16 / 9
    assert not floorplan.cut_by_frame({"x": .5, "feet": .9, "size": .6}, a, True)
    assert floorplan.cut_by_frame({"x": .97, "feet": .9, "size": 1.0}, a, True)      # half past the right side
    assert floorplan.cut_by_frame({"x": .6, "feet": 1.2, "size": 1.0}, a, True)      # a wide shot: cut at the knees
    assert not floorplan.cut_by_frame({"x": .6, "feet": 1.2, "size": 1.0}, a, False)  # a medium is meant to be
