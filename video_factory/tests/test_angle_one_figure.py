"""A character's side/back view must hold one figure: 'turnaround sheet' drew two side by side, and the cut-out of
that view put the same villager in a shot twice. figures() counts them on the cut-out's matte; make_angle draws again."""
from pathlib import Path

from PIL import Image, ImageDraw

from app import cutout, jobs


def _people(path: Path, xs: list[int]) -> Path:
    im = Image.new("RGB", (832, 1216), (120, 160, 90))   # a drawn village behind, not a plain grey
    d = ImageDraw.Draw(im)
    for x in xs:
        d.rectangle((x, 150, x + 220, 1150), fill=(40, 40, 50))
    im.save(path)
    return path


def _matte(monkeypatch):
    def cut(im):
        a = im.convert("L").point(lambda v: 255 if v < 80 else 0)
        out = im.convert("RGBA")
        out.putalpha(a)
        return out
    monkeypatch.setattr(cutout, "_cut", cut)


def test_two_figures_side_by_side_are_counted(tmp_path, monkeypatch):
    _matte(monkeypatch)
    assert jobs.figures(_people(tmp_path / "two.png", [120, 480])) == 2
    assert jobs.figures(_people(tmp_path / "one.png", [300])) == 1


def test_no_matting_keeps_the_picture(tmp_path, monkeypatch):
    def broken(im):
        raise RuntimeError("no rembg")
    monkeypatch.setattr(cutout, "_cut", broken)
    assert jobs.figures(_people(tmp_path / "x.png", [300])) == -1


def test_make_angle_draws_again_until_one_figure(tmp_path, monkeypatch):
    _matte(monkeypatch)
    front = _people(tmp_path / "front.png", [300])
    out = tmp_path / "back.jpg"
    monkeypatch.setattr(jobs.cast, "body", lambda cid, name: front)
    monkeypatch.setattr(jobs.cast, "angle", lambda cid, name, view: out)
    drawn, prompts = [[120, 480], [300]], []

    def gen(prompt, negative, w, h, dst, **kw):
        prompts.append(prompt)
        _people(Path(dst), drawn[len(prompts) - 1])
    monkeypatch.setattr(jobs.images, "generate", gen)
    jobs.make_angle({"id": 1, "config": {}}, {"name": "Người làng 2", "look": "A 62-year-old man, short"}, "back")
    assert len(prompts) == 2 and "sheet" not in prompts[0] and "ONE single figure" in prompts[0]
    assert jobs.figures(out) == 1
