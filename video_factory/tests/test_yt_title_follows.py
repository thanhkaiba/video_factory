"""A channel renamed on YouTube after it was connected: the app takes the new name when it next reads the channel."""
from types import SimpleNamespace


def test_renamed_channel_name_is_followed(monkeypatch):
    from app import db, ytprofile
    from app.pipeline import youtube

    db.init()
    cid = db.save_channel(None, "Kênh đổi tên", {})
    db.set_channel_token(cid, "{}", "UC1", "Tên cũ")
    call = lambda d: SimpleNamespace(execute=lambda: d)  # noqa: E731
    yt = SimpleNamespace(channels=lambda: SimpleNamespace(list=lambda **k: call({"items": [
        {"id": "UC1", "snippet": {"title": "Tên mới"}, "statistics": {}, "contentDetails": {}}]})))
    monkeypatch.setattr(youtube, "_service", lambda c: yt)
    assert ytprofile._with_api(cid)["title"] == "Tên mới"
    assert db.get_channel(cid)["yt_title"] == "Tên mới"
