"""Shot breakdown (app/shotscan.py): cuts found with an adaptive threshold, shots never shorter than MIN_SHOT, the AI's
words written into each shot and a failed AI answer leaving the cut list standing."""
from pathlib import Path

from app import shotscan as S


def _scores(cuts, total=20.0, fps=30, base=0.001, jump=0.03):
    out = []
    n = int(total * fps)
    for k in range(n):
        t = k / fps
        out.append((t, jump if any(abs(t - c) < 0.5 / fps for c in cuts) else base))
    return out


def test_soft_cuts_found_and_noise_ignored():
    sc = _scores([3.0, 7.0, 7.3, 12.0])          # 7.3 is too close to 7.0: one cut
    got = S.cuts_in(sc)
    assert [round(x, 1) for x in got] == [3.0, 7.0, 12.0]


def test_busy_motion_raises_the_bar():
    sc = [(k / 30, 0.02) for k in range(300)]   # a whole second of steady 0.02 change (a pan): no cut in it
    assert S.cuts_in(sc) == []


def test_shots_from_cuts():
    assert S.shots_from([3.0, 7.0], 10.0) == [(0.0, 3.0), (3.0, 7.0), (7.0, 10.0)]
    assert S.shots_from([3.0, 9.8], 10.0) == [(0.0, 3.0), (3.0, 10.0)]   # a last sliver joins the shot before


def test_stats():
    st = S.stats([(0, 1.5), (1.5, 4.5), (4.5, 10)])
    assert st["shots"] == 3 and st["under_2s"] == 1 and st["2_to_4s"] == 1 and st["4_to_8s"] == 1


def test_look_writes_words_and_survives_a_failure(tmp_path: Path):
    (tmp_path / "001_b.jpg").write_bytes(b"x")
    (tmp_path / "002_b.jpg").write_bytes(b"x")
    shots = [{"n": 1, "dur": 3.0, "frames": ["001_b.jpg"]}, {"n": 2, "dur": 2.0, "frames": ["002_b.jpg"]}]

    def ask(system, prompt, schema, **k):
        assert len(k["images"]) == 2 and "shot 2" in prompt
        return {"shots": [{"n": 2, "shot_size": "close-up", "angle": "eye level", "movement": "static", "people": 1,
                           "speaking": "the woman", "description": "x"}]}

    S.look(shots, tmp_path, log=lambda m: None, ask=ask)
    assert shots[1]["shot_size"] == "close-up" and "shot_size" not in shots[0]

    def broken(*a, **k):
        raise RuntimeError("down")

    S.look(shots, tmp_path, log=lambda m: None, ask=broken)   # no raise
