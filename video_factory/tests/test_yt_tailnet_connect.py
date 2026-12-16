import json

from app import config
from app.pipeline import youtube

WEB = {"web": {"client_id": "w.apps", "client_secret": "s", "auth_uri": "https://accounts.google.com/o/oauth2/auth",
               "token_uri": "https://oauth2.googleapis.com/token",
               "redirect_uris": ["https://pc.tail.ts.net:8765/api/auth/google/callback", "http://127.0.0.1:8765/api/auth/google/callback"]}}
DESK = {"installed": {"client_id": "d.apps", "client_secret": "s", "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                      "token_uri": "https://oauth2.googleapis.com/token", "redirect_uris": ["http://localhost"]}}


def _cfg(monkeypatch):
    vals = {"google_login_client": json.dumps(WEB), "youtube_client_secret": json.dumps(DESK), "port": 8765}
    monkeypatch.setattr(config, "get", lambda k, d=None: vals.get(k, d))


def test_tailnet_comes_back_through_tailscale(monkeypatch):
    _cfg(monkeypatch)
    url = youtube.auth_url(5, "https://pc.tail.ts.net:8765")
    assert "client_id=w.apps" in url and "redirect_uri=https%3A%2F%2Fpc.tail.ts.net%3A8765%2Fapi%2Fauth%2Fgoogle%2Fcallback" in url
    assert url.split("state=")[1].split("&")[0] in youtube._pending


def test_this_machine_and_unknown_hosts_keep_desktop(monkeypatch):
    _cfg(monkeypatch)
    for origin in ("http://127.0.0.1:8765", "https://other.ts.net:8765", ""):
        url = youtube.auth_url(5, origin)
        assert "client_id=d.apps" in url and "redirect_uri=http%3A%2F%2F127.0.0.1%3A8765" in url
