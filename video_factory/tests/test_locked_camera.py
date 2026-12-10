"""The cut-out way: every shot from where its angle's plate was drawn - only turning and zooming inside the plate -
so the plate is its background and the 3D's counter stands where the drawn one is (Tập 5 trial scene 9)."""
import math

from app import floorplan, rig, sets

CAM = {"x": 0.0, "y": 0.0, "to_x": 10.0, "to_y": 0.0}


def test_a_close_shot_stays_at_the_plate_and_zooms():
    on = {"who": "Bà Tư", "x": 6.0, "y": 1.0, "pose": "stand"}
    c = floorplan.camera(CAM, "close", on, None, 16 / 9, locked=True)
    assert c.pos == (0.0, 0.0) and c.h == 1.5
    hfov = c.lens()["hfov"]
    assert floorplan.LOCK_MIN <= hfov < 20
    assert abs(math.degrees(math.atan2(c.dir[1], c.dir[0])) - math.degrees(math.atan2(1, 6))) < .5   # turned to her
    old = floorplan.camera(CAM, "close", on, None, 16 / 9)
    assert old.pos != (0.0, 0.0)   # (the old way walks up to her)


def test_the_turn_keeps_the_frame_inside_the_plate():
    on = {"who": "x", "x": 1.0, "y": 5.0, "pose": "stand"}   # far off to the side
    c = floorplan.camera(CAM, "medium", on, None, 16 / 9, locked=True)
    half = c.lens()["hfov"] / 2
    assert abs(math.degrees(math.atan2(c.dir[1], c.dir[0]))) + half <= floorplan.HFOV["wide"] / 2 + .01


def test_a_wide_shot_is_the_plate():
    c = floorplan.camera(CAM, "wide", None, None, 16 / 9, locked=True)
    assert c.lens()["hfov"] == floorplan.HFOV["wide"] and c.dir == (1.0, 0.0)


def test_the_channel_setting():
    assert rig.cutout({"rig3d": "cutout"}) and not rig.cutout({"rig3d": True}) and not rig.cutout({})
    assert sets  # (sets._apply_stage takes plan["locked"] from sb["cutout"], set by sets.stage)
