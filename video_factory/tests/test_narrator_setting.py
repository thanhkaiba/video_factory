def test_the_owners_elevenlabs_narrator_survives_a_save(tmp_path, monkeypatch):
    from app import db

    monkeypatch.setattr(db, "DB_PATH", tmp_path / "f.db", raising=False)
    assert "voice_api_narrator" in db.CHANNEL_DEFAULTS
