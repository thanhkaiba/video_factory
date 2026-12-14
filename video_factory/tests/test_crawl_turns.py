from app.pipeline import vietsub

SRC = """# 爆爆和笨笨
https://www.douyin.com/video/1111111111
https://www.douyin.com/video/1111111112
https://www.douyin.com/video/1111111113
# 糯米丸子的日常
https://www.douyin.com/video/2222222221
https://www.douyin.com/video/2222222222
"""


def test_groups_by_hash_lines():
    g = vietsub.source_groups({"sources": SRC})
    assert [name for name, _ in g] == ["爆爆和笨笨", "糯米丸子的日常"]
    assert len(g[0][1]) == 3 and len(g[1][1]) == 2
    assert vietsub.source_groups({"sources": "https://a.com/x\nhttps://a.com/y"}) == [("", ["https://a.com/x", "https://a.com/y"])]


def test_creators_take_turns_and_nothing_twice():
    cfg = {"sources": SRC}
    taken = {"Douyin:1111111111"}
    # the newest video came from the first creator: the second one is next, then they alternate
    order = vietsub.crawl_order(cfg, taken, "Douyin:1111111111")
    assert [u[-10:] for u in order] == ["2222222221", "1111111112", "2222222222", "1111111113"]
    # the newest from the second creator: back to the first, the one already made left out
    taken |= {"Douyin:2222222221"}
    order = vietsub.crawl_order(cfg, taken, "Douyin:2222222221")
    assert [u[-10:] for u in order] == ["1111111112", "2222222222", "1111111113"]
    # nothing made yet: from the top
    assert vietsub.crawl_order(cfg, set(), "")[0].endswith("1111111111")
    # a creator with nothing left: the others go on
    all_b = {f"Douyin:111111111{i}" for i in (1, 2, 3)}
    assert [u[-10:] for u in vietsub.crawl_order(cfg, all_b | {"Douyin:2222222221"}, "Douyin:2222222221")] == ["2222222222"]
