"""A place's background air is heard while the story stays at that place, and the main bed comes back when it leaves
(DE #141, 2026-12-21: gulls from a flood outdoors at 1:39 ran on to the end of the video, through classrooms)."""
from app import jobs


def sc(place, sound=""):
    return {"place": place, "place_sound": sound}


def test_a_place_bed_ends_when_the_story_leaves_the_place():
    scenes = [sc("kitchen"), sc("island", "gulls crying, wind"), sc("island"), sc("classroom"), sc("classroom"), sc("island")]
    assert jobs.ambience_spans(scenes) == [(0, 0, 1), (1, 1, 3), (0, 3, 6)]


def test_the_next_place_sound_takes_over():
    scenes = [sc("a"), sc("b", "rain"), sc("c", "market"), sc("c"), sc("d")]
    assert jobs.ambience_spans(scenes) == [(0, 0, 1), (1, 1, 2), (2, 2, 4), (0, 4, 5)]


def test_places_past_the_cap_keep_the_main_bed():
    scenes = [sc("start")] + [sc(f"p{i}", f"air {i}") for i in range(jobs.AMBIENCE_MARKS + 2)]
    spans = jobs.ambience_spans(scenes)
    assert max(k for k, _, _ in spans) == jobs.AMBIENCE_MARKS
    assert spans[-1] == (0, jobs.AMBIENCE_MARKS + 1, len(scenes))


def test_no_place_sound_is_one_main_bed():
    assert jobs.ambience_spans([sc("a"), sc("b"), sc("c")]) == [(0, 0, 3)]
