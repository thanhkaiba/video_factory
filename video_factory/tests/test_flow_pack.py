from pathlib import Path

from app import flow_pack


def _sc(text, place="A|x", speakers=None):
    return {"narration": text, "setup": place, "speakers": speakers or []}


def test_spoken_line_is_timed_with_its_numbers_read_out():
    # "1991" is four words when said; a spoken line gets its lead-in time
    sc = _sc("Chiều chủ nhật năm 1991.", speakers=["Cường"])
    words = len("Chiều chủ nhật năm một nghìn chín trăm chín mươi mốt".split())
    assert flow_pack.seconds_of(sc, None) == round(words / flow_pack.RATE_SPOKEN + 0.8, 2)
    assert flow_pack.seconds_of(_sc("Ừ."), None) == 2.0


def test_clips_break_at_a_new_place_and_at_the_length_cap():
    sb = {"scenes": [_sc("một hai ba bốn năm"), _sc("một hai ba"), _sc("một", "B|y"), _sc(" ".join(["từ"] * 40), "B|y")]}
    got = flow_pack.groups(sb, 1, 1, 4, 10.0, Path("nowhere"), flow_narrates=True)
    assert got == [[0, 1], [2], [3]]


def test_a_villager_plays_two_labels_never_seen_together():
    pool = [{"name": "Người làng 2", "woman": False, "age": 62}, {"name": "Người làng 4", "woman": False, "age": 38}]
    sb = {"cast": [], "scenes": [
        {"staged": {"present": [{"who": "village man in the queue"}, {"who": "stooped old village man"}]}},
        {"staged": {"present": [{"who": "village man in the queue"}]}},
        {"staged": {"present": [{"who": "post office worker"}]}}]}
    got = flow_pack.stand_ins(sb, 999, pool)
    assert got["village man in the queue"] != got["stooped old village man"]
    assert set(got) == {"village man in the queue", "stooped old village man", "post office worker"}


def test_a_clip_casts_only_who_the_camera_sees():
    # Tập 5's telephone insert named the four people at the stall as "the only people who appear"
    people = [{"who": "A", "x": 5, "y": 0}, {"who": "B", "x": -5, "y": 0}, {"who": "C", "x": 5, "y": 1}]
    cam = {"x": 0, "y": 0, "dir": [1, 0], "hfov": 40}
    insert = {"shot": "object", "staged": {"frame": "insert", "camera": cam, "present": people}}
    assert flow_pack._in_frame(insert, {}) == []
    medium = {"shot": "medium", "staged": {"frame": "medium", "camera": cam, "present": people, "on": "A"}}
    assert flow_pack._in_frame(medium, {}) == ["A", "C"]          # B stands behind the camera
    over = {"shot": "over_shoulder", "staged": {"frame": "over_shoulder", "camera": cam, "present": people, "on": "A", "over": "B"}}
    assert flow_pack._in_frame(over, {}) == ["A", "B", "C"]       # the shoulder in the near foreground counts
