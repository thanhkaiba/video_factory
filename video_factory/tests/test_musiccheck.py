"""Copyrighted music under a dubbed film: only the known recordings are taken out (musiccheck.py, dub source_audio check)."""
import json

import numpy as np

from app import config
from app.pipeline import dub, musiccheck, vietsub

R = 8000


def tone(sec, amp=0.3):
    t = np.arange(int(sec * R)) / R
    return (amp * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def quiet(sec):
    return np.zeros(int(sec * R), dtype=np.float32)


def test_spans_find_music_and_skip_short_effects():
    x = np.concatenate([quiet(3), tone(12), quiet(1), tone(5), quiet(6), tone(1.5), quiet(4), tone(30)])
    spans = musiccheck.music_spans(x, R)
    assert len(spans) == 2                       # 12 s + 5 s bridged over the 1 s gap; the 1.5 s hit dropped
    assert abs(spans[0][0] - 3) < 0.6 and abs(spans[0][1] - 21) < 0.6
    assert spans[1][1] - spans[1][0] > 29


def test_a_long_stretch_is_checked_in_pieces():
    assert musiccheck.chunks((0, 8)) == [(0, 8)]
    p = musiccheck.chunks((10, 95))
    assert len(p) == 5 and p[0][0] == 10 and p[-1][1] == 95 and all(b - a <= musiccheck.PIECE for a, b in p)


def test_without_keys_every_music_stretch_counts_as_copyrighted(tmp_path, monkeypatch):
    monkeypatch.setattr(musiccheck, "keys", lambda: None)
    rows = musiccheck.check(np.concatenate([quiet(2), tone(8)]), R, tmp_path / "c.json", log=lambda m: None)
    assert len(rows) == 1 and rows[0]["claimed"] and "AudD" in rows[0]["why"]


def test_only_the_matched_stretch_is_claimed_and_a_failed_call_is_safe(tmp_path, monkeypatch):
    monkeypatch.setattr(musiccheck, "keys", lambda: ("h", "k", "s"))
    x = np.concatenate([tone(8), quiet(5), tone(8, 0.5), quiet(5), tone(8, 0.2)])
    asked = []

    def ask(sample, creds):
        asked.append(sample)
        if len(asked) == 1:
            return [{"title": "Song", "artists": "Singer", "score": 95}]
        if len(asked) == 2:
            return [{"title": "Weak", "artists": "x", "score": 30}]
        raise RuntimeError("limit")

    rows = musiccheck.check(x, R, tmp_path / "c.json", log=lambda m: None, ask=ask)
    assert [r["claimed"] for r in rows] == [True, False, True]
    assert rows[0]["found"][0]["title"] == "Song" and "không kiểm tra được" in rows[2]["why"]
    assert json.loads((tmp_path / "c.json").read_text(encoding="utf-8")) == rows   # cached: not asked again
    assert musiccheck.check(x, R, tmp_path / "c.json", ask=lambda *a: 1 / 0) == rows


def test_envelope_mutes_only_the_claimed_stretch_with_fades():
    env = musiccheck.envelope(20 * R, R, [{"start": 5, "end": 10, "claimed": True}, {"start": 12, "end": 15, "claimed": False}])
    assert env[int(2 * R)] == 1 and env[int(7 * R)] == 0 and env[int(13 * R)] == 1
    assert 0 < env[int(4.85 * R)] < 1 and 0 < env[int(10.15 * R)] < 1


def test_dub_check_mode_keeps_speech_and_free_music(tmp_path, monkeypatch):
    monkeypatch.setattr(dub, "RATE", R)
    (tmp_path / "orig.wav").write_bytes(b"x")
    instr = np.concatenate([tone(8), quiet(4), tone(8)])
    voc = np.full(len(instr), 0.01, dtype=np.float32)
    dub._write(instr, tmp_path / "background.wav")
    dub._write(voc, tmp_path / "speech.wav")
    monkeypatch.setattr(vietsub, "_worker", lambda *a, **k: 1 / 0)    # stems already made: no second split
    monkeypatch.setattr(musiccheck, "keys", lambda: ("h", "k", "s"))
    monkeypatch.setattr(musiccheck, "identify", lambda s, c: [{"title": "OST", "artists": "A", "score": 99}])
    calls = iter([True, False])
    real = musiccheck.check
    monkeypatch.setattr(musiccheck, "check", lambda i, r, c, log=print, ask=None: real(i, r, c, log, lambda s, cr: [{"title": "OST", "artists": "A", "score": 99}] if next(calls) else []))
    out = dub.background(tmp_path / "src.mp4", "check", tmp_path, cfg={}, log=lambda m: None)
    assert out.name == "checked_mute.wav"
    bed = musiccheck.decode(out, R)
    assert np.abs(bed[int(4 * R): int(6 * R)]).max() < 0.05          # the copyrighted stretch: speech only
    assert np.abs(bed[int(15 * R): int(17 * R)]).max() > 0.2          # the free one: the music stays


def test_audd_is_used_first_and_read(monkeypatch):
    monkeypatch.setattr(config, "get", lambda k, d=None: {"audd_token": " tok ", "acr_host": "h", "acr_key": "k", "acr_secret": "s"}.get(k, d))
    assert musiccheck.keys() == ("audd", "tok")
    import requests

    class Resp:
        def __init__(self, body): self.body = body
        def raise_for_status(self): pass
        def json(self): return self.body

    sent = {}
    bodies = iter([{"status": "success", "result": {"artist": "Singer", "title": "Song"}}, {"status": "success", "result": None},
                   {"status": "error", "error": {"error_code": 901, "error_message": "limit"}}])
    monkeypatch.setattr(requests, "post", lambda url, **kw: (sent.update(url=url, data=kw["data"]), Resp(next(bodies)))[1])
    assert musiccheck.identify(b"wav", ("audd", "tok")) == [{"title": "Song", "artists": "Singer", "score": 100}]
    assert sent["url"] == "https://api.audd.io/" and sent["data"]["api_token"] == "tok"
    assert musiccheck.identify(b"wav", ("audd", "tok")) == []
    try:
        musiccheck.identify(b"wav", ("audd", "tok"))
        raise AssertionError("an error body must raise")
    except RuntimeError as e:
        assert "901" in str(e)


def test_audd_needs_two_samples_to_agree(tmp_path, monkeypatch):
    monkeypatch.setattr(musiccheck, "keys", lambda: ("audd", "tok"))
    x = np.concatenate([tone(12), quiet(5), tone(12, 0.5), quiet(5), tone(12, 0.2)])
    answers = iter([
        [{"title": "Song A", "artists": "x", "score": 100}], [{"title": "song a!", "artists": "x", "score": 100}],   # agree
        [{"title": "Song B", "artists": "y", "score": 100}], [{"title": "Other", "artists": "z", "score": 100}],    # differ
        [],                                                                                                       # none: no 2nd call
    ])
    calls = []
    rows = musiccheck.check(x, R, tmp_path / "c.json", log=lambda m: None, ask=lambda s, c: (calls.append(1), next(answers))[1])
    assert [r["claimed"] for r in rows] == [True, False, False]
    assert len(calls) == 5
