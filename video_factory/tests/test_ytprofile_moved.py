"""2026-12-20: Trà Sen's YouTube channel became Martorul Tăcut's; Trà Sen kept reading its public page and showed the
other channel's banner and name."""
import pytest

from app import ytprofile


def test_a_youtube_channel_another_app_channel_owns_is_forgotten(tmp_path, monkeypatch):
    monkeypatch.setattr(ytprofile.config, "DATA", tmp_path)
    monkeypatch.setattr(ytprofile.db, "list_channels", lambda: [{"id": 56}, {"id": 66}])
    monkeypatch.setattr(ytprofile.db, "get_channel", lambda cid: {"id": cid, "config": {}})
    monkeypatch.setattr(ytprofile, "_with_api", lambda cid: None)
    monkeypatch.setattr(ytprofile, "_public", lambda c: pytest.fail("read the other channel's page"))
    ytprofile._save(66, {"channel_id": "UC" + "x" * 22, "how": "api"})
    ytprofile._save(56, {"channel_id": "UC" + "x" * 22, "how": "public", "title": "Martorul Tăcut"})
    (ytprofile.folder(56) / "banner.jpg").write_bytes(b"b")
    with pytest.raises(ValueError):
        ytprofile.refresh(56)
    assert ytprofile.load(56) == {} and not (ytprofile.folder(56) / "banner.jpg").exists()
    assert (ytprofile.folder(56) / "_youtube_moved" / "banner.jpg").exists()


def test_a_disconnected_channel_forgets_its_old_youtube(tmp_path, monkeypatch):
    """Nếu Thì Sao (2026-12-20): YouTube disconnected, the old banner, picture and videos still showed."""
    monkeypatch.setattr(ytprofile.config, "DATA", tmp_path)
    monkeypatch.setattr(ytprofile.db, "list_channels", lambda: [{"id": 59}])
    monkeypatch.setattr(ytprofile.db, "get_channel", lambda cid: {"id": cid, "config": {}})
    monkeypatch.setattr(ytprofile, "_with_api", lambda cid: None)
    ytprofile._save(59, {"channel_id": "UC" + "y" * 22, "how": "api", "items": [{"id": "a"}]})
    with pytest.raises(ValueError):
        ytprofile.refresh(59)
    assert ytprofile.load(59) == {}


def test_a_login_that_failed_keeps_what_it_had(tmp_path, monkeypatch):
    monkeypatch.setattr(ytprofile.config, "DATA", tmp_path)
    monkeypatch.setattr(ytprofile.db, "list_channels", lambda: [{"id": 1}])
    monkeypatch.setattr(ytprofile.db, "get_channel", lambda cid: {"id": cid, "config": {}})

    def boom(cid):
        raise RuntimeError("token expired")
    monkeypatch.setattr(ytprofile, "_with_api", boom)
    monkeypatch.setattr(ytprofile, "_public", lambda c: {"channel_id": c, "title": "Rơm Vàng", "items": [], "how": "public"})
    monkeypatch.setattr(ytprofile, "_keep_image", lambda *a: "")
    ytprofile._save(1, {"channel_id": "UC" + "z" * 22, "how": "api", "title": "Rơm Vàng"})
    assert ytprofile.refresh(1)["title"] == "Rơm Vàng"
