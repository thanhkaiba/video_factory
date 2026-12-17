"""Reference pictures drawn on Google Flow by the Playwright tool, no Claude (owner, 2026-12-13)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from app import flowdraw, steps


class FlowDraw(unittest.TestCase):
    def test_a_drawing_without_a_reference_starts_from_the_style_picture(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            style = d / "style.png"
            Image.new("RGB", (600, 900), "white").save(style)
            seen = {}

            def run(args, **k):
                seen["args"] = args
                Image.new("RGB", (800, 800), "grey").save(args[args.index("--out") + 1])
                return mock.Mock(returncode=0, stdout="OK", stderr="")

            cfg = {"image_provider": "flow", "flow_url": "https://flow/x", "flow_style_person": str(style)}
            with mock.patch.object(flowdraw.subprocess, "run", run):
                flowdraw.draw(1, cfg, "an old man @Lâm", 1024, 1024, d / "head.tmp.png", None, person=True)
            self.assertEqual(Image.open(d / "head.tmp.png").size, (1024, 1024))
            words = seen["args"][4]
            self.assertTrue(words.startswith(flowdraw.NEW_IN_STYLE))
            self.assertNotIn("@", words)   # an @ would be read as a Flow chip
            self.assertTrue(Path(seen["args"][3]).name.startswith("head_"))   # the base, a copy under a name of its own

    def test_with_references_the_first_is_the_base(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            a, b = d / "front.png", d / "head.png"
            for f in (a, b):
                Image.new("RGB", (100, 100)).save(f)
            seen = {}

            def run(args, **k):
                seen["args"] = args
                Image.new("RGB", (832, 1216)).save(args[args.index("--out") + 1])
                return mock.Mock(returncode=0, stdout="OK", stderr="")

            with mock.patch.object(flowdraw.subprocess, "run", run):
                flowdraw.draw(1, {"image_provider": "flow", "flow_url": "u"}, "the left side", 832, 1216, d / "left.png", [a, b])
            self.assertEqual(seen["args"][4], "the left side")
            self.assertEqual(seen["args"].count("--ref"), 1)

    def test_a_place_over_its_3d_view_also_gets_the_channels_style_picture(self):
        """Tập 6's banyan, drawn over its grey 3D view with words alone, came out grey watercolour (2026-12-17)."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            box, style = d / "blockout.png", d / "style.png"
            for f in (box, style):
                Image.new("RGB", (100, 100)).save(f)
            seen = {}

            def run(args, **k):
                seen["args"] = args
                Image.new("RGB", (1216, 832)).save(args[args.index("--out") + 1])
                return mock.Mock(returncode=0, stdout="OK", stderr="")

            cfg = {"image_provider": "flow", "flow_url": "u", "flow_style_place": str(style)}
            with mock.patch.object(flowdraw.subprocess, "run", run):
                flowdraw.draw(1, cfg, "the banyan", 1216, 832, d / "plate.png", [box])
            self.assertEqual(seen["args"].count("--ref"), 1)
            self.assertIn("style sample only", seen["args"][4])

    def test_a_failed_run_raises(self):
        with tempfile.TemporaryDirectory() as d:
            style = Path(d) / "s.png"
            Image.new("RGB", (10, 10)).save(style)
            with mock.patch.object(flowdraw.subprocess, "run", return_value=mock.Mock(returncode=1, stdout="DỪNG: Flow báo giá ['20']", stderr="")):
                with self.assertRaises(flowdraw.FlowDrawError):
                    flowdraw.draw(1, {"image_provider": "flow", "flow_url": "u", "flow_style_place": str(style)}, "x", 10, 10, Path(d) / "o.png")

    def test_the_images_step_runs_here(self):
        self.assertEqual(steps.needs("images", {"image_provider": "flow"}, {})["kinds"], ["local"])

    def test_flow_settings_are_kept_when_a_channel_is_saved(self):
        from app import db
        for k in ("flow_url", "flow_tab", "flow_style_person", "flow_style_place"):
            self.assertIn(k, db.CHANNEL_DEFAULTS)


if __name__ == "__main__":
    unittest.main()


def test_one_master_picture_per_place_on_flow():
    """Owner 2026-12-17: three cameras of the banyan did not read as one place; a Flow channel draws one per place."""
    from app import sets
    sb = {"sets": {"places": [{"name": "banyan", "angles": [{"id": "a", "scenes": [1]}, {"id": "b", "scenes": [2, 3, 4]},
                                                             {"id": "c", "scenes": []}]}]}}
    assert sets.main_angle(sb, "banyan") == "b"
    assert sets.main_angle(sb, "nowhere") is None
    assert sets.one_view({"image_provider": "flow", "flow_url": "u"})
    assert not sets.one_view({"image_provider": "flow", "flow_url": "u", "one_view_per_place": False})
