"""The director's tests for each scene, written before anything is drawn (the owner, 2026-12-09: "Để tránh việc hiểu sai
ý đạo diễn khi dựng cảnh hay clip, đạo diễn nên viết tdd cho cảnh để Review check nhé").

The picture check judged a picture against the director's prose and read it its own way: a person on the wrong side,
a back where a face was meant, day light in a night scene came back "passed". Here the director first writes, for every
scene, a few facts a reviewer can check by eye - who is in the frame and on which side, which way they face, what the
hands hold, the light, the framing, and for a clip what moves and what must stay still. The picture check and the clip
check then answer each test, passed or failed; a failed test the director marked as a must is a hard fault, and its
words go to the redraw.

    sc["tests"] = (at most 3: the scene's main point) [{"id": "t1", "what": <English, for the reviewer>, "vi": <Vietnamese, for the owner>,
                    "on": "image" | "clip", "must": bool}]
    sc["tests_for"] = the mark of the words they were written for (a re-staged scene gets new ones)
"""
from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor

from . import cast, llm, sets

BATCH = 12      # scenes per AI call
PARALLEL = 3

SCHEMA = {
    "type": "object",
    "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
        "scene": {"type": "integer"},
        "tests": {"type": "array", "items": {"type": "object", "properties": {
            "what": {"type": "string"}, "vi": {"type": "string"}, "on": {"type": "string", "enum": ["image", "clip"]},
            "must": {"type": "boolean"}}, "required": ["what", "vi", "on", "must"], "additionalProperties": False}}},
        "required": ["scene", "tests"], "additionalProperties": False}}},
    "required": ["scenes"],
    "additionalProperties": False,
}

SYSTEM = (
    "You are the film's director. Your painter and your animator draw each scene from your words, and a reviewer then "
    "checks what they made. The reviewer has misread your intent before: a person on the wrong side of the frame, a "
    "back where you meant a face, daylight in a night scene, a hand holding nothing, a lamp that should be lit - all "
    "passed. So before anything is drawn you write, for every scene, the TESTS its picture (and its clip, when the "
    "scene has one) must pass: like unit tests for a picture.\n"
    "Each test is ONE fact a reviewer can check by eye on the finished picture, in a few concrete words, with no "
    "taste in it: 'Cường is on the left half of the frame', 'Hạnh faces the camera; her face is visible', 'the "
    "receiver is in Hạnh's right hand, held to her ear', 'it is night: dark sky, the oil lamp is lit', 'a close shot: "
    "only the two hands and the phone fill the frame'. Write AT MOST 3 tests per scene, clip included - only the main "
    "point, what the scene MEANS: the people (who, which side, facing which way, from the blocking), the key action "
    "and what the hands hold, the key thing and its state (the pen pulled down, the door open), night or day. When a "
    "hand holds a part taken off a thing - a receiver off its telephone, a lid off its pot - the test says the thing "
    "is without it: 'the telephone's cradle is empty: its only receiver is in Cường's hand' (the painter copies the "
    "object's own picture, whole, and drew a second receiver on the cradle). One "
    "test is enough when one thing carries the scene. Never a test on a detail the words do not ask for, on hair, "
    "jewellery, a headscarf or a small clothing detail, or on style.\n"
    "`must` is true for a test that, failed, makes the picture tell another story or break the film's continuity "
    "(sides, who is there, the key action, night or day); false for a test that is good to have.\n"
    "When the scene has a clip, one of the (at most 3) tests may have `on` = 'clip': the main MOTION ('Hạnh lifts "
    "the receiver to her ear') or the thing that must stay still. Every other test has `on` = 'image'.\n"
    "`what` is in English for the reviewer; `vi` is the same test in short natural Vietnamese for the channel owner. "
    "Use the people's names exactly as given."
)


def mark(sc: dict) -> str:
    """The words the tests were written for: the drawn words, the blocking, the clip's motion."""
    key = "\n".join([sets.words(sc), sets.blocking_key(sc) or "", str(sc.get("clip") or ""), str(sc.get("video_prompt") or "")])
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def of(sc: dict, on: str = "image") -> list[dict]:
    """The scene's tests for its picture ('image') or its clip ('clip'), when they were written for what it is now."""
    if not sc.get("tests") or sc.get("tests_for") != mark(sc):
        return []
    return [t for t in sc["tests"] if isinstance(t, dict) and t.get("on", "image") == on and t.get("what")]


def write(ch: dict, sb: dict, todo: list[int], log=print) -> int:
    """Write the tests of scenes `todo` that have none for what they are now. Returns how many scenes got tests; a failed
    call leaves its scenes without (checked as before)."""
    scenes = sb.get("scenes") or []
    due = [i for i in todo if 0 <= i < len(scenes) and scenes[i].get("tests_for") != mark(scenes[i])]
    if not due:
        return 0
    looks = {c["name"]: c.get("look", "") for c in cast.load(ch["id"])}
    people = "; ".join(f"{n}: {(lk or '')[:140]}" for n, lk in looks.items() if lk)
    log(f"Đạo diễn viết bài kiểm tra cho {len(due)} cảnh (điều ảnh và clip phải đúng, để bước soát chấm từng điều)...")

    def row(i: int) -> str:
        sc = scenes[i]
        st = sc.get("staged") or {}
        bits = [f"[scene {i + 1}] narration: {sc.get('narration', '')}", f"  picture words: {sets.words(sc)}"]
        blocking = sets.blocking_words(sc, looks)
        if blocking:
            bits.append(f"  blocking (from the floor plan): {blocking}")
        if st.get("time"):
            bits.append(f"  time of day: {st['time']}")
        if sc.get("clip") and sc.get("video_prompt"):
            bits.append(f"  clip ({sc['clip']}): {sc['video_prompt']}")
        else:
            bits.append("  no clip: a still picture")
        return "\n".join(bits)

    def one(b: list[int]) -> dict:
        try:
            with llm.channel(ch.get("config")):
                out = llm.ask(SYSTEM, f"{sb.get('setting', '')}\nCharacters: {people}\n\nSCENES\n" + "\n".join(row(i) for i in b)
                              + f"\n\nReturn the tests of every one of these {len(b)} scenes, by their scene number.",
                              SCHEMA, max_tokens=16000)
            return {int(s.get("scene", 0)) - 1: s.get("tests") or [] for s in out.get("scenes") or [] if isinstance(s, dict)}
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001
            log(f"Chưa viết được bài kiểm tra cảnh {b[0] + 1}-{b[-1] + 1}: {str(e)[:120]}")
            return {}

    batches = [due[k:k + BATCH] for k in range(0, len(due), BATCH)]
    done = 0
    with ThreadPoolExecutor(max_workers=PARALLEL, thread_name_prefix="scenetests") as pool:
        for b, got in zip(batches, pool.map(one, batches)):
            for i in b:
                tests = []
                for t in got.get(i) or []:
                    what = " ".join(str(t.get("what") or "").split())
                    if not what:
                        continue
                    tests.append({"id": f"t{len(tests) + 1}", "what": what[:240], "vi": " ".join(str(t.get("vi") or "").split())[:240],
                                  "on": "clip" if t.get("on") == "clip" and scenes[i].get("clip") else "image", "must": bool(t.get("must"))})
                if tests:
                    scenes[i]["tests"] = tests[:3]   # the owner, 2026-12-09: "chỉ check ý chính thôi, tối đa 3"
                    scenes[i]["tests_for"] = mark(scenes[i])
                    done += 1
    log(f"Đạo diễn viết xong bài kiểm tra cho {done}/{len(due)} cảnh.")
    return done


def ask_words(tests: list[dict]) -> str:
    """The tests as the checker is told them."""
    return "\n".join(f"- {t['id']}{' (must)' if t.get('must') else ''}: {t['what']}" for t in tests)


RESULT = {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "string"}, "passed": {"type": "boolean"}, "seen": {"type": "string"}},
    "required": ["id", "passed", "seen"], "additionalProperties": False}}


def failed(tests: list[dict], answers) -> tuple[list[dict], list[dict]]:
    """(must tests failed, other tests failed) from the checker's answers; a test it did not answer is not failed."""
    by = {str(a.get("id")): a for a in answers or [] if isinstance(a, dict)}
    must, soft = [], []
    for t in tests:
        a = by.get(t["id"])
        if a is not None and a.get("passed") is False:
            (must if t.get("must") else soft).append({**t, "seen": str(a.get("seen") or "")[:200]})
    return must, soft


def fault_words(bad: list[dict]) -> str:
    """Failed tests as a redraw instruction."""
    return "; ".join(f"{t['what']} (seen: {t['seen']})" if t.get("seen") else t["what"] for t in bad)


# --- the reference pictures: the characters, the places and the main objects (the owner, 2026-12-09: "Đạo diễn viết
# tdd cho cả cảnh, clip, nhân vật, vật ... agent review ảnh hay clip thì review theo checklist và theo danh sách của
# đạo diễn"). Every scene copies these pictures, so a thing missed here is missed in every scene.
SET_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
        "key": {"type": "string"},
        "tests": {"type": "array", "items": {"type": "object", "properties": {
            "what": {"type": "string"}, "vi": {"type": "string"}, "must": {"type": "boolean"}},
            "required": ["what", "vi", "must"], "additionalProperties": False}}},
        "required": ["key", "tests"], "additionalProperties": False}}},
    "required": ["items"],
    "additionalProperties": False,
}

SET_SYSTEM = (
    "You are the film's director. Before the painter draws the reference pictures every scene will copy - each "
    "character's sheet, each place seen from one camera, each main object - you write the TESTS each picture must "
    "pass, so the reviewer checks your intent and not their reading of it. AT MOST 3 tests per picture, only the main "
    "point, each ONE fact checkable by eye in a few concrete words. A character: what makes them THEM in every scene - "
    "build and height, age, the clothes and their colours, a headwear the look gives them ('a tall burly man in a white "
    "short-sleeved shirt', 'grey bristly hair, about fifty'); not the face's fine detail nor small jewellery. A place: "
    "what stands where, seen from this camera, and that it is empty of people ('the thatched tea stall fills the left "
    "half', 'the earth road runs to the right edge', 'no person anywhere'). An object: the thing itself, whole, alone, "
    "of the right kind and era ('one black rotary desk telephone with its receiver on the cradle'). `must` is true when "
    "a picture failing it would put the wrong thing in every scene. `what` in English for the reviewer, `vi` the same in "
    "short natural Vietnamese for the channel owner."
)


def _hash(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def for_set(sb: dict, key: str, text: str) -> list[dict]:
    """The tests of a reference picture ("cast:<name>", "place:<name>|<angle>", "object:<name>") while it is to look as
    `text` says."""
    got = (sb.get("set_tests") or {}).get(key) or {}
    return got.get("tests") or [] if got.get("for") == _hash(text) else []


def write_sets(ch: dict, sb: dict, items: list[tuple[str, str]], log=print) -> int:
    """Tests for the reference pictures `items` [(key, what it must look like)] that have none for that look yet."""
    have = sb.setdefault("set_tests", {})
    due = [(k, t) for k, t in items if (have.get(k) or {}).get("for") != _hash(t)]
    if not due:
        return 0
    log(f"Đạo diễn viết bài kiểm tra cho {len(due)} ảnh mẫu (nhân vật, địa điểm, đồ vật)...")

    def one(b: list[tuple[str, str]]) -> dict:
        try:
            with llm.channel(ch.get("config")):
                out = llm.ask(SET_SYSTEM, f"{sb.get('setting', '')}\n\nPICTURES\n" + "\n".join(f"[{k}] {t}" for k, t in b)
                              + f"\n\nReturn the tests of every one of these {len(b)} pictures, by their key exactly as written in [].",
                              SET_SCHEMA, max_tokens=12000)
            return {str(x.get("key")): x.get("tests") or [] for x in out.get("items") or [] if isinstance(x, dict)}
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - checked as before without them
            log(f"Chưa viết được bài kiểm tra ảnh mẫu: {str(e)[:120]}")
            return {}

    batches = [due[k:k + 15] for k in range(0, len(due), 15)]
    done = 0
    with ThreadPoolExecutor(max_workers=PARALLEL, thread_name_prefix="settests") as pool:
        for b, got in zip(batches, pool.map(one, batches)):
            for k, t in b:
                tests = [{"id": f"t{n + 1}", "what": " ".join(str(x.get("what") or "").split())[:240],
                          "vi": " ".join(str(x.get("vi") or "").split())[:240], "on": "image", "must": bool(x.get("must"))}
                         for n, x in enumerate((got.get(k) or [])[:3]) if str(x.get("what") or "").strip()]
                if tests:
                    have[k] = {"for": _hash(t), "tests": tests}
                    done += 1
    return done
