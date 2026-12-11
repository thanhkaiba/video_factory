"""floorplan.tidy: the plan fixed before anything is drawn from it (Tập 5, owner 2026-12-11)."""
from app import floorplan


def _lane():
    return {"size": 20, "landmarks": [
        {"what": "packed-earth lane", "x": 10, "y": 10, "w": 3.2, "d": 20, "h": .05, "z": 0},
        {"what": "low lime-washed wall with tile cap", "x": 8.2, "y": 6.5, "w": .35, "d": 5, "h": 1.6, "z": 0},
        {"what": "bamboo hedge", "x": 8.1, "y": 6.5, "w": .8, "d": 10, "h": 4, "z": 0},
        {"what": "bamboo hedge", "x": 11.9, "y": 10, "w": .8, "d": 3, "h": 4, "z": 0}]}


def test_a_bamboo_wall_along_a_wall_becomes_clumps_set_back_from_it():
    plan = _lane()
    said = floorplan.tidy(plan)
    clumps = [m for m in plan["landmarks"] if m["what"] == "bamboo clump"]
    assert len(clumps) == 2 and all(m["x"] == round(8.2 - floorplan.SET_BACK, 2) for m in clumps)   # away from the lane
    assert any(m["what"] == "bamboo hedge" for m in plan["landmarks"])                     # a short one stays
    assert said and "lùi" in said[0]


def test_pillars_with_nothing_on_them_get_their_roof():
    plan = {"size": 20, "landmarks": [
        {"what": "low tiled house", "x": 10, "y": 17.5, "w": 14, "d": 5, "h": 3.6, "z": 0},
        *({"what": "square brick veranda pillar", "x": x, "y": 13.9, "w": .35, "d": .35, "h": 2.8, "z": 0} for x in (6, 8.6, 11.4, 14))]}
    floorplan.tidy(plan)
    roof = next(m for m in plan["landmarks"] if m["what"] == "veranda roof")
    assert roof["z"] == 2.8 and roof["y"] - roof["d"] / 2 < 13.8 and roof["y"] + roof["d"] / 2 >= 15   # pillars to house
    assert floorplan.tidy(plan) == []   # roofed now: nothing more to add
