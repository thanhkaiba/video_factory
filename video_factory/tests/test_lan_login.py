"""Name-and-password sign-in, and the home network reaching the app by IP only signed in (owner 2026-12-16)."""
import pytest
from fastapi.testclient import TestClient

from app import accounts, config, main


@pytest.fixture
def lan(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(main.config, "get", lambda k, _g=config.get: True if k == "lan_access" else _g(k))
    accounts._fails.clear()
    from app import db
    db.init()
    accounts.set_password("admin", "pass-for-test")
    return TestClient(main.app, base_url="http://192.168.1.20:8765", client=("192.168.1.30", 5000))


def test_password_hashed_and_checked(lan, tmp_path):
    raw = (tmp_path / "accounts.json").read_text(encoding="utf-8")
    assert "pass-for-test" not in raw
    with pytest.raises(PermissionError):
        accounts.password_login("admin", "wrong", "1.1.1.1")
    assert accounts.user_for(accounts.password_login("ADMIN", "pass-for-test", "1.1.1.1"))["role"] == "owner"


def test_five_wrong_tries_lock_the_address(lan):
    for _ in range(5):
        with pytest.raises(PermissionError):
            accounts.password_login("admin", "x", "9.9.9.9")
    with pytest.raises(PermissionError, match="1 phút"):
        accounts.password_login("admin", "pass-for-test", "9.9.9.9")


def test_lan_browser_must_sign_in_even_without_browser_headers(lan):
    assert lan.get("/api/videos").status_code == 401           # curl-like, from another PC: no way round the sign-in
    r = lan.post("/api/auth/password", json={"user": "admin", "password": "pass-for-test"}, headers={"origin": "http://192.168.1.20:8765"})
    assert r.status_code == 200
    assert lan.get("/api/videos").status_code == 200


def test_lan_off_refuses_other_hosts(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    c = TestClient(main.app, base_url="http://192.168.1.20:8765", client=("192.168.1.30", 5000))
    assert c.get("/api/videos").status_code == 403
