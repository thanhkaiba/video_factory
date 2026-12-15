"""The crawl card's choice: one "#" group, or the newest first (a series channel: the newest series, in episode order)."""
from app.pipeline import vietsub

D = "https://www.douyin.com/video/"
SRC = "\n".join([
    "# 旧剧 · Bộ cũ (tập 1-2)", D + "7100000000000000001", D + "7100000000000000002",
    "# 新剧 · Bộ mới (tập 1-3)", D + "7300000000000000001", D + "7300000000000000002", D + "7300000000000000003",
    "# 中剧 · Bộ giữa", D + "7200000000000000001",
])


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_ai(monkeypatch):
    """The cards ask the AI for Chinese names in the background: never a real AI call from the tests."""
    from app import llm
    from app.pipeline import vietsub

    monkeypatch.setattr(llm, "ask", lambda *a, **k: {"items": []})
    vietsub._names_tried.clear()
    vietsub._names_busy.clear()


def test_pick_one_group_in_episode_order():
    cfg = {"sources": SRC, "crawl_series": True}
    taken = {"Douyin:7300000000000000001"}
    assert vietsub.crawl_order(cfg, taken, pick="1") == [D + "7300000000000000002", D + "7300000000000000003"]
    assert vietsub.crawl_order(cfg, taken, pick="9") == []
    assert vietsub.crawl_order({"sources": SRC, "crawl_series": True}, {"Douyin:7200000000000000001"}, pick="2") == []


def test_newest_series_first_from_its_next_episode():
    cfg = {"sources": SRC, "crawl_series": True}
    order = vietsub.crawl_order(cfg, {"Douyin:7300000000000000001"}, pick="newest")
    assert order == [D + "7300000000000000002", D + "7300000000000000003", D + "7200000000000000001",
                     D + "7100000000000000001", D + "7100000000000000002"]


def test_newest_videos_first_on_a_creator_channel():
    order = vietsub.crawl_order({"sources": SRC}, set(), pick="newest")
    assert order[0] == D + "7300000000000000003" and order[-1] == D + "7100000000000000001"
    assert vietsub.crawl_order({"sources": SRC}, set())[:3] == [D + "7100000000000000001", D + "7300000000000000001", D + "7200000000000000001"]


def test_groups_show_progress():
    g = vietsub.crawl_groups({"sources": SRC, "crawl_series": True}, {"Douyin:7100000000000000001", "Douyin:7100000000000000002"})
    assert [(x["name"], x["done"], x["total"]) for x in g] == [("Bộ cũ", 2, 2), ("Bộ mới", 0, 3), ("Bộ giữa", 0, 1)]
    page = vietsub.crawl_groups({"sources": "# a · Kênh A (ghi chú)\nhttps://www.douyin.com/user/abc"}, set())
    assert page[0]["name"] == "a · Kênh A" and page[0]["total"] == 0


def test_groups_show_what_they_reached_on_the_channel():
    """Each group's card: what the videos made from it reached here (YouTube + Facebook)."""
    from fastapi.testclient import TestClient

    from app import db, main

    db.init()
    cid = db.save_channel(None, "Kênh bộ", {"content_type": "vietsub", "crawl_series": True, "sources": SRC})
    vid = db.create_video(cid, "Tập 1")
    db.update_video(vid, youtube_id="abc", meta={"source": {"key": "Douyin:7300000000000000001"},
                                                 "stats": {"viewCount": "1200", "likeCount": "30", "commentCount": "4"},
                                                 "fb": {"video_id": "9", "stats": {"likes": 5, "comments": 1}}})
    g = TestClient(main.app, base_url="http://127.0.0.1").get(f"/api/channels/{cid}/crawl/groups").json()["groups"]
    assert (g[1]["done"], g[1]["posted"], g[1]["views"], g[1]["likes"], g[1]["comments"]) == (1, 1, 1200, 35, 5)
    assert g[0]["posted"] == 0 and g[0]["views"] == 0


def test_one_group_marked_a_series_gets_its_own_playlist():
    """A channel that is not all series: the owner marks one group; only it goes into a playlist, by the Vietnamese name."""
    from fastapi.testclient import TestClient

    from app import db, main
    from app.pipeline import vietsub

    db.init()
    cid = db.save_channel(None, "Kênh lẫn", {"content_type": "vietsub", "sources": SRC})
    c = TestClient(main.app, base_url="http://127.0.0.1")
    g = c.post(f"/api/channels/{cid}/crawl/series", json={"i": 1, "on": True}).json()["groups"]
    # 旧剧/新剧 lines say "tập 1-…": series by themselves; 中剧 does not
    assert [x["series"] for x in g] == [True, True, False] and g[1]["playlist"] == "Bộ mới"
    cfg = db.get_channel(cid)["config"]
    assert cfg["series_groups"] == ["新剧 · Bộ mới"]
    assert vietsub.is_series(cfg, vietsub.series_of(cfg, D + "7300000000000000002"))
    assert not vietsub.is_series(cfg, vietsub.series_of(cfg, D + "7200000000000000001"))
    g = c.post(f"/api/channels/{cid}/crawl/series", json={"i": 1, "on": False}).json()["groups"]
    assert [x["series"] for x in g] == [True, False, False]
    g = c.post(f"/api/channels/{cid}/crawl/series", json={"i": 2, "on": True}).json()["groups"]
    assert [x["series"] for x in g] == [True, False, True]
    assert c.post(f"/api/channels/{cid}/crawl/series", json={"i": 9, "on": True}).status_code == 404


def test_chinese_names_are_said_in_vietnamese(monkeypatch):
    """The cards' Chinese words get a Hán-Việt reading and a meaning, asked of the AI once and kept."""
    import time

    from fastapi.testclient import TestClient

    from app import db, llm, main
    from app.pipeline import vietsub

    asked = []

    def fake(system, prompt, schema, **k):
        asked.append(prompt)
        return {"items": [{"zh": "新剧", "hanviet": "Tân Kịch", "meaning": "phim mới"}]}

    monkeypatch.setattr(llm, "ask", fake)
    vietsub._names_file().unlink(missing_ok=True)
    db.init()
    cid = db.save_channel(None, "Kênh tên Trung", {"content_type": "vietsub", "sources": SRC})
    c = TestClient(main.app, base_url="http://127.0.0.1")
    first = c.get(f"/api/channels/{cid}/crawl/groups").json()
    assert first["names_pending"]
    for _ in range(50):
        if not vietsub._names_busy:
            break
        time.sleep(0.05)
    again = c.get(f"/api/channels/{cid}/crawl/groups").json()
    assert again["groups"][1]["names"] == [{"zh": "新剧", "hanviet": "Tân Kịch", "meaning": "phim mới"}]
    assert len(asked) == 1 and "新剧" in asked[0] and "旧剧" in asked[0]
