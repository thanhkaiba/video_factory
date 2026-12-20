"""The logo ending (owner 2026-12-20): logo, channel name and a sting; a host thanks the viewer."""
from app import brand_end


def test_the_page_holds_the_name_letter_by_letter_and_the_logo():
    html = brand_end.page("Wyrok Zapadł", "", 1920, 1080, 6.0, 1.0, "#d4af5a", False)
    assert html.count('<span>') == len("Wyrok Zapadł")   # (the space is a &nbsp; span too)
    assert "&nbsp;" in html and "assets/logo.jpg" in html and 'window.__timelines["brandend"]' in html
    assert 'data-duration="6.0000"' in html


def test_a_banner_is_blurred_a_drawn_background_is_not():
    banner = brand_end.page("X", "", 1920, 1080, 6.0, 1.0, "#fff", False, own_bg=False)
    drawn = brand_end.page("X", "", 1920, 1080, 6.0, 1.0, "#fff", False, own_bg=True)
    assert "--blur:34.0px" in banner and "--blur:3.0px" in drawn


def test_a_long_japanese_name_fits_a_tall_frame():
    html = brand_end.page("世界経済マップ解説", "ご視聴ありがとうございました。", 1080, 1920, 6.0, 0.6, "#fff", False)
    nf = float(html.split("--nf:")[1].split("px")[0])
    assert nf * 9 * 1.18 <= 1080 * 0.87


def test_each_channel_keeps_its_own_key():
    assert brand_end._root_hz(63) == brand_end._root_hz(63 + 4) != brand_end._root_hz(64)
