"""Reup (vietsub) channels: dub timing, and videos taken from a folder on this machine."""
import shutil
import subprocess
import tempfile
from pathlib import Path

from app import config
from app.pipeline import dub, vietsub


def test_plan_fits_speeds_and_flags():
    segs = [{"start": 0.0, "end": 2.0}, {"start": 3.0, "end": 5.0}, {"start": 5.5, "end": 6.0}, {"start": 8.0, "end": 9.0}]
    # line 0 fits its 3 s; line 1 needs 2.9 s in 2.5 s (sped up); line 2 needs 6 s in 2.5 s (too long even sped up)
    placed, over = dub.plan(segs, {0: 2.5, 1: 2.9, 2: 6.0, 3: 0.5}, 10.0)
    got = {k: (t, sp) for k, t, sp in placed}
    assert got[0] == (0.0, 1.0)
    assert got[1][0] == 3.0 and 1.1 < got[1][1] <= dub.MAX_SPEED
    assert got[2][1] == dub.MAX_SPEED and over == [2]
    assert got[3][0] > 8.0   # line 2 ran over: line 3 waits for it instead of talking over it


def test_slots_borrow_the_gap():
    segs = [{"start": 1.0, "end": 2.0}, {"start": 4.0, "end": 5.0}]
    assert vietsub.slots(segs, 7.0) == [3.0, 3.0]


def test_folder_source():
    ff = config.find_tool("ffmpeg")
    d = Path(tempfile.mkdtemp())
    try:
        (d / "notes.txt").write_text("x")
        subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=360x640:d=2", "-f", "lavfi", "-i", "sine=f=440:d=2",
                        "-shortest", "-c:v", "libx264", "-c:a", "aac", str(d / "clip one.mp4")], check=True)
        assert vietsub.source_urls({"sources": f"https://example.com/a\n{d}\nnot a path"}) == ["https://example.com/a", str(d)]
        entries = vietsub.list_source(str(d), 5, d / "work")
        assert [e["title"] for e in entries] == ["clip one"] and entries[0]["platform"] == "file" and entries[0]["duration"] > 1.5
        out = d / "work" / "source.mp4"
        info = vietsub.download(entries[0]["url"], out)
        assert out.exists() and info["title"] == "clip one" and vietsub.probe(out)[:2] == (360, 640)
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    for f in (test_plan_fits_speeds_and_flags, test_slots_borrow_the_gap, test_folder_source):
        f()
        print("PASS", f.__name__)
