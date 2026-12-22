"""Every post carries the video's hot keywords (owner, 2026-12-22)."""
from app import hashtags as H, jobs


def test_a_post_gets_its_line_once_and_never_a_wall():
    t = ["DaHanhChiQuai", "phimhoathinh", "phim AI", "phimcotrang", "vietsub", "lieutrai"]
    yt = H.with_tags("Mô tả.\n\nNguồn: 昔年", t, "youtube")
    assert yt.endswith("\n\n#DaHanhChiQuai #phimhoathinh #phimAI #phimcotrang #vietsub") and H.with_tags(yt, t, "youtube") == yt
    assert H.with_tags("x", t, "shorts").splitlines()[-1].split()[:2] == ["#shorts", "#DaHanhChiQuai"]
    assert H.with_tags("説明\n\n#半導体 #サプライチェーン", ["半導体", "日本経済"], "youtube").endswith("#半導体 #サプライチェーン #日本経済")
    assert len(H.with_tags("a", t * 3, "facebook").split("#")) == 7


def test_chosen_from_what_people_type():
    seen = []

    def ask(system, user, schema, **k):
        seen.append(user)
        return {"hashtags": ["#Sơn Quân", "phim hoạt hình", "phimhoathinh", "viet-sub", "shorts"]}
    got = H.choose("[Vietsub] Dạ Hành: Sơn Quân", "x", ["phim hoạt hình AI"], "vi", ask=ask, suggest=lambda s, lang: [s + " mới nhất"])
    assert got == ["SơnQuân", "phimhoạthình", "phimhoathinh", "vietsub"] and "phim hoạt hình AI mới nhất" in seen[0]


def test_no_answer_means_its_own_tags():
    def broken(*a, **k):
        raise RuntimeError("no AI")
    assert H.choose("t", "", ["phim AI", "hổ yêu", "một cụm từ rất dài không ai viết thành hashtag"], "vi", ask=broken, suggest=lambda *a: []) == ["phimAI", "hổyêu"]


def test_every_place_uses_it():
    import inspect
    assert '"youtube"' in inspect.getsource(jobs.publish) or '"youtube")' in inspect.getsource(jobs)
    src = inspect.getsource(jobs)
    assert src.count('post_words(vid, desc, "shorts")') == 2 and '"reels")' in src and '"facebook")' in src
