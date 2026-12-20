"""RO #139 (2026-12-20): briefs said "seen from behind", the pictures showed the real killer's face, and the check let
them through. A real-events video's picture check now treats a readable face of a real person as a fault."""
from pathlib import Path

from app.pipeline import script


def _asked(monkeypatch, scene):
    got = {}

    def fake(system, user, schema, max_tokens=0, images=None):
        got["user"] = user
        return {"seen": "", "score": 9, "problem": ""}

    monkeypatch.setattr(script, "_ask", fake)
    script._check_image_scored(Path("x.png"), scene, "", [])
    return got["user"]


def test_a_real_events_check_looks_for_faces(monkeypatch):
    assert "REAL EVENTS" in _asked(monkeypatch, {"image_prompt": "a man", "narration": "n", "real_events": True})


def test_a_story_check_does_not(monkeypatch):
    assert "REAL EVENTS" not in _asked(monkeypatch, {"image_prompt": "a man", "narration": "n"})
