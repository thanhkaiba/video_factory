import json
import subprocess

from app import config
from app.pipeline import adcut, vietsub


def _segs(n, step=2.0):
    return [{"start": i * step, "end": i * step + 1.5, "text": f"line {i}"} for i in range(n)]


def test_ranges_cover_the_gaps_and_merge():
    segs = _segs(10)
    cut = adcut.ranges(segs, [{"first": 3, "last": 5, "what": "x"}, {"first": 6, "last": 6, "what": "y"}], 20.0)
    # halfway into the gap before line 3 (1.5..2 -> 5.75) to halfway after line 6 (13.5..14 -> 13.75)
    assert cut == [(5.75, 13.75)]


def test_ranges_drop_short_and_huge():
    segs = _segs(10)
    assert adcut.ranges(segs, [{"first": 4, "last": 4, "what": "x"}], 20.0) == []          # 2 s: a mention
    assert adcut.ranges(segs, [{"first": 0, "last": 8, "what": "x"}], 20.0) == []          # most of the video


def test_shift_drops_and_moves_lines():
    segs = _segs(10)
    kept, idx = adcut.shift(segs, [(5.75, 13.75)])
    assert idx == [0, 1, 2, 7, 8, 9]
    assert kept[3]["start"] == 14.0 - 8.0 and kept[3]["text"] == "line 7"


def test_apply_cuts_the_source_and_the_files(tmp_path, monkeypatch):
    src = tmp_path / "source.mp4"
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=25:duration=20",
                    "-f", "lavfi", "-i", "sine=duration=20", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(src)], check=True)
    segs = _segs(10)
    lines = [f"dòng {i}" for i in range(10)]
    (tmp_path / "source_subs.json").write_text(json.dumps({"language": "zh", "segments": segs, "from": "ocr"}), encoding="utf-8")
    (tmp_path / "hardsub.json").write_text(json.dumps({"box": [0, 0], "segments": segs}), encoding="utf-8")
    (tmp_path / "subs_vi.json").write_text(json.dumps(lines), encoding="utf-8")
    monkeypatch.setattr(adcut.llm, "ask", lambda *a, **k: {"ads": [{"first": 3, "last": 6, "what": "túi ngải cứu"}]})
    kept, new_lines, dur = adcut.apply(tmp_path, src, segs, lines, {"title": "t"}, 20.0, log=lambda m: None)
    assert new_lines == ["dòng 0", "dòng 1", "dòng 2", "dòng 7", "dòng 8", "dòng 9"]
    assert abs(dur - 12.0) < 0.01
    assert abs(vietsub.probe(src)[2] - 12.0) < 0.2
    assert (tmp_path / "source_full.mp4").exists()
    assert json.loads((tmp_path / "subs_vi.json").read_text(encoding="utf-8")) == new_lines
    assert len(json.loads((tmp_path / "hardsub.json").read_text(encoding="utf-8"))["segments"]) == 6
    # done once: a second call does nothing
    monkeypatch.setattr(adcut.llm, "ask", lambda *a, **k: (_ for _ in ()).throw(AssertionError("asked twice")))
    assert adcut.apply(tmp_path, src, kept, new_lines, {}, dur)[2] == dur


def test_no_ads_leaves_the_video(tmp_path, monkeypatch):
    monkeypatch.setattr(adcut.llm, "ask", lambda *a, **k: {"ads": []})
    segs = _segs(5)
    out = adcut.apply(tmp_path, tmp_path / "source.mp4", segs, ["a"] * 5, {}, 10.0, log=lambda m: None)
    assert out == (segs, ["a"] * 5, 10.0)
    assert json.loads((tmp_path / "ads.json").read_text(encoding="utf-8"))["cut"] == []
