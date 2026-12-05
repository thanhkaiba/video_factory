""""GPU thuê" (app/rent.py, app/gpu_remote.py) tested with no GPU, no cloud account and no network:

  * the provider APIs (RunPod REST + GraphQL, Vast.ai) are a small stand-in server below; creating a "pod" starts the
    real vf-gpu server (gpubox/vf_gpu, fake engines) with the token the app put in the pod's environment
  * ComfyUI is gpubox/tests/fake_comfy.py, reached only through vf-gpu's authenticated /comfy proxy
  * the remote-mode test runs with every DNS lookup outside 127.0.0.1 refused and Firebase's functions poisoned

    pip install -r ../gpubox/requirements.txt        (fastapi, uvicorn, httpx: vf-gpu's own)
    python tests/test_gpu_rent.py                    (or: python -m pytest tests/test_gpu_rent.py)
"""
from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

os.environ["VF_DATA_DIR"] = tempfile.mkdtemp(prefix="vf_rent_test_")  # before the app is imported: never the real data folder
HERE = Path(__file__).resolve().parent
APP = HERE.parent
GPUBOX = APP.parent / "gpubox"
for p in (APP, GPUBOX, GPUBOX / "tests"):
    sys.path.insert(0, str(p))

import uvicorn  # noqa: E402
from fake_comfy import FakeComfy  # noqa: E402
from vf_gpu.fake import fake_engines, mark_ready, tone  # noqa: E402
from vf_gpu.selfdestruct import Destroyer  # noqa: E402
from vf_gpu.server import create_app  # noqa: E402
from vf_gpu.settings import Settings  # noqa: E402

from app import cloud, config, db, gpu_remote, http, jobs, myvoice, rent  # noqa: E402
from app.pipeline import images, music, sfx, tts, vietsub  # noqa: E402

db.init()
_sleep = time.sleep


# ------------------------------------------------------------------------------------------------ a rented "pod"
class Pod:
    """The real vf-gpu (fake engines) over real HTTP on 127.0.0.1, as the image would run it."""

    def __init__(self, env: dict, comfy_url: str, ready: bool = True):
        self.env = env
        s = Settings(token=env["VF_GPU_TOKEN"], data_dir=Path(tempfile.mkdtemp(prefix="pod_")), comfy_url=comfy_url, idle_minutes=0,
                     features=set(env.get("VF_FEATURES", "").split(",")))
        if ready:
            mark_ready(s)
        self.app = create_app(s, fake_engines(), destroyer=Destroyer(), start_threads=False)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        self.server = uvicorn.Server(uvicorn.Config(self.app, log_level="warning", lifespan="on"))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [sock]}, daemon=True)
        self.thread.start()
        for _ in range(200):
            if self.server.started:
                break
            time.sleep(0.02)
        self.alive = True

    def stop(self):
        if self.alive:
            self.server.should_exit = True
            self.thread.join(timeout=5)
            self.alive = False


class Providers:
    """RunPod (REST /v1, GraphQL /graphql) and Vast.ai (/api/v0) in one stand-in."""

    def __init__(self, comfy_url: str):
        self.comfy_url = comfy_url
        self.calls: list[tuple[str, str, str | None, dict]] = []
        self.pods: dict[str, Pod] = {}
        self.status: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.runpod_price = 0.34
        self.vast_offers = [{"id": 9001, "dph_total": 0.31, "gpu_name": "RTX 4090"}]
        self.extra = []          # other pods on the account
        self.ready = True
        self.n = 0
        prov = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj=None, text=None):
                body = text.encode() if text is not None else json.dumps(obj if obj is not None else {}).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _do(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}") if n else {}
                path = self.path
                prov.calls.append((self.command, path, self.headers.get("Authorization"), body))
                return prov.handle(self, self.command, path, body)

            do_GET = do_POST = do_PUT = do_DELETE = _do

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def start_pod(self, env: dict, name: str) -> str:
        self.n += 1
        pid = f"pod{self.n}"
        self.pods[pid] = Pod(env, self.comfy_url, ready=self.ready)
        self.status[pid] = "RUNNING"
        self.names[pid] = name
        return pid

    def handle(self, h, method, path, body):
        if path == "/graphql":
            if "podTerminate" in body.get("query", ""):
                return h._send(200, {"data": {"podTerminate": None}})
            return h._send(200, {"data": {"gpuTypes": [{"id": body["variables"]["id"], "communityPrice": self.runpod_price}]}})
        if path == "/v1/pods" and method == "POST":
            pid = self.start_pod(body["env"], body["name"])
            return h._send(201, {"id": pid, "costPerHr": self.runpod_price, "desiredStatus": "RUNNING"})
        if path == "/v1/pods" and method == "GET":
            rows = [{"id": k, "name": self.names[k], "desiredStatus": v, "costPerHr": 0.34} for k, v in self.status.items() if v != "TERMINATED"]
            return h._send(200, rows + self.extra)
        if path.startswith("/v1/pods/"):
            pid = path.split("/")[3]
            if method == "DELETE":
                self.kill(pid)
                return h._send(200, {})
            if pid not in self.status:
                return h._send(404, {"error": "no pod"})
            return h._send(200, {"id": pid, "desiredStatus": self.status[pid], "costPerHr": self.runpod_price, "name": self.names[pid]})
        if path == "/api/v0/bundles/":
            return h._send(200, {"offers": [o for o in self.vast_offers if o["dph_total"] <= body["dph_total"]["lte"]]})
        if path.startswith("/api/v0/asks/"):
            env = {k: v for k, v in body["env"].items() if not k.startswith("-p")}
            pid = self.start_pod(env, body["label"])
            return h._send(200, {"success": True, "new_contract": pid})
        if path.startswith("/api/v0/instances/request_logs/"):
            pid = path.rstrip("/").split("/")[-1]
            return h._send(200, {"success": True, "result_url": f"{self.url}/logs/{pid}"})
        if path.startswith("/logs/"):
            pid = path.split("/")[-1]
            return h._send(200, text=f"[boot] tunnel\nVF_GPU_URL={self.pods[pid].url}\n[boot] pulling\n")
        if path == "/api/v0/instances/":
            return h._send(200, {"instances": [{"id": k, "label": self.names[k], "actual_status": "running"} for k, v in self.status.items() if v != "TERMINATED"]})
        if path.startswith("/api/v0/instances/"):
            pid = path.rstrip("/").split("/")[-1]
            if method == "DELETE":
                self.kill(pid)
                return h._send(200, {"success": True})
            return h._send(200, {"instances": {"id": pid, "actual_status": "running" if self.status.get(pid) == "RUNNING" else "exited", "dph_total": 0.31}})
        return h._send(404, {"error": path})

    def kill(self, pid):
        if pid in self.pods:
            self.pods[pid].stop()
        self.status[pid] = "TERMINATED"

    def creates(self):
        return [c for c in self.calls if (c[0] == "POST" and c[1] == "/v1/pods") or c[1].startswith("/api/v0/asks/")]

    def deletes(self):
        return [c for c in self.calls if c[0] == "DELETE"]

    def close(self):
        for p in self.pods.values():
            p.stop()
        self.srv.shutdown()


BASE_SETTINGS = {"gpu_rent": True, "gpu_provider": "runpod", "gpu_fallback": True, "gpu_runpod_key": "rp-key", "gpu_vast_key": "vast-key",
                 "gpu_max_price": 0.7, "gpu_r2_endpoint": "https://acct.r2.example", "gpu_r2_key_id": "ro-id", "gpu_r2_secret": "ro-secret",
                 "cloud_enabled": False, "cloud_pairing": "", "image_backend": "comfyui", "music_backend": "comfyui", "image_qa": False}


def make_voice(name: str = "me") -> None:
    d = config.VOICES / name
    d.mkdir(parents=True, exist_ok=True)
    tone(d / "ke_thuong.wav", 1.0)
    files = {"ke_thuong": {"file": "ke_thuong.wav", "wav": "ke_thuong.wav", "text": "Xin chào, đây là giọng của tôi.", "hash": "0" * 64}}
    (d / "voice.json").write_text(json.dumps({"name": name, "files": files, "hash": "x"}), encoding="utf-8")


class RentCase(unittest.TestCase):
    def setUp(self):
        self.comfy = FakeComfy()
        self.prov = Providers(self.comfy.url)
        config.save_settings(dict(BASE_SETTINGS))
        self.patches = [mock.patch.object(rent, "RUNPOD_REST", self.prov.url + "/v1"), mock.patch.object(rent, "RUNPOD_GRAPHQL", self.prov.url + "/graphql"),
                        mock.patch.object(rent, "VAST_API", self.prov.url + "/api/v0"),
                        mock.patch.object(rent.RunPod, "url", lambda _self, pid: self.prov.pods[pid].url),
                        mock.patch.object(rent.time, "sleep", lambda s: _sleep(min(s, 0.05)))]
        for p in self.patches:
            p.start()
        images._uploaded.clear()
        rent.STATE.unlink(missing_ok=True)
        rent.HISTORY.unlink(missing_ok=True)

    def tearDown(self):
        try:
            rent.destroy("test over", log=lambda m: None)
        finally:
            for p in self.patches:
                p.stop()
            self.prov.close()
            self.comfy.close()
            config.save_settings({"gpu_rent": False})

    def quiet(self, *a, **k):
        pass


# ------------------------------------------------------------------------------------------------ tests
class TestRentLifecycle(RentCase):
    def test_a_whole_batch_runs_on_the_rented_machine_and_it_is_destroyed(self):
        logs = []
        rent.ensure(logs.append, features=set(rent.ALL))
        (method, path, auth, body), = self.prov.creates()
        env = body["env"]
        self.assertEqual(auth, "Bearer rp-key")
        self.assertEqual(body["cloudType"], "COMMUNITY")
        self.assertEqual(body["ports"], ["8000/http"])
        self.assertGreaterEqual(len(env["VF_GPU_TOKEN"]), 32)
        self.assertEqual(env["VF_FEATURES"], "align,clips,images,music,sfx,tts")
        self.assertEqual((env["R2_ACCESS_KEY_ID"], env["R2_SECRET_ACCESS_KEY"], env["R2_ENDPOINT"]), ("ro-id", "ro-secret", "https://acct.r2.example"))
        self.assertNotIn("rp-key", json.dumps(env))                       # the owner's provider key never goes to the pod
        pod = self.prov.pods["pod1"]
        self.assertEqual(config.get("comfy_url"), pod.url + "/comfy")
        self.assertTrue(rent.STATE.exists())
        self.assertTrue(any("sẵn sàng" in m for m in logs))

        work = Path(tempfile.mkdtemp())
        # pictures, a clip and music: ComfyUI through the token-checked proxy, with the pod's own workflows
        images.generate("a village at dawn", "", 1344, 768, work / "a.png", seed=1, backend="comfyui")
        self.assertEqual(work.joinpath("a.png").read_bytes()[:4], b"\x89PNG")
        images.animate(work / "a.png", "the trees sway", "long", work / "clip.mp4", seed=2)
        self.assertIn(b"ftyp", work.joinpath("clip.mp4").read_bytes())
        music.generate("calm piano", "calm", 30, work / "m.mp3", seed=3)
        self.assertTrue(work.joinpath("m.mp3").read_bytes().startswith(b"ID3"))
        loaders = [n["inputs"].get("unet_name") for p in self.comfy.prompts for n in p["prompt"].values() if n.get("class_type") == "UNETLoader"]
        self.assertIn("flux3-image-klein-bf16.safetensors", loaders)
        self.assertNotIn("flux3-image-klein-int8-convrot.safetensors", loaders)
        self.assertIn("acestep_v1.5_xl_sft_bf16.safetensors", loaders)
        self.assertIn("wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", loaders)
        self.assertTrue(all("authorization" not in {k.lower() for k in h} for _, _, h in self.comfy.seen))   # the token stops at vf-gpu

        # VoxCPM2: the job tts builds, read remotely, each wav where the local worker would write it
        make_voice("me")
        items = [(f"⟪me⟫ ⟨sad⟩ Câu số {k}.", work / f"{k:04d}.raw.wav") for k in range(3)]
        ticks = []
        tts._voxcpm_synth(items, {"tts_voice": "me"}, ticks.append)
        self.assertEqual(ticks, [1, 2, 3])
        for _, out in items:
            with wave.open(str(out)) as w:
                self.assertGreater(w.getnframes(), 0)

        # MMAudio from a scene's picture, and one sound that fails (the others still come back)
        res = sfx.mm_run([{"key": "1", "prompt": "a door knock", "negative": "", "seconds": 1, "seed": 1, "image": str(work / "a.png"), "video": "", "out": str(work / "1.wav")},
                          {"key": "2", "prompt": "please fail", "negative": "", "seconds": 1, "seed": 1, "image": "", "video": "", "out": str(work / "2.wav")}])
        self.assertTrue(res["1"]["ok"] and work.joinpath("1.wav").exists())
        self.assertIn("error", res["2"])
        self.assertFalse(work.joinpath("2.wav").exists())
        self.assertTrue(sfx.mm_ready())
        self.assertEqual(sfx._generators(), [])   # no Stable Audio through the rented ComfyUI

        # Whisper (Vietsub): the speech goes up once, the segments come back
        speech = work / "src.wav"
        tone(speech, 1.0, 16000)
        heard = vietsub.transcribe(speech, "ru", work)
        self.assertEqual(heard["language"], "ru")
        self.assertEqual(heard["segments"][0]["text"], "hello from the fake whisper")

        st = rent.status()
        self.assertTrue(st["live"])
        self.assertEqual(st["stats"]["image"]["n"], 1)
        self.assertEqual(st["stats"]["clip"]["n"], 1)
        self.assertEqual(st["stats"]["tts"]["items"], 3)

        self.assertTrue(rent.destroy("batch done", log=self.quiet))
        self.assertEqual([c[1] for c in self.prov.deletes()], ["/v1/pods/pod1"])
        self.assertFalse(pod.alive)
        self.assertFalse(rent.STATE.exists())
        self.assertFalse(rent.live())
        self.assertEqual(config.get("comfy_url"), config.DEFAULTS["comfy_url"])
        self.assertEqual(http._auth_for(pod.url + "/health"), {})
        row = json.loads(rent.HISTORY.read_text().splitlines()[-1])
        self.assertTrue(row["destroyed"])
        self.assertEqual(row["stats"]["image"]["n"], 1)
        self.assertEqual(row["price"], 0.34)

    def test_reference_pictures_go_to_the_rented_comfyui_once(self):
        rent.ensure(self.quiet, features={"images"})
        work = Path(tempfile.mkdtemp())
        portrait = work / "face.png"
        from PIL import Image

        Image.new("RGB", (64, 64), (200, 150, 120)).save(portrait)
        for k in range(3):
            images.generate("close-up of the hero", "", 832, 1216, work / f"p{k}.png", seed=k, backend="comfyui", refs=[portrait])
        self.assertEqual(len(self.comfy.uploads), 1)
        self.assertTrue(all(any(n.get("class_type") == "ReferenceLatent" for n in p["prompt"].values()) for p in self.comfy.prompts))

    def test_too_dear_on_runpod_goes_to_vast_through_the_tunnel_address(self):
        self.prov.runpod_price = 0.95
        logs = []
        rent.ensure(logs.append, features={"images"})
        self.assertFalse([c for c in self.prov.calls if c[1] == "/v1/pods" and c[0] == "POST"])   # never created on RunPod
        (_, path, auth, body), = self.prov.creates()
        self.assertEqual(path, "/api/v0/asks/9001/")
        self.assertEqual(auth, "Bearer vast-key")
        self.assertEqual(body["env"]["-p 8000:8000"], "1")
        self.assertEqual(body["env"]["VF_PROVIDER"], "vast")
        self.assertTrue(body["label"].startswith(rent.PREFIX))
        self.assertTrue(any("quá mức tối đa" in m for m in logs))
        self.assertEqual(config.get("comfy_url"), self.prov.pods["pod1"].url + "/comfy")
        self.assertTrue(rent.destroy("t", log=self.quiet))
        self.assertEqual([c[1] for c in self.prov.deletes()], ["/api/v0/instances/pod1/"])

    def test_no_card_anywhere_at_the_price_is_said_and_nothing_is_rented(self):
        self.prov.runpod_price = 0.95
        self.prov.vast_offers = [{"id": 1, "dph_total": 0.9}]
        with self.assertRaises(rent.RentError):
            rent.ensure(self.quiet, features={"images"})
        self.assertEqual(self.prov.creates(), [])

    def test_a_machine_that_never_gets_ready_is_destroyed(self):
        self.prov.ready = False
        config.save_settings({"gpu_boot_minutes": 0.003})
        try:
            with self.assertRaises(rent.RentError):
                rent.ensure(self.quiet, features={"images"})
        finally:
            config.save_settings({"gpu_boot_minutes": 45})
        self.assertEqual([c[1] for c in self.prov.deletes()], ["/v1/pods/pod1"])
        self.assertFalse(rent.STATE.exists())
        self.assertFalse(rent.live())

    def test_a_machine_that_stops_while_booting_is_destroyed(self):
        self.prov.ready = False
        orig = self.prov.start_pod

        def dies(env, name):
            pid = orig(env, name)
            self.prov.status[pid] = "EXITED"
            return pid

        self.prov.start_pod = dies
        with self.assertRaises(rent.RentError) as cm:
            rent.ensure(self.quiet, features={"images"})
        self.assertIn("đã dừng", str(cm.exception))
        self.assertEqual(len(self.prov.deletes()), 1)

    def test_a_machine_gone_by_itself_is_replaced(self):
        rent.ensure(self.quiet, features={"tts"})
        self.prov.pods["pod1"].stop()            # its idle watch deleted it, say
        rent.ensure(self.quiet, features={"tts"})
        self.assertEqual(len(self.prov.creates()), 2)
        self.assertEqual(rent.status()["pod"], "pod2")

    def test_more_features_on_a_live_machine_are_pulled_not_rented_again(self):
        rent.ensure(self.quiet, features={"tts"})
        rent.ensure(self.quiet, features={"tts", "sfx"})
        self.assertEqual(len(self.prov.creates()), 1)
        self.assertIn("sfx", rent.status()["features"])

    def test_idle_machine_is_given_back_after_the_grace_but_not_while_in_use(self):
        rent.ensure(self.quiet, features={"tts"})
        watch = self.prov.pods["pod1"].app.state.watch
        t = time.time()
        self.assertFalse(rent.idle_check(True, self.quiet, now=t))
        self.assertFalse(rent.idle_check(False, self.quiet, now=t))
        self.assertFalse(rent.idle_check(False, self.quiet, now=t + rent.GRACE - 5))
        # something outside the queue called it a moment ago (a portrait drawn from the channel page): kept
        watch.touch()
        self.assertFalse(rent.idle_check(False, self.quiet, now=t + rent.GRACE + 1))
        self.assertTrue(rent.live())
        # quiet for long enough: given back
        watch.last = time.time() - 600
        self.assertTrue(rent.idle_check(False, self.quiet, now=t + 2 * rent.GRACE + 2))
        self.assertFalse(rent.live())
        self.assertEqual(len(self.prov.deletes()), 1)

    def test_cleanup_deletes_only_our_leftover_machines(self):
        rent.ensure(self.quiet, features={"tts"})
        self.prov.status["old7"] = "RUNNING"
        self.prov.names["old7"] = "vf-gpu-20261101-101010"
        self.prov.extra = [{"id": "keep1", "name": "my-own-notebook", "desiredStatus": "RUNNING"}]
        gone = rent.cleanup(self.quiet)
        self.assertIn("runpod:old7", gone)
        self.assertNotIn("runpod:pod1", gone)               # the one in use stays
        self.assertFalse(any("keep1" in g for g in gone))   # not ours
        self.assertEqual(sorted(c[1] for c in self.prov.deletes() if c[1].startswith("/v1/")), ["/v1/pods/old7"])

    def test_a_crash_leaves_a_record_that_the_next_start_cleans(self):
        rent.ensure(self.quiet, features={"tts"})
        pid = rent.status()["pod"]
        rec = json.loads(rent.STATE.read_text())
        self.assertEqual(rec["pod"], pid)
        # the app "crashes": its memory is gone, the record and the machine are not
        rent._s.update(pod="", base="", token="")
        rent._detach()
        self.prov.names[pid] = "renamed-by-hand"     # found by the record, not only by its name
        gone = rent.cleanup(self.quiet)
        self.assertIn(f"runpod:{pid}", gone)
        self.assertFalse(rent.STATE.exists())

    def test_the_rental_does_not_start_while_the_portal_is_on(self):
        config.save_settings({"cloud_enabled": True})
        try:
            with self.assertRaises(rent.RentError):
                rent.ensure(self.quiet)
            from fastapi.testclient import TestClient

            from app import main

            config.save_settings({"gpu_rent": False})
            r = TestClient(main.app, base_url="http://127.0.0.1").post("/api/settings", json={"gpu_rent": True})
            self.assertEqual(r.status_code, 400)
            self.assertFalse(config.rented())
            self.assertIn("Portal", r.json()["detail"])
        finally:
            config.save_settings({"cloud_enabled": False, "gpu_rent": True})
        self.assertEqual(self.prov.calls, [])


class TestRentedSettings(unittest.TestCase):
    def test_the_pod_mode_picks_the_24gb_workflows_whatever_this_machine_or_the_channel_would(self):
        config.save_settings({"gpu_rent": True, "image_workflow": "flux3_klein_int8.json", "music_workflow": "music_ace_step_1_5_xl_turbo.json",
                              "helpers_on": True, "comfy_helpers": "http://192.168.1.20:8188"})
        try:
            with config.for_channel({"image_workflow": "z_image_turbo_fp8.json", "quality": "fhd"}):
                self.assertEqual(config.get("image_workflow"), "flux3_klein.json")
                self.assertEqual(config.get("image_long_edge"), 1920)   # the channel's quality still applies
            self.assertEqual(config.get("music_workflow"), "music_ace_step_1_5_xl_sft.json")
            self.assertEqual(music.workflow(), "music_ace_step_1_5_xl_sft.json")
            self.assertEqual(config.get("video_workflow"), "video_wan2_2_i2v.json")
            self.assertFalse(config.get("helpers_on"))
            self.assertEqual(images.helpers(), [])
            self.assertTrue(images.comfy_takes_refs())
        finally:
            config.save_settings({"gpu_rent": False})
        with config.for_channel({"image_workflow": "z_image_turbo_fp8.json"}):
            self.assertEqual(config.get("image_workflow"), "z_image_turbo_fp8.json")   # off: as before
        self.assertEqual(config.get("music_workflow"), "music_ace_step_1_5_xl_turbo.json")

    def test_features_follow_what_the_channel_uses(self):
        config.save_settings({"image_backend": "comfyui", "music_backend": "library"})
        self.assertEqual(rent.features_for({"ai_clips": 2, "tts_engine": "voxcpm", "language": "vi"}), {"images", "clips", "tts", "sfx"})
        self.assertEqual(rent.features_for({"image_provider": "replicate", "sfx": False, "tts_engine": "dummy", "language": "vi"}), set())
        self.assertEqual(rent.features_for({"content_type": "vietsub"}), {"align"})


class TestRemoteModeNeverTouchesFirebase(RentCase):
    """Everything the rented-GPU path does, with Firebase settings filled in (but the portal off), every DNS lookup of a
    host other than this machine refused, and the app's Firebase functions made to fail the test if called."""

    def test_no_firebase(self):
        config.save_settings({"cloud_db_url": "https://vf-test-default-rtdb.firebasedatabase.app", "cloud_owner_uid": "owner1",
                              "cloud_bucket": "vf-test.appspot.com"})
        looked_up: list[str] = []
        real = socket.getaddrinfo

        def only_here(host, *a, **k):
            looked_up.append(str(host))
            if str(host) not in ("127.0.0.1", "localhost", "::1"):
                raise AssertionError(f"network lookup of {host} in rented-GPU mode")
            return real(host, *a, **k)

        def firebase(*a, **k):
            raise AssertionError("Firebase was called in rented-GPU mode")

        poison = [mock.patch("socket.getaddrinfo", only_here)]
        for name in ("_db", "get_file", "put_file", "_token", "_storage"):
            if hasattr(cloud, name):
                poison.append(mock.patch.object(cloud, name, firebase))
        for p in poison:
            p.start()
        try:
            rent.ensure(self.quiet, features=set(rent.ALL))
            work = Path(tempfile.mkdtemp())
            images.generate("a harbour at night", "", 1344, 768, work / "a.png", seed=1, backend="comfyui")
            images.animate(work / "a.png", "waves", "long", work / "c.mp4", seed=1)
            music.generate("calm", "calm", 30, work / "m.mp3", seed=1)
            make_voice("me")
            tts._voxcpm_synth([("Một câu.", work / "0.raw.wav")], {"tts_voice": "me"}, lambda n: None)
            with self.assertRaises(tts.TTSError):        # a voice not on this machine: said, never fetched from the portal
                tts._voxcpm_synth([("Một câu.", work / "1.raw.wav")], {"tts_voice": "khong_co"}, lambda n: None)
            self.assertIsNone(myvoice._cloud_base())
            myvoice.sync(wait=True, force=True)
            sfx.mm_run([{"key": "1", "prompt": "rain", "negative": "", "seconds": 1, "seed": 1, "image": str(work / "a.png"), "video": "", "out": str(work / "1.wav")}])
            speech = work / "s.wav"
            tone(speech, 0.5, 16000)
            gpu_remote.align(speech, "vi")
            self.assertEqual(images.helpers(), [])
            jobs._rent_turn()
            rent.idle_check(False, self.quiet)
            rent.destroy("done", log=self.quiet)
        finally:
            for p in poison:
                p.stop()
            config.save_settings({"cloud_db_url": "", "cloud_owner_uid": "", "cloud_bucket": ""})
        self.assertTrue(looked_up)                                     # the guard really was in the way
        self.assertTrue(all(h in ("127.0.0.1", "localhost", "::1") for h in looked_up))


class TestBatchQueue(RentCase):
    def _video(self, cid: int) -> int:
        vid = db.create_video(cid, "a topic")
        db.update_video(vid, status="queued")
        return vid

    def test_scripts_are_written_before_a_gpu_is_rented(self):
        cid = db.save_channel(None, "kênh thử", {"language": "vi", "tts_engine": "voxcpm", "ai_clips": 1})
        vids = [self._video(cid) for _ in range(2)]
        wrote = []

        def fake_ahead(vid):   # what the made-ahead run does: the script, then the video waits in the queue again
            wrote.append(vid)
            jobs.save_storyboard(vid, {"title": "t", "scenes": []})
            db.update_video(vid, status="queued")
            jobs._ahead["vid"] = 0

        try:
            with mock.patch.object(jobs, "_ahead_job", fake_ahead):
                self.assertTrue(jobs._rent_turn())
                self.assertTrue(jobs._rent_turn())
                self.assertFalse(jobs._rent_turn())      # every waiting video has its script: now the GPU
            self.assertEqual(sorted(wrote), sorted(vids))
            self.assertEqual(self.prov.creates(), [])   # nothing rented while writing
            self.assertTrue(jobs._gpu_wanted())
            self.assertTrue(jobs._rent_ready(db.get_video(vids[0])))
            self.assertEqual(len(self.prov.creates()), 1)
            self.assertEqual(set(self.prov.creates()[0][3]["env"]["VF_FEATURES"].split(",")), {"images", "clips", "music", "tts", "sfx"})
        finally:
            for v in vids:
                db.update_video(v, status="done")

    def test_a_rental_that_fails_pauses_the_queue_and_the_video_waits(self):
        cid = db.save_channel(None, "kênh 2", {"language": "vi"})
        vid = self._video(cid)
        self.prov.runpod_price = 5.0
        self.prov.vast_offers = []
        try:
            self.assertFalse(jobs._rent_ready(db.get_video(vid)))
            self.assertIn("GPU thuê", jobs._pause["reason"])
            self.assertEqual(db.get_video(vid)["status"], "queued")
        finally:
            jobs._pause.update(until=0.0, reason="")
            db.update_video(vid, status="done")


if __name__ == "__main__":
    unittest.main(verbosity=2)
