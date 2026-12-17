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


def test_same_story_under_another_link_or_inside_a_compilation():
    from app.pipeline import audiostory as AS
    a = [{"text": "从前有一只小兔子，它住在森林边上的一棵大树下面，每天早上都去河边喝水，"
                  "有一天它遇到了一只迷路的小鸭子，小鸭子哭着说找不到妈妈了，小兔子决定帮它一起去找。"}]
    b = [{"text": "很久以前，一个小女孩和她的奶奶住在山脚下，奶奶每天晚上给她讲故事，"
                  "冬天下雪的时候，她们围着火炉烤红薯，窗外的风呼呼地吹，屋里却暖洋洋的。"}]
    whole = [a[0], b[0]]
    assert AS.same_story([{"text": a[0]["text"].replace("，", " ")}], {7: a})[0] == 7   # heard again, other commas
    assert AS.same_story(a, {9: whole})[0] == 9      # inside an earlier compilation
    assert AS.same_story(whole, {7: a})[0] == 7      # a compilation holding an earlier story
    assert AS.same_story(b, {7: a}) is None


def test_v3_reads_whole_paragraphs_together():
    """Eleven v3: few long requests (each new one may sound like another reader, Đèn Dầu #111); Flash keeps short ones."""
    from app.pipeline import audiostory as AS
    paras = ["Câu một. Câu hai." * 10, "Đoạn hai ngắn.", "x" * 4400]
    v3 = AS.parts_of(paras, True)
    assert len(v3) == 2 and v3[0][0].endswith("Đoạn hai ngắn.") and "\n\n" in v3[0][0]
    assert len(AS.parts_of(paras, AS.V4_PART_CHARS)) == 1   # v4: the whole story in one request
    assert len(AS.parts_of(paras)) > len(v3)
