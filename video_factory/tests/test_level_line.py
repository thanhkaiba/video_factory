"""A short spoken line reaches the same loudness as a long one (loudnorm could not lift lines under 3 s)."""
import subprocess

from app import config
from app.pipeline import render


def _tone(path, secs, db):
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=1000:duration={secs}:sample_rate=48000",
                    "-af", f"volume={db}dB", str(path)], check=True)


def test_short_and_long_lines_end_level(tmp_path):
    for name, secs in (("short", 1.2), ("long", 6.0)):
        src, dst = tmp_path / f"{name}.wav", tmp_path / f"{name}_out.wav"
        _tone(src, secs, -12)   # lavfi sine is already 18 dB under full scale: about -31 LUFS
        gain = render.level_line(src, dst, lufs=-16.0)
        assert gain is not None and gain > 5
        got = render.loudness(dst)
        assert got is not None and abs(got - -16.0) < 1.0, (name, got)


def test_unmeasurable_line_is_copied(tmp_path):
    src, dst = tmp_path / "silent.wav", tmp_path / "silent_out.wav"
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "1", str(src)], check=True)
    assert render.level_line(src, dst) is None
    assert dst.exists()
