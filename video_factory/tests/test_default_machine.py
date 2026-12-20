from app import config, steps


def test_a_channel_on_the_owners_machine_does_not_rent_for_its_other_steps(monkeypatch):
    """JP #138 (2026-12-20): pictures and render on the 4090, music left to the machine's choice on a PC that rents:
    a Vast 4090 was rented. The steps left open go to the channel's own machine."""
    monkeypatch.setattr(config, "load_settings", lambda: {"gpu_rent": True})
    cfg = {"where": {"image": "peer"}, "where_peer": {"image": "DESKTOP-P2R8703"}}
    for step in ("sound", "sfx", "images"):
        assert steps.default_machine(cfg, step) == "peer:DESKTOP-P2R8703"
    assert steps.default_machine({"render_peer": "BOX"}, "sound") == "peer:BOX"
    assert steps.default_machine({}, "sound") == "rent"   # a channel with no machine of its own: as before
    monkeypatch.setattr(config, "load_settings", lambda: {})
    assert steps.default_machine(cfg, "sound") == "local"
