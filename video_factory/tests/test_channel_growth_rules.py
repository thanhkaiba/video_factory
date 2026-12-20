"""Owner 2026-12-20 after the YouTube research: no gore in the packaging, a different shape for each video."""
from app.pipeline import script


def test_titles_never_lean_on_gore():
    assert "gore" in script.title_brief({}) and "respect" in script.title_brief({})


def test_each_new_video_takes_the_shape_used_longest_ago(tmp_path, monkeypatch):
    monkeypatch.setattr(script, "_structures_file", lambda cid: tmp_path / f"{cid}.json")
    ch = {"id": 7, "config": {"vary_structure": True}}
    seen = []
    for _ in range(len(script.STRUCTURES) + 2):
        k = script.next_structure(ch)
        seen.append(k)
        script.used_structure(ch, k)
    n = len(script.STRUCTURES)
    assert len(set(seen[:n])) == n           # every shape once before any comes back
    assert seen[n:] == seen[:2]               # then the oldest first


def test_a_channel_that_does_not_ask_keeps_its_way():
    assert script.next_structure({"id": 7, "config": {}}) == ""


def test_a_short_cover_shows_the_scene_of_its_stretch_with_its_headline(tmp_path, monkeypatch):
    import json
    from PIL import Image
    from app import jobs

    proj = tmp_path / "p"
    (proj / "images").mkdir(parents=True)
    (proj / "scenes_at.json").write_text(json.dumps([[0, 10, 0], [10, 30, 0], [40, 5, 0]]))
    for i, c in enumerate(((200, 0, 0), (0, 200, 0), (0, 0, 200))):
        Image.new("RGB", (1920, 1080), c).save(proj / "images" / f"{i:03d}.png")
    monkeypatch.setattr(jobs, "project_dir", lambda vid: proj)
    monkeypatch.setattr(jobs.db, "get_video", lambda vid: {"channel_id": 1})
    monkeypatch.setattr(jobs.db, "get_channel", lambda cid: {"config": {"language": "en"}})
    got = {}
    monkeypatch.setattr(jobs.thumbnail, "compose", lambda base, out, lines, *a, **k: got.update(lines=lines, base=Image.open(base).copy()) or Image.new("RGB", (720, 1280)).save(out))
    assert jobs.short_cover(1, 5, 30, "Why did the tower clock run twelve minutes slow?", tmp_path / "c.jpg")
    assert 2 <= len(got["lines"]) <= 3
    assert got["base"].size == (720, 1280) and got["base"].getpixel((360, 900))[1] > 150   # the green scene (longest inside)


def test_a_japanese_headline_is_cut_into_lines_too(tmp_path, monkeypatch):
    import json
    from PIL import Image
    from app import jobs

    proj = tmp_path / "p"
    (proj / "images").mkdir(parents=True)
    (proj / "scenes_at.json").write_text(json.dumps([[0, 60, 0]]))
    Image.new("RGB", (1920, 1080)).save(proj / "images" / "000.png")
    monkeypatch.setattr(jobs, "project_dir", lambda vid: proj)
    monkeypatch.setattr(jobs.db, "get_video", lambda vid: {"channel_id": 1})
    monkeypatch.setattr(jobs.db, "get_channel", lambda cid: {"config": {"language": "ja"}})
    got = {}
    monkeypatch.setattr(jobs.thumbnail, "compose", lambda base, out, lines, *a, **k: got.update(lines=lines) or Image.new("RGB", (720, 1280)).save(out))
    head = "日本の石油備蓄248日分、それで足りるのか？"
    jobs.short_cover(1, 0, 30, head, tmp_path / "c.jpg")
    assert got["lines"] == ["日本の石油備蓄", "248日分、", "それで足りるのか？"]
    assert any("248" in ln for ln in got["lines"])   # a number is never cut


def test_japanese_lines_break_after_the_marks():
    from app import jobs
    assert jobs._cjk_lines("ホルムズ海峡、「11日後」に何が起きた？", 3) == ["ホルムズ海峡、", "「11日後」", "に何が起きた？"]


def test_a_video_queued_without_a_topic_takes_the_directors_next_proposal(monkeypatch):
    from app import jobs, topic_director
    monkeypatch.setattr(topic_director, "propose", lambda ch: {"assessment": "Hooks with a clock kept viewers.", "keep": ["Hilde's tea"], "change": ["not the church again"],
                                                               "proposals": [{"topic": "Die stumme Glocke", "title": "", "why": "made"},
                                                                             {"topic": "Landunter", "title": "", "why": "a storm tide is new"}]})
    saved = {}
    monkeypatch.setattr(jobs.db, "update_video", lambda vid, **kw: saved.update(kw))
    v = {"topic": "", "notes": ""}
    jobs._director_pick({"config": {"content_type": "story"}}, 1, v, ["Die stumme Glocke"], lambda m: None)
    assert v["topic"] == "Landunter" == saved["topic"]
    assert "a storm tide is new" in v["notes"] and "not the church again" in v["notes"]


def test_a_video_with_no_script_is_written_beside_the_line(monkeypatch):
    from app import jobs
    started, saved = [], {}
    monkeypatch.setattr(jobs.config, "rented", lambda: False)
    monkeypatch.setattr(jobs, "load_storyboard", lambda vid: None)
    monkeypatch.setattr(jobs.db, "get_channel", lambda cid: {"config": {"content_type": "story"}})
    monkeypatch.setattr(jobs.db, "get_video", lambda vid: {"status": "queued"})
    monkeypatch.setattr(jobs.db, "update_video", lambda vid, **kw: saved.update(kw))
    monkeypatch.setattr(jobs.db, "log", lambda *a, **k: None)
    monkeypatch.setattr(jobs.threading, "Thread", lambda target, args, **k: type("T", (), {"start": lambda self: started.append(args)})())
    monkeypatch.setattr(jobs, "_writers", set())
    assert jobs._to_writer({"id": 141, "channel_id": 63, "meta": {}})
    assert started == [(141, True)] and saved["status"] == "running" and 141 in jobs._writers
    monkeypatch.setattr(jobs, "load_storyboard", lambda vid: {"scenes": []})   # machine work: the line takes it
    assert not jobs._to_writer({"id": 137, "channel_id": 65, "meta": {}, "stage": "render"})
    assert jobs._to_writer({"id": 143, "channel_id": 63, "meta": {}, "stage": "script"})   # a script stopped half way: beside


def test_a_kept_render_is_stale_when_a_picture_is_newer(monkeypatch, tmp_path):
    import os
    from app import jobs
    (tmp_path / "images").mkdir()
    f = tmp_path / "final.mp4"; f.write_bytes(b"x")
    pic = tmp_path / "images" / "047.png"; pic.write_bytes(b"p")
    os.utime(pic, (f.stat().st_mtime - 100,) * 2)
    meta = {"rendered": {"at": f.stat().st_mtime, "key": jobs._render_key({})}}
    monkeypatch.setattr(jobs.db, "get_video", lambda vid: {"meta": meta})
    assert jobs._rendered(1, tmp_path)
    os.utime(pic, (f.stat().st_mtime + 100,) * 2)
    assert jobs._rendered(1, tmp_path) is None
