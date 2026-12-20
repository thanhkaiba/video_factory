"""#133, 2026-12-20: a map still drawn by older code is drawn again; one drawn before keys existed is kept."""
from app import jobs
from app.pipeline import motion


def test_a_still_from_older_code_is_set_aside(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "scene_files", lambda vid, i: (tmp_path / f"{i:03d}.wav", tmp_path / f"{i:03d}.png"))
    scenes = [{"graphic": {"kind": "map_route_full", "stops": [1]}}, {"graphic": {"kind": "bar"}}, {"narration": "x"}]
    for i in range(3):
        (tmp_path / f"{i:03d}.png").write_bytes(b"png")
    said = []
    assert jobs.stale_graphics(1, scenes, said.append) == []          # no keys yet: adopted, nothing redrawn
    assert (tmp_path / "000.gkey").exists() and (tmp_path / "001.gkey").exists() and not (tmp_path / "002.gkey").exists()
    monkeypatch.setattr(motion.still_rev, "v", "changed-code", raising=False)
    assert jobs.stale_graphics(1, scenes, said.append) == [0, 1]       # the drawing code changed
    assert not (tmp_path / "000.png").exists() and (tmp_path / "_stale_graphics" / "000.png").exists()
    assert (tmp_path / "002.png").exists()                              # a drawn picture is never touched


def test_the_animated_graphics_alone_draw_no_still_again():
    """2026-12-20: the host's board (CSS in motion.py) made all 132 of #133's stills "old"."""
    src = open(motion.__file__, encoding="utf-8").read()
    assert "HOST_ROOM" in src and "HOST_ROOM" not in __import__("inspect").getsource(motion.render_still_preview)
