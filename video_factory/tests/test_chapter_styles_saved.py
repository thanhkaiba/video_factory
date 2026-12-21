"""A channel's chapter_styles is kept when the channel is saved (save_channel keeps only CHANNEL_DEFAULTS keys: the
setting was dropped on 2026-12-21 and every chapter card stayed the plain one)."""
from app import db


def test_chapter_styles_is_a_channel_setting():
    assert "chapter_styles" in db.CHANNEL_DEFAULTS


def test_save_keeps_chapter_styles(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "t.db")
    if hasattr(db, "init"):
        db.init()
    cid = db.save_channel(None, "x", {**db.CHANNEL_DEFAULTS, "chapter_styles": ["file", "wipe"]})
    assert db.get_channel(cid)["config"]["chapter_styles"] == ["file", "wipe"]
