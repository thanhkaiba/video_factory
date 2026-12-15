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


def test_plan_reads_every_line_at_least_at_the_channel_pace():
    segs = [{"start": 0, "end": 2}, {"start": 3, "end": 5}, {"start": 5.5, "end": 9}]
    placed, over = dub.plan(segs, {0: 1.1, 1: 2.9, 2: 1.0}, 10.0, base=1.1)
    sp = {k: s for k, _, s in placed}
    assert sp[0] == 1.1 and sp[2] == 1.1          # a short line still at the faster pace
    assert 1.1 < sp[1] <= dub.MAX_SPEED and not over


def test_checked_turns_the_original_voices_down(tmp_path, monkeypatch):
    import numpy as np
    from app.pipeline import musiccheck
    n = dub.RATE * 2
    voc, instr = np.full(n, 0.4, np.float32), np.full(n, 0.2, np.float32)
    dub._write(voc, tmp_path / "speech.wav")
    dub._write(instr, tmp_path / "background.wav")
    monkeypatch.setattr(musiccheck, "check", lambda *a, **k: [])
    out = dub._checked(tmp_path / "orig.wav", tmp_path, lambda n: None, {"source_speech": 50}, lambda m: None)
    assert out.name == "checked_mute_v50.wav"
    got = musiccheck.decode(out, dub.RATE)
    assert abs(float(np.median(got)) - (0.2 + 0.2)) < 0.01
    full = dub._checked(tmp_path / "orig.wav", tmp_path, lambda n: None, {}, lambda m: None)
    assert full.name == "checked_mute.wav" and abs(float(np.median(musiccheck.decode(full, dub.RATE))) - 0.6) < 0.01


def test_a_muted_dub_gets_the_channels_library_music(tmp_path, monkeypatch):
    # Tủ Đồ Xinh #82 (2026-12-15): the Douyin song at 5% under the dub was found by Content ID, the video blocked
    import subprocess
    from app import config
    from app.pipeline import dub

    lib = tmp_path / "music" / "upbeat"
    lib.mkdir(parents=True)
    ff = config.find_tool("ffmpeg")
    subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=3", str(lib / "a.mp3")], check=True)
    src = tmp_path / "src.mp4"
    subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=8", "-f", "lavfi", "-i", "sine=frequency=220:duration=8",
                    "-shortest", "-c:v", "libx264", "-c:a", "aac", str(src)], check=True)
    monkeypatch.setattr(config, "MUSIC", tmp_path / "music")
    work = tmp_path / "p" / "dub"
    work.mkdir(parents=True)
    bed = dub.background(src, "mute", work, cfg={"music_bed": "upbeat"}, log=lambda m: None)
    assert bed and bed.exists()
    out = subprocess.run([config.find_tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(bed)],
                         capture_output=True, text=True).stdout
    assert abs(float(out) - 8.0) < 0.2   # looped to the video's length
    assert dub.level({"music_bed": "upbeat"}, "mute") == 0.12
    assert dub.background(src, "mute", work, cfg={}, log=lambda m: None) is None   # no bed asked: the voice alone
