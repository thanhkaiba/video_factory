"""Subtitles translated sentence by sentence (owner 2026-12-15, Sử Vui: piece-by-piece lines were choppy): a sentence
split over several source lines is written once, on its first line, and "+" on the others; it stays on screen and is
spoken through all of them."""
from app.pipeline import dub, vietsub

SEGS = [{"start": 0.0, "end": 1.0, "text": "曹操"}, {"start": 1.1, "end": 2.0, "text": "跟玩儿似的"},
        {"start": 2.2, "end": 3.0, "text": "拿下荆州"}, {"start": 5.0, "end": 6.0, "text": "然后"}]


def test_groups_and_events_span_the_joined_lines():
    lines = ["Tào Tháo chiếm Kinh Châu dễ như chơi", "+", "+", "Rồi sau đó"]
    assert vietsub.groups(lines) == [(0, 2), (3, 3)]
    evs = vietsub.events(SEGS, lines)
    assert len(evs) == 2 and evs[0][0] == 0.0 and evs[0][1] >= 3.0 and evs[0][1] < 5.0


def test_a_plus_with_nothing_before_it_is_noise():
    assert vietsub.tidy(["+", "Một câu", "", "+"]) == ["", "Một câu", "", ""]
    assert len(vietsub.events(SEGS, ["+", "", "", "Rồi"])) == 1


def test_the_voice_gets_the_whole_sentence_time():
    placed, over = dub.plan(SEGS, {0: 2.8, 3: 0.8}, 6.5)
    assert over == [] and [p[0] for p in placed] == [0, 3]
