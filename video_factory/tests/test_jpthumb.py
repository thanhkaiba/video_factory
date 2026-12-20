from pathlib import Path

from PIL import Image

from app.pipeline import thumbnail

FONT = Path("D:/VideoFactory/data/fonts/NotoSansCJKjp-Black.otf")


def test_the_japanese_card_keeps_its_words_left_of_the_host(tmp_path, monkeypatch):
    import pytest
    if not FONT.exists():
        pytest.skip("no Japanese font here")
    bg, host, out = tmp_path / "bg.png", tmp_path / "host.png", tmp_path / "t.jpg"
    Image.new("RGB", (1600, 900), (90, 120, 160)).save(bg)
    h = Image.new("RGBA", (400, 500), (0, 0, 0, 0))
    h.paste(Image.new("RGBA", (300, 480), (20, 30, 60, 255)), (50, 10))
    h.save(host)
    monkeypatch.setattr(thumbnail.fonts, "thumbnail_pick", lambda lang, font="": (FONT, ""))
    where = thumbnail.compose(bg, out, ["京都の1社が世界を止める", "100週待ち"], "100週", "ja", "long", "#FFE600",
                              look={"style": "jp_news", "host": str(host), "frame": "#FFD23F"})
    im = Image.open(out)
    assert im.size == (1280, 720)
    assert where and where[1] < 0.05 and where[3] > 0.85   # the band at the top, the headline at the bottom
    assert im.getpixel((5, 360))[:2] == (255, 210) or sum(abs(a - b) for a, b in zip(im.getpixel((5, 360)), (255, 210, 63))) < 40   # the frame


def test_chapter_styles_are_taken_in_turn():
    from app import jobs
    cfg = {"chapter_styles": ["wipe", "agenda", "shutter", "rule"]}
    names = ["A", "B", "C", "D", "E", "F"]
    kinds = [jobs._chapter_card(cfg, "ja", n, names[n - 1], names)["kind"] for n in range(2, 7)]
    assert kinds == ["chapter_wipe", "chapter_agenda", "chapter_shutter", "chapter", "chapter_wipe"]
    assert jobs._chapter_card({}, "ja", 2, "B", names)["kind"] == "chapter"
    assert jobs._chapter_card({"chapter_styles": ["agenda"]}, "ja", 2, "B", ["A", "B"])["kind"] == "chapter"   # too few for a map


def test_the_agenda_card_ticks_the_chapters_done():
    from app.pipeline import motion
    html = motion._markup("chapter_agenda", 0, {"head": "x", "items": ["a", "b", "c", "d"], "pos": 3})
    assert html.count('class="agi done"') == 2 and html.count('class="agi now"') == 1
