from app.pipeline import vietsub

SRC = """# 东北留学生 · Du Học Sinh Đông Bắc (tập 1 trở đi)
https://www.douyin.com/video/100000001
https://www.douyin.com/video/100000002
# 荒年有妻 · Năm Đói Có Vợ (阿翔导演AIGC)
https://www.douyin.com/video/200000001
https://www.douyin.com/video/200000002
"""


def test_series_channel_finishes_one_series_before_the_next():
    got = vietsub.crawl_order({"sources": SRC, "crawl_series": True}, {"Douyin:100000001"}, "Douyin:100000001")
    assert got == ["https://www.douyin.com/video/100000002", "https://www.douyin.com/video/200000001", "https://www.douyin.com/video/200000002"]


def test_other_channels_still_take_turns():
    got = vietsub.crawl_order({"sources": SRC}, set(), "")
    assert got[:2] == ["https://www.douyin.com/video/100000001", "https://www.douyin.com/video/200000001"]


def test_series_name_and_playlist():
    cfg = {"sources": SRC}
    s = vietsub.series_of(cfg, "https://www.douyin.com/video/200000002")
    assert s.startswith("荒年有妻")
    assert vietsub.playlist_name(s) == "Năm Đói Có Vợ"
    assert vietsub.playlist_name("古古依人 (陈二可)") == "古古依人"
    assert vietsub.series_of(cfg, "https://www.douyin.com/video/999") == ""
