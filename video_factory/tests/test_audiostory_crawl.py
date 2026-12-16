"""An audio-story channel takes its next stories from its sources, sound only (2026-12-16)."""
from app.pipeline import vietsub


def _fake(monkeypatch, audio_url=None):
    d = {"aweme_id": "123", "title": "t", "author": "a", "duration": 60000, "media_type": "video", "audio_url": audio_url,
         "qualities": [{"height": 720, "bitrate": 900, "size": 9000, "url": "big"},
                       {"height": 576, "bitrate": 100, "size": 1000, "url": "small"},
                       {"height": 720, "bitrate": 500, "size": 5000, "url": "mid"}]}
    monkeypatch.setattr(vietsub, "_douyin_parse", lambda url: d)


def test_video_takes_the_best(monkeypatch):
    _fake(monkeypatch)
    assert vietsub.douyin_entry("https://www.douyin.com/video/123")["media"] == "big"


def test_sound_only_takes_the_smallest(monkeypatch):
    _fake(monkeypatch)
    assert vietsub.douyin_entry("https://www.douyin.com/video/123", audio=True)["media"] == "small"


def test_sound_only_prefers_the_sound_file(monkeypatch):
    _fake(monkeypatch, audio_url="sound.mp3")
    assert vietsub.douyin_entry("https://www.douyin.com/video/123", audio=True)["media"] == "sound.mp3"


def test_niche_filter_asks_once_and_keeps_the_answer(monkeypatch, tmp_path):
    from app import config
    monkeypatch.setattr(config, "DATA", tmp_path)
    calls = []
    monkeypatch.setattr(vietsub.llm, "ask", lambda *a, **k: calls.append(1) or {"fits": False, "why": "bán hàng"})
    cfg = {"crawl_filter": True, "niche": "đồ công sở"}
    e = {"platform": "Douyin", "id": "9", "title": "链接在小黄车"}
    assert vietsub.fits_niche(cfg, 62, e) == (False, "bán hàng")
    assert vietsub.fits_niche(cfg, 62, e) == (False, "bán hàng")
    assert len(calls) == 1


def test_niche_filter_off_or_no_answer_lets_it_through(monkeypatch, tmp_path):
    from app import config
    monkeypatch.setattr(config, "DATA", tmp_path)
    assert vietsub.fits_niche({"niche": "x"}, 62, {"id": "1"}) == (True, "")

    def boom(*a, **k):
        raise RuntimeError("no AI")
    monkeypatch.setattr(vietsub.llm, "ask", boom)
    assert vietsub.fits_niche({"crawl_filter": True, "niche": "x"}, 62, {"id": "1"}) == (True, "")


def test_creator_found_elsewhere_is_kept_and_skipped(monkeypatch, tmp_path):
    from app import config
    monkeypatch.setattr(config, "DATA", tmp_path)
    calls = []
    monkeypatch.setattr(vietsub.llm, "research", lambda *a, **k: calls.append(1) or ("Có trang FB cùng tên.\nVERDICT: FOUND https://facebook.com/x", True))
    cfg = {"crawl_filter": True}
    e = {"uploader": "A", "url": "u"}
    found, why = vietsub.creator_elsewhere(cfg, 62, e)
    assert found and "facebook.com/x" in why
    assert vietsub.creator_elsewhere(cfg, 62, e)[0] and len(calls) == 1
    monkeypatch.setattr(vietsub.llm, "research", lambda *a, **k: ("Không thấy.\nVERDICT: NOT_FOUND", True))
    assert vietsub.creator_elsewhere(cfg, 62, {"uploader": "B"}) == (False, "Không thấy.")
