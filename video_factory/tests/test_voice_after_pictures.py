"""The owner, 2026-12-20: pictures and the thumbnail before the voices (ElevenLabs credits run out fast)."""
from app import jobs, steps


def test_the_switch_is_on_by_default_but_not_where_pictures_come_from_the_voices():
    assert jobs.voice_after_pictures({})
    assert not jobs.voice_after_pictures({"voice_after_pictures": False})
    assert not jobs.voice_after_pictures({"rig3d": True})
    assert not jobs.voice_after_pictures({"picture_source": "footage"})


def test_the_steps_list_the_voices_after_the_pictures():
    assert steps.ORDER.index("images") < steps.ORDER.index("voice") < steps.ORDER.index("clips")


def test_the_pipeline_reads_them_after_the_pictures_stop_and_the_thumbnail():
    src = open(jobs.__file__, encoding="utf-8").read()
    late = src.index("    if late:   # the pictures are there: the thumbnail, then the voices")
    assert src.index("_pictures_gate(vid, ch, sb, log, idle=_idle_work(vid, ch, sb, log, voices=not late))") < late
    block = src[late:src.index("_join_voices(vid)   # the clips, the hand-off", late)]
    assert block.index("_thumbnail(") < block.index('steps.before(vid, "voice"') < block.index("read_voices()")


def test_no_voice_is_read_while_the_owner_waits_before_the_pictures(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "scene_files", lambda vid, i: (tmp_path / f"{i}.wav", tmp_path / f"{i}.png"))
    read = []
    monkeypatch.setattr(jobs, "_voice_scenes", lambda *a, **k: read.append(1))
    monkeypatch.setattr(jobs.tts, "ensure_engine", lambda *a, **k: None)
    monkeypatch.setattr(jobs, "cast_voices", lambda *a, **k: None)
    monkeypatch.setattr(jobs, "save_storyboard", lambda *a, **k: None)
    import threading
    ch = {"config": {"sfx": False}}
    sb = {"scenes": [{"narration": "a"}, {"narration": "b"}]}
    jobs._idle_work(1, ch, sb, lambda m: None, sounds=False)(threading.Event())
    assert not read   # pictures still to draw
    for i in range(2):
        (tmp_path / f"{i}.png").write_bytes(b"x")
    jobs._idle_work(1, ch, sb, lambda m: None, sounds=False, voices=False)(threading.Event())
    assert not read   # the pictures' stop of a voices-later video
