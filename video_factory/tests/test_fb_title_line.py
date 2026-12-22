"""A Page's video is shown as a Reel, which hides the title: the post starts with it (owner, 2026-12-22)."""
from app.pipeline import facebook


def test_the_name_is_the_first_line_once():
    assert facebook.with_title("Sơn Quân - Mùa 1", "Thầy trò đi diệt hổ yêu.") == "Sơn Quân - Mùa 1\n\nThầy trò đi diệt hổ yêu."
    assert facebook.with_title("Sơn Quân - Mùa 1", "Sơn  Quân - Mùa 1\n\nThầy trò.") == "Sơn  Quân - Mùa 1\n\nThầy trò."
    assert facebook.with_title("", "x") == "x" and facebook.with_title("Tên", "") == "Tên"


def test_the_upload_sends_it(monkeypatch, tmp_path):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"1234")
    sent = []

    def call(method, path, params=None, token="", files=None, **k):
        sent.append(params)
        return {"start": {"upload_session_id": "s", "video_id": "9", "start_offset": 0, "end_offset": 4},
                "transfer": {"start_offset": 4, "end_offset": 4}}.get((params or {}).get("upload_phase"), {"success": True})
    monkeypatch.setattr(facebook, "_need", lambda cid: {"token": "t", "page_id": "1"})
    monkeypatch.setattr(facebook, "call", call)
    monkeypatch.setattr(facebook, "locate", lambda cid, vid: {})
    monkeypatch.setattr(facebook.fb_guard, "acquire", lambda *a, **k: None)
    facebook.upload(1, f, "Tên phim", "Mô tả")
    assert sent[-1]["upload_phase"] == "finish" and sent[-1]["description"] == "Tên phim\n\nMô tả" and sent[-1]["title"] == "Tên phim"
