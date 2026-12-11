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


def test_a_person_blinks_every_few_seconds_on_their_own_rhythm():
    b = facekit.blinks(24 * 10, seed=7)
    starts = [k for k in range(1, len(b)) if b[k] and not b[k - 1]] + ([0] if b[0] else [])
    assert 2 <= len(starts) <= 5 and sum(b) == len(starts) * facekit.BLINK_FRAMES
    assert facekit.blinks(240, seed=8) != b


def test_poses_of_one_person_share_one_canvas_heads_in_line(tmp_path):
    def fig(f, arm):
        im = Image.new("RGBA", (300 + arm, 800), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((90, 30, 210, 190), fill=(200, 160, 130, 255))
        d.rectangle((135, 185, 165, 215), fill=(200, 160, 130, 255))
        d.rectangle((60, 210, 240, 800), fill=(180, 120, 40, 255))
        if arm:
            d.rectangle((240, 215, 300 + arm, 240), fill=(180, 120, 40, 255))
        im.save(f)
        return str(f)
    a, b = fig(tmp_path / "stand.png", 0), fig(tmp_path / "point.png", 200)
    how = facekit.canvas([a, b, a])
    ia, ib = Image.open(facekit.on_canvas(a, how[a])), Image.open(facekit.on_canvas(b, how[b]))
    assert ia.size == ib.size
    ca, cb = facekit.head_box(ia), facekit.head_box(ib)
    assert abs((ca[0] + ca[2]) / 2 - ia.width / 2) <= 3 and abs((cb[0] + cb[2]) / 2 - ib.width / 2) <= 3   # the head mid-plane
    assert facekit.canvas([a, a]) == {} and facekit.on_canvas(a, None) == a


def test_a_beat_holds_till_the_next_and_the_head_turns_to_whom_they_look_at():
    cam = {"x": 0.0, "y": -5.0, "dir": [0.0, 1.0]}          # looking north: east is the right of the picture
    me, him = {"who": "Bà Tư", "x": -1.0, "y": 0.0}, {"who": "Cường", "x": 1.0, "y": 0.0}
    beats = [{"at": 0.0, "pose": "hands_together", "face": "neutral", "look": "ahead"},
             {"at": .5, "pose": "arms_crossed", "face": "surprised", "look": "Cường (áo trắng)"}]
    pose, head = facekit.states(beats, 10, me, [me, him], cam)
    assert pose[:5] == ["hands_together"] * 5 and pose[5:] == ["arms_crossed"] * 5
    assert head[0] == "front_neutral" and head[9] == "right_surprised"
    assert facekit.turn_to(cam, him, me) == "left"
    _, head = facekit.states(beats, 10, me, [me, him], cam, speaking=[True] * 10)
    assert head[9] == "front_surprised"     # talking: the drawn mouths face front


def test_everyone_seen_from_the_front_plays_their_beats_frame_by_frame(tmp_path, monkeypatch):
    from app import poses

    def fig(name, w):
        f = tmp_path / name
        im = Image.new("RGBA", (w, 800), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse((w // 2 - 60, 30, w // 2 + 60, 190), fill=(200, 160, 130, 255))
        ImageDraw.Draw(im).rectangle((w // 2 - 90, 200, w // 2 + 90, 800), fill=(180, 120, 40, 255))
        im.save(f)
        return f
    body, point = fig("body.png", 300), fig("point.png", 500)
    monkeypatch.setattr(poses, "pose_file", lambda cid, who, pose: point if pose == "point" else tmp_path / "none.png")
    monkeypatch.setattr(facekit, "cues", lambda wav: [{"start": 0.0, "end": .5, "value": "D"}])
    seen = []

    def frames(ch, picture, look, states, shapes, blink, log):
        seen.append((picture.name, states, shapes))
        return [str(picture)] * len(states)
    monkeypatch.setattr(facekit, "frames", frames)
    monkeypatch.setattr(cutout_scene, "extras", lambda cid: [])
    sc = {"beats": {"Cường": [{"at": 0.0, "pose": "stand", "face": "worried", "look": "ahead"},
                              {"at": .5, "pose": "point", "face": "angry", "look": "ahead"}]}}
    j = {"scene": 0, "frames": 24, "fps": 24, "camera": {"x": 0.0, "y": -5.0, "dir": [0.0, 1.0]}, "talk": ["Cường"],
         "people": [{"who": "Cường", "plays": "Cường", "x": 0.0, "y": 0.0, "gx": 0.0, "gy": -1.0, "cuts": {"body": str(body)}},
                    {"who": "back", "plays": "x", "x": 1.0, "y": 0.0, "gx": 0.0, "gy": 1.0, "cuts": {"body": str(body)}}]}
    got = cutout_scene.act({"id": 1}, {"scenes": [sc], "cast": []}, j, tmp_path / "v.wav")
    assert got == ["Cường"]                                   # the one seen from behind keeps their sheet view
    assert [s[0] for s in seen] == ["body.png", "point.png"] and seen[0][1][0] == "front_worried" and seen[1][1][0] == "front_angry"
    assert seen[0][2][0] == "D" and seen[1][2][-1] == "X"
    tex = j["people"][0]["tex_frames"]
    assert len(tex) == 24 and Image.open(tex[0]).size == Image.open(tex[-1]).size and j["sound"].endswith("v.wav")


def test_the_shoulder_looked_over_stands_where_the_shot_frames_it():
    cam = {"x": 0.0, "y": 0.0, "dir": [0.0, 1.0], "hfov": 40.0}
    x, y = cutout_scene.shoulder_at(cam, 16 / 9, .1, 3.0, 1.55)
    import math
    th = math.tan(math.radians(20))
    assert 0.5 < y < 2.0 and x < 0                                   # near, on the left of the picture
    assert abs((.5 + x / y / (2 * th)) - .1) < 1e-6                  # seen at x = 0.1 across
    assert abs(1.55 / (2 * y * th / (16 / 9)) - 3.0) < 1e-6          # three frame heights tall
