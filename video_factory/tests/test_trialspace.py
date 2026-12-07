"""The free trial bench: Black Forest Labs' public demo Space for FLUX 3 Klein, drawn through the team's Hugging Face
tokens one after another (the owner, 2026-12-07: "cho option add HF token, không nên limit 4")."""
import re
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parent.parent / "app"


class TrialSpaceTest(unittest.TestCase):
    def setUp(self):
        from app import trialspace
        self.t = trialspace
        self.cfg = {"hf_token": "hf_main", "hf_trial_tokens": "hf_a\nhf_b , hf_c\n\nhf_a hf_d;hf_e\nhf_f\nhf_g"}
        self.p = mock.patch.object(trialspace.config, "get", side_effect=lambda k: self.cfg.get(k))
        self.p.start()
        self.addCleanup(self.p.stop)
        trialspace._spent.clear()

    def test_any_number_of_tokens_the_main_one_first_each_once(self):
        self.assertEqual(self.t.tokens(), ["hf_main", "hf_a", "hf_b", "hf_c", "hf_d", "hf_e", "hf_f", "hf_g"])

    def test_no_token_still_draws_anonymously(self):
        self.cfg = {}
        self.assertEqual(self.t.tokens(), [""])

    def test_a_spent_token_is_passed_over_for_the_next(self):
        used = []

        def draw(token, *a):
            used.append(token)
            if token in ("hf_main", "hf_a"):
                raise self.t.Spent("ZeroGPU quota exceeded")
            return b"png"

        with mock.patch.object(self.t, "_draw", side_effect=draw):
            self.assertEqual(self.t.generate("p", 64, 64), b"png")
            self.assertEqual(self.t.generate("p", 64, 64), b"png")
        self.assertEqual(used, ["hf_main", "hf_a", "hf_b", "hf_b"])   # the spent ones are not asked again today

    def test_all_spent_says_so_without_any_token_in_the_message(self):
        with mock.patch.object(self.t, "_draw", side_effect=self.t.Spent("quota")):
            with self.assertRaises(self.t.Spent) as e:
                self.t.generate("p", 64, 64)
        self.assertIn("8", str(e.exception))
        self.assertNotIn("hf_", str(e.exception))

    def test_the_tokens_are_secrets_and_stay_off_rented_machines(self):
        from app import handover, selfheal
        secrets = re.search(r"^SECRETS = \(.*?\)", (APP / "main.py").read_text(encoding="utf-8"), re.S | re.M).group(0)
        self.assertIn('"hf_trial_tokens"', secrets)
        self.assertNotIn("hf_trial_tokens", handover.GPU_KEYS)
        with mock.patch.object(selfheal.config, "get", side_effect=lambda k: self.cfg.get(k)):
            self.assertNotIn("hf_cccccccc", selfheal.redact("a log with hf_cccccccc in it".replace("hf_cccccccc", "hf_c" * 1)) + "")
            self.cfg["hf_trial_tokens"] = "hf_secret_one\nhf_secret_two"
            out = selfheal.redact("x hf_secret_one y hf_secret_two z")
        self.assertNotIn("hf_secret", out)

    def test_the_portal_has_a_box_for_them(self):
        hub = (APP.parent / "portal" / "hub.js").read_text(encoding="utf-8")
        self.assertRegex(hub, r'id: "hf_trial_tokens"[^}]*type: "area"')


if __name__ == "__main__":
    unittest.main()
