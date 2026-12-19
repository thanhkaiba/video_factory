from app.pipeline import motion


def test_six_digit_frames(tmp_path):
    for i in (1, 2):
        (tmp_path / f"frame_{i:06d}.png").write_bytes(b"x")
    assert motion.frame_pattern(tmp_path) == "frame_%06d.png"


def test_four_digit_frames(tmp_path):
    (tmp_path / "frame_0001.png").write_bytes(b"x")
    assert motion.frame_pattern(tmp_path) == "frame_%04d.png"
