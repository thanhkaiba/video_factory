"""A scene with no words (`silent`, owner 2026-12-13: the narrator told gestures the clip already acts): it lasts its
beat, nobody reads it, and the timeline gives it no line or subtitle. Run: python -m unittest tests.test_silent_scene"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="vf_silent_"))
os.environ.setdefault("VF_DATA_DIR", str(TMP))

from app import flow_pack, timeline as T  # noqa: E402


class SilentScene(unittest.TestCase):
    def test_beat_length(self):
        self.assertEqual(flow_pack.seconds_of({"narration": "Bà Sửu hít một hơi căng cả ngực áo.", "silent": True}, None), flow_pack.SILENT_S)
        self.assertEqual(flow_pack.seconds_of({"narration": "x", "silent": True, "silent_s": 3.2}, None), 3.2)
        self.assertGreater(flow_pack.seconds_of({"narration": "Bà Sửu hít một hơi căng cả ngực áo."}, None), 0)

    def test_silent_still_has_no_line(self):
        vid = 77
        p = Path(os.environ["VF_DATA_DIR"]) / "projects" / str(vid)
        p.mkdir(parents=True, exist_ok=True)
        (p / "storyboard.json").write_text(json.dumps({"scenes": [{"narration": "Cả sân im phắc.", "silent": True},
                                                                  {"narration": "Rồi tiếng vỗ tay vỡ ra."}]}), encoding="utf-8")
        fd = TMP / "flow"; fd.mkdir(exist_ok=True)
        (fd / "clips.json").write_text("[]", encoding="utf-8")
        (fd / "stills.json").write_text(json.dumps([
            {"still": "s001", "scene": 1, "seconds": 2.5, "wav": "", "text": "", "silent": True},
            {"still": "s002", "scene": 2, "seconds": 3.0, "wav": "", "text": "Rồi tiếng vỗ tay vỡ ra."}]), encoding="utf-8")
        tl = T.build(vid, fd)
        lines = {s["id"]: s["lines"] for s in tl["shots"]}
        self.assertEqual(lines["s001"], [])
        self.assertEqual(len(lines["s002"]), 1)


if __name__ == "__main__":
    unittest.main()
