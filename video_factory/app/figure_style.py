"""How a channel draws its people: the channel's `figure_style`.

The owner, 2026-12-19: a 30-40 minute story is 300-400 pictures, and every person in them is another chance for a
fault - a person twice, an extra hand, a face turned the wrong way, a wrong scale, a cast that changes from picture to
picture. Drawn more abstractly, as silhouettes or in a loose painted style, those faults mostly cannot happen. The
Polish night-shift mysteries (65) and the Romanian life stories (66) need it.

"" (as before) | "silhouette": people only as dark backlit silhouettes, from behind or at a distance | "painterly": a
loose oil/watercolour illustration, people at medium distance with soft simplified faces | "distant": the channel's
own photographic look, people at a medium distance or further, from behind or in profile, known by their clothes, most
pictures the objects and places the story turns on (the Romanian life-story channels all use photoreal pictures; a
face up close is where the model fails and where the cast stops looking the same - research, 2026-12-19).

The image model (FLUX.2 Klein) samples at CFG 1 and draws whatever the words name, so the words below only say what
IS in the picture ("seen only as a dark silhouette against the light"), never "no faces".
"""
from __future__ import annotations

STYLES = ("silhouette", "painterly", "distant")

# said once in every picture of the channel, right after its art style (a place alone too: the painted look is the
# picture's, not only its people's)
_LOOK = {
    "silhouette": "",
    "painterly": "loose painterly illustration in oil and watercolour, visible soft brushstrokes, simplified shapes",
    "distant": "",
}
# said in every picture that shows people, in place of jobs.BODY_WORDS (whose "a clear well-shaped face, two arms, two
# hands" asks for exactly the detail these styles leave out)
_PEOPLE = {
    "silhouette": ("every person seen only as a whole dark silhouette against a brighter background, backlit by a "
                   "window, a lamp, a doorway or the sky, or seen from behind or far away, the outline of the body, "
                   "the clothing and the hair clear and simple, a calm natural posture"),
    "painterly": ("every person painted whole at a medium distance or further, in a few loose brushstrokes, the face "
                  "soft and simplified, the posture of the whole body telling the mood, arms resting naturally"),
    "distant": ("every person seen whole at a medium distance or further, from behind, from the side or turned away, "
                "known by the clothing, the scarf or headwear and the hair, the posture of the whole body telling the "
                "mood, arms resting naturally"),
}
# how the writer and the director describe a person in `image_prompt` (script.py: the words in the brackets)
_WHO = {
    "silhouette": "build, height, posture, the outline of the clothing and the hair, where they stand against the light",
    "painterly": "age, gender, nationality, build, hair, clothing and its colours, posture",
    "distant": "age, gender, build, hair or headwear, clothing and its colours, posture, which way they face",
}
_RULE = {
    "silhouette": (
        "PEOPLE IN THIS CHANNEL'S PICTURES (this wins over every rule above about faces, expressions, hands and close "
        "shots): every person is drawn as a dark silhouette against the light, seen from behind, or small at a "
        "distance, so a face is never read. In `image_prompt` describe each person by what a silhouette shows: build "
        "and height, the posture and gesture of the whole body, the outline of the clothing and of the hair or "
        "headwear, where they stand in the frame and what light is behind them (a window, a lamp, a doorway, the "
        "sky). Never describe a facial expression, the eyes, a mouth or fingers: a feeling is carried by the posture "
        "(shoulders dropped, head bowed, a figure turned away), by the light and by the place. Shots: establishing, "
        "wide, medium from behind, over_shoulder from behind, object and place views; never a close view of a face "
        "or of hands - a moment that turns on a hand shows the object it touches instead."),
    "painterly": (
        "PEOPLE IN THIS CHANNEL'S PICTURES (this wins over every rule above about faces, expressions, hands and close "
        "shots): the pictures are loose painted illustrations (oil and watercolour) and people are seen at a medium "
        "distance or further, whole or from the knees up, their faces soft and simplified. In `image_prompt` describe "
        "each person by age, build, hair, clothing and its colours, posture, what they are doing and where they "
        "stand; a feeling is said through the posture and gesture of the whole body, at most one plain word for the "
        "mood of a face ('calm', 'tired'), never the eyes, a mouth or fingers in detail. Shots: establishing, wide, "
        "medium, over_shoulder, object and place views; never a close view of a face or of hands - a moment that "
        "turns on a hand shows the object it touches instead."),
    "distant": (
        "PEOPLE IN THIS CHANNEL'S PICTURES (this wins over every rule above about faces, expressions, hands and close "
        "shots): the pictures look like still frames of a film, and people are seen at a medium distance or further, "
        "from behind, from the side or turned away, so a face is never the subject of a picture. Each person is "
        "recognised by the same clothing, scarf or headwear and hair in every picture: say them each time. In "
        "`image_prompt` describe each person by age, build, hair or headwear, clothing and its colours, posture, "
        "which way they face, what they do and where they stand; a feeling is carried by the posture, the light and "
        "the place, never the eyes, a mouth or fingers in detail. Most pictures show the objects and places the "
        "story turns on (a suitcase, an envelope, a key, a gate, a kitchen table, a bus stop) with a person small or "
        "partly in frame. Shots: establishing, wide, medium from behind or in profile, over_shoulder, object and "
        "place views; never a close view of a face or of hands - a moment that turns on a hand shows the object it "
        "touches instead."),
}


def style(cfg: dict | None) -> str:
    """The channel's figure style, '' when it draws people as before (or the value is not one this code knows)."""
    s = str((cfg or {}).get("figure_style") or "").strip().lower()
    return s if s in STYLES else ""


def look(cfg: dict | None) -> str:
    return _LOOK.get(style(cfg), "")


def people(cfg: dict | None) -> str:
    return _PEOPLE.get(style(cfg), "")


def who(cfg: dict | None, default: str) -> str:
    """What the writer spells out for each person in a picture: `default` for a channel that draws people as before."""
    return _WHO.get(style(cfg), default)


def rule(cfg: dict | None) -> str:
    """The writer's and the director's rule for this channel's people ('' when it draws them as before)."""
    return _RULE.get(style(cfg), "")
