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


TANKER = {"avoid": "empty tanker riding high", "instead": "tanker riding deep and fully loaded, thin red hull band", "where": ["ship", "pier", "jetty"],
          "about": ["tanker"], "period": False, "hits": 14, "videos": 2}
LETTERS = {"avoid": "garbled numbers and letters", "instead": "plain unmarked surfaces", "where": ["sign", "street"], "about": [], "period": False, "hits": 30, "videos": 3}


def test_a_subjects_rule_stays_with_its_subject():
    """Owner, 2026-12-22: "quy tắc thế này hỏng hết các video" - what a video on oil taught is not for one on cables."""
    sb = {"learned": learn.clean([TANKER, LETTERS])}
    assert learn.fixes(sb, "a cable repair ship at a pier") == ""
    assert "riding deep" in learn.fixes(sb, "an empty tanker at the jetty")   # (the scene names it: that is when it is needed)
    assert learn.fixes(sb, "a city street with a shop sign") == "plain unmarked surfaces"
    assert "do not bring one in" in learn.director_note(sb["learned"])


def test_old_rules_are_sorted_once_and_kept(monkeypatch):
    old = [{k: v for k, v in r.items() if k != "about"} for r in (LETTERS, TANKER)]
    saved, asked = [], []
    monkeypatch.setattr(learn, "save", lambda ch, rules: saved.append(rules))
    monkeypatch.setattr(script, "image_rule_subjects", lambda rules: asked.append(rules) or [[], ["tanker"]])
    got = learn.scoped({"id": 1, "config": {}}, learn.clean(old), log=lambda m: None)
    assert {r["avoid"]: r["about"] for r in got} == {"garbled numbers and letters": [], "empty tanker riding high": ["tanker"]} and saved == [got]
    assert learn.scoped({"id": 1, "config": {}}, got) == got and len(asked) == 1
    monkeypatch.setattr(script, "image_rule_subjects", lambda rules: [])
    assert learn.scoped({"id": 1, "config": {}}, learn.clean(old), log=lambda m: None) == learn.clean(old)   # (no answer: as before)
