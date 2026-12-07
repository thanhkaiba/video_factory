"""The spoken 'Claude signed out' warning spammed the 4090 and the 5070 (the owner, 2026-12-07: "tắt chức năng thông
báo thôi"): off by default, only a setting turns it on."""
import unittest
from unittest import mock

from app import config, loginalarm


class LoginAlarmOffTest(unittest.TestCase):
    def test_off_by_default(self):
        self.assertFalse(config.DEFAULTS["login_alarm"])

    def test_nothing_is_said_while_it_is_off(self):
        vals = {"login_alarm": False}
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))), \
                mock.patch.object(loginalarm, "signed_in", return_value=False), mock.patch.object(loginalarm, "say") as say, \
                mock.patch("app.llm._exe", return_value="claude"):
            loginalarm._state["said"] = 0
            loginalarm._maybe_say()
            say.assert_not_called()
            vals["login_alarm"] = True
            loginalarm._maybe_say()
            say.assert_called_once()


if __name__ == "__main__":
    unittest.main()


class TrayToggleTest(unittest.TestCase):
    def test_the_tray_icon_has_the_switch(self):
        src = open(__file__.replace("tests\test_loginalarm_off.py", "app\windowless.py").replace("tests/test_loginalarm_off.py", "app/windowless.py"), encoding="utf-8").read()
        self.assertIn("Báo bằng tiếng khi Claude bị đăng xuất", src)
        self.assertIn('config.save_settings({"login_alarm": not config.get("login_alarm")})', src)
