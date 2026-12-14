from fastapi.testclient import TestClient


def test_pasted_address_from_another_machine_finishes_sign_in(monkeypatch):
    from app import main
    from app.pipeline import youtube

    got = {}
    monkeypatch.setattr(youtube, "finish_auth", lambda state, code: got.update(state=state, code=code) or "Xưởng AI Vietsub")
    c = TestClient(main.app, base_url="http://127.0.0.1")
    url = "http://127.0.0.1:8765/api/youtube/callback?state=abc123&iss=https://accounts.google.com&code=4/0Ab-xyz&scope=https://www.googleapis.com/auth/youtube.upload"
    r = c.post("/api/youtube/finish", json={"url": url})
    assert r.status_code == 200 and r.json()["title"] == "Xưởng AI Vietsub"
    assert got == {"state": "abc123", "code": "4/0Ab-xyz"}
    bad = c.post("/api/youtube/finish", json={"url": "http://127.0.0.1:8765/"})
    assert bad.status_code >= 400 and "state" in bad.text
