from app import jobs
from app.pipeline import sfx


def test_a_place_sound_nothing_fits_is_not_searched_again(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(sfx, "find", lambda cues, log=print, heard=None: calls.append(cues) or {})
    proj = tmp_path / "p"
    (proj / "sfx").mkdir(parents=True)
    assert jobs._ambience(proj, "wind in a tower", "ambience1", lambda m: None) is None
    assert jobs._ambience(proj, "wind in a tower", "ambience1", lambda m: None) is None
    assert len(calls) == 1
    jobs._ambience(proj, "rain on a roof", "ambience1", lambda m: None)   # other words: searched
    assert len(calls) == 2
