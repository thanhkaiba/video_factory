"""Vietsub: subtitles already burned into the source picture (read by OCR, covered by the translation) and Douyin links."""
import shutil
import subprocess
import tempfile
from pathlib import Path

from app import config
from app.pipeline import vietsub

W, H = 768, 576


def _item(t, x0, x1, y0=513, y1=548, s=0.99):
    return {"t": t, "s": s, "x0": x0, "x1": x1, "y0": y0, "y1": y1}


def _frames(lines, every=0.25, watermark=True):
    """lines: [(start, end, text)] -> one OCR frame every `every` s, with a channel watermark in every frame."""
    out, t = [], 0.0
    end = max(b for _, b, _ in lines) + 1
    while t < end:
        items = [_item("爆爆和笨笨", 20, 160, 20, 50)] if watermark else []
        for a, b, text in lines:
            if a <= t < b:
                items.append(_item(text, 384 - 12 * len(text), 384 + 12 * len(text)))
        out.append({"time": round(t, 2), "items": items})
        t += every
    return out


LINES = [(1.0, 2.4, "怎么弄呀"), (7.5, 8.8, "大家好呀"), (9.3, 11.6, "我们的名字是笨笨和爆爆"), (14.6, 16.4, "我们以后会给大家")]


def test_band_is_the_changing_line_not_the_watermark():
    band = vietsub.find_band(_frames(LINES), W, H)
    assert band == (513, 548)


def test_no_band_without_subtitles():
    assert vietsub.find_band(_frames([(0, 5, "")], watermark=True), W, H) is None


def test_segments_follow_the_lines():
    fr = _frames(LINES)
    fr[30]["items"] = [i for i in fr[30]["items"] if i["y0"] < 500]   # the OCR missed one frame inside line 2 (7.5 s)
    fr.append({"time": 20.0, "items": [_item("福", 300, 330, s=0.7)]})  # a lone low-confidence blip
    segs = vietsub.hardsub_segments(sorted(fr, key=lambda f: f["time"]), (513, 548))
    assert [s["text"] for s in segs] == [x[2] for x in LINES]
    assert abs(segs[0]["start"] - 0.875) < 0.01 and abs(segs[0]["end"] - 2.375) < 0.01
    assert all(a["end"] <= b["start"] for a, b in zip(segs, segs[1:]))


def test_cover_box_and_times():
    segs = vietsub.hardsub_segments(_frames(LINES), (513, 548))
    x0, y0, x1, y1 = vietsub.cover_box(segs, (513, 548), W, H)
    assert x0 < 384 - 12 * 11 and x1 > 384 + 12 * 11 and y0 < 513 and 548 < y1 <= H
    # the blur shows while the source line or its translation shows; a translation held longer stretches it
    times = vietsub.cover_times(segs, [(segs[0]["start"], segs[0]["end"] + 1.0, "Làm sao đây")])
    assert times[0] == (segs[0]["start"], round(segs[0]["end"] + 1.0, 2))
    assert len(times) == 3   # lines 2 and 3 are 0.5 s apart: bridged, no flicker


def test_clear_time_skips_source_subtitles():
    segs = [{"start": 2.0, "end": 4.0}]
    assert vietsub.clear_time(segs, 3.0, 10.0) not in [x / 4 for x in range(8, 17)]
    assert vietsub.clear_time(segs, 6.0, 10.0) == 6.0


def test_link_in_a_share_sentence():
    s = "9.76 复制打开抖音，看看【爆爆和笨笨的作品】小猫咪要多七饭！ # 猫猫 https://v.douyin.com/3qO82u4jzWg/ 06/07 :1pm ATl:/ B@T.yT"
    assert vietsub.link_in(s) == "https://v.douyin.com/3qO82u4jzWg/"
    assert vietsub.link_in("https://www.bilibili.com/video/BV1x") == "https://www.bilibili.com/video/BV1x"
    assert vietsub.source_urls({"sources": s + "\nhttps://rutube.ru/video/abc/\n"}) == ["https://v.douyin.com/3qO82u4jzWg/", "https://rutube.ru/video/abc/"]


def test_douyin_links():
    assert vietsub.is_douyin("https://v.douyin.com/3qO82u4jzWg/") and vietsub.is_douyin("https://www.douyin.com/video/7696839468338236722")
    assert not vietsub.is_douyin("https://www.tiktok.com/@a/video/1")
    assert vietsub.douyin_id("https://www.douyin.com/video/7696839468338236722?x=1") == "7696839468338236722"
    assert vietsub.douyin_id("https://www.iesdouyin.com/share/video/7696839468338236722/") == "7696839468338236722"


def test_credit_keeps_chinese_names_readable():
    line = vietsub._credit_text("Nguồn: 爆爆和笨笨 (Douyin)")
    assert "{\\fn" in line and "爆爆和笨笨{\\fn}" in line and line.startswith("Nguồn: ")


def test_burn_with_cover():
    ff = config.find_tool("ffmpeg")
    d = Path(tempfile.mkdtemp())
    try:
        src = d / "src.mp4"
        subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:d=3", "-f", "lavfi", "-i", "sine=d=3",
                        "-c:v", "libx264", "-c:a", "aac", "-shortest", str(src)], check=True)
        proj = d / "p"
        proj.mkdir()
        segs = [{"start": 0.5, "end": 1.5, "text": "大家好呀", "x0": 335, "x1": 432}]
        cover = {"box": vietsub.cover_box(segs, (513, 548), W, H), "size": [W, H], "segments": segs}
        cfg = {"language": "vi", "format": "long", "sub_lang": "vi"}
        out, dur = vietsub.burn(proj, src, [(0.5, 1.5, "Chào mọi người")], cfg, "Nguồn: 爆爆和笨笨 (Douyin)", cover=cover)
        assert out.exists() and dur > 2.5
        ass = (proj / "subs.ass").read_text(encoding="utf-8")
        assert "\\an5\\pos(384," in ass
        w, h, _ = vietsub.probe(out)
        assert (w, h) == (W, H)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_band_is_the_subtitle_line_not_a_scrolling_page():
    """A screen recording scrolls a page of text at every height; the subtitle line sits low and centred in every
    frame, with a corner mark beside it (video #68, 2026-12-14: the whole picture was taken for the strip)."""
    W, H = 1280, 720
    frames = []
    for n in range(40):
        items = [{"t": f"字幕第{n}句话", "s": 0.99, "x0": 450, "x1": 830, "y0": 620, "y1": 665},
                 {"t": "千问AI生成", "s": 0.98, "x0": 1100, "x1": 1260, "y0": 625, "y1": 660}]
        if 10 <= n < 25:   # the page scrolls: different lines at every height, left-aligned
            items += [{"t": f"文档第{n + k}行内容", "s": 0.95, "x0": 40, "x1": 1000, "y0": 30 + 22 * k, "y1": 46 + 22 * k} for k in range(24)]
        frames.append({"time": n * 0.5, "items": items})
    assert vietsub.find_band(frames, W, H) == (620, 665)


def test_lines_are_the_centred_subtitle_not_the_page_beside_it():
    """The page a tutorial scrolls through sits at the subtitle's height too: only the centred line is read, and a
    line whose letters pop in (grow and shrink) stays one line (videos #64 and #68, 2026-12-14)."""
    frames = []
    for n in range(12):
        h = (40, 44, 46, 36)[n % 4]
        items = [{"t": "大家好呀" if n < 6 else "我们的名字", "s": 0.99, "x0": 420, "x1": 540, "y0": 666 - h // 2, "y1": 666 + h // 2},
                 {"t": f"文档第{n}行", "s": 0.97, "x0": 40, "x1": 300, "y0": 650, "y1": 668},
                 {"t": f"核心特征{n}", "s": 0.97, "x0": 30, "x1": 900, "y0": 690, "y1": 704},
                 {"t": "千问AI生成", "s": 0.98, "x0": 760, "x1": 940, "y0": 650, "y1": 682}]
        frames.append({"time": n * 0.25, "items": items})
    segs = vietsub.hardsub_segments(frames, (640, 700), cx=480)
    assert [s["text"] for s in segs] == ["大家好呀", "我们的名字"]


def test_each_line_gets_its_own_box_not_the_widest_one():
    """#70 (2026-12-14): one box for the whole video was as wide as a page line that flashed by; each line now has its
    own box, held over a short gap, and a solid plate also covers the translation laid on it."""
    segs = [{"start": 0.0, "end": 1.0, "text": "短", "x0": 300, "x1": 420, "y0": 900, "y1": 940},
            {"start": 1.5, "end": 2.0, "text": "一行很宽的网页文字", "x0": 0, "x1": 719, "y0": 905, "y1": 945},
            {"start": 5.0, "end": 6.0, "text": "又一句", "x0": 280, "x1": 440, "y0": 900, "y1": 940}]
    cover = {"segments": segs, "box": [0, 880, 720, 960], "size": [720, 1280], "band": [880, 960]}
    boxes = vietsub.line_boxes(cover)
    assert boxes[0][1] == 1.5            # held over the 0.5 s gap
    assert boxes[1][1] == 2.0            # not over the 3 s gap
    x0, y0, x1, y1 = boxes[0][2]
    assert 270 <= x0 and x1 <= 450 and y1 - y0 < 80   # the short line's own size, not the 720 px band
    wide = {**cover, "over": {"evs": [(0.0, 1.0, "một câu tiếng Việt dài hơn nhiều")], "size": 40.0, "cx": 360, "cy": 920}}
    wx0, _, wx1, _ = vietsub.line_boxes(wide)[0][2]
    assert wx1 - wx0 > x1 - x0           # the plate covers the translation too
    assert vietsub.sub_spot(cover)[1] == 920


def test_plate_and_line_come_and_go_together():
    from app.pipeline import vietsub

    segs = [{"start": 0.0, "end": 1.0, "text": "一", "x0": 100, "x1": 300, "y0": 800, "y1": 860},
            {"start": 1.5, "end": 2.0, "text": "二", "x0": 100, "x1": 300, "y0": 800, "y1": 860},
            {"start": 6.0, "end": 7.0, "text": "三", "x0": 100, "x1": 300, "y0": 800, "y1": 860}]
    lines = ["Một", "Câu này dài hơn nhiều so với chữ gốc rất ngắn kia", "Ba"]
    evs = vietsub.events(segs, lines)
    assert abs(evs[0][1] - 1.46) < 1e-6                 # short gap bridged: no empty plate between lines 1 and 2
    assert evs[1][1] > 2.5                              # line 2 read longer than its source showed
    cover = {"size": [720, 1280], "band": [790, 870], "box": [0, 790, 720, 870], "segments": segs,
             "over": {"evs": evs, "size": 40, "cx": 360, "cy": 830}}
    boxes = vietsub.line_boxes(cover)
    for (ea, eb, _), (ba, bb, _) in zip(evs, boxes):
        assert ba <= ea and bb >= eb - 1e-6             # the plate is up the whole time its line is


def test_an_unreadable_second_line_under_the_chinese_one_is_covered_too():
    from app.pipeline import vietsub

    zh = {"t": "滚", "s": 0.96, "x0": 617, "x1": 663, "y0": 600, "y1": 646}
    ko = {"x0": 520, "x1": 700, "y0": 652, "y1": 694}          # 빨리 꺼져: found, not read by the Chinese model
    sign = {"x0": 50, "x1": 200, "y0": 100, "y1": 140}         # far away: not part of the subtitle
    frames = [{"time": 19.5 + 0.25 * i, "items": [zh], "other": [ko, sign]} for i in range(4)]
    seg = vietsub.hardsub_segments(frames, (579, 659), cx=640)[0]
    assert seg["y1"] == 694 and seg["x0"] == 520 and seg["y0"] == 600   # the Korean line is inside the box
    lone = [{"time": 19.5 + 0.25 * i, "items": [zh], "other": [ko] if i == 0 else []} for i in range(8)]
    assert vietsub.hardsub_segments(lone, (579, 659), cx=640)[0]["y1"] == 646   # one passing blip is not


def test_a_second_line_read_on_the_strip_widens_the_box():
    from app.pipeline import vietsub

    seg = {"start": 19.3, "end": 20.4, "text": "滚", "x0": 617, "x1": 663, "y0": 600, "y1": 646}
    strip = [{"time": 19.85, "items": [{"t": "滚", "s": 0.9, "x0": 617, "x1": 663, "y0": 592, "y1": 654},
                                       {"t": "引叫对", "s": 0.65, "x0": 560, "x1": 720, "y0": 642, "y1": 696}], "other": []}]
    out = vietsub.widen([dict(seg)], strip)[0]
    assert out["y1"] == 696 and out["x0"] == 560 and out["y0"] == 600


def test_text_only_plate_is_the_size_of_the_translation_not_the_source_line():
    from app.pipeline import vietsub

    segs = [{"start": 0.0, "end": 2.0, "text": "这是一个很长很长的中文字幕行", "x0": 40, "x1": 680, "y0": 800, "y1": 860},
            {"start": 3.0, "end": 4.0, "text": "没有翻译", "x0": 300, "x1": 420, "y0": 800, "y1": 860}]
    evs = [(0.0, 2.0, "Ngắn")]
    cover = {"size": [720, 1280], "band": [790, 870], "box": [0, 790, 720, 870], "segments": segs,
             "over": {"evs": evs, "size": 40, "cx": 360, "cy": 830}, "only_text": True}
    boxes = vietsub.line_boxes(cover)
    assert len(boxes) == 1                                   # no plate where nothing is written
    x0, y0, x1, y1 = boxes[0][2]
    assert x1 - x0 < 200 and x0 > 200                        # about "Ngắn", not the 640 px source line


def test_under_mode_hangs_the_line_below_the_source_or_stands_it_above():
    from app.pipeline import subtitles, vietsub

    mid = {"size": [1280, 720], "box": [0, 560, 1280, 620], "segments": [{"start": 0, "end": 2, "x0": 540, "x1": 740, "y0": 560, "y1": 600}]}
    got = vietsub.under_spot(mid, 1280, 720, 1280, 720, 37)
    assert got == {"subtitle_pos": (640, 609), "subtitle_anchor": "top"}
    low = {"size": [1920, 1080], "box": [0, 930, 1920, 1070], "segments": [{"start": 0, "end": 2, "x0": 434, "x1": 1486, "y0": 936, "y1": 1058}]}
    got = vietsub.under_spot(low, 1920, 1080, 1920, 1080, 56)
    assert got["subtitle_anchor"] == "bottom" and got["subtitle_pos"][1] < 936
    out = __import__("pathlib").Path(__import__("tempfile").mkdtemp()) / "s.ass"
    subtitles.write_ass([(0.0, 1.0, "Xin chào")], out, {"subtitle_pos": (640, 609), "subtitle_anchor": "top", "subtitle_style": "page", "format": "long", "language": "vi"}, 1280, 720)
    assert "\\an8\\pos(640,609)" in out.read_text(encoding="utf-8")


def test_a_vertical_video_keeps_the_line_out_of_the_shorts_buttons():
    """Sử Vui #87: the line hung under the source's at 85% of the height, under YouTube's title and buttons on a phone."""
    from app.pipeline import vietsub

    cover = {"size": [720, 1280], "box": [60, 990, 660, 1070], "segments": [{"start": 0, "end": 2, "x0": 220, "x1": 500, "y0": 1000, "y1": 1060}]}
    got = vietsub.under_spot(cover, 720, 1280, 720, 1280, 41)
    assert got["subtitle_anchor"] == "bottom" and got["subtitle_pos"][1] < 1000
    high = {"size": [720, 1280], "box": [60, 700, 660, 760], "segments": [{"start": 0, "end": 2, "x0": 220, "x1": 500, "y0": 700, "y1": 750}]}
    assert vietsub.under_spot(high, 720, 1280, 720, 1280, 41)["subtitle_anchor"] == "top"   # room below, inside the safe part


def _marked(lines, mark="@昔年·AIGC CREATION", end=120.0):
    """Lines at y 460-500 with a maker's mark right under them in every frame, misread now and then (#143)."""
    out, t, k = [], 0.0, 0
    while t < end:
        read = {5: mark[:-3], 11: mark[3:], 17: "CREATION"}.get(k % 20, mark)
        items = [_item(read, 290 if read != "CREATION" else 390, 478, 502, 540)]
        for a, b, text in lines:
            if a <= t < b:
                items.append(_item(text, 384 - 12 * len(text), 384 + 12 * len(text), 460, 500))
        out.append({"time": round(t, 2), "items": items})
        t, k = t + 0.25, k + 1
    return out


SAID = [(4, 5.5, "師父我還是不明白"), (5.5, 7, "師父你還是不明白"), (20, 21.5, "你懂個卵"), (40, 42, "哪那麼多妖啊"), (60, 62, "把鏡子拿來"), (90, 92, "小狐狸")]


def test_a_mark_under_the_lines_is_not_the_subtitle():
    fr = _marked(SAID)
    marks = vietsub.standing_marks(fr)
    assert [m["t"] for m in marks] == ["@昔年·AIGC CREATION"]
    clean = vietsub.without_marks(fr, marks)
    assert vietsub.find_band(clean, W, H) == (460, 500)
    segs = vietsub.hardsub_segments(clean, (460, 500), cx=W / 2)
    assert "".join(s["text"] for s in segs).count("師父") >= 1 and [s["text"] for s in segs][-4:] == [x[2] for x in SAID][-4:]
    assert all("CREATION" not in s["text"] and s["y1"] <= 500 for s in segs)
    assert vietsub.unread_lines(clean, segs, W) == []


def test_lines_that_never_reached_the_subtitles_are_told():
    clean = vietsub.without_marks(_marked(SAID), vietsub.standing_marks(_marked(SAID)))
    segs = vietsub.hardsub_segments(clean, (460, 500), cx=W / 2)
    left = vietsub.unread_lines(clean, [s for s in segs if s["text"] != "把鏡子拿來"], W)
    assert [t for _, t in left] == ["把鏡子拿來"]


def test_ordinary_lines_are_no_mark():
    lines = [(k * 3.0, k * 3.0 + 2, f"{'甲乙丙丁戊己庚辛壬癸'[k % 10] * 3}{'子丑寅卯辰巳午未申酉戌亥'[k % 12] * 2}") for k in range(40)]
    assert [m["t"] for m in vietsub.standing_marks(_frames(lines))] == ["爆爆和笨笨"]
    assert vietsub.standing_marks(_frames(lines, watermark=False)) == []


def _s(a, b, t):
    return {"start": a, "end": b, "text": t}


def test_a_film_with_little_talk_keeps_its_own_subtitles():
    ocr = [_s(10.0, 10.8, "开门红"), _s(18.3, 20.1, "走前面还有好东西"), _s(66.0, 67.9, "这畜生祸害了那么多庄稼")]
    heard = [_s(9.9, 10.6, "开门红"), _s(19.0, 20.2, "前面还有好东西"), _s(20.2, 41.8, "云哥"), _s(59.5, 60.6, "这东西可不好惹"),
             _s(66.1, 67.6, "这出身祸害了那么多庄家"), _s(73.9, 148.1, "你带一头猪")]
    assert vietsub._span(heard) > 2 * vietsub._span(ocr) and not vietsub.prefer_speech(ocr, heard)   # (#130)
    assert [s["text"] for s in vietsub.with_heard(ocr, heard)] == ["开门红", "走前面还有好东西", "这东西可不好惹", "这畜生祸害了那么多庄稼"]


def test_a_spreadsheet_is_still_not_the_subtitles():
    sheet = [_s(k * 10.0, k * 10.0 + 0.6, f"销售额 {k}00 华东") for k in range(8)]
    heard = [_s(k * 6.0, k * 6.0 + 5, "我们先把几十个文件拖进来") for k in range(14)]
    assert vietsub.prefer_speech(sheet, heard)   # (#77)


def test_a_season_is_not_packaged_as_an_episode(monkeypatch):
    seen = []
    monkeypatch.setattr(vietsub.llm, "ask", lambda system, *a, **k: seen.append(system) or {})
    vietsub._write_meta(["a"], {"title": "山君·第一季"}, {"name": "x", "config": {"language": "vi", "sub_lang": "vi"}})
    assert "SEASON is not an episode" in seen[0] and "{name}" not in seen[0]


def test_a_name_that_wanders_is_not_part_of_a_line():
    """#145: the maker's name drifts over the picture and crosses the subtitles."""
    import random

    rnd, fr = random.Random(3), _frames([(k * 4.0, k * 4.0 + 3, f"{'甲乙丙丁戊己庚辛壬癸'[k % 10] * 3}{'子丑寅卯辰巳午未申酉戌亥'[k % 12] * 2}") for k in range(40)], watermark=False)
    for k, f in enumerate(fr):
        y = 531 if k % 9 == 0 else rnd.randrange(20, 500)
        f["items"].append(_item("剧说AIGC" if k % 7 else "剧说AIGG", 340, 420, y - 12, y + 12))
    m = vietsub.roaming_marks(fr, H)
    assert [x["t"] for x in m] == ["剧说AIGC"]
    segs = vietsub.hardsub_segments(vietsub.without_marks(fr, m), (513, 548), cx=W / 2)
    assert len(segs) == 40 and not any("AIG" in s["text"] for s in segs)
    assert vietsub.roaming_marks(_frames(LINES), H) == []


def test_a_line_that_came_back_empty_is_asked_again(monkeypatch):
    """#145: two lines stood on screen with no translation."""
    calls = []

    def ask(system, prompt, schema, **k):
        calls.append(prompt)
        if "left without" in prompt:
            return {"lines": [{"i": 1, "t": "Gối gỗ"}]}
        return {"lines": [{"i": 0, "t": "Chào"}, {"i": 1, "t": ""}, {"i": 2, "t": ""}]}

    monkeypatch.setattr(vietsub.llm, "ask", ask)
    segs = [{"start": k, "end": k + 1, "text": t} for k, t in enumerate(("你好", "老柏树根雕成木枕", "啊"))]
    assert vietsub.translate(segs, {}, "vi") == ["Chào", "Gối gỗ", ""] and len(calls) == 2 and "老柏树根雕成木枕" in calls[1]
