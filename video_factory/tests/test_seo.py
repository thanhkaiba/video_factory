"""Titles and first lines with the words people type (owner, 2026-12-22: "phải nghiên cứu phương án SEO tốt")."""
from app import seo

PACK = {"title": "Nghịch Mệnh Tượng Sư - Tập 1-18 (Trọn bộ)", "title_options": ["x"], "summary": "Một dòng.", "tags": ["phim AI Trung Quốc"], "hashtags": ["a", "b", "c"]}
SUG = lambda s, lang: ["phim ai trung quốc full", "phim ai trung quốc vietsub"] if "phim" in s else []  # noqa: E731
GOOD = {"phrase": "phim ai trung quốc full", "title": "Nghịch Mệnh Tượng Sư - Tập 1-18 (Trọn bộ) | Phim AI Trung Quốc Full", "summary": "Hai câu.",
        "tags": ["phim ai trung quốc full", "b", "c", "d", "e"], "hashtags": ["#nghichmenhtuongsu", "phimaitrungquoc", "phim vietsub", "viral!"]}


def test_the_typed_words_reach_title_line_and_hashtags():
    seen = []
    got = seo.polish(PACK, {"config": {"title_rules": "Có tên phim"}}, "chuyện", ask=lambda s, u, *a, **k: seen.append((s, u)) or GOOD, suggest=SUG)
    assert got["title"] == GOOD["title"] and got["title_options"][0] == PACK["title"] and got["summary"] == "Hai câu."
    assert got["hot_tags"] == ["nghichmenhtuongsu", "phimaitrungquoc", "phimvietsub", "viral"]
    assert "phim ai trung quốc vietsub" in seen[0][1] and "Có tên phim" in seen[0][0]


def test_an_episode_mark_is_never_lost():
    got = seo.polish(PACK, {"config": {}}, ask=lambda *a, **k: {**GOOD, "title": "Nghịch Mệnh Tượng Sư | Phim AI Trung Quốc Full"}, suggest=SUG)
    assert got["title"] == PACK["title"] and got["summary"] == "Hai câu."


def test_no_answer_leaves_the_draft():
    assert seo.polish(PACK, {"config": {}}, ask=None, suggest=lambda *a: []) == PACK
    assert seo.polish(PACK, {"config": {}}, ask=lambda *a, **k: 1 / 0, suggest=SUG) == PACK
    assert seo.note(["x"], "vi", suggest=lambda *a: []) == "" and "phim ai trung quốc full" in seo.note(["phim"], "vi", suggest=SUG)
