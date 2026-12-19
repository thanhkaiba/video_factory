from app.pipeline import subtitles


def _style(tmp_path, **cfg):
    f = tmp_path / "s.ass"
    subtitles.write_ass([(0.0, 1.0, "テスト 2024年")], f, {"language": "ja", "format": "long", **cfg}, 1920, 1080)
    return next(line for line in f.read_text(encoding="utf-8").splitlines() if line.startswith("Style: Sub,"))


def test_box_uses_opaque_box_in_the_box_colour(tmp_path):
    parts = _style(tmp_path, subtitle_box="#FFFFFF", subtitle_box_alpha=70, subtitle_color="#111318").split(",")
    assert parts[6] == "&H46FFFFFF"     # BackColour paints the one box of BorderStyle 4
    assert parts[15] == "4"


def test_no_box_keeps_the_outline(tmp_path):
    parts = _style(tmp_path).split(",")
    assert parts[15] == "1" and parts[5] == "&H00000000"


def test_lines_keep_clear_of_the_badge(tmp_path):
    assert _style(tmp_path, watermark=True).split(",")[19] == str(int(1920 * 0.13))
    assert _style(tmp_path).split(",")[19] == str(int(1920 * 0.06))


def test_badge_top_right_leaves_the_lines_wide(tmp_path):
    assert _style(tmp_path, watermark=True, watermark_pos="tr").split(",")[19] == str(int(1920 * 0.06))
