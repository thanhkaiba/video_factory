"""The Short maker (app/shortmaker.py): prompts say a person the same way in every clip, a clip's last frame feeds the next
one, the joined film is as long as its clips, and nothing is posted that was not joined from what is there now."""
import json
import subprocess
import wave

import pytest
from PIL import Image

from app import config, shortmaker as M

FF = config.find_tool("ffmpeg")


def _clip(**kw):
    return {"place": "yard", "people": ["Tí"], "continues": False, "first_frame": "Tí left", "beats": [{"until": 3, "what": "walks"}, {"until": 9, "what": "stops"}],
            "camera": "still", "sound": "cicadas.", "speaker": "", "line": "", "line_at": 0, "narration": "Trưa hè năm ấy.", "about": "Tí đi", **kw}


def _script(clips, **kw):
    return {"title": "Trốn ngủ trưa", "hook": "Bà dậy kìa", "description": "Chuyện nhỏ.", "tags": ["tuổi thơ"], "style": "warm drawing.",
            "people": [{"name": "Tí", "look": "a boy of 8, blue shirt"}, {"name": "Bà", "look": "an old woman, brown blouse"}],
            "places": [{"name": "yard", "look": "a brick yard at noon"}, {"name": "river", "look": "a green river"}], "clips": clips, **kw}


@pytest.fixture
def ch(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(M.db, "get_channel", lambda cid: {"id": cid, "name": "K", "config": {"language": "vi", "niche": "chuyện xưa"}})
    monkeypatch.setattr(M.cast, "load", lambda cid: [])
    M._busy.clear()
    return 7


def _made(cid, clips, talk=False, seconds=10):
    s = {"id": "20261222-150000", "at": 0, "idea": {"title": "x"}, "count": len(clips), "seconds": seconds, "voice": "talk" if talk else "narrator", "state": "making", "error": ""}
    return M.save(cid, {**s, **M.tidy(_script(clips), len(clips), seconds, {}, "talk" if talk else "narrator")})["id"]


def _video(f, color, seconds=2.0, sound=True, size="540x960"):
    a = ["-f", "lavfi", "-i", f"sine=440:duration={seconds}"] if sound else []
    subprocess.run([FF, "-y", "-v", "error", "-f", "lavfi", "-i", f"color={color}:s={size}:r=24:d={seconds}", *a, "-pix_fmt", "yuv420p", str(f)], check=True)
    return f


def test_a_script_is_made_sure_of():
    t = M.tidy(_script([_clip(continues=True), _clip(continues=True, people=["Tí", "Bà", "Ma"]), _clip(continues=True), _clip(continues=True),
                        _clip(continues=True, place="river"), _clip(place="nowhere", speaker="Tí", line="Chào")]), 6, 10, {"Tí": "the channel's own words"}, "narrator")
    assert [c["continues"] for c in t["clips"]] == [False, True, True, False, False, False]   # never the first, 3 in a row, never into another place
    assert t["clips"][1]["people"] == ["Tí", "Bà"] and t["clips"][5]["place"] == "river"
    assert t["clips"][5]["line"] == "" and t["clips"][0]["beats"][-1]["until"] == 10
    assert t["people"][0]["look"] == "the channel's own words"
    with pytest.raises(M.ShortError):
        M.tidy(_script([_clip()]), 6, 10, {}, "narrator")


def test_prompts_say_a_person_the_same_and_name_the_pictures(ch):
    sid = _made(ch, [_clip(), _clip(continues=True), _clip(place="river")])
    v = M.view(ch, sid)
    d = [json.loads(c["json"]) for c in v["clips"]]
    assert len({json.dumps(x["characters"]) for x in d}) == 1
    assert [a["file"] for a in v["clips"][0]["attach"]] == ["p1", "s1"]
    assert [a["file"] for a in v["clips"][1]["attach"]] == ["c1_last"]
    assert [a["file"] for a in v["clips"][2]["attach"]] == ["p1", "s2"]
    assert list(d[0]["action"]) == ["0-3s", "3-10s"] and "nobody speaks" in d[0]["sound"] and "dialogue" not in d[0]
    assert "blue shirt" in v["clips"][0]["words"] and "white background" in v["people"][0]["prompt"]
    M.edit(ch, sid, {"people": {"1": "a boy of 8, red shirt"}})
    assert all("red shirt" in c["json"] for c in M.view(ch, sid)["clips"])


def test_a_spoken_line_goes_into_the_prompt_with_its_numbers_as_words(ch):
    v = M.view(ch, _made(ch, [_clip(speaker="Tí", line="Có 3 con cá", line_at=2)], talk=True))
    said = json.loads(v["clips"][0]["json"])["dialogue"]
    assert said["speaker"] == "Tí" and "3" not in said["words"] and v["clips"][0]["line"] == "Có 3 con cá"


def test_a_clip_leaves_its_last_frame_and_a_replaced_one_is_told(ch, tmp_path):
    sid = _made(ch, [_clip(), _clip(continues=True)])
    two = tmp_path / "two.mp4"
    subprocess.run([FF, "-y", "-v", "error", "-f", "lavfi", "-i", "color=red:s=90x160:r=24:d=1.5", "-f", "lavfi", "-i", "color=blue:s=90x160:r=24:d=0.2",
                    "-filter_complex", "[0][1]concat=n=2:v=1:a=0", "-pix_fmt", "yuv420p", str(two)], check=True)
    M.add_clip(ch, sid, 1, two)
    r, g, b = Image.open(M.folder(ch, sid) / "c1_last.png").convert("RGB").getpixel((40, 80))
    assert b > 200 and r < 60
    v = M.add_clip(ch, sid, 2, _video(tmp_path / "b.mp4", "green"))
    assert v["clips"][1]["attach"][0]["ready"] and not v["clips"][1]["stale"]
    v = M.add_clip(ch, sid, 1, _video(tmp_path / "c.mp4", "white"))
    assert v["clips"][1]["stale"] and list((M.folder(ch, sid) / "_old").glob("c1_*.mp4"))
    bad = tmp_path / "x.mp4"
    bad.write_bytes(b"no video")
    with pytest.raises(M.ShortError):
        M.add_clip(ch, sid, 1, bad)


def _say(seconds):
    def synth(items, cfg, tick=None):
        for _, f in items:
            with wave.open(str(f), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000)
                w.writeframes(b"\x10\x20" * int(48000 * seconds))
    return synth


def test_the_film_is_joined_and_only_that_film_is_posted(ch, tmp_path, monkeypatch):
    from app import outro
    from app.pipeline import tts
    from app.proc import media_duration

    monkeypatch.setattr(outro, "append", lambda *a: False)
    monkeypatch.setattr(tts, "ensure_engine", lambda *a, **k: None)
    calls = []
    monkeypatch.setattr(tts, "synthesize", lambda items, cfg, tick=None: (calls.append(len(items)), _say(3.0)(items, cfg)))
    sid = _made(ch, [_clip(), _clip(continues=True, narration=""), _clip(place="river", narration="")])
    with pytest.raises(M.ShortError):
        M.start_make(ch, sid)
    M.add_clip(ch, sid, 1, _video(tmp_path / "a.mp4", "red"))
    M.add_clip(ch, sid, 2, _video(tmp_path / "b.mp4", "green", sound=False, size="960x540"))
    M.add_clip(ch, sid, 3, _video(tmp_path / "c.mp4", "blue"))
    f = M.make(ch, sid)
    assert abs(media_duration(f) - (3.5 + 1.95 + 2.0)) < 0.15   # the first clip waits for its line
    assert M.make(ch, sid) and calls == [1]                      # the same line is not read twice
    v = M.view(ch, sid)
    assert v["state"] == "ready" and not v["old_film"]
    M.edit(ch, sid, {"clips": {"1": {"narration": "Lời khác."}}})
    assert M.view(ch, sid)["old_film"]
    with pytest.raises(M.ShortError, match="Ghép lại"):
        M.start_publish(ch, sid, ["youtube"])


def test_each_place_is_posted_once(ch, monkeypatch):
    from app.pipeline import facebook, youtube

    sid = _made(ch, [_clip()])
    M._change(ch, sid, state="ready", hot_tags=["tuoitho"])
    (M.folder(ch, sid) / "short.mp4").write_bytes(b"x")
    ups = []
    monkeypatch.setattr(youtube, "upload", lambda cid, f, title, desc, tags, cfg, *a, **k: ups.append((title, desc, cfg["privacy"])) or "abc")

    def no(*a, **k):
        raise RuntimeError("held")

    monkeypatch.setattr(facebook, "upload_reel", no)
    s = M.publish(ch, sid, ["youtube", "facebook"])
    assert s["yt"]["id"] == "abc" and "Facebook: held" in s["error"] and ups[0][0].endswith("#shorts") and "#tuoitho" in ups[0][1] and ups[0][2] == "public"
    M.publish(ch, sid, ["youtube"])
    assert len(ups) == 1


def test_shorts_far_beyond_their_channel_come_first():
    class Yt:
        def __init__(self, got=None): self.got = got
        def list(self, **k): return self
        def execute(self): return self.got
        def search(self): return Yt({"items": [{"id": {"videoId": x}} for x in "abc"]})
        def videos(self):
            row = lambda i, c, n, d: {"id": i, "snippet": {"title": i, "channelId": c}, "statistics": {"viewCount": str(n)}, "contentDetails": {"duration": d}}
            return Yt({"items": [row("a", "big", 900000, "PT30S"), row("b", "small", 200000, "PT50S"), row("c", "small", 500000, "PT9M")]})
        def channels(self): return Yt({"items": [{"id": "big", "statistics": {"subscriberCount": "1000000"}}, {"id": "small", "statistics": {"subscriberCount": "2000"}}]})

    got = M.took_off(7, ["x"], "vi", yt=Yt())
    assert [x["title"] for x in got] == ["b", "a"] and got[0]["times"] == 100


def test_ideas_come_without_youtube_and_say_so(ch, monkeypatch):
    from app import llm

    def no(*a, **k):
        raise RuntimeError("chưa kết nối")

    monkeypatch.setattr(M, "took_off", no)
    monkeypatch.setattr(M.seo, "typed", lambda *a, **k: {"tuổi thơ": ["tuổi thơ dữ dội"]})
    monkeypatch.setattr(llm, "ask", lambda system, prompt, schema, **k: {"phrases": ["tuổi thơ"]} if schema is M.PHRASES else
                        {"ideas": [{"title": "Ý", "hook": "h", "story": "s", "twist": "t", "why": "w", "source": "https://made.up"}]})
    d = M.find(ch, "trốn ngủ trưa")
    assert d["ideas"][0]["source"] is None and "chưa kết nối" in d["notes"][0] and M.ideas_of(ch)["ideas"]


def test_the_api_keeps_to_its_own_files(ch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app import shorts_api

    app = FastAPI()
    app.include_router(shorts_api.router)
    c, sid = TestClient(app), _made(ch, [_clip()])
    base = f"/api/channels/{ch}/shorts"
    assert c.get(base).json()["shorts"][0]["id"] == sid
    assert c.get(f"{base}/{sid}/file/short.json").status_code == 404 and c.get(f"{base}/..%2f..%2fx/file/p1.png").status_code in (400, 404)
    assert c.post(f"{base}/{sid}/picture/p1", files={"file": ("a.png", b"zz")}).status_code == 400
    assert c.post(f"{base}/{sid}/make").status_code == 400
    assert c.post(f"{base}/{sid}/remove").json()["ok"] and not c.get(base).json()["shorts"]


def test_the_line_is_read_where_the_channel_reads_and_never_on_a_rented_machine(ch, tmp_path, monkeypatch):
    from app import peerjob
    from app.pipeline import tts

    seen = []
    monkeypatch.setattr(tts, "ensure_engine", lambda *a, **k: None)
    monkeypatch.setattr(tts, "synthesize", lambda items, cfg, tick=None: (seen.append((peerjob.target(), config.rented())), _say(1)(items, cfg)))
    s = {"clips": [{"narration": "Một câu."}]}
    try:
        for k, where in enumerate(({"voice": "peer"}, {"voice": "rent"}, {})):
            (tmp_path / str(k)).mkdir()
            M._read(s, {"language": "vi", "factory": "rent", "where": where, "where_peer": {"voice": "BOX"}}, tmp_path / str(k))
    finally:
        config.use_channel(None)
    assert seen == [("BOX", False), (None, False), (None, False)]


def test_each_kind_has_its_recipe_and_says_who_is_heard(ch):
    from app import shortkinds

    for k, d in shortkinds.KINDS.items():
        assert d["voice"] in ("narrator", "talk", "none") and d["idea"] and d["write"] and d["search"] and d["group"] and d["label"] and d["note"] and (d["own_style"] or d["style"]), k
        for w in ("sheet", "place"):
            assert "{look}" in shortkinds.of(k)[1][w]
    assert shortkinds.of("no such")[0] == "story"
    s = {"style": "macro", "kind": "tiny"}
    assert "figurine" in M.person_prompt(s, {"look": "a man."}) and "eye-level" not in M.place_prompt(s, {"look": "a cake"})
    t = M.tidy(_script([_clip(speaker="Tí", line="Chào", product=True)]), 1, 10, {}, "none")["clips"][0]
    assert not t["line"] and not t["narration"] and t["product"] is False


def test_a_product_keeps_its_photo_its_facts_and_its_link(ch, tmp_path, monkeypatch):
    import io

    from app import llm

    with pytest.raises(M.ShortError, match="tên sản phẩm"):
        M.create(ch, {"title": "Ý"}, kind="product")
    v = M.create(ch, {"title": "Ý"}, 2, 10, kind="product", product={"name": "Bàn chải", "facts": "cọ khe gạch", "link": "https://shop.example/x"})
    sid = v["id"]
    assert not v["busy"] and "ảnh sản phẩm" in v["error"]
    with pytest.raises(M.ShortError, match="ảnh sản phẩm"):
        M.write(ch, sid)
    b = io.BytesIO()
    Image.new("RGB", (40, 40), "red").save(b, "PNG")
    M.add_picture(ch, sid, "g1", b.getvalue())
    seen = {}

    def ask(system, prompt, schema, images=None, **k):
        seen.update(prompt=prompt, images=images)
        return _script([_clip(product=False), _clip(product=True)], product_look="a red brush.")

    monkeypatch.setattr(llm, "ask", ask)
    M.write(ch, sid)
    assert "cọ khe gạch" in seen["prompt"] and [p.name for p in seen["images"]] == ["g1.png"]
    v = M.view(ch, sid)
    one, two = (json.loads(c["json"]) for c in v["clips"])
    assert "product" not in one and "a red brush" in two["product"] and "label" in two["avoid"] and "logos" not in two["avoid"]
    assert v["clips"][1]["attach"][1]["file"] == "g1" and v["clips"][1]["attach"][1]["ready"]
    assert "https://shop.example/x" in M._words(v, "vi") and "hoa hồng" in M._words(v, "vi")
    M.edit(ch, sid, {"link": ""})
    assert M._words(M.load(ch, sid), "vi") == "Chuyện nhỏ."
    monkeypatch.setattr(llm, "ask", lambda *a, **k: _script([_clip(product=False)] * 2, product_look="x"))
    with pytest.raises(M.ShortError, match="quên"):
        M.write(ch, sid)
    with pytest.raises(M.ShortError):
        M.add_picture(ch, _made(ch, [_clip()]), "g1", b.getvalue())


def test_words_for_children_are_said_and_spelled_in_the_clip_and_posted_as_made_for_kids(ch, monkeypatch):
    from app.pipeline import youtube

    sid = _made(ch, [_clip(people=[], narration="", beats=[{"until": 3, "what": "a cow walks in, COW pops up"}, {"until": 10, "what": "a PIG"}], sound="a voice says cow")])
    M._change(ch, sid, kind="words", voice="none", state="ready", hot_tags=[])
    d = json.loads(M.view(ch, sid)["clips"][0]["json"])
    assert "nobody speaks" not in d["sound"] and "spelling" in d["avoid"] and "on-screen text" not in d["avoid"] and "characters" not in d
    (M.folder(ch, sid) / "short.mp4").write_bytes(b"x")
    seen = []
    monkeypatch.setattr(youtube, "upload", lambda cid, f, title, desc, tags, cfg, *a, **k: seen.append(cfg["made_for_kids"]) or "abc")
    M.publish(ch, sid, ["youtube"])
    M._change(ch, sid, kind="story", yt=None)
    M.publish(ch, sid, ["youtube"])
    assert seen == [True, False]
    t = M.tidy(_script([_clip(people=["Tí", "Bà", "Ba"])], people=[{"name": n, "look": n} for n in ("Tí", "Bà", "Ba")]), 1, 10, {}, "none", shots=True, cast_max=3)
    assert len(t["clips"][0]["people"]) == 3


def test_a_legend_is_told_in_quick_scenes_inside_one_clip(ch):
    five = [{"until": 2 * k, "what": f"scene {k}"} for k in range(1, 6)]
    t = M.tidy(_script([_clip(beats=five), _clip(beats=five, continues=True)]), 2, 10, {}, "narrator", shots=True)
    assert [len(c["beats"]) for c in t["clips"]] == [5, 5] and not any(c["continues"] for c in t["clips"])
    sid = _made(ch, [_clip()])
    M._change(ch, sid, kind="legend", **t)
    d = json.loads(M.view(ch, sid)["clips"][0]["json"])
    assert "5 quick scenes" in d["format"] and "cuts to another shot" not in d["avoid"] and list(d["action"])[-1] == "8-10s"
    assert "one continuous shot" in json.loads(M.clip_json({**M.load(ch, sid), "kind": "story"}, 1))["format"]


def test_a_downloaded_picture_has_the_name_the_prompt_calls_it_by(ch):
    """Flow finds an upload by its file's name; "image 1" alone, pasted, attaches nothing (the owner, 2026-12-22)."""
    sid = _made(ch, [_clip(people=["Tí", "Bà"]), _clip(continues=True)])
    s = M.load(ch, sid)
    assert [M.asset_name(s, f) for f in ("p1", "p2", "s1", "c1_last", "c2")] == ["ti", "ba", "yard", "doan1_cuoi", "doan2"]
    v = M.view(ch, sid)
    refs = [json.loads(c["json"])["reference_images"] for c in v["clips"]]
    assert list(refs[0]) == ["image 1 (start frame)"] and list(refs[1]) == ["image 1 (doan1_cuoi)"]
    assert all(f"Attached image {i} ({n})" in v["clips"][0]["opening"] for i, n in enumerate(("ti", "ba", "yard"), 1)) and not v["clips"][1]["opening"]
    twins = {**s, "people": [{"name": "Bà", "look": "a"}, {"name": "Bà", "look": "b"}]}
    assert len({M.asset_name(twins, f) for f in ("p1", "p2")}) == 2


def test_of_two_pictures_the_one_the_clips_need_is_taken_and_can_be_changed(ch, monkeypatch):
    import io
    import time

    from app import llm

    def png(c):
        b = io.BytesIO()
        Image.new("RGB", (30, 40), c).save(b, "PNG")
        return b.getvalue()

    seen = {}
    monkeypatch.setattr(llm, "ask", lambda system, prompt, schema, images=None, **k: seen.update(p=prompt, n=len(images)) or {"best": 2, "why": "Thấy rõ cánh cổng."})
    monkeypatch.setattr(llm, "use_channel", lambda c: None)
    sid = _made(ch, [_clip(beats=[{"until": 10, "what": "she pulls the gate shut"}])])
    d = M.folder(ch, sid)
    M.add_pictures(ch, sid, "s1", [png("red"), png("blue")])
    for _ in range(100):
        if not M._busy:
            break
        time.sleep(0.05)
    x = M.view(ch, sid)["places"][0]
    assert seen["n"] == 2 and "pulls the gate shut" in seen["p"] and x["why"] == "Thấy rõ cánh cổng." and [a["n"] for a in x["alts"]] == [1]
    assert Image.open(d / "s1.png").getpixel((5, 5)) == (0, 0, 255) and not list(d.glob("try_*"))
    M.swap(ch, sid, "s1", 1)
    assert Image.open(d / "s1.png").getpixel((5, 5)) == (255, 0, 0) and Image.open(d / "s1_alt1.png").getpixel((5, 5)) == (0, 0, 255)
    with pytest.raises(M.ShortError):
        M.swap(ch, sid, "s1", 3)
    M.add_pictures(ch, sid, "p1", [png("green")])
    assert (d / "p1.png").exists() and not M._busy

    def no(*a, **k):
        raise RuntimeError("AI bận")

    monkeypatch.setattr(llm, "ask", no)
    files = [d / "try_s1_1.png", d / "try_s1_2.png"]
    for f, c in zip(files, ("white", "black")):
        f.write_bytes(png(c))
    assert "chưa so được" in M.pick(ch, sid, "s1", files)["picks"]["s1"] and Image.open(d / "s1.png").getpixel((5, 5)) == (255, 255, 255)


def test_a_picture_left_in_flow_is_not_missing(ch):
    """The owner, 2026-12-22: made on Flow, downloaded, and put on Flow again? It stays there."""
    sid = _made(ch, [_clip()])
    v = M.edit(ch, sid, {"onflow": {"s1": True}})
    assert v["places"][0]["onflow"] and not v["people"][0]["onflow"] and [a["onflow"] for a in v["clips"][0]["attach"]] == [False, True]
    assert not M.edit(ch, sid, {"onflow": {"s1": False}})["places"][0]["onflow"]
    with pytest.raises(M.ShortError):
        M.edit(ch, sid, {"onflow": {"s9": True}})


def test_the_flow_button_opens_the_owners_project(ch):
    p = "https://flow.google.com/project/da5c1536-fbd0-4718-af09-fcdc9eb84b44"
    assert M.flow_link(ch) == M.FLOW and M.set_flow_link(ch, p + "?x=1") == p and M.flow_link(ch) == p
    with pytest.raises(M.ShortError):
        M.set_flow_link(ch, "https://example.com/project/1")
    assert M.set_flow_link(ch, "") == M.FLOW


def test_a_clip_starts_from_a_picture_with_everyone_in_it(ch):
    """From loose pictures Flow made up the opening: one woman in bed, the other popping out at 4 s (the owner, 2026-12-22)."""
    sid = _made(ch, [_clip(people=["Tí", "Bà"], first_frame="Tí lies left, Bà lies right"), _clip(people=[], first_frame="an empty yard")])
    s, (a, b) = M.load(ch, sid), M.view(ch, sid)["clips"]
    assert "Exactly 2 people in the picture: Tí and Bà" in a["opening"] and "Tí lies left, Bà lies right" in a["opening"]
    assert "Nobody in the picture" in b["opening"] and "start exactly from this picture" in a["json"]
    shots = next(k for k in M.shortkinds.KINDS if M.shortkinds.of(k)[1]["shots"])
    assert not M.opens({**s, "kind": shots}, 1) and "start frame" not in M.clip_json({**s, "kind": shots}, 1)
