"""Learned picture rules reject only period faults; ordinary furnishing is no fault (#141: 27 of 62 pictures)."""
from app import learn
from app.pipeline import script

SB = {"learned": [
    {"avoid": "extra small wall clocks", "instead": "plain walls", "where": ["wall"], "period": False, "hits": 97, "videos": 2},
    {"avoid": "pendulum wall clock", "instead": "bare lime-washed walls", "where": ["wall"], "period": True, "hits": 20, "videos": 2},
]}


def test_the_check_rejects_only_what_is_wrong_for_the_period():
    note = learn.check_note(SB, "a kitchen")
    assert "pendulum wall clock" in note and "extra small wall clocks" not in note
    assert learn.hard_avoids(SB, "the old pendulum wall clock stopped at ten") == []


def test_the_check_and_the_learner_are_told_furnishing_is_no_fault():
    import inspect

    src = inspect.getsource(script)
    assert "they forbid no furniture" in src and "ordinary furnishing of a lived-in place (a wall clock" in src


def test_a_rule_about_one_things_size_stays_with_that_thing():
    """JP #144 (2026-12-22): a street with sign panels got the gas flow controller's steel block in its foreground."""
    rule = {"avoid": "oversized multi-piped gas flow controller", "instead": "small palm-sized separate stainless block, one short pipe fitting each end",
            "where": ["flow", "controller", "gas", "panel", "box"]}
    sb = {"learned": [rule]}
    assert learn.fixes(sb, "Five office workers walk along a city pavement, shop fronts glowing with plain blank light panels") == ""
    assert "stainless block" in learn.fixes(sb, "An engineer holds a gas flow part over an open box on the bench")
