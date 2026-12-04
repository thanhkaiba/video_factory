"""End-to-end smoke test against a running Video Factory (started by run.bat / run.sh).

Standard library only, so it runs with any Python. Used by the Windows CI job and locally:

    python tests/smoke.py core            # app, installers for FFmpeg and fonts, full pipeline, review gates
    python tests/smoke.py vieneu          # install VieNeu-TTS through the app and make a video with it
    python tests/smoke.py comfy           # install ComfyUI through the app, validate every workflow, run the pipeline through it
    python tests/smoke.py claude          # install Claude Code through the app and call it
    python tests/smoke.py f5 | voicevox   # optional voice engines
    python tests/smoke.py myvoice         # "Giọng của tôi": reading a voice zip, feelings -> recordings (also run by core)

Environment: VF_URL (default http://127.0.0.1:8765), VF_ROOT (folder that holds run.bat; default: parent of tests/).
"""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import zlib
from pathlib import Path

BASE = os.environ.get("VF_URL", "http://127.0.0.1:8765")
ROOT = Path(os.environ.get("VF_ROOT") or Path(__file__).resolve().parent.parent)
WIN = sys.platform.startswith("win")
failures: list[str] = []


def say(msg: str) -> None:
    print(msg.encode("ascii", "backslashreplace").decode() if WIN else msg, flush=True)


def ok(name: str, cond: bool, detail: str = "") -> bool:
    say(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f" :: {detail}" if detail and not cond else ""))
    if not cond:
        failures.append(f"{name} :: {detail}")
        if os.environ.get("GITHUB_ACTIONS"):
            say(f"::error title=smoke::{name} :: {detail[:300]}".replace("\n", " "))
    return cond


def api(path: str, method: str = "GET", body=None, files: dict | None = None, fields: dict | None = None, headers: dict | None = None, raw: bool = False, timeout: float = 600):
    """Returns (status, parsed json or bytes)."""
    url = path if path.startswith("http") else BASE + path
    data, hdrs = None, dict(headers or {})
    if files is not None:
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in (fields or {}).items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'.encode() + str(v).encode("utf-8") + b"\r\n")
        for k, (fname, blob) in files.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + blob + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        data = b"".join(parts)
        hdrs["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif method == "POST":
        data = b""
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            blob, status = r.read(), r.status
    except urllib.error.HTTPError as e:
        blob, status = e.read(), e.code
    if raw:
        return status, blob
    try:
        return status, json.loads(blob)
    except ValueError:
        return status, blob


def png(w: int = 320, h: int = 180, rgb=(200, 80, 60)) -> bytes:
    """A valid PNG without needing Pillow."""
    row = b"\x00" + bytes(rgb) * w
    def chunk(tag: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(row * h)) + chunk(b"IEND", b"")


def wait_task(key: str, timeout: float) -> bool:
    """Wait for an install task started through the app; print its log tail when it fails."""
    end = time.time() + timeout
    last = ""
    while time.time() < end:
        _, d = api("/api/system/tasks")
        t = next((x for x in d["tasks"] if x["key"] == key), None)
        if t and t["status"] != "running":
            if t["status"] != "done":
                say("    task log:\n      " + "\n      ".join(t["log"][-25:]))
            return t["status"] == "done"
        if t and t["log"] and t["log"][-1] != last:
            last = t["log"][-1]
            say("    ... " + last[:140])
        time.sleep(5)
    say(f"    task {key} timed out")
    return False


def install(key: str, timeout: float) -> bool:
    status, _ = api(f"/api/system/install/{key}", "POST")
    return status == 200 and wait_task(key, timeout)


def video(vid: int) -> dict:
    return api(f"/api/videos/{vid}")[1]


def wait_video(vid: int, want: tuple[str, ...], timeout: float = 900) -> dict:
    end = time.time() + timeout
    v = video(vid)
    while time.time() < end:
        v = video(vid)
        if v["status"] in want or v["status"] in ("error", "cancelled"):
            break
        time.sleep(3)
    if v["status"] not in want:
        say(f"    video {vid} is '{v['status']}' (wanted {want}); error: {v.get('error')}")
        say("    log:\n      " + "\n      ".join(l["msg"] for l in v.get("logs", [])[-25:]))
    return v


def new_channel(name: str, **cfg) -> int:
    status, ch = api("/api/channels", "POST", {"name": name, "config": cfg})
    assert status == 200, ch
    return ch["id"]


def new_video(cid: int, topic: str) -> int:
    return api("/api/videos", "POST", {"channel_id": cid, "topics": [topic]})[1]["ids"][0]


def system_row(key: str) -> dict:
    return next(r for r in api("/api/system")[1]["rows"] if r["key"] == key)


def venv_python() -> Path:
    return ROOT / ".venv" / ("Scripts/python.exe" if WIN else "bin/python")


# --------------------------------------------------------------------------- core
def core() -> None:
    say("== core")
    status, st = api("/api/state")
    ok("server answers /api/state", status == 200 and "languages" in st, str(st)[:200])
    ok("index page and static files load", all(api(p, raw=True)[0] == 200 for p in ("/", "/static/app.js", "/static/style.css")))
    api("/api/settings", "POST", {"image_backend": "placeholder", "music_backend": "library", "setup_done": True})

    if WIN or not system_row("ffmpeg")["ok"]:  # on Windows always exercise the installer, even when FFmpeg is on PATH
        ok("FFmpeg installs through the app", install("ffmpeg", 1200))
        ok("the app uses its own FFmpeg copy", "tools" in str(system_row("ffmpeg")["detail"]), system_row("ffmpeg")["detail"])
    ok("FFmpeg is found", bool(system_row("ffmpeg")["ok"]), system_row("ffmpeg")["detail"])
    for lang in ("vi", "ja"):
        done = install(f"fonts_{lang}", 900)
        ok(f"font download for {lang}", done and system_row(f"fonts_{lang}")["ok"] is True)

    status, rec = api("/api/system/recommend/rule", "POST")
    ok("hardware is detected (RAM, disk)", status == 200 and rec["machine"]["ram_gb"] > 0 and rec["machine"]["disk_free_gb"] > 0, str(rec.get("machine")))
    status, setup = api("/api/setup")
    ok("setup guide state loads", status == 200 and len(setup["steps"]) == 7, str(setup)[:200])

    # a file download from Hugging Face through the app's own downloader (resume + redirect handling)
    snippet = (
        "import sys; sys.path.insert(0, '.');"
        "from pathlib import Path; from app import config; from app.setup import tasks;"
        "d = config.DATA / 'tmp' / 'hf_test.json';"
        "tasks.download('https://huggingface.co/hynt/F5-TTS-Vietnamese-ViVoice/resolve/main/config.json', d, lambda *a, **k: None, {'Authorization': 'Bearer hf_dummy_token_for_redirect_test'});"
        "print(d.stat().st_size)"
    )
    p = subprocess.run([str(venv_python()), "-c", snippet], cwd=ROOT, capture_output=True, text=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    ok("Hugging Face download works (token not forwarded to the CDN)", p.returncode == 0 and p.stdout.strip().isdigit() and int(p.stdout.strip()) > 1000, (p.stderr or p.stdout)[-300:])

    # 1. fully automatic channel, Vietnamese long format, every effect on
    auto = new_channel("Kênh tự động", language="vi", tts_engine="dummy", format="long", ai_review=False, script_review=False, ask_refs=False,
                       subtitle_style="karaoke", transition="mix", look="cinematic", motion_strength="strong")
    a = new_video(auto, "Kiểm thử tự động trên Windows")
    va = wait_video(a, ("review",))
    ok("automatic pipeline reaches review (vi, karaoke, mixed transitions, cinematic look)", va["status"] == "review" and va["has_video"] and va["has_thumb"], va.get("error", ""))
    ok("video has a duration", (va["meta"].get("duration") or 0) > 3, str(va["meta"]))
    s, blob = api(f"/files/{a}/final.mp4", raw=True)
    ok("final.mp4 is served and not empty", s == 200 and len(blob) > 50_000, f"{s} {len(blob)}")
    s, blob = api(f"/files/{a}/final.mp4", raw=True, headers={"Range": "bytes=0-99"})
    ok("video supports range requests (seeking in the browser)", s == 206 and len(blob) == 100, f"{s} {len(blob)}")
    # Burned-in subtitles: the karaoke highlight colour (#FFE600) must appear in a frame, drawn with a real font.
    snippet = (
        "import sys, subprocess; sys.path.insert(0, '.');"
        "from app import config; from PIL import Image;"
        f"src = config.PROJECTS / '{a}' / 'final.mp4'; out = config.DATA / 'tmp' / 'frame.png'; out.parent.mkdir(exist_ok=True);"
        "subprocess.run([config.find_tool('ffmpeg'), '-y', '-v', 'error', '-ss', '1.6', '-i', str(src), '-frames:v', '1', str(out)], check=True);"
        "im = Image.open(out).convert('RGB'); w, h = im.size; band = im.crop((0, int(h * .75), w, h));"
        "print(sum(1 for r, g, b in band.getdata() if r > 225 and g > 195 and b < 90), w, h)"
    )
    p = subprocess.run([str(venv_python()), "-c", snippet], cwd=ROOT, capture_output=True, text=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    yellow = int(p.stdout.split()[0]) if p.returncode == 0 and p.stdout.split() else -1
    ok("subtitles are burned into the picture (highlight colour found in a frame)", yellow > 150, f"yellow pixels={yellow} {(p.stderr or '')[-300:]}")
    s, srt = api(f"/files/{a}/subs.srt", raw=True)
    ok("subtitles keep Vietnamese diacritics", s == 200 and "dây chuyền" in srt.decode("utf-8"), srt[:120].decode("utf-8", "replace"))

    # 2. gated channel, Japanese short: script review -> edit, delete, approve -> reference step -> review
    gated = new_channel("日本語チャンネル", language="ja", tts_engine="dummy", format="short", ai_review=False, script_review=True, ask_refs=True,
                        subtitle_style="word", transition="slide", look="warm")
    b = new_video(gated, "日本語のテスト")
    vb = wait_video(b, ("script_review",))
    ok("video stops for script approval", vb["status"] == "script_review", vb.get("error", ""))
    n = len(vb["storyboard"]["scenes"])
    s, r = api(f"/api/videos/{b}/scenes/0", "PUT", {"narration": "編集したナレーションです。", "spoken": "へんしゅうしたナレーションです。"})
    ok("scene edit is saved", s == 200 and video(b)["storyboard"]["scenes"][0]["narration"].startswith("編集"))
    s, _ = api(f"/api/videos/{b}/scenes/{n - 1}", "DELETE")
    ok("scene delete works during script review", s == 200 and len(video(b)["storyboard"]["scenes"]) == n - 1)
    s, r = api(f"/api/videos/{b}/feedback", "POST", files={}, fields={"feedback": "test"})
    ok("feedback without an AI is refused with a clear message", s == 400 and "AI" in str(r), f"{s} {r}")
    api(f"/api/videos/{b}/approve_script", "POST")
    vb = wait_video(b, ("refs",))
    ok("video stops to ask for reference images", vb["status"] == "refs", vb.get("error", ""))
    s, r = api(f"/api/videos/{b}/refs", "POST", files={"files": ("ảnh tham khảo.png", png())})
    ok("reference image upload (non-ASCII file name)", s == 200 and len(r.get("refs", [])) == 1, f"{s} {r}")
    s, r = api(f"/api/videos/{b}/scenes/0/image", "POST", files={"file": ("mine.png", png(640, 360, (40, 120, 220)))})
    ok("own picture for a scene", s == 200, f"{s} {r}")
    api(f"/api/videos/{b}/refs_done", "POST")
    vb = wait_video(b, ("review",))
    ok("gated pipeline reaches review (ja, word subtitles, slide transitions, warm look)", vb["status"] == "review" and vb["has_video"], vb.get("error", ""))

    # 3. re-render and change music on a finished video; edits stay, no gate re-triggers
    api(f"/api/videos/{a}/scenes/1", "PUT", {"narration": "Câu thứ hai đã được sửa.", "spoken": "Câu thứ hai đã được sửa."})
    api(f"/api/videos/{a}/retry", "POST")
    va = wait_video(a, ("review",))
    ok("re-render after an edit returns to review", va["status"] == "review" and va["storyboard"]["scenes"][1]["narration"].startswith("Câu thứ hai"), va.get("error", ""))
    api(f"/api/videos/{b}/new_music", "POST")
    ok("re-render of a gated video does not ask for references again", wait_video(b, ("review",))["status"] == "review")
    s, _ = api(f"/api/videos/{a}/thumbnail", "POST", {"lines": ["THỬ NGHIỆM", "TRÊN WINDOWS"], "highlight": "WINDOWS"})
    ok("thumbnail text update", s == 200)

    # 3b. a video whose topic the app chooses itself (no AI configured: a sample topic), and editable research notes
    s, r = api("/api/videos", "POST", {"channel_id": auto, "auto": 1})
    c = r["ids"][0] if s == 200 and r.get("ids") else 0
    vc = wait_video(c, ("review",)) if c else {}
    ok("video with an app-chosen topic reaches review", bool(c) and vc.get("status") == "review" and bool(vc.get("topic")), str(vc.get("error")))
    s, _ = api(f"/api/videos/{a}", "PUT", {"research": "- Ghi chú nghiên cứu có dấu tiếng Việt (https://example.com)"})
    ok("research notes can be edited and are kept", s == 200 and "tiếng Việt" in video(a).get("research", ""))

    # 4. safety and housekeeping
    s, _ = api(f"/api/videos/{a}/rewrite", "POST", headers={"Origin": "http://evil.example"})
    ok("cross-site requests are refused", s == 403, str(s))
    s, d = api("/api/videos")
    kinds = {x["kind"] for x in d["notifications"]}
    ok("notifications were recorded", {"done", "review"} <= kinds, str(kinds))
    s, _ = api(f"/api/videos/{b}", "DELETE")
    ok("video delete", s == 200 and api(f"/api/videos/{b}")[0] == 404)
    s, ch = api("/api/channels", "POST", {"name": "x", "config": {"publish_time": "25:99"}})
    ok("bad publish time is rejected", s == 400, f"{s} {ch}")
    myvoice()   # seconds, and only FFmpeg is needed


# ------------------------------------------------------------------------- vieneu
def vieneu() -> None:
    say("== vieneu")
    ok("VieNeu-TTS installs through the app", install("tts_vieneu", 2400))
    s, d = api("/api/voices?engine=vieneu")
    voices = d.get("voices", [])
    ok("VieNeu voices are listed", len(voices) > 5, str(d)[:300])
    api("/api/settings", "POST", {"image_backend": "placeholder", "music_backend": "library"})
    s, blob = api("/api/voices/preview", "POST", {"config": {"language": "vi", "tts_engine": "vieneu", "tts_voice": voices[0]["id"] if voices else ""}, "text": "Xin chào, đây là bài kiểm tra giọng đọc trên Windows."}, raw=True)
    ok("voice preview returns audio", s == 200 and blob[:4] == b"RIFF" and len(blob) > 20_000, f"{s} {blob[:200]!r}")
    cid = new_channel("Giọng VieNeu", language="vi", tts_engine="vieneu", tts_voice=voices[0]["id"] if voices else "", format="short", ai_review=False, script_review=False, ask_refs=False)
    v = wait_video(new_video(cid, "Video với giọng VieNeu"), ("review",), 1500)
    ok("pipeline with the real VieNeu voice reaches review", v["status"] == "review" and v["has_video"], v.get("error", ""))


# -------------------------------------------------------------------------- comfy
TEST_WF = {
    "_test_img.json": {"1": {"class_type": "EmptyImage", "inputs": {"width": "%WIDTH%", "height": "%HEIGHT%", "batch_size": 1, "color": 3368601}}, "2": {"class_type": "SaveImage", "inputs": {"images": ["1", 0], "filename_prefix": "t_%SEED%"}}, "_": {"class_type": "PrimitiveString", "inputs": {"value": "%PROMPT%"}}},
    "music__test.json": {"1": {"class_type": "EmptyAudio", "inputs": {"duration": "%SECONDS%", "sample_rate": 44100, "channels": 2}}, "2": {"class_type": "SaveAudioMP3", "inputs": {"audio": ["1", 0], "filename_prefix": "audio/t_%SEED%", "quality": "V0"}}, "_": {"class_type": "PrimitiveString", "inputs": {"value": "%PROMPT% %BPM% %KEY%"}}},
    "video__test.json": {"1": {"class_type": "LoadImage", "inputs": {"image": "%IMAGE%"}}, "2": {"class_type": "RepeatImageBatch", "inputs": {"image": ["1", 0], "amount": "%FRAMES%"}}, "3": {"class_type": "CreateVideo", "inputs": {"images": ["2", 0], "fps": 16.0}}, "4": {"class_type": "SaveVideo", "inputs": {"video": ["3", 0], "filename_prefix": "video/t_%SEED%", "format": "auto", "codec": "auto"}}, "_": {"class_type": "PrimitiveString", "inputs": {"value": "%PROMPT% %WIDTH% %HEIGHT%"}}},
}


def comfy() -> None:
    say("== comfy")
    api("/api/settings", "POST", {"comfy_extra_args": "--cpu", "comfy_autostart": True})
    ok("ComfyUI installs through the app (download, unzip, venv, PyTorch, requirements)", install("comfyui", 3600))
    ok("ComfyUI is detected as installed", bool(system_row("comfyui")["ok"]), system_row("comfyui")["detail"])
    s, r = api("/api/system/comfy/start", "POST")
    ok("ComfyUI start command accepted", s == 200, str(r))
    comfy_url = api("/api/state")[1]["settings"]["comfy_url"].rstrip("/")
    up = False
    for _ in range(120):
        try:
            if api(comfy_url + "/system_stats", timeout=5)[0] == 200:
                up = True
                break
        except OSError:
            pass
        time.sleep(5)
    if not ok("ComfyUI comes up", up, (ROOT / "data" / "comfyui.log").read_text(encoding="utf-8", errors="replace")[-1200:] if (ROOT / "data" / "comfyui.log").exists() else "no log"):
        return

    # Every shipped workflow must pass ComfyUI's own validation (node names, input types, model file names).
    # Empty stand-in files satisfy the file-name check; nothing is generated with them.
    models = ROOT / "tools" / "ComfyUI" / "models"
    wanted: set[tuple[str, str]] = set()
    shipped = sorted(p for p in (ROOT / "workflows").glob("*.json") if not p.name.startswith("_") and "__test" not in p.name)
    folders = {"unet_name": "diffusion_models", "clip_name": "text_encoders", "clip_name1": "text_encoders", "clip_name2": "text_encoders", "vae_name": "vae", "lora_name": "loras"}
    for wf in shipped:
        for node in json.loads(wf.read_text(encoding="utf-8")).values():
            for key, val in node.get("inputs", {}).items():
                if key in folders and isinstance(val, str):
                    wanted.add((folders[key], val))
    for folder, name in wanted:
        (models / folder).mkdir(parents=True, exist_ok=True)
        (models / folder / name).touch()
    s, up_img = api(comfy_url + "/upload/image", "POST", files={"image": ("vf_smoke.png", png())}, fields={"overwrite": "true"})
    ok("image upload to ComfyUI", s == 200 and up_img.get("name"), f"{s} {up_img}")
    values = {"%PROMPT%": "a red fox in snow", "%NEGATIVE%": "blurry", "%SEED%": 123, "%WIDTH%": 832, "%HEIGHT%": 480, "%FRAMES%": 81, "%IMAGE%": up_img.get("name", "vf_smoke.png"), "%SECONDS%": 60.0, "%BPM%": 90, "%KEY%": "D minor"}

    def fill(x):
        if isinstance(x, dict):
            return {k: fill(v) for k, v in x.items()}
        if isinstance(x, list):
            return [fill(v) for v in x]
        return values.get(x, x) if isinstance(x, str) else x

    for wf in shipped:
        s, r = api(comfy_url + "/prompt", "POST", {"prompt": fill(json.loads(wf.read_text(encoding="utf-8")))})
        ok(f"workflow {wf.name} is accepted by ComfyUI", s == 200 and "prompt_id" in r, json.dumps(r)[:500] if isinstance(r, dict) else str(r)[:300])
    api(comfy_url + "/queue", "POST", {"clear": True})
    api(comfy_url + "/interrupt", "POST")
    time.sleep(8)

    # The app's whole ComfyUI path (image, image-to-video clip, music) with model-free workflows.
    for name, wf in TEST_WF.items():
        (ROOT / "workflows" / name).write_text(json.dumps(wf), encoding="utf-8")
    try:
        api("/api/settings", "POST", {"image_backend": "comfyui", "image_workflow": "_test_img.json", "music_backend": "comfyui", "music_workflow": "music__test.json", "video_workflow": "video__test.json", "image_qa": False})
        cid = new_channel("Qua ComfyUI", language="vi", tts_engine="dummy", format="short", ai_review=False, script_review=False, ask_refs=False, ai_clips=1)
        v = wait_video(new_video(cid, "Video sinh qua ComfyUI"), ("review",), 1500)
        log = "\n".join(l["msg"] for l in v.get("logs", []))
        ok("pipeline through ComfyUI reaches review", v["status"] == "review" and v["has_video"], v.get("error", ""))
        ok("AI clip stage ran through ComfyUI", "clip video AI" in log and "Không tạo được clip" not in log and v["storyboard"]["scenes"][0].get("has_clip"), log[-600:])
        ok("music stage ran through ComfyUI", "Sinh nhạc nền" in log and "Không sinh được nhạc" not in log, log[-600:])
    finally:
        for name in TEST_WF:
            (ROOT / "workflows" / name).unlink(missing_ok=True)
        api("/api/settings", "POST", {"image_backend": "placeholder", "image_workflow": "qwen_image_2_1.json", "music_backend": "library", "music_workflow": "music_ace_step_1_5_xl_turbo.json", "video_workflow": "video_wan2_2_i2v.json"})
    s, _ = api("/api/system/comfy/stop", "POST")
    ok("ComfyUI stop command accepted", s == 200)


# ------------------------------------------------------------------------- claude
def claude() -> None:
    say("== claude")
    ok("Claude Code installs through the app (npm)", install("claude_code", 1200))
    st = api("/api/state")[1]
    ok("the app finds the claude command", st.get("claude_cli") is True, str(st.get("ai")))
    step = api("/api/setup")[1]["steps"][0]
    ok("setup guide shows 'installed, sign-in needed'", step["state"] in ("login", "ok"), str(step))
    # Not signed in on a test machine: the call must come back quickly as a clean, explained error (not a crash or a hang).
    t = time.time()
    s, r = api("/api/setup/claude/check", "POST", timeout=300)
    took = time.time() - t
    signed_in = s == 200
    ok("calling the claude command works on this OS (clean answer)", signed_in or (s == 400 and "Claude Code" in str(r) and took < 240), f"{s} {str(r)[:400]} ({took:.0f}s)")
    say(f"    claude check: HTTP {s} in {took:.0f}s :: {str(r)[:200]}")


# ----------------------------------------------------------------------------- f5
def f5() -> None:
    say("== f5")
    ok("F5-TTS Vietnamese installs through the app", install("tts_f5vi", 3600))
    ref = next(iter(sorted((ROOT / "data" / "projects").glob("*/audio/000.wav"))), None)
    if not ok("a reference clip is available", ref is not None):
        return
    s, up = api("/api/voices/upload", "POST", files={"file": ("ref.wav", ref.read_bytes())})
    ok("reference clip upload", s == 200, str(up))
    s, blob = api("/api/voices/preview", "POST", {"config": {"language": "vi", "tts_engine": "f5vi", "tts_ref_audio": up.get("name", ""), "tts_ref_text": "xin chào các bạn"}, "text": "đây là bài kiểm tra giọng đọc."}, raw=True, timeout=1800)
    ok("F5-TTS produces audio", s == 200 and blob[:4] == b"RIFF" and len(blob) > 20_000, f"{s} {blob[:600]!r}")


# ----------------------------------------------------------------------- voicevox
def voicevox() -> None:
    say("== voicevox")
    s, d = api("/api/voices?engine=voicevox")
    voices = d.get("voices", [])
    if not ok("VOICEVOX engine voices are listed", len(voices) > 0, str(d)[:300]):
        return
    api("/api/settings", "POST", {"image_backend": "placeholder", "music_backend": "library"})
    cid = new_channel("VOICEVOX", language="ja", tts_engine="voicevox", tts_voice=voices[0]["id"], format="short", ai_review=False, script_review=False, ask_refs=False)
    v = wait_video(new_video(cid, "VOICEVOXのテスト"), ("review",), 1500)
    ok("pipeline with the real VOICEVOX engine reaches review (Japanese)", v["status"] == "review" and v["has_video"], v.get("error", ""))


def tone_wav(seconds: float, amp: float = 0.4, rate: int = 16000, freq: float = 220.0) -> bytes:
    """A mono 16-bit wav of a plain tone, without needing any audio library. amp 1.0 reaches the ceiling (0 dB)."""
    import math

    n = int(seconds * rate)
    frames = b"".join(struct.pack("<h", max(-32767, min(32767, int(amp * 32767 * math.sin(2 * math.pi * freq * i / rate))))) for i in range(n))
    return b"RIFF" + struct.pack("<I", 36 + len(frames)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(frames)) + frames


def voice_zip(entries: dict) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def myvoice() -> None:
    say("== Giọng của tôi (VoxCPM2 voices from a zip)")
    # the rules themselves, in this process (app.myvoice needs only the standard library to load)
    sys.path.insert(0, str(ROOT))
    import ast

    from app import myvoice as mv

    ok("feeling from the end of the file name", mv.emotion_of("nam_ke_thuong.mp3") == "ke_thuong" and mv.emotion_of("Giong-Nam_CANG_THANG.wav") == "cang_thang"
       and mv.emotion_of("x_so_hai.flac") == "so_hai" and mv.emotion_of("nam_buon_ba.mp3") == "" and mv.emotion_of("khoc.m4a") == "khoc")
    want = {"": "ke_thuong", "curious": "ke_thuong", "sad": "buon", "sighs": "buon", "scared": "so_hai", "tense": "cang_thang", "excited": "vui", "playful": "vui",
            "laughs": "vui", "tender": "diu_dang", "soft": "diu_dang", "angry": "gian", "loud": "gian", "shouts": "gian", "whispers": "thi_tham", "crying": "khoc"}
    got = {d: mv.emotion_for(d) for d in want}
    ok("every delivery of the director maps to its feeling", got == want, str({k: v for k, v in got.items() if want[k] != v}))
    src = (ROOT / "app" / "pipeline" / "script.py").read_text(encoding="utf-8")
    deliveries = next(ast.literal_eval(n.value) for n in ast.parse(src).body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "DELIVERIES")
    ok("no delivery of script.DELIVERIES is left without a feeling", set(deliveries) <= set(mv.DELIVERY_EMO), str(set(deliveries) - set(mv.DELIVERY_EMO)))
    voice = {"name": "t", "files": {"ke_thuong": {"wav": "a.wav", "text": "a"}, "buon": {"wav": "b.wav", "text": "b"}}}
    ok("a line is read from the recording of its feeling", mv.pick(voice, "sad")[0] == "buon" and mv.pick(voice, "sighs")[0] == "buon")
    ok("a feeling the voice has no recording of falls back to ke_thuong", mv.pick(voice, "angry")[0] == "ke_thuong" and mv.pick(voice, "whispers")[0] == "ke_thuong" and mv.pick(voice, "")[0] == "ke_thuong")
    parts = mv.chunk_text(" ".join(f"Câu số {i} kể một chuyện nhỏ trong làng." for i in range(30)))
    ok("long text read in parts of about 300 characters, cut between sentences", len(parts) > 1 and all(len(p) <= 300 and p.endswith(".") for p in parts), str([len(p) for p in parts]))

    # a zip through the app: what is wrong is said file by file, and only the good recordings are kept
    good = tone_wav(6)
    z = voice_zip({
        "nam_ke_thuong.wav": good, "nam_ke_thuong.txt": "Ngày xửa ngày xưa, ở một làng nhỏ ven sông.".encode("utf-8"),
        "nam_buon.wav": tone_wav(7, freq=180), "nam_buon.txt": "Bà ngồi lặng im bên bếp lửa đã tắt.".encode("utf-8-sig"),
        "nam_vui.wav": tone_wav(6), # no .txt
        "nam_gian.wav": tone_wav(2), "nam_gian.txt": "Ngắn quá.".encode(),
        "nam_so_hai.wav": tone_wav(6, amp=1.0), "nam_so_hai.txt": "Tiếng gì ngoài cửa thế?".encode(),
        "nam_khoc.wav": tone_wav(31), "nam_khoc.txt": "Dài quá.".encode(),
        "ghi_chu.wav": good, "ghi_chu.txt": b"x",
        "con/nam_thi_tham.wav": good, "../nam_diu_dang.wav": good, "readme.pdf": b"%PDF",
    })
    code, r = api("/api/myvoices/check", "POST", files={"file": ("giong_nam.zip", z)})
    ok("voice zip checked", code == 200 and isinstance(r, dict) and "files" in r, f"{code} {str(r)[:300]}")
    if code != 200:
        return
    rows = {f["file"]: f for f in r["files"]}
    probs = lambda n: " ".join(rows.get(n, {}).get("problems", []))  # noqa: E731
    ok("the plain and the sad recordings are usable", rows["nam_ke_thuong.wav"]["ok"] and rows["nam_buon.wav"]["ok"] and rows["nam_buon.wav"]["text"].startswith("Bà ngồi"), str(r["files"])[:400])
    ok("a recording without its .txt is named", "thiếu file lời nam_vui.txt" in probs("nam_vui.wav"), probs("nam_vui.wav"))
    ok("a recording under 5 s is named", "ngắn quá" in probs("nam_gian.wav"), probs("nam_gian.wav"))
    ok("a recording over 30 s is named", "dài quá" in probs("nam_khoc.wav"), probs("nam_khoc.wav"))
    ok("a recording that hits the ceiling is named as distorted", "bị rè" in probs("nam_so_hai.wav"), probs("nam_so_hai.wav"))
    ok("a file without a feeling at the end of its name is named", "không kết thúc bằng một cảm xúc" in probs("ghi_chu.wav"), probs("ghi_chu.wav"))
    sk = " | ".join(r["skipped"])
    ok("files in a folder, a path that climbs out and other files are left out", "con/nam_thi_tham.wav" in sk and "../nam_diu_dang.wav" in sk and "readme.pdf" in sk, sk)
    ok("the zip can be saved (a usable ke_thuong is there)", r["ok"], str(r["problems"]))
    code, wav = api(f"/api/myvoices/check/{r['token']}/0", raw=True)
    ok("a recording can be listened to before saving", code == 200 and wav[:4] == b"RIFF")
    code, bad = api("/api/myvoices/save", "POST", {"token": r["token"], "name": "Anh Nam!"})
    ok("a voice name with spaces or capitals is refused", code >= 400, f"{code} {bad}")
    code, saved = api("/api/myvoices/save", "POST", {"token": r["token"], "name": "smoke_nam", "gender": "male", "age": "adult"})
    ok("voice saved with only its good recordings", code == 200 and saved.get("emotions") == ["buon", "ke_thuong"], f"{code} {saved}")
    code, lst = api("/api/voices?engine=voxcpm")
    ok("the voice is offered to channels using VoxCPM2", code == 200 and any(v["id"] == "smoke_nam" and v.get("gender") == "male" for v in lst.get("voices", [])), str(lst)[:300])
    code, r2 = api("/api/myvoices/check", "POST", files={"file": ("x.zip", voice_zip({"a_buon.wav": good, "a_buon.txt": b"Mot cau."}))})
    ok("a zip without a plain recording cannot be saved", code == 200 and not r2["ok"] and "ke_thuong" in " ".join(r2["problems"]), str(r2)[:300])
    code, r3 = api("/api/myvoices/check", "POST", files={"file": ("x.zip", b"not a zip at all")})
    ok("a file that is no zip is refused", code >= 400, f"{code} {r3}")
    api("/api/myvoices/smoke_nam", "DELETE")
    code, lst = api("/api/voices?engine=voxcpm")
    ok("a voice can be removed", not any(v["id"] == "smoke_nam" for v in lst.get("voices", [])))


if __name__ == "__main__":
    for _ in range(120):  # wait for the server started by run.bat
        try:
            if api("/api/state", timeout=5)[0] == 200:
                break
        except OSError:
            pass
        time.sleep(3)
    else:
        say("server did not start")
        sys.exit(2)
    for name in sys.argv[1:] or ["core"]:
        try:
            globals()[name]()
        except Exception as e:  # keep going so one broken section does not hide the others
            import traceback

            traceback.print_exc()
            ok(f"section {name} ran to the end", False, repr(e))
    say(f"\n{len(failures)} failure(s)")
    for f in failures:
        say("  - " + f[:400])
    sys.exit(1 if failures else 0)
