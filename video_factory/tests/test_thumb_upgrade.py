"""The thumbnail upgrade of 2026-12-17 (Antigravity's review, applied): a highlight cut by the line break keeps its
block, the payoff line is drawn bigger, an accent that fills the picture is turned to its opposite, a home-made film's
poster has no VIETSUB tag, a Flow channel draws its thumbnail from its character sheets, and the audio-story
thumbnail fits its right half."""
from __future__ import annotations

from pathlib import Path
from unittest import mock

from PIL import Image

from tests import isolate

TMP = isolate.data("vf_thumbup_")

from app import jobs  # noqa: E402
from app.pipeline import audiostory, script, thumbnail  # noqa: E402


def test_a_highlight_cut_by_the_line_break_is_boxed_on_both_lines():
    got = thumbnail.highlight_spans(["BÀ MẸ", "CHỒNG QUỲ"], "MẸ CHỒNG")
    assert got == [(3, 5), (0, 5)]
    assert thumbnail.highlight_spans(["AI ĐÃ", "BÁN NHÀ?"], "BÁN NHÀ") == [None, (0, 7)]
    assert thumbnail.highlight_spans(["MỘT", "HAI"], "") == [None, None]


def test_an_accent_that_fills_the_picture_turns_to_its_opposite_and_a_small_one_stays(tmp_path):
    big = tmp_path / "orange.png"
    Image.new("RGB", (200, 120), (240, 120, 20)).save(big)
    small = tmp_path / "dark.png"
    im = Image.new("RGB", (200, 120), (20, 20, 30))
    im.paste((240, 120, 20), (0, 0, 20, 20))
    im.save(small)
    assert thumbnail.standout_accent(small, "#F07814") == "#F07814"
    flipped = thumbnail.standout_accent(big, "#F07814")
    assert flipped != "#F07814"
    r, g, b = (int(flipped[i:i + 2], 16) for i in (1, 3, 5))
    assert b > r   # orange's opposite is a blue


def test_compose_draws_the_payoff_line_and_measures_its_ink(tmp_path):
    bg = tmp_path / "bg.png"
    Image.new("RGB", (1280, 720), (60, 80, 120)).save(bg)
    out = tmp_path / "t.jpg"
    box = thumbnail.compose(bg, out, ["Bà mẹ chồng", "Quỳ xuống!"], "Quỳ xuống!", "vi", "long", "#FFE600", "left")
    assert out.exists() and box and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1


def test_a_home_made_films_poster_has_no_vietsub_tag():
    assert jobs.thumb_look({"image_provider": "flow", "flow_url": "https://flow.google.com/x"})["tag"] == ""
    assert jobs.thumb_look({"thumb_style": "poster"})["tag"] == "VIETSUB"
    assert jobs.thumb_look({"thumb_tag": "PHIM"})["tag"] == "PHIM"


def test_a_story_film_gets_drama_thumbnail_kinds():
    assert script.is_drama({"dialogue_drama": True}, {"cast": [{"name": "A"}]})
    assert not script.is_drama({}, {"cast": [{"name": "A"}]})
    assert not script.is_drama({"dialogue_drama": True}, {})
    assert {"confront", "secret", "evidence"} <= set(script.DRAMA_KINDS)


def test_a_flow_channel_draws_its_thumbnail_from_its_character_sheets(tmp_path):
    sheet = tmp_path / "ba_suu_front.png"
    Image.new("RGB", (64, 64)).save(sheet)
    ch = {"id": 1, "config": {"format": "long", "image_provider": "flow", "flow_url": "https://flow.google.com/p/1",
                              "flow_auto_playwright": True}}   # (Flow by hand is the default now: the panel draws it)
    sb = {"thumbnail_prompt": "an old woman shouting at a well", "thumbnail_cast": ["Bà Sửu"], "scenes": [{"image_prompt": "x"}]}
    with mock.patch.object(jobs.sets, "pic", side_effect=lambda cid, n, v: sheet if v == "front" else tmp_path / "none.png"), \
            mock.patch.object(jobs, "_full_prompt", side_effect=lambda cfg, p, sb: p), \
            mock.patch.object(jobs.flowdraw, "draw") as draw:
        jobs.make_thumb_bg(ch, sb, tmp_path / "bg.png")
    args, kw = draw.call_args
    assert kw["refs"] == [sheet]
    assert "Bà Sửu" in args[2] and "no text" in args[2]


def test_the_audio_story_thumbnail_fits_a_long_name_in_the_right_half(tmp_path):
    bg = tmp_path / "bg.png"
    Image.new("RGB", (1280, 720), (240, 240, 235)).save(bg)
    out = tmp_path / "a.jpg"
    audiostory.thumbnail(bg, ["Người con gái bán hoa bên bờ sông vắng"], out)
    im = Image.open(out).convert("L")
    # nothing but the shade beyond x = 1240: the letters stayed inside
    strip = im.crop((1245, 0, 1280, 720))
    assert max(strip.getdata()) - min(strip.getdata()) < 60


def test_a_flow_banner_asks_for_the_channel_name_inside_the_safe_band():
    from app import art

    w = art.flow_words("banner", "Rơm Vàng", " (phim làng quê)", "Đồng lúa chiều.", "Phim hoạt hình làng quê Việt")
    assert '"Rơm Vàng"' in w and "Phim hoạt hình làng quê Việt" in w and art.SAFE_BAND in w
    assert "No other words" in w
    assert "No words" in art.flow_words("thumb", "X", "", "A face.")


def test_a_banner_drawn_on_flow_comes_back_at_banner_size(tmp_path):
    from app import art

    src = tmp_path / "avatar.png"
    Image.new("RGB", (800, 800), (200, 150, 60)).save(src)

    def fake_draw(cid, cfg, words, w, h, out, refs=None, **k):
        assert refs and refs[0].exists() and cfg["flow_url"]
        Image.new("RGB", (w, h), (90, 120, 60)).save(out)

    with mock.patch("app.outro.flow_url", return_value="https://flow.google.com/p/1"), \
            mock.patch("app.outro.style_picture", return_value=src), \
            mock.patch("app.outro.name_of", return_value="Rơm Vàng"), \
            mock.patch("app.flowdraw.draw", side_effect=fake_draw):
        art._tasks["t1"] = {"kind": "banner", "status": "running", "started": 0}
        art._run("t1", {"provider": "flow", "cid": 1, "cfg": {}, "idea": "x"})
    t = art._tasks["t1"]
    assert t["status"] == "done", t.get("error")
    im = Image.open(__import__("io").BytesIO(t["full"]))
    assert im.size == (2560, 1440) and t["by"] == "Google Flow"
