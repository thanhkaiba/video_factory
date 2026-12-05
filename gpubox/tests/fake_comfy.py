"""A fake ComfyUI over real HTTP (stdlib only): enough of its API for the app's client and vf-gpu's proxy.

Every queued prompt "finishes" at once and its output is a small PNG (or an .mp4 / .mp3 when the workflow saves a
video / audio). What it was asked is kept in .prompts, .uploads and .seen (every path requested) for the tests.
"""
from __future__ import annotations

import io
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


def png_bytes(w: int = 16, h: int = 16) -> bytes:
    try:
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (w, h), (90, 120, 200)).save(buf, "PNG")
        return buf.getvalue()
    except ImportError:   # a valid 1x1 PNG
        import base64

        return base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


class FakeComfy:
    def __init__(self):
        self.prompts: list[dict] = []
        self.uploads: list[str] = []
        self.seen: list[tuple[str, str, dict]] = []   # (method, path, headers)
        self.history: dict[str, dict] = {}
        self.models = {"UNETLoader": {"input": {"required": {"unet_name": [["flux3-image-klein-bf16.safetensors", "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors",
                                                                             "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors", "acestep_v1.5_xl_sft_bf16.safetensors"]]}}}}
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code: int, body: bytes, ctype: str = "application/json"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _json(self, obj, code=200):
                self._send(code, json.dumps(obj).encode())

            def do_GET(self):
                u = urlparse(self.path)
                fake.seen.append(("GET", u.path, dict(self.headers)))
                if u.path == "/system_stats":
                    return self._json({"system": {"comfyui_version": "fake"}, "devices": [{"name": "fake"}]})
                if u.path.startswith("/history/"):
                    pid = u.path.split("/")[-1]
                    return self._json({pid: fake.history[pid]} if pid in fake.history else {})
                if u.path == "/history":
                    return self._json(fake.history)
                if u.path == "/queue":
                    return self._json({"queue_running": [], "queue_pending": []})
                if u.path.startswith("/object_info"):
                    cls = u.path.split("/")[-1] if u.path.count("/") > 1 else ""
                    return self._json({cls: fake.models.get(cls, {})} if cls else fake.models)
                if u.path == "/view":
                    q = parse_qs(u.query)
                    name = q.get("filename", [""])[0]
                    if name.endswith(".mp4"):
                        return self._send(200, b"\x00\x00\x00\x18ftypmp42fake-video", "video/mp4")
                    if name.endswith(".mp3"):
                        return self._send(200, b"ID3fake-mp3", "audio/mpeg")
                    return self._send(200, png_bytes(), "image/png")
                return self._json({"error": "not found"}, 404)

            def do_POST(self):
                u = urlparse(self.path)
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                fake.seen.append(("POST", u.path, dict(self.headers)))
                if u.path == "/prompt":
                    d = json.loads(body or b"{}")
                    pid = uuid.uuid4().hex
                    fake.prompts.append(d)
                    wf = d.get("prompt") or {}
                    kinds = {n.get("class_type") for n in wf.values() if isinstance(n, dict)}
                    if "SaveVideo" in kinds:
                        out = {"images": [{"filename": f"{pid}.mp4", "subfolder": "", "type": "output"}]}
                    elif "SaveAudioMP3" in kinds:
                        out = {"audio": [{"filename": f"{pid}.mp3", "subfolder": "", "type": "output"}]}
                    else:
                        out = {"images": [{"filename": f"{pid}.png", "subfolder": "", "type": "output"}]}
                    fake.history[pid] = {"status": {"status_str": "success", "completed": True, "messages": []}, "outputs": {"9": out}, "prompt": [0, pid, wf, {"client_id": d.get("client_id")}]}
                    return self._json({"prompt_id": pid, "number": len(fake.prompts)})
                if u.path == "/upload/image":
                    text = body.decode("latin-1")
                    name = text.split('filename="', 1)[1].split('"', 1)[0] if 'filename="' in text else "x.png"
                    fake.uploads.append(name)
                    return self._json({"name": name, "subfolder": "", "type": "input"})
                if u.path in ("/free", "/interrupt"):
                    return self._json({})
                return self._json({"error": "not found"}, 404)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
