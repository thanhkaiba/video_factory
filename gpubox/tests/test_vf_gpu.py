"""vf-gpu without a GPU: fake engines, a fake ComfyUI, a fake provider API, a mocked R2."""
from __future__ import annotations

import subprocess
import hashlib
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from vf_gpu import engines as real
from vf_gpu.fake import fake_engines, mark_ready, tone
from vf_gpu.selfdestruct import Destroyer, IdleWatch, RunPodDestroyer, VastDestroyer, from_env
from vf_gpu.server import create_app
from vf_gpu.settings import Settings

TOKEN = "t" * 40
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class CountingDestroyer(Destroyer):
    name, ready = "test", True

    def __init__(self):
        self.calls = 0

    def destroy(self):
        self.calls += 1
        return True

    def describe(self):
        return "test pod"


def settings(tmp_path: Path, **kw) -> Settings:
    s = Settings(token=TOKEN, data_dir=tmp_path / "data", features={"tts", "sfx", "align"}, **kw)
    mark_ready(s)
    return s


@pytest.fixture
def box(tmp_path):
    clock, d = Clock(), CountingDestroyer()
    app = create_app(settings(tmp_path), fake_engines(), destroyer=d, clock=clock, start_threads=False)
    with TestClient(app) as c:
        c.clock, c.destroyer, c.app = clock, d, app
        yield c


def put_blob(c, data: bytes) -> str:
    sha = hashlib.sha256(data).hexdigest()
    r = c.put(f"/blobs/{sha}", content=data, headers=AUTH)
    assert r.status_code == 200, r.text
    return sha


def wait_job(c, jid: str, timeout: float = 10) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        j = c.get(f"/jobs/{jid}", headers=AUTH).json()
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


# ---------------------------------------------------------------- auth
def test_every_request_needs_the_token(box):
    assert box.get("/health").status_code == 401
    assert box.get("/health", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert box.get("/health", headers={"Authorization": TOKEN}).status_code == 401
    assert box.post("/tts", json={}).status_code == 401
    assert box.get("/comfy/system_stats").status_code == 401
    assert box.put("/blobs/" + "0" * 64, content=b"x").status_code == 401
    r = box.get("/health", headers=AUTH)
    assert r.status_code == 200 and r.json()["ready"] is True
    assert r.json()["features"] == ["align", "sfx", "tts"]


def test_settings_refuse_a_missing_or_short_token():
    with pytest.raises(SystemExit):
        Settings.from_env({})
    with pytest.raises(SystemExit):
        Settings.from_env({"VF_GPU_TOKEN": "short"})
    s = Settings.from_env({"VF_GPU_TOKEN": TOKEN, "VF_FEATURES": "images, tts", "VF_IDLE_MINUTES": "5"})
    assert s.features == {"images", "tts"} and s.idle_minutes == 5


# ---------------------------------------------------------------- idle self-destruct
def test_idle_timer_destroys_after_silence_and_only_authenticated_requests_count(box):
    watch = box.app.state.watch
    box.get("/health", headers=AUTH)
    box.clock.t += 19 * 60
    assert not watch.check() and box.destroyer.calls == 0
    box.get("/health", headers=AUTH)          # resets
    box.clock.t += 19 * 60
    assert not watch.check()
    for _ in range(5):                        # strangers knocking do not keep it alive
        box.get("/health")
    box.clock.t += 2 * 60
    assert watch.check() is True and box.destroyer.calls == 1
    assert watch.check() is True and box.destroyer.calls == 1   # asked once


def test_idle_timer_retries_when_the_provider_refuses():
    clock = Clock()

    class Refuses(CountingDestroyer):
        def destroy(self):
            self.calls += 1
            return self.calls >= 2

    d = Refuses()
    w = IdleWatch(20, d, clock=clock, log=lambda m: None)
    clock.t += 21 * 60
    assert w.check() is False and d.calls == 1
    clock.t += 30
    assert w.check() is False and d.calls == 1   # not hammered
    clock.t += 31
    assert w.check() is True and d.calls == 2


# ---------------------------------------------------------------- blobs and jobs
def test_blob_is_uploaded_once_and_checked(box):
    data = b"RIFF-voice-bytes"
    sha = hashlib.sha256(data).hexdigest()
    assert box.head(f"/blobs/{sha}", headers=AUTH).status_code == 404
    assert box.put(f"/blobs/{'a' * 64}", content=data, headers=AUTH).status_code == 400   # wrong hash
    assert box.put("/blobs/notahash", content=data, headers=AUTH).status_code == 400
    assert box.put(f"/blobs/{sha}", content=data, headers=AUTH).json() == {"sha": sha, "size": len(data), "had": False}
    assert box.head(f"/blobs/{sha}", headers=AUTH).status_code == 200
    assert box.put(f"/blobs/{sha}", content=data, headers=AUTH).json()["had"] is True


def test_tts_job_is_async_and_its_files_download(box, tmp_path):
    wav = tmp_path / "ref.wav"
    tone(wav)
    ref = put_blob(box, wav.read_bytes())
    spec = {"refs": {"me/calm": {"blob": ref, "ext": ".wav", "text": "hello"}},
            "items": [{"name": "0000.wav", "ref": "me/calm", "parts": ["one"]}, {"name": "0001.wav", "ref": "me/calm", "parts": ["two", "three"]}]}
    r = box.post("/tts", json=spec, headers=AUTH)
    assert r.status_code == 202 and r.json()["total"] == 2
    j = wait_job(box, r.json()["id"])
    assert j["status"] == "done" and j["done"] == 2 and j["files"] == ["0000.wav", "0001.wav"]
    f = box.get(f"/jobs/{j['id']}/files/0001.wav", headers=AUTH)
    assert f.status_code == 200 and f.content[:4] == b"RIFF"
    assert box.get(f"/jobs/{j['id']}/files/../spec.json", headers=AUTH).status_code == 404
    assert box.get(f"/jobs/{j['id']}/files/nothere.wav", headers=AUTH).status_code == 404
    assert box.delete(f"/jobs/{j['id']}", headers=AUTH).json() == {"ok": True}
    assert box.get(f"/jobs/{j['id']}", headers=AUTH).status_code == 404


def test_job_refused_when_a_file_was_not_uploaded_or_names_are_bad(box):
    spec = {"refs": {"me/calm": {"blob": "b" * 64, "text": "x"}}, "items": [{"name": "0.wav", "ref": "me/calm", "parts": ["x"]}]}
    r = box.post("/tts", json=spec, headers=AUTH)
    assert r.status_code == 400 and "not uploaded" in r.json()["error"]
    data = b"x" * 10
    sha = put_blob(box, data)
    bad = {"refs": {"me/calm": {"blob": sha}}, "items": [{"name": "../../etc/passwd", "ref": "me/calm", "parts": ["x"]}]}
    assert box.post("/tts", json=bad, headers=AUTH).status_code == 400
    assert box.post("/jobs/nothing", json={}, headers=AUTH).status_code == 404


def test_sfx_job_reports_each_sound(box, tmp_path):
    pic = put_blob(box, b"\x89PNG fake picture")
    spec = {"items": [{"key": "3", "prompt": "a door knock", "seconds": 1, "image": {"blob": pic, "ext": ".png"}},
                      {"key": "5", "prompt": "please fail", "seconds": 1}]}
    j = wait_job(box, box.post("/sfx", json=spec, headers=AUTH).json()["id"])
    assert j["status"] == "done"
    assert j["result"]["3"]["ok"] is True and "error" in j["result"]["5"]
    assert j["files"] == ["3.wav"]


def test_align_job(box, tmp_path):
    wav = tmp_path / "speech.wav"
    tone(wav, 1.0, 16000)
    sha = put_blob(box, wav.read_bytes())
    j = wait_job(box, box.post("/align", json={"audio": {"blob": sha, "ext": ".wav"}, "lang": "ru"}, headers=AUTH).json()["id"])
    assert j["status"] == "done" and j["done"] == 100
    assert j["result"]["language"] == "ru" and j["result"]["segments"][0]["end"] == 1.0


def test_a_failing_job_says_why_and_the_lane_goes_on(tmp_path):
    class Boom(real.TtsEngine):
        def __init__(self):
            pass

        def run(self, spec, ctx):
            raise RuntimeError("card fell over")

    eng = {**fake_engines(), "tts": Boom()}
    app = create_app(settings(tmp_path), eng, destroyer=CountingDestroyer(), start_threads=False)
    with TestClient(app) as c:
        sha = put_blob(c, b"voice")
        spec = {"refs": {"a/b": {"blob": sha}}, "items": [{"name": "0.wav", "ref": "a/b", "parts": ["x"]}]}
        j = wait_job(c, c.post("/tts", json=spec, headers=AUTH).json()["id"])
        assert j["status"] == "error" and "card fell over" in j["error"]
        wav = tmp_path / "s.wav"
        tone(wav, 0.2, 16000)
        a = put_blob(c, wav.read_bytes())
        assert wait_job(c, c.post("/align", json={"audio": {"blob": a}}, headers=AUTH).json()["id"])["status"] == "done"


def test_old_jobs_are_cleaned(box, tmp_path):
    wav = tmp_path / "s.wav"
    tone(wav, 0.2, 16000)
    a = put_blob(box, wav.read_bytes())
    j = wait_job(box, box.post("/align", json={"audio": {"blob": a}}, headers=AUTH).json()["id"])
    store = box.app.state.jobs
    assert store.cleanup(now=time.time() + 3600) == 0
    assert store.cleanup(now=time.time() + 7 * 3600) == 1
    assert box.get(f"/jobs/{j['id']}", headers=AUTH).status_code == 404


# ---------------------------------------------------------------- the real engine adapters, with stand-in workers
def test_real_tts_engine_builds_the_worker_job_the_app_builds(tmp_path):
    """TtsEngine runs voxcpm_worker.py with the same job format as app/pipeline/tts::_voxcpm_synth (paths made here)."""
    workers = tmp_path / "workers"
    workers.mkdir()
    (workers / "voxcpm_worker.py").write_text(
        "import json,sys,shutil\n"
        "job=json.load(open(sys.argv[1]))\n"
        "assert set(job)>={'model_dir','refs','items','cfg_value','steps'}\n"
        "for i,it in enumerate(job['items']):\n"
        "    ref=job['refs'][it['ref']]\n"
        "    shutil.copyfile(ref['wav'], it['out'])\n"
        "    print('DONE', i+1, flush=True)\n")
    s = settings(tmp_path, workers_dir=workers, voxcpm_python=sys.executable)
    app = create_app(s, real.real_engines(s), destroyer=CountingDestroyer(), start_threads=False)
    with TestClient(app) as c:
        wav = tmp_path / "ref.wav"
        tone(wav)
        sha = put_blob(c, wav.read_bytes())
        spec = {"refs": {"me/sad": {"blob": sha, "ext": ".wav", "text": "t"}}, "items": [{"name": f"{i:04d}.wav", "ref": "me/sad", "parts": ["x"]} for i in range(3)]}
        j = wait_job(c, c.post("/tts", json=spec, headers=AUTH).json()["id"])
        assert j["status"] == "done", j["error"]
        assert j["files"] == ["0000.wav", "0001.wav", "0002.wav"]
        assert c.get(f"/jobs/{j['id']}/files/0002.wav", headers=AUTH).content == wav.read_bytes()


def test_real_worker_failure_is_reported(tmp_path):
    workers = tmp_path / "workers"
    workers.mkdir()
    (workers / "vietsub_worker.py").write_text("import sys\nprint('CUDA out of memory', flush=True)\nsys.exit(3)\n")
    s = settings(tmp_path, workers_dir=workers, whisper_python=sys.executable)
    app = create_app(s, real.real_engines(s), destroyer=CountingDestroyer(), start_threads=False)
    with TestClient(app) as c:
        sha = put_blob(c, b"wav")
        j = wait_job(c, c.post("/align", json={"audio": {"blob": sha}}, headers=AUTH).json()["id"])
        assert j["status"] == "error" and "CUDA out of memory" in j["error"] and "exited with 3" in j["error"]


# ---------------------------------------------------------------- ComfyUI behind the token
def test_comfy_proxy_forwards_without_the_token(tmp_path):
    from fake_comfy import FakeComfy

    fc = FakeComfy()
    try:
        s = Settings(token=TOKEN, data_dir=tmp_path / "d", features={"images"}, comfy_url=fc.url)
        mark_ready(s)
        app = create_app(s, fake_engines(), destroyer=CountingDestroyer(), start_threads=False)
        with TestClient(app) as c:
            assert c.get("/health", headers=AUTH).json()["ready"] is True   # ComfyUI answers
            r = c.post("/comfy/prompt", json={"prompt": {"1": {"class_type": "SaveImage", "inputs": {}}}, "client_id": "x"}, headers=AUTH)
            assert r.status_code == 200
            pid = r.json()["prompt_id"]
            h = c.get(f"/comfy/history/{pid}", headers=AUTH).json()
            name = h[pid]["outputs"]["9"]["images"][0]["filename"]
            r = c.get("/comfy/view", params={"filename": name, "type": "output"}, headers=AUTH)
            assert r.content[:4] == b"\x89PNG" and r.headers["content-type"] == "image/png"
            r = c.post("/comfy/upload/image", files={"image": ("a.png", b"img", "application/octet-stream")}, data={"overwrite": "true"}, headers=AUTH)
            assert r.json()["name"] == "a.png"
            assert c.get("/comfy/object_info/UNETLoader", headers=AUTH).json()["UNETLoader"]["input"]
            assert c.get("/comfy/../../etc/passwd", headers=AUTH).status_code == 404
            assert c.get("/comfy/api/userdata", headers=AUTH).status_code == 404
        paths = [p for _, p, _ in fc.seen]
        assert "/prompt" in paths and "/view" in paths and "/upload/image" in paths
        assert all("authorization" not in {k.lower() for k in h} for _, _, h in fc.seen)
        assert fc.uploads == ["a.png"] and fc.prompts[0]["client_id"] == "x"
    finally:
        fc.close()


def test_not_ready_until_comfy_answers(tmp_path):
    s = Settings(token=TOKEN, data_dir=tmp_path / "d", features={"images"})
    mark_ready(s)
    app = create_app(s, fake_engines(), destroyer=CountingDestroyer(), comfy_transport=httpx.MockTransport(lambda r: httpx.Response(502)), start_threads=False)
    with TestClient(app) as c:
        h = c.get("/health", headers=AUTH).json()
        assert h["ready"] is False and h["comfy"] is False


# ---------------------------------------------------------------- provider APIs for the self-destruct
class Recorder:
    def __init__(self, code=200, body=b"{}"):
        self.calls = []
        rec = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _do(self):
                n = int(self.headers.get("Content-Length") or 0)
                rec.calls.append((self.command, self.path, self.headers.get("Authorization"), self.rfile.read(n) if n else b""))
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_DELETE = do_PUT = _do

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()


def test_runpod_self_destruct_calls_delete_with_the_pod_key():
    r = Recorder()
    try:
        d = from_env({"VF_PROVIDER": "runpod", "RUNPOD_POD_ID": "abc123", "RUNPOD_API_KEY": "podkey", "VF_RUNPOD_REST": r.url + "/v1"})
        assert isinstance(d, RunPodDestroyer) and d.ready
        assert d.destroy() is True
        assert r.calls[0][:3] == ("DELETE", "/v1/pods/abc123", "Bearer podkey")
    finally:
        r.close()


def test_runpod_falls_back_to_graphql():
    rest, gql = Recorder(code=403), Recorder(body=b'{"data": {"podTerminate": null}}')
    try:
        d = RunPodDestroyer("p9", "k", rest=rest.url + "/v1", graphql=gql.url + "/graphql")
        assert d.destroy() is True
        assert json.loads(gql.calls[0][3])["variables"] == {"id": "p9"}
    finally:
        rest.close()
        gql.close()


def test_vast_self_destruct_and_destroy_key_override():
    r = Recorder(body=b'{"success": true}')
    try:
        d = from_env({"CONTAINER_ID": "777", "CONTAINER_API_KEY": "ck", "VF_DESTROY_KEY": "override", "VF_VAST_API": r.url + "/api/v0"})
        assert isinstance(d, VastDestroyer) and d.destroy() is True
        assert r.calls[0][:3] == ("DELETE", "/api/v0/instances/777/", "Bearer override")
    finally:
        r.close()


def test_no_provider_means_it_says_it_cannot_self_destruct():
    d = from_env({})
    assert not d.ready and d.destroy() is False and "cannot" in d.describe()


def test_comfy_restart_kills_only_comfyui(tmp_path, monkeypatch):
    """POST /comfy/restart ends the ComfyUI process (boot.sh starts a fresh one); a machine without ComfyUI says so."""
    import vf_gpu.server as server

    seen = []
    monkeypatch.setattr(server.subprocess, "run", lambda cmd, **kw: seen.append(cmd) or subprocess.CompletedProcess(cmd, 0))
    s = Settings(token=TOKEN, data_dir=tmp_path / "d", features={"images"})
    mark_ready(s)
    with TestClient(create_app(s, fake_engines(), destroyer=CountingDestroyer(), start_threads=False)) as c:
        assert c.post("/comfy/restart", headers=AUTH).json() == {"ok": True}
        assert c.post("/comfy/restart").status_code == 401
    assert seen == [["pkill", "-f", "main.py --listen 127.0.0.1 --port 8188"]]
    with TestClient(create_app(settings(tmp_path / "x"), fake_engines(), destroyer=CountingDestroyer(), start_threads=False)) as c:
        assert c.post("/comfy/restart", headers=AUTH).status_code == 404
