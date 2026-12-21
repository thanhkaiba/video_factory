"""The free Klein Space draws scene pictures beside the ComfyUIs when help_hf_space is on (owner, 2026-12-21)."""
from io import BytesIO

from PIL import Image

from app import config, trialspace
from app.pipeline import images


def _png(w, h):
    b = BytesIO()
    Image.new("RGB", (w, h), "gray").save(b, "PNG")
    return b.getvalue()


def test_the_space_is_a_helper_only_when_asked(monkeypatch):
    vals = {"help_hf_space": False, "hf_token": "x", "comfy_url": "http://127.0.0.1:8188"}
    monkeypatch.setattr(config, "get", lambda k, d=None: vals.get(k, d))
    monkeypatch.setattr(config, "rented", lambda: False)
    assert images.SPACE not in images.helpers()
    vals["help_hf_space"] = True
    assert images.SPACE in images.helpers()
    assert images.SPACE not in images.lan_clip_helpers()


def test_a_picture_drawn_there_is_saved_at_the_asked_size(monkeypatch, tmp_path):
    monkeypatch.setattr(trialspace, "generate", lambda p, w, h, refs=None, seed=None: _png(1024, 576))
    monkeypatch.setattr(config, "get", lambda k, d=None: {"image_backend": "comfyui"}.get(k, d))
    images._tls.base = images.SPACE
    try:
        images.generate("a kitchen", "", 1344, 768, tmp_path / "a.png", seed=1)
    finally:
        images._tls.base = None
    assert Image.open(tmp_path / "a.png").size == (1344, 768)


def test_a_spent_quota_rests_the_space_for_the_day(monkeypatch, tmp_path):
    def spent(*a, **k):
        raise trialspace.Spent("quota")

    monkeypatch.setattr(trialspace, "generate", spent)
    images._tls.base = images.SPACE
    try:
        try:
            images._space_generate("x", 64, 64, tmp_path / "b.png", 1, [])
            raise AssertionError("no error")
        except images.ImageError:
            pass
    finally:
        images._tls.base = None
    assert not images._helper_free(images.SPACE)
    images._helper_bad.pop(images.SPACE, None)
