"""A Short's Japanese lines stay inside the frame (JP #144, 2026-12-22: the headline and the lines ran off both sides)."""
import re

from app.pipeline import subtitles as S


def _rows(line):
    text = re.sub(r"\{[^}]*\}", "", line.split(",", 9)[9])
    return text.split("\\N")


def _write(tmp_path, events, title, lang="ja", **k):
    f = tmp_path / "t.ass"
    S.write_teaser_ass(events, 0.0, 30.0, f, lang, "Noto", bottom=696, size=66, left=70, right=150, title=title, **k)
    d = [x for x in f.read_text(encoding="utf-8").splitlines() if x.startswith("Dialogue")]
    return [x for x in d if ",Title," in x], [x for x in d if ",Cap," in x]


def test_long_japanese_lines_take_two_rows(tmp_path):
    title, caps = _write(tmp_path, [(0.1, 4.0, "本当にこわいのは、二つが同時に使えなくなるとき"), (4, 6, "ここからは、もしもの話です")],
                         {"lines": ["修理できる船は3隻だけ？日本のネットの弱点"], "size": 74, "hot": "修理できる船は3隻だけ"})
    assert _rows(title[0]) == ["修理できる船は3隻だけ？", "日本のネットの弱点"]
    assert all(S._wide(r) <= 860 / 66 for r in _rows(caps[0])) and len(_rows(caps[0])) == 2 and "".join(_rows(caps[0])) == "本当にこわいのは、二つが同時に使えなくなるとき"
    assert len(_rows(caps[1])) == 1 and ",0,0,0,," in caps[1] and ",0,0,655,," in caps[0]


def test_a_spaced_language_wraps_by_itself(tmp_path):
    title, caps = _write(tmp_path, [(0, 4, "Sư phụ, hổ yêu này chưa từng hại ai cả mà thầy vẫn giết nó sao")], {"lines": ["Giết sư phụ hay tha cho ông ấy đây hả con"], "size": 74}, lang="vi")
    assert "\\N" not in caps[0] and "\\N" not in title[0]


def test_a_long_title_loses_a_whole_part_and_keeps_its_episode():
    from app import jobs

    long = "[Vietsub] Nghịch Mệnh Tượng Sư: Rắn Chết Trên Xà - Phim Trung Quốc Vietsub - Tập 1-18"
    assert jobs.fit_title(long) == "[Vietsub] Nghịch Mệnh Tượng Sư: Rắn Chết Trên Xà - Tập 1-18"
    assert jobs.fit_title("Ngắn - Tập 2") == "Ngắn - Tập 2"
    cut = jobs.fit_title("một hai ba bốn năm sáu bảy tám chín mười " * 4)
    assert len(cut) <= 80 and not cut.endswith(" ") and cut.split()[-1] in "một hai ba bốn năm sáu bảy tám chín mười".split()
