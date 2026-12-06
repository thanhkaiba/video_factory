"""Every result is copied to R2 as soon as it exists, so a power cut or a lost network on the owner's PC (the 1660S that
drives the batch) loses nothing that was made: when it comes back it finds the files there by their key and goes on.

The bucket is the work bucket (vf-work, objects deleted by R2 itself after 7 days), never the models' one. The key of
a result is the same one the app computes from what it asked for, so asking again for the same thing finds it:

    r/comfy/<sha256 of the ComfyUI prompt>/<node>_<file>   + outputs.json (ComfyUI's "outputs" of that prompt)
    r/job/<the job's "key">/<file>                         + result.json  (the job's JSON result)

The R2 keys come in the pod's environment (VF_WORK_*): temporary credentials the app made for this rental, limited to
the work bucket's r/ prefix, or a key limited to that bucket. Without them nothing is copied (the app still works,
only without the safety net).

A result the app has downloaded already is not copied: it is on the owner's PC, and the host bills every byte the pod
sends out (an upload to R2 as much as the download by the app, which takes most results within a second or two of
their making). So a result waits `delay` seconds (VF_BACKUP_DELAY, 60 by default) before it is copied, and is
dropped then when every one of its files was served to the app meanwhile (mark_served); if a single one was not,
all of it is copied, its marker (result.json / outputs.json) last, as before.
"""
from __future__ import annotations

import hashlib
import json
import os
import queue
import threading
import time
from pathlib import Path
from typing import Callable
from urllib.parse import quote

PREFIX = "r/"


def prompt_key(prompt: dict) -> str:
    """The key of a ComfyUI prompt: the same in the app (app/r2.py) and here."""
    return hashlib.sha256(json.dumps(prompt, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def view_token(subfolder: str, filename: str) -> str:
    """How a ComfyUI output is named in Backup.served (the proxy marks it when the app has /view'ed it)."""
    return f"view/{subfolder or ''}/{filename}"


def work_client(env: dict | None = None):
    """An S3 client for the work bucket, or None when the pod was given no key for it."""
    e = os.environ if env is None else env
    if not (e.get("VF_WORK_ENDPOINT") and e.get("VF_WORK_KEY_ID") and e.get("VF_WORK_SECRET") and e.get("VF_WORK_BUCKET")):
        return None
    import boto3
    from botocore.config import Config

    return boto3.client("s3", endpoint_url=e["VF_WORK_ENDPOINT"], aws_access_key_id=e["VF_WORK_KEY_ID"],
                        aws_secret_access_key=e["VF_WORK_SECRET"], aws_session_token=e.get("VF_WORK_SESSION") or None,
                        region_name="auto", config=Config(retries={"max_attempts": 5, "mode": "standard"}))


class Backup:
    """A queue of files to copy to R2, worked by one thread; pending() says how many are still to go (the pod does
    not delete itself while some are)."""

    def __init__(self, client=None, bucket: str = "", log: Callable[[str], None] = print, delay: float = 0.0):
        self.client = client
        self.bucket = bucket
        self.log = log
        self.delay = float(delay)
        self.served: set[str] = set()   # "job/<key>/<name>", "view/<subfolder>/<filename>": the app has these
        self.skipped = 0
        self.q: queue.Queue = queue.Queue()
        self._pending = 0
        self._lock = threading.Lock()
        self.done = 0
        self.failed = 0
        self._thread: threading.Thread | None = None

    @classmethod
    def from_env(cls, env: dict | None = None, log=print) -> "Backup":
        e = os.environ if env is None else env
        try:
            delay = float(e.get("VF_BACKUP_DELAY") or 60)
        except ValueError:
            delay = 60.0
        return cls(work_client(e), str(e.get("VF_WORK_BUCKET") or ""), log, delay)

    @property
    def enabled(self) -> bool:
        return self.client is not None and bool(self.bucket)

    def pending(self) -> int:
        with self._lock:
            return self._pending

    def mark_served(self, token: str) -> None:
        """The app downloaded this file (called once the whole response went out)."""
        if token:
            with self._lock:
                self.served.add(token)

    def put(self, key: str, data: bytes | Path) -> None:
        """Copy `data` (bytes or a file) to r/<key>, in the background."""
        self._group([(key, data)], set())

    def _group(self, items: list[tuple[str, bytes | Path]], tokens: set[str]) -> None:
        """Copy these together after the delay, unless every one of `tokens` was served by then (then none)."""
        if not self.enabled:
            return
        ready = []
        for key, data in items:
            if isinstance(data, Path):   # read now: the job's folder may be removed before the copy runs
                try:
                    data = data.read_bytes()
                except OSError as e:
                    self.log(f"[backup] cannot read {data}: {e}")
                    continue
            ready.append((PREFIX + key, data))
        if not ready:
            return
        with self._lock:
            self._pending += len(ready)
        self.q.put((time.time() + (self.delay if tokens else 0.0), ready, frozenset(tokens)))
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True, name="backup")
            self._thread.start()

    def _loop(self) -> None:
        while True:
            when, items, tokens = self.q.get()
            wait = when - time.time()
            if wait > 0:
                time.sleep(wait)
            with self._lock:
                skip = bool(tokens) and tokens <= self.served
            if skip:
                with self._lock:
                    self._pending -= len(items)
                    self.skipped += len(items)
                continue
            for key, data in items:
                self._copy(key, data)

    def _copy(self, key: str, data: bytes) -> None:
        try:
            for k in range(5):
                try:
                    self.client.put_object(Bucket=self.bucket, Key=key, Body=data)
                    self.done += 1
                    break
                except Exception as e:  # noqa: BLE001 - tried again; the result stays downloadable from the pod
                    if k == 4:
                        self.failed += 1
                        self.log(f"[backup] {key} not copied to R2: {e}")
                    time.sleep(2 * (k + 1))
        finally:
            with self._lock:
                self._pending -= 1

    def wait(self, timeout: float = 600) -> bool:
        end = time.time() + timeout
        while self.pending() and time.time() < end:
            time.sleep(0.5)
        return not self.pending()

    # ------------------------------------------------------------------ what is copied
    def job(self, key: str, out_dir: Path, result: dict) -> None:
        """A finished job of vf-gpu: its files, then result.json (written last: the app takes it as "all there")."""
        if not self.enabled or not key:
            return
        files = [p for p in sorted(Path(out_dir).iterdir()) if p.is_file()] if Path(out_dir).is_dir() else []
        items: list[tuple[str, bytes | Path]] = [(f"job/{key}/{p.name}", p) for p in files]
        items.append((f"job/{key}/result.json", json.dumps(result, ensure_ascii=False).encode("utf-8")))
        self._group(items, {f"job/{key}/{p.name}" for p in files})

    def comfy(self, key: str, files: list[tuple[str, bytes]], outputs: dict, tokens: set[str] | None = None) -> None:
        """`tokens`: the "view/<subfolder>/<filename>" of every output file, as the app downloads them."""
        if not self.enabled:
            return
        items: list[tuple[str, bytes | Path]] = [(f"comfy/{key}/{name}", data) for name, data in files]
        items.append((f"comfy/{key}/outputs.json", json.dumps(outputs, ensure_ascii=False).encode("utf-8")))
        self._group(items, set(tokens or ()) if files else set())


class ComfyWatch:
    """Looks at ComfyUI's history every few seconds: each prompt that finished has its output files copied to R2
    under the prompt's key. It also remembers which prompt id has which key, so the app, coming back after losing
    the pod's answer, can wait for the run already under way instead of asking for it twice (GET /keys/comfy/<key>)."""

    def __init__(self, comfy_url: str, backup: Backup, every: float = 5.0, log=print, get=None):
        self.url = comfy_url.rstrip("/")
        self.backup = backup
        self.every = every
        self.log = log
        self.keys: dict[str, dict] = {}       # key -> {"prompt_id", "done", "copied"}
        self._copied: set[str] = set()
        self._stop = threading.Event()
        self._get = get
        self.busy = False                     # ComfyUI has a prompt running or waiting

    def _json(self, path: str):
        if self._get:
            return self._get(path)
        import httpx

        r = httpx.get(self.url + path, timeout=30)
        r.raise_for_status()
        return r.json() if path != "/view" else r.content

    def _bytes(self, params: dict) -> bytes:
        if self._get:
            return self._get("/view?" + "&".join(f"{k}={quote(str(v))}" for k, v in params.items()))
        import httpx

        r = httpx.get(self.url + "/view", params=params, timeout=300)
        r.raise_for_status()
        return r.content

    def scan(self) -> None:
        try:
            q = self._json("/queue") or {}
        except Exception:  # noqa: BLE001 - ComfyUI not up yet
            return
        running = list(q.get("queue_running") or []) + list(q.get("queue_pending") or [])
        self.busy = bool(running)
        for item in running:   # [number, prompt_id, prompt, extra, outputs_to_execute]
            if len(item) > 2 and isinstance(item[2], dict):
                self.keys.setdefault(prompt_key(item[2]), {"prompt_id": item[1], "done": False, "copied": False})
        try:
            hist = self._json("/history?max_items=64") or {}
        except Exception:  # noqa: BLE001
            return
        for pid, h in hist.items():
            prompt = (h.get("prompt") or [None, None, None])[2]
            if not isinstance(prompt, dict):
                continue
            key = prompt_key(prompt)
            st = h.get("status") or {}
            done = bool(st.get("completed")) or st.get("status_str") in ("success", "error")
            row = self.keys.setdefault(key, {"prompt_id": pid, "done": False, "copied": False})
            row.update(prompt_id=pid, done=done, error=st.get("status_str") == "error")
            if not done or st.get("status_str") == "error" or pid in self._copied:
                continue
            self._copied.add(pid)
            files, tokens = [], set()
            for node, out in (h.get("outputs") or {}).items():
                for val in out.values():
                    if not (isinstance(val, list) and val and isinstance(val[0], dict) and "filename" in val[0]):
                        continue
                    for it in val:
                        if it.get("type", "output") != "output":
                            continue
                        tokens.add(view_token(it.get("subfolder", ""), it["filename"]))
                        try:
                            files.append((f"{node}_{it['filename']}", self._bytes({"filename": it["filename"], "subfolder": it.get("subfolder", ""), "type": "output"})))
                        except Exception as e:  # noqa: BLE001
                            self.log(f"[backup] ComfyUI output {it.get('filename')} not read: {e}")
            self.backup.comfy(key, files, h.get("outputs") or {}, tokens)
            row["copied"] = True

    def start(self) -> None:
        def loop():
            while not self._stop.wait(self.every):
                try:
                    self.scan()
                except Exception as e:  # noqa: BLE001
                    self.log(f"[backup] ComfyUI watch: {e}")

        threading.Thread(target=loop, daemon=True, name="comfy-watch").start()

    def stop(self) -> None:
        self._stop.set()
