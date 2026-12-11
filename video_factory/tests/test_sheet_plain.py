from app import jobs


def test_villager_sheet_drops_backdrop_words_and_place_rules():
    cfg = {"style_prompt": "2D cel shading, rice-field greens, simple watercolour backgrounds, softly blurred behind the people, expressive faces"}
    got_cfg, got_sb = jobs._sheet(cfg, {"learned": ["plank shutters"], "ref_style": "x", "title": "t"})
    assert got_cfg["style_prompt"] == "2D cel shading, expressive faces"
    assert got_sb["learned"] == [] and got_sb["ref_style"] == "" and got_sb["title"] == "t"
    assert cfg["style_prompt"].startswith("2D cel shading, rice")   # the channel's own settings untouched
