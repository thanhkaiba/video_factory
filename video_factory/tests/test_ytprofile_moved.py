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
