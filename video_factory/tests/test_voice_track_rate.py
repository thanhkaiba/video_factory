"""build_voice_track converts a scene wav that is not 48 kHz instead of copying its bytes (RO #136 chipmunk voice)."""
import math, struct, wave
import pytest
from app import config
from app.pipeline import render

pytestmark = pytest.mark.skipif(not config.find_tool("ffmpeg"), reason="needs ffmpeg")


def _tone(path, rate, secs=1.0):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 200 * i / rate))) for i in range(int(rate * secs))))


def _voiced_seconds(path):
    with wave.open(str(path)) as w:
        rate = w.getframerate(); data = w.readframes(w.getnframes())
    s = struct.unpack(f"<{len(data)//2}h", data)
    return sum(1 for x in s if abs(x) > 100) / rate


def test_24k_line_keeps_its_length(tmp_path):
    a = tmp_path / "a.wav"; _tone(a, 24000)
    out = tmp_path / "voice.wav"
    render.build_voice_track([{"audio": str(a), "dur": 2.0, "voice_start": 0.0}], out)
    with wave.open(str(out)) as w:
        assert w.getframerate() == 48000 and abs(w.getnframes() / 48000 - 2.0) < 0.01
    assert 0.9 < _voiced_seconds(out) * 1 < 1.1     # one second of tone, not half a second


def test_48k_line_copied_as_is(tmp_path):
    a = tmp_path / "a.wav"; _tone(a, 48000, 0.5)
    out = tmp_path / "voice.wav"
    render.build_voice_track([{"audio": str(a), "dur": 1.0, "voice_start": 0.25}], out)
    with wave.open(str(out)) as w, wave.open(str(a)) as r:
        lead = w.readframes(12000); body = w.readframes(24000)
        assert lead == b"\0\0" * 12000 and body == r.readframes(24000)
