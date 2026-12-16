"""The Page's copy gets Meta Sound Collection music (Facebook/Instagram only) under the same voice; YouTube keeps its
bed, and the Facebook library never feeds a YouTube bed (owner 2026-12-16)."""
import json

from app import config
from app.pipeline import dub, music
from app.proc import run


def _ff(*a):
    run([config.find_tool("ffmpeg"), "-y", "-v", "error", *map(str, a)])


def _setup(tmp_path, monkeypatch, moods=("cong-so", "gym")):
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    monkeypatch.setattr(config, "MUSIC", tmp_path / "data" / "music")
    for m in moods:
        d = tmp_path / "data" / "music_fb" / "tdx" / m
        d.mkdir(parents=True)
        _ff("-f", "lavfi", "-i", "sine=f=440:d=2", d / f"{m} song.mp3")
    proj = tmp_path / "p"
    (proj / "dub").mkdir(parents=True)
    _ff("-f", "lavfi", "-i", "sine=f=220:d=4", "-ar", "44100", proj / "dub" / "voice.wav")
    _ff("-f", "lavfi", "-i", "color=c=red:s=320x568:d=4", "-f", "lavfi", "-i", "sine=f=330:d=4", "-c:v", "libx264", "-c:a", "aac", "-shortest", proj / "final.mp4")
    return proj


def test_fb_cut_uses_the_mood_the_ai_picks(tmp_path, monkeypatch):
    proj = _setup(tmp_path, monkeypatch)
    monkeypatch.setattr(dub.llm, "ask", lambda *a, **k: {"folder": "gym"})
    cfg = {"fb_music": "tdx", "source_audio": "mute"}
    out, track = dub.fb_cut(proj / "final.mp4", proj, cfg, "Đồ tập gym", 1, log=lambda m: None)
    assert out.name == "final.fb.mp4" and track == "gym song" and out.exists()
    assert abs(dub.vietsub.probe(out)[2] - 4) < 0.3
    assert json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))["track"] == "gym song"
    monkeypatch.setattr(dub.llm, "ask", lambda *a, **k: 1 / 0)   # kept: not mixed or asked again
    assert dub.fb_cut(proj / "final.mp4", proj, cfg, "x", 1, log=lambda m: None) == (out, "gym song")


def test_off_or_original_sound_keeps_the_youtube_cut(tmp_path, monkeypatch):
    proj = _setup(tmp_path, monkeypatch)
    f = proj / "final.mp4"
    assert dub.fb_cut(f, proj, {"source_audio": "mute"}, "x", 1) == (f, "")
    assert dub.fb_cut(f, proj, {"fb_music": "tdx", "source_audio": "separate"}, "x", 1) == (f, "")
    assert dub.fb_cut(f, proj, {"fb_music": "empty", "source_audio": "mute"}, "x", 1, log=lambda m: None) == (f, "")


def test_youtube_bed_never_falls_back_to_facebook_music(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    assert music.from_library("upbeat", 1) is None   # data/music empty: no bed, never a Meta track
