"""The cut-out way's drawn mouths (owner 2026-12-11: LivePortrait faded Cường's mustache and hid his lips)."""
from PIL import Image, ImageDraw

from app import cutout_scene, facekit


def test_each_frame_shows_the_shape_rhubarb_heard_and_rests_after_the_line():
    cs = [{"start": 0.0, "end": .1, "value": "B"}, {"start": .1, "end": .3, "value": "D"}, {"start": .3, "end": .4, "value": "H"}]
    got = facekit.per_frame(cs, 12, 24)
    assert got[0] == "B" and got[3] == "D" and got[8] == "X"     # H (not drawn) and past the line: at rest
    assert got[-1] == "X"


def test_the_mouth_region_is_where_the_drawings_differ_from_the_face():
    base = Image.new("RGB", (200, 200), (180, 150, 120))
    drawn = []
    for r in (6, 14, 22):
        d = base.copy()
        ImageDraw.Draw(d).ellipse((100 - r, 150 - r // 2, 100 + r, 150 + r // 2), fill=(60, 20, 20))
        ImageDraw.Draw(d).point((30, 30), fill=(0, 0, 0))   # a redrawing's small drift elsewhere
        drawn.append(d)
    m = facekit.region(base, drawn)
    assert m.getpixel((100, 150)) > 200 and m.getpixel((100, 60)) == 0 and m.getpixel((30, 30)) == 0


def test_a_cut_out_scene_lasts_its_voice_and_a_breath_with_no_four_second_cap():
    assert cutout_scene.cut_frames(5.0) == 125 and cutout_scene.cut_frames(1.0) == 29


def test_the_head_is_found_down_to_the_neck_whatever_the_hair_and_arms():
    # a short woman with her hair in a bun, pointing: a bun on top, the face below, a thin neck, an arm out at the shoulder
    im = Image.new("RGBA", (500, 800), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((230, 0, 270, 40), fill=(40, 40, 40, 255))          # the bun
    d.ellipse((190, 30, 310, 190), fill=(200, 160, 130, 255))     # the head, its chin at 190
    d.rectangle((235, 185, 265, 215), fill=(200, 160, 130, 255))  # the neck
    d.rectangle((160, 210, 340, 800), fill=(180, 120, 40, 255))   # the body
    d.rectangle((0, 215, 160, 240), fill=(180, 120, 40, 255))     # the arm pointing
    x0, y0, x1, y1 = facekit.head_box(im)
    assert y0 == 0 and 190 <= y1 <= 260 and x0 <= 190 and x1 >= 310 and x1 - x0 == y1 - y0
