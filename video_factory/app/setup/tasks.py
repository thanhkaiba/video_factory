"""Background install/download tasks with a log the web page can poll."""
from __future__ import annotations

import itertools
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

_tasks: dict[int, dict] = {}
_ids = itertools.count(1)
_lock = threading.Lock()


def start(key: str, title: str, fn) -> dict:
    """Run fn(log) in a thread. Only one task per key runs at a time."""
    with _lock:
        for t in _tasks.values():
            if t["key"] == key and t["status"] == "running":
                return t
        task = {"id": next(_ids), "key": key, "title": title, "status": "running", "log": [], "started": time.time()}
        _tasks[task["id"]] = task

    def log(msg: str, replace: bool = False):
        if replace and task["log"] and task["log"][-1].startswith("  "):
            task["log"][-1] = "  " + msg
        else:
            task["log"].append(("  " if replace else "") + msg)
        del task["log"][:-400]

    def work():
        from .. import remote

        remote.audit("task", title, "running")
        try:
            fn(log)
            task["status"] = "done"
            log("Hoàn tất.")
            remote.audit("task", title, "done")
        except Exception as e:
            task["status"] = "error"
            log(f"LỖI: {e}")
            remote.audit("task", f"{title}: {e}", "error")

    threading.Thread(target=work, daemon=True).start()
    return task


def all_tasks() -> list[dict]:
    return sorted(_tasks.values(), key=lambda t: -t["id"])[:12]


class _DropAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    """Hugging Face redirects downloads to a CDN with a signed URL: the token must not follow it there."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlparse(newurl).netloc != urllib.parse.urlparse(req.full_url).netloc:
            for store in (new.headers, new.unredirected_hdrs):
                store.pop("Authorization", None)
        return new


_opener = urllib.request.build_opener(_DropAuthOnRedirect)


def download(url: str, dest: Path, log, headers: dict | None = None) -> None:
    """Resumable download with progress lines."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    hdrs = {"User-Agent": "video-factory", **(headers or {})}
    if have:
        hdrs["Range"] = f"bytes={have}-"
    req = urllib.request.Request(url, headers=hdrs)
    try:
        resp = _opener.open(req, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code == 416 and have:  # already complete
            _settle(part, dest)
            return
        hint = " (model yêu cầu đăng nhập: nhập Hugging Face token ở trang Cài đặt và chấp nhận điều khoản trên trang model)" if e.code in (401, 403) and "huggingface.co" in url else ""
        raise RuntimeError(f"Tải {url} lỗi HTTP {e.code}{hint}") from e
    with resp:
        if have and resp.status != 206:
            have = 0  # server ignored the range request
        total = have + int(resp.headers.get("Content-Length") or 0)
        log(f"Tải {dest.name} ({total / 1e6:.0f} MB)...")
        last = 0.0
        with open(part, "ab" if have else "wb") as f:
            while chunk := resp.read(1024 * 512):
                f.write(chunk)
                have += len(chunk)
                if time.time() - last > 1:
                    last = time.time()
                    pct = f"{100 * have / total:.0f}%" if total else ""
                    log(f"{dest.name}: {have / 1e6:.0f} MB {pct}", replace=True)
    if total and have < total:   # the server closed the line early: an end of data is not the end of the file
        raise RuntimeError(f"Tải {dest.name} bị ngắt ở {have / 1e6:.0f}/{total / 1e6:.0f} MB: bấm tải lại để tải tiếp phần còn thiếu.")
    _settle(part, dest)


def _settle(part: Path, dest: Path) -> None:
    """The finished download takes its name. A virus scanner (Windows Defender) reads a big new file for a while
    and keeps it open meanwhile ("being used by another process"): the rename is tried again for up to 3 minutes."""
    for i in range(36):
        try:
            part.replace(dest)
            return
        except PermissionError:
            if i == 35:
                raise
            time.sleep(5)


def unzip(archive: Path, dest: Path, strip_top: bool = True) -> None:
    """Extract a zip; with strip_top the single top-level folder is flattened away."""
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        top = names[0].split("/")[0] + "/" if strip_top and all(n.startswith(names[0].split("/")[0] + "/") for n in names) else ""
        for info in z.infolist():
            rel = info.filename[len(top) :]
            if not rel or rel.endswith("/"):
                continue
            target = (dest / rel).resolve()
            if dest.resolve() not in target.parents:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                while data := src.read(1024 * 1024):
                    out.write(data)


def shell(cmd: list[str], log, cwd=None) -> None:
    log("$ " + " ".join(str(c) for c in cmd)[:300])
    p = subprocess.Popen([str(c) for c in cmd], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for line in p.stdout:
        line = line.rstrip()
        if line:
            log(line[:300], replace="%" in line or "Downloading" in line)
    if p.wait() != 0:
        raise RuntimeError(f"Lệnh thoát với mã {p.returncode}")
