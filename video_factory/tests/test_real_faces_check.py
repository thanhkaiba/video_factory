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


def test_a_real_events_thumbnail_shows_no_face(monkeypatch):
    """RO #139: the packaging asked for 'a face as the focal point' and drew the killer staring at the camera."""
    seen = {}
    monkeypatch.setattr(script, "_ask", lambda system, user, schema, **k: seen.setdefault("s", system) and {"concepts": []})
    sb = {"title": "t", "scenes": [{"narration": "n"}]}
    script.thumbnail_concepts({"config": {"language": "ro", "content_type": "facts"}}, sb)
    assert "REAL EVENTS" in seen["s"]
    seen.clear()
    script.thumbnail_concepts({"config": {"language": "de", "content_type": "story"}}, sb)
    assert "REAL EVENTS" not in seen["s"]
