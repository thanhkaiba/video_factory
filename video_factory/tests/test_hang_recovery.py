"""An app that answers nobody is found and brought back (app/guard.py, app/hangwatch.py), nvidia-smi can no longer hold
the app's request threads (app/smi.py), and the update's own pause is not kept over the restart (jobs.hold)."""
import json
import subprocess
import sys
import textwrap
import time

from app import guard, hangwatch, jobs, smi


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def test_a_hung_app_is_stopped_and_started_again(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "_log_dir", lambda: tmp_path)
    c, calls = Clock(), []
    answers = iter([True, True] + [False] * 20)
    why = guard.watch(42, 9999, ask=lambda port: next(answers), running=lambda pid: not any(x[0] == "kill" for x in calls),
                      kill=lambda pid: calls.append(("kill", pid)), start=lambda cmd, cwd: calls.append(("start", cmd)),
                      sleep=c.sleep, clock=c, cmd=["app"], cwd=".")
    assert why == "restarted"
    assert calls == [("kill", 42), ("start", ["app"])]
    assert c() - 1000 >= guard.HANG_S   # not before three minutes without an answer
    assert "tắt app và mở lại" in (tmp_path / "guard.log").read_text(encoding="utf-8")
    assert guard.restarts_left(c()) == guard.MAX_RESTARTS - 1


def test_an_app_stuck_while_starting_is_brought_back_too(tmp_path, monkeypatch):
    # the first trial on the real app froze it before its first answer: the keeper waited for it forever
    monkeypatch.setattr(guard, "_log_dir", lambda: tmp_path)
    c, calls = Clock(), []
    answers = iter([False] * 100)
    why = guard.watch(7, 1, ask=lambda p: next(answers), running=lambda pid: not calls, kill=lambda pid: calls.append(pid),
                      start=lambda *a: None, sleep=c.sleep, clock=c)
    assert why == "restarted" and calls == [7]
    assert guard.FIRST_S <= c() - 1000 < guard.FIRST_S + 2 * guard.PERIOD


def test_a_slow_first_start_is_not_a_hang(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "_log_dir", lambda: tmp_path)
    c, n = Clock(), {"k": 0}
    answers = iter([False] * 20 + [True])   # 400 s: under FIRST_S

    def running(pid):
        n["k"] += 1
        return n["k"] <= 21   # the app goes after it finally answered once

    why = guard.watch(1, 1, ask=lambda p: next(answers), running=running, kill=lambda pid: 1 / 0, start=lambda *a: 1 / 0,
                      sleep=c.sleep, clock=c)
    assert why == "gone"


def test_a_short_silence_is_waited_out(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "_log_dir", lambda: tmp_path)
    c, n = Clock(), {"k": 0}
    answers = iter([True, False, False, False, True, True])   # 60 s without an answer: well under HANG_S

    def running(pid):
        n["k"] += 1
        return n["k"] <= 6

    assert guard.watch(1, 1, ask=lambda p: next(answers), running=running, kill=lambda pid: 1 / 0, start=lambda *a: 1 / 0,
                       sleep=c.sleep, clock=c) == "gone"
    assert "trả lời lại" in (tmp_path / "guard.log").read_text(encoding="utf-8")


def test_an_app_that_hangs_again_and_again_is_left_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(guard, "_log_dir", lambda: tmp_path)
    (tmp_path / "guard.json").write_text(json.dumps({"restarts": [990.0, 995.0, 999.0]}), encoding="utf-8")
    c = Clock()
    answers = iter([True] + [False] * 30)
    why = guard.watch(1, 1, ask=lambda p: next(answers), running=lambda pid: True, kill=lambda pid: 1 / 0,
                      start=lambda *a: 1 / 0, sleep=c.sleep, clock=c)
    assert why == "given_up"
    assert guard.restarts_left(c()) == 0


def test_the_keeper_really_stops_a_hung_process(tmp_path, monkeypatch):
    """A real process that answers /api/alive and then stops answering (its request handling stuck): the keeper stops
    it. (Started again: faked, the app is not started here.)"""
    import socket

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    flag = tmp_path / "stick"
    app = tmp_path / "fake_app.py"
    app.write_text(textwrap.dedent(f"""
        import http.server, pathlib, time
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if pathlib.Path(r"{flag}").exists():
                    time.sleep(3600)   # stuck, connection taken, never answered
                self.send_response(200); self.end_headers(); self.wfile.write(b"{{}}")
            def log_message(self, *a): pass
        http.server.HTTPServer(("127.0.0.1", {port}), H).serve_forever()
    """), encoding="utf-8")
    p = subprocess.Popen([sys.executable, str(app)])
    try:
        for _ in range(50):
            if guard.answers(port):
                break
            time.sleep(0.1)
        assert guard.answers(port)
        monkeypatch.setattr(guard, "_log_dir", lambda: tmp_path)
        monkeypatch.setattr(guard, "PERIOD", 0.2)
        monkeypatch.setattr(guard, "ASK_S", 1.0)
        monkeypatch.setattr(guard, "HANG_S", 2.0)
        started = []
        rounds = {"n": 0}

        def sleep(s):
            rounds["n"] += 1
            if rounds["n"] == 3:
                flag.write_text("x")
            time.sleep(s)

        why = guard.watch(p.pid, port, start=lambda cmd, cwd: started.append(cmd), sleep=sleep, cmd=["again"], cwd=".")
        assert why == "restarted" and started == [["again"]]
        assert p.wait(timeout=10) is not None
        assert not guard.alive(p.pid)
    finally:
        if p.poll() is None:
            p.kill()


def test_the_watch_inside_writes_the_threads_down_and_resets_the_tailnet(tmp_path, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(hangwatch, "_state", {"local_miss": 0, "net_miss": 0, "dumped": 0.0, "reshared": 0.0, "started": False})
    up = {"http://here": False, "https://net": True}
    monkeypatch.setattr(hangwatch, "_ok", lambda url: up[url])
    re = []
    assert hangwatch.check("http://here", "https://net", lambda: re.append(1), now=5000) == ""
    assert hangwatch.check("http://here", "https://net", lambda: re.append(1), now=5030) == "dumped"
    dumps = list((tmp_path / "logs").glob("hang-*.txt"))
    assert dumps and "MainThread" in dumps[0].read_text(encoding="utf-8")
    assert hangwatch.check("http://here", "https://net", lambda: re.append(1), now=5060) == ""   # once per 15 min
    up.update({"http://here": True, "https://net": False})
    assert hangwatch.check("http://here", "https://net", lambda: re.append(1), now=5090) == ""
    assert hangwatch.check("http://here", "https://net", lambda: re.append(1), now=5120) == "reshared"
    assert re == [1]


def test_a_stuck_nvidia_smi_never_holds_its_caller(monkeypatch):
    class Stuck:
        killed = False

        def __init__(self, *a, **k):
            pass

        def communicate(self, timeout=None):
            raise subprocess.TimeoutExpired("nvidia-smi", timeout)

        def kill(self):
            Stuck.killed = True

        def wait(self, timeout=None):   # what subprocess.run does after the kill, with no limit
            raise AssertionError("waited for a stuck nvidia-smi")

    monkeypatch.setattr(smi.shutil, "which", lambda name: "nvidia-smi")
    monkeypatch.setattr(smi.subprocess, "Popen", Stuck)
    monkeypatch.setattr(smi, "_quiet", {"until": 0.0})
    t0 = time.time()
    assert smi.query("temperature.gpu", timeout=1) is None
    assert Stuck.killed
    assert smi.query("temperature.gpu") is None   # resting: not asked again for a minute
    assert time.time() - t0 < 1


def test_one_nvidia_smi_at_a_time(monkeypatch):
    monkeypatch.setattr(smi.shutil, "which", lambda name: "nvidia-smi")
    monkeypatch.setattr(smi, "_quiet", {"until": 0.0})
    assert smi._one.acquire(blocking=False)
    try:
        assert smi.query("name") is None   # another is asking: no second one, no waiting
    finally:
        smi._one.release()


def test_the_updates_pause_is_not_kept_over_the_restart(tmp_path, monkeypatch):
    hold = tmp_path / "queue_hold.json"
    monkeypatch.setattr(jobs, "HOLD", hold)
    monkeypatch.setattr(jobs, "busy", lambda: [])
    saved = dict(jobs._pause)
    try:
        jobs.hold(f"{jobs.UPDATE_HOLD}: hàng đợi tự chạy tiếp sau khi bản mới khởi động.", keep=False)
        assert not hold.exists()
        jobs.hold("Bạn đã tạm dừng hàng đợi.")
        assert hold.exists()
        # a file left by a build before the fix: the queue goes on
        hold.write_text(json.dumps({"reason": f"{jobs.UPDATE_HOLD}: hàng đợi tự chạy tiếp sau khi bản mới khởi động."}, ensure_ascii=False), encoding="utf-8")
        jobs._pause.update(until=0.0, reason="")
        jobs._kept_hold()
        assert not hold.exists() and jobs._pause["until"] == 0.0
        hold.write_text(json.dumps({"reason": "Bạn đã tạm dừng hàng đợi."}, ensure_ascii=False), encoding="utf-8")
        jobs._kept_hold()
        assert jobs._pause["until"] > time.time()
    finally:
        jobs._pause.clear()
        jobs._pause.update(saved)


def test_the_peer_job_store_never_locks_itself_after_its_last_job(tmp_path, monkeypatch):
    # the 4090's hangs of 2026-12-10: a minute after the last job the loop called cleanup() holding the store's lock
    import threading

    from app import peerjob

    monkeypatch.setattr(peerjob, "root", lambda: tmp_path)
    monkeypatch.setattr(peerjob, "plan", lambda kind, spec: 1)
    s = peerjob.Store({"x": lambda spec, work, out, progress: {}})
    s.IDLE_WAIT = .1
    j = s.submit("x", {}, "who")
    time.sleep(.8)   # the job done, then several idle rounds (each one a cleanup)
    asked = threading.Thread(target=s.busy, daemon=True)
    asked.start()
    asked.join(3)
    assert not asked.is_alive(), "the store's lock is held forever"
    assert s.get(j["id"])["status"] == "done"
    s.submit("x", {}, "who")   # and it still takes jobs
