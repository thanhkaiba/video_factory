"""The AI's CLI being updated on this machine is a passing failure: the video is run again, no setting is changed.
2026-12-10 17:34: an old copy refused the model mid-update, and the self-heal switched the channel's writer to Codex."""
import unittest

from app import selfheal


class CliMidUpdate(unittest.TestCase):
    def test_an_old_copy_refusing_the_model_is_transient(self):
        m = ("Claude Code lỗi: API Error: 400 Claude Code 2.1.204 does not support this model; version 2.1.280 or newer "
             "is required. Run 'claude update', or update the Claude desktop app, then try again.")
        self.assertTrue(selfheal.TRANSIENT.search(m))
        self.assertFalse(selfheal.ACCOUNT.search(m))

    def test_a_missing_program_is_transient(self):
        self.assertTrue(selfheal.TRANSIENT.search("'claude' is not recognized as an internal or external command"))

    def test_a_real_fault_is_not(self):
        self.assertFalse(selfheal.TRANSIENT.search("[Errno 2] No such file or directory: 'rig/011_pose.png'"))


if __name__ == "__main__":
    unittest.main()


def _heal(monkeypatch, tmp_path, status):
    """handle() on one incident whose AI says: run it again. Returns (told, incident, queued)."""
    inc = {"id": 1, "kind": "error", "message": "[WinError 5] Access is denied", "detail": "", "status": "new", "actions": [{"what": "seen", "video": 9}]}
    told, queued, vids = [], [], {"status": status, "id": 9, "channel_id": 1, "meta": {}}
    monkeypatch.setattr(selfheal, "_get", lambda i: inc)
    monkeypatch.setattr(selfheal, "_update", lambda i, **f: inc.update(f))
    monkeypatch.setattr(selfheal, "setting_options", lambda *a, **k: [])
    monkeypatch.setattr(selfheal, "_context", lambda v: (None, {}))
    monkeypatch.setattr(selfheal, "_ai_workaround", lambda *a, **k: {"action": "retry", "reason": "x", "code_bug": False})
    monkeypatch.setattr(selfheal.db, "get_video", lambda v: vids)
    monkeypatch.setattr(selfheal.db, "log", lambda *a: None)
    monkeypatch.setattr(selfheal.db, "notify", lambda v, k, t: told.append(t))
    from app import jobs

    monkeypatch.setattr(jobs, "enqueue", lambda v: queued.append(v))
    selfheal.handle(inc, 9)
    return told, inc, queued, vids


def test_a_video_run_again_is_not_told_as_unsolved_until_it_fails_again(monkeypatch, tmp_path):
    """2026-12-22: #145 was running again, and finished, while the bell said it could not be repaired."""
    told, inc, queued, _ = _heal(monkeypatch, tmp_path, "error")
    assert queued == [9] and not told and inc["status"] == "worked_around"
    selfheal.handle({**inc, "_repeat": True}, 9)
    assert queued == [9] and len(told) == 1 and inc["status"] == "open"


def test_a_stopped_video_stays_stopped_when_its_step_breaks_off(monkeypatch):
    import threading

    from app import jobs

    done = {}
    monkeypatch.setattr(jobs, "run_pipeline", lambda v: (_ for _ in ()).throw(PermissionError(5, "Access is denied")))
    monkeypatch.setattr(jobs.db, "update_video", lambda v, **k: done.update(k))
    monkeypatch.setattr(jobs.db, "log", lambda *a: done.setdefault("log", []).append(a[1]))
    monkeypatch.setattr(jobs.db, "notify", lambda *a: done.setdefault("told", []).append(a))
    monkeypatch.setattr(jobs.db, "get_video", lambda v: {"id": v, "meta": {}, "status": "running"})
    monkeypatch.setattr(jobs, "_record_cost", lambda *a: None)
    monkeypatch.setattr(jobs.gates, "clear", lambda v: None)
    jobs._cancel.add(987654)
    jobs._run_job(987654, {"title": "t", "topic": ""}, threading.Event())
    assert done["status"] == "cancelled" and "told" not in done and not any("LỖI" in x for x in done["log"]) and 987654 not in jobs._cancel
