"""Drama poster thumbnails and the dark plate under white text on light pictures (owner, 2026-12-14)."""
from PIL import Image

from app import jobs
from app.pipeline import thumbnail


def test_poster_text_splits_name_and_episode():
    assert jobs.poster_text("[Vietsub] Du Học Sinh Đông Bắc Thu Phục Idol Hàn - Tập 1") == ("Du Học Sinh Đông Bắc Thu Phục Idol Hàn", "01")
    assert jobs.poster_text("Ngọc Điệm Thu | Tập 12") == ("Ngọc Điệm Thu", "12")
    assert jobs.poster_text("[Vietsub] Mèo con đi ị") == ("Mèo con đi ị", "")


def test_white_text_on_a_white_page_gets_a_plate(tmp_path):
    bg = tmp_path / "bg.png"
    Image.new("RGB", (1280, 720), (245, 245, 245)).save(bg)
    out = tmp_path / "t.jpg"
    where = thumbnail.compose(bg, out, ["Quay về", "năm 1992"], "1992", "vi", "long", "#22D3EE", "left", "", look={"style": "", "outline": "#0B1F3A"})
    x0, y0, x1, y1 = where
    im = Image.open(out).convert("L")
    # just left of the letters, inside the plate: dark now, not the white page
    assert im.getpixel((int(1280 * x0) + 4, int(720 * (y0 + y1) / 2))) < 90


def test_dark_pictures_get_no_plate(tmp_path):
    bg = tmp_path / "bg.png"
    Image.new("RGB", (1280, 720), (20, 20, 30)).save(bg)
    out = tmp_path / "t.jpg"
    thumbnail.compose(bg, out, ["Quay về"], "", "vi", "long", "#22D3EE", "left", "", look={"style": "", "outline": "#0B1F3A"})
    im = Image.open(out).convert("RGB")
    r, g, b = im.getpixel((20, 360))
    assert abs(r - 11) < 25 and b < 60   # the picture's own dark, no navy panel drawn on it


def test_poster_draws_name_and_episode(tmp_path):
    bg = tmp_path / "bg.png"
    Image.new("RGB", (1280, 720), (90, 120, 160)).save(bg)
    out = tmp_path / "p.jpg"
    where = thumbnail.compose(bg, out, ["Du Học Sinh Đông Bắc"], "01", "vi", "long", "#FF4D6D", "", "", look={"style": "poster", "outline": "#3A0A14"})
    assert where and where[0] < 0.2 and where[3] > 0.7   # lower left
    assert Image.open(out).size == (1280, 720)
