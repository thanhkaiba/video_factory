"""The safety net: every result copied to R2 (vf-work) under the key the app computes, and a pod that never deletes
itself while work is under way or results are not yet copied, but always does after its hard cap.

R2 is moto's S3 (no network); ComfyUI is the fake one over real HTTP."""
from __future__ import annotations

import json
import time

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from fake_comfy import FakeComfy
from test_vf_gpu import AUTH, Clock, CountingDestroyer, put_blob, settings, wait_job
from vf_gpu.backup import Backup, ComfyWatch, prompt_key, work_client
from vf_gpu.fake import fake_engines
from vf_gpu.selfdestruct import IdleWatch
from vf_gpu.server import create_app

ENV = {"VF_WORK_ENDPOINT": "https://acct.r2.cloudflarestorage.com", "VF_WORK_KEY_ID": "k", "VF_WORK_SECRET": "s", "VF_WORK_BUCKET": "vf-work"}


@pytest.fixture
def s3():
    with mock_aws():
        c = boto3.client("s3", region_name="us-east-1")
        c.create_bucket(Bucket="vf-work")
        yield c


def keys(c) -> list[str]:
    return sorted(o["Key"] for o in c.list_objects_v2(Bucket="vf-work").get("Contents") or [])


def test_no_keys_means_no_backup_and_nothing_breaks():
    assert work_client({}) is None
    b = Backup.from_env({})
    assert not b.enabled
    b.put("job/x/a.wav", b"data")   # a no-op
    assert b.pending() == 0


def test_a_finished_job_is_copied_under_its_key_result_last(s3, tmp_path):
    b = Backup(s3, "vf-work", log=lambda m: None)
    clock, d = Clock(), CountingDestroyer()
    app = create_app(settings(tmp_path), fake_engines(), destroyer=d, clock=clock, start_threads=False, backup=b)
    with TestClient(app) as c:
        ref = put_blob(c, b"RIFF....WAVEfake")
        spec = {"refs": {"me": {"blob": ref, "ext": ".wav", "text": "xin chao"}}, "items": [{"name": "0000.wav", "ref": "me", "parts": ["Một câu."]}],
                "key": "k" * 64}
        jid = c.post("/jobs/tts", json=spec, headers=AUTH).json()["id"]
        assert wait_job(c, jid)["status"] == "done"
        assert b.wait(10)
        got = keys(s3)
        assert got == [f"r/job/{'k' * 64}/0000.wav", f"r/job/{'k' * 64}/result.json"]
        res = json.loads(s3.get_object(Bucket="vf-work", Key=f"r/job/{'k' * 64}/result.json")["Body"].read())
        assert res == c.get(f"/jobs/{jid}", headers=AUTH).json()["result"]
        # the app, back after losing its answer, finds the job by its key instead of sending it again
        assert c.get(f"/keys/job/{'k' * 64}", headers=AUTH).json()["id"] == jid
        assert c.get(f"/keys/job/{'z' * 64}", headers=AUTH).status_code == 404
        assert c.get(f"/keys/job/{'k' * 64}").status_code == 401   # the token, as everywhere
        h = c.get("/health", headers=AUTH).json()
        assert h["backup"]["on"] and h["backup"]["done"] == 2 and h["backup"]["pending"] == 0


def test_a_job_without_a_key_is_not_copied(s3, tmp_path):
    b = Backup(s3, "vf-work", log=lambda m: None)
    app = create_app(settings(tmp_path), fake_engines(), destroyer=CountingDestroyer(), start_threads=False, backup=b)
    with TestClient(app) as c:
        jid = c.post("/jobs/sfx", json={"variant": "large_44k_v2", "items": [{"key": "a", "prompt": "rain", "seconds": 2, "seed": 1}]}, headers=AUTH).json()["id"]
        assert wait_job(c, jid)["status"] == "done"
        b.wait(5)
        assert keys(s3) == []


def test_comfy_outputs_are_copied_under_the_prompts_key(s3):
    comfy = FakeComfy()
    try:
        import httpx

        wf = {"9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "x"}}, "3": {"class_type": "KSampler", "inputs": {"seed": 7}}}
        pid = httpx.post(comfy.url + "/prompt", json={"prompt": wf}).json()["prompt_id"]
        b = Backup(s3, "vf-work", log=lambda m: None)
        w = ComfyWatch(comfy.url, b, log=lambda m: None)
        w.scan()
        assert b.wait(10)
        k = prompt_key(wf)
        assert keys(s3) == [f"r/comfy/{k}/9_{pid}.png", f"r/comfy/{k}/outputs.json"]
        outs = json.loads(s3.get_object(Bucket="vf-work", Key=f"r/comfy/{k}/outputs.json")["Body"].read())
        assert outs["9"]["images"][0]["filename"] == f"{pid}.png"
        assert w.keys[k]["prompt_id"] == pid and w.keys[k]["copied"]
        w.scan()   # seen once, copied once
        b.wait(5)
        assert len(keys(s3)) == 2
    finally:
        comfy.close()


def test_the_prompt_key_is_the_apps():
    import importlib.util
    import pathlib

    spec = importlib.util.spec_from_file_location("app_r2_keys", pathlib.Path(__file__).resolve().parents[2] / "video_factory" / "app" / "r2.py")
    src = spec.loader.get_source("app_r2_keys")
    # the app's r2.py imports the app; the key function is checked by its text and by running the same expression
    assert 'json.dumps(prompt, sort_keys=True, separators=(",", ":"), ensure_ascii=False)' in src
    wf = {"b": {"x": "Đà Lạt"}, "a": [1, 2]}
    import hashlib

    assert prompt_key(wf) == hashlib.sha256(json.dumps(wf, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- self-destruct with work in flight
def test_the_pod_waits_for_its_work_before_deleting_itself():
    clock, d = Clock(), CountingDestroyer()
    busy = {"v": True}
    w = IdleWatch(20, d, clock=clock, log=lambda m: None, busy=lambda: busy["v"], max_hours=8)
    clock.t += 60 * 60                 # the owner's PC went away an hour ago, a clip is still being made
    assert w.check() is False and d.calls == 0
    busy["v"] = False                  # done and copied to R2
    assert w.check() is True and d.calls == 1


def test_the_hard_cap_holds_whatever_is_running():
    clock, d = Clock(), CountingDestroyer()
    w = IdleWatch(20, d, clock=clock, log=lambda m: None, busy=lambda: True, max_hours=8)
    clock.t += 7.9 * 3600
    w.touch()
    assert w.check() is False
    clock.t += 0.2 * 3600
    w.touch()                          # even with requests coming
    assert w.check() is True and d.calls == 1


def test_a_busy_check_that_fails_keeps_the_pod():
    clock, d = Clock(), CountingDestroyer()

    def boom():
        raise RuntimeError("comfy down")

    w = IdleWatch(20, d, clock=clock, log=lambda m: None, busy=boom, max_hours=8)
    clock.t += 30 * 60
    assert w.check() is False and d.calls == 0


def test_the_server_counts_running_jobs_and_uncopied_results_as_busy(s3, tmp_path):
    b = Backup(s3, "vf-work", log=lambda m: None)
    clock, d = Clock(), CountingDestroyer()
    app = create_app(settings(tmp_path, idle_minutes=20), fake_engines(), destroyer=d, clock=clock, start_threads=False, backup=b)
    with TestClient(app) as c:
        watch = app.state.watch
        with b._lock:
            b._pending = 1             # a result still on its way to R2
        clock.t += 25 * 60
        assert watch.check() is False and d.calls == 0
        with b._lock:
            b._pending = 0
        assert watch.check() is True and d.calls == 1


def test_settings_read_the_hard_cap():
    from vf_gpu.settings import Settings

    assert Settings.from_env({"VF_GPU_TOKEN": "t" * 40}).max_hours == 8.0
    assert Settings.from_env({"VF_GPU_TOKEN": "t" * 40, "VF_MAX_HOURS": "3"}).max_hours == 3.0


def test_backup_retries_then_gives_up_without_blocking(monkeypatch):
    calls = []

    class Flaky:
        def put_object(self, **kw):
            calls.append(kw["Key"])
            raise RuntimeError("503")

    monkeypatch.setattr(time, "sleep", lambda s: None)
    logs = []
    b = Backup(Flaky(), "vf-work", log=logs.append)
    b.put("job/a/x.wav", b"1")
    assert b.wait(5)
    assert len(calls) == 5 and b.failed == 1 and "not copied" in logs[-1]


def test_a_result_the_app_downloaded_is_not_copied_one_it_did_not_is(s3, tmp_path):
    """The host bills every byte the pod sends: what the app took within the delay is on the owner's PC already."""
    b = Backup(s3, "vf-work", log=lambda m: None, delay=0.3)
    app = create_app(settings(tmp_path), fake_engines(), destroyer=CountingDestroyer(), start_threads=False, backup=b)
    with TestClient(app) as c:
        ref = put_blob(c, b"RIFF....WAVEfake")

        def job(k: str) -> str:
            spec = {"refs": {"me": {"blob": ref, "ext": ".wav", "text": ""}}, "key": k * 64,
                    "items": [{"name": "0000.wav", "ref": "me", "parts": ["Một."]}, {"name": "0001.wav", "ref": "me", "parts": ["Hai."]}]}
            jid = c.post("/jobs/tts", json=spec, headers=AUTH).json()["id"]
            assert wait_job(c, jid)["status"] == "done"
            return jid

        taken = job("a")
        for n in ("0000.wav", "0001.wav"):
            assert c.get(f"/jobs/{taken}/files/{n}", headers=AUTH).status_code == 200
        half = job("b")
        assert c.get(f"/jobs/{half}/files/0000.wav", headers=AUTH).status_code == 200   # the PC went away after one
        job("c")                                                                         # ... or before any
        assert b.pending() > 0   # waiting out the delay: the pod is busy meanwhile
        assert b.wait(10)
        got = keys(s3)
        assert not any(k.startswith(f"r/job/{'a' * 64}/") for k in got)
        assert [k for k in got if k.startswith(f"r/job/{'b' * 64}/")] == [f"r/job/{'b' * 64}/{n}" for n in ("0000.wav", "0001.wav", "result.json")]
        assert len([k for k in got if k.startswith(f"r/job/{'c' * 64}/")]) == 3
        assert c.get("/health", headers=AUTH).json()["backup"]["skipped"] == 3


def test_a_comfy_output_the_app_viewed_through_the_pod_is_not_copied(s3, tmp_path):
    import httpx

    comfy = FakeComfy()
    try:
        b = Backup(s3, "vf-work", log=lambda m: None, delay=0.3)
        s = settings(tmp_path)
        s.features = {"images"}
        s.comfy_url = comfy.url
        app = create_app(s, fake_engines(), destroyer=CountingDestroyer(), start_threads=False, backup=b)
        with TestClient(app) as c:
            wf_seen = {"9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "x"}}, "3": {"class_type": "KSampler", "inputs": {"seed": 1}}}
            wf_lost = {"9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "x"}}, "3": {"class_type": "KSampler", "inputs": {"seed": 2}}}
            pid = c.post("/comfy/prompt", json={"prompt": wf_seen, "client_id": "x"}, headers=AUTH).json()["prompt_id"]
            httpx.post(comfy.url + "/prompt", json={"prompt": wf_lost})
            out = c.get(f"/comfy/history/{pid}", headers=AUTH).json()[pid]["outputs"]["9"]["images"][0]
            assert c.get("/comfy/view", params={"filename": out["filename"], "subfolder": out.get("subfolder", ""), "type": "output"}, headers=AUTH).status_code == 200
            app.state.cwatch.scan()
            assert b.wait(10)
            got = keys(s3)
            assert not any(k.startswith(f"r/comfy/{prompt_key(wf_seen)}/") for k in got)
            assert f"r/comfy/{prompt_key(wf_lost)}/outputs.json" in got
    finally:
        comfy.close()
