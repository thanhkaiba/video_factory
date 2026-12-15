"""Personal details on screen blurred out of the source (#77 removed by YouTube, 2026-12-15: a sample spreadsheet of
names and full mobile numbers in a screen recording)."""
import json

from app.pipeline import privacy


def test_what_counts_as_a_personal_detail():
    for t in ("13707121027", "137 0712 1027", "+84 912 345 678", "Tel: 010-12345678", "320106199001011234", "6222 0212 3456 7890 123",
              "尹倩主任|运营|银川|Tel:15286752598", "刘丽 产品部 北京市 电话175-0369-3425", "郑聪市场部手机15158656775(试用期）"):
        assert privacy.private(t) == "phone", t
    assert privacy.private("邮箱：邹@xx.com") == "email"
    for t in ("¥1,056.40", "100,000", "20260820", "197****2915", "销售周报_20260820.docx", "+@连接技能", "99.04%", "v1.2.3",
              "91888971842CE20C8F8", "数据周期2026-08-23-11-20", "jimeng-2026-05-09-8323-把三视图", "026-05-10-9430-0-"):
        assert privacy.private(t) == "", t


def _frame(t, rows):
    return {"time": t, "items": [{"t": txt, "s": 0.95, "x0": 900, "x1": 1000, "y0": y, "y1": y + 20} for txt, y in rows]}


def test_a_column_of_numbers_is_one_blur_held_between_reads():
    col = [("13707121027", 100), ("17558764862", 130), ("17707517821", 160)]
    frames = [_frame(0, [("Hello", 50)]), _frame(2, col), _frame(4, col), _frame(6, [("销售总表", 50)])]
    out = privacy.tracks(frames, 2.0, 1920, 1080, 10)
    assert len(out) == 1
    b = out[0]
    assert b["a"] < 2 and b["b"] > 4 and b["a"] > 0 and b["b"] < 6
    assert b["y"] < 100 and b["y"] + b["h"] > 180 and b["what"] == ["phone"]


def test_reuses_the_subtitles_full_ocr_pass(tmp_path, monkeypatch):
    src = tmp_path / "source.mp4"
    src.write_bytes(b"x")
    (tmp_path / "job_ocr.json").write_text(json.dumps({"mode": "ocr", "video": str(src), "every": 0.25}), encoding="utf-8")
    (tmp_path / "result_ocr.json").write_text(json.dumps({"frames": [_frame(1.0, [("a@b.com", 300)])]}), encoding="utf-8")
    monkeypatch.setattr("app.pipeline.vietsub.probe", lambda v: (1920, 1080, 10.0))
    blurred = []
    monkeypatch.setattr(privacy, "blur", lambda s, k, boxes: blurred.extend(boxes))
    monkeypatch.setattr(privacy, "scan", lambda *a, **k: (_ for _ in ()).throw(AssertionError("read again")))
    assert privacy.apply(tmp_path, src, log=lambda m: None) == 1
    assert blurred[0]["what"] == ["email"]
    assert privacy.apply(tmp_path, src, log=lambda m: None) == 0   # once per video
