"""Self-setup of the configuration recommended for this machine (setup/system.py: "Đề xuất cho máy này").

The recommendation picks the best quality the hardware runs (image model and resolution, music, models to
download) and, on cards that can (20 GB VRAM+), an image model that reads character portraits so faces stay
the same in every scene (FLUX 3 Klein; Klein Base at 1920 px from 32 GB). As soon as the app starts it does
every step by itself, in the background, shown in a big banner on every page: find (or install) ComfyUI,
update it when it lacks the nodes the face workflow needs, check the Hugging Face token (gated models) or
the API key (machines that draw through an API), check the disk, download the missing models, run a real
two-picture test of face keeping, and only then apply the recommended settings and turn face keeping on for
the channels. The owner's part is only the token / key; the banner says exactly how to get it and saving it
resumes the setup. Skipping it takes typing "tôi chấp nhận". Nothing is switched before the test passes.
"""
from __future__ import annotations

import os
import re
import shutil
import string
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from .. import config, db, providers
from ..pipeline import images
from . import comfy, system, tasks

KEY = "local_faces"  # task key and settings prefix
NEEDED_NODES = ("ReferenceLatent", "EmptyFlux2LatentImage", "ImageScaleToTotalPixels", "VAEEncode", "LoadImage")
TEST_DIR = config.DATA / "local_faces_test"


class Waiting(Exception):
    """The setup stops here until the owner does something (the state says what)."""

    def __init__(self, state: str, msg: str):
        super().__init__(msg)
        self.state = state


# --- facts --------------------------------------------------------------------
_plan: tuple[float, dict | None] = (0.0, None)  # (checked at, plan): nvidia-smi is slow for a page that polls

# settings the banner lists when the recommendation changes them, with how to show a value
_LABELS = {
    "image_backend": ("Nguồn ảnh", lambda v: "ComfyUI trên máy" if v == "comfyui" else str(v)),
    "image_workflow": ("Model ảnh", lambda v: next((m["title"].split(" (")[0] for m in system.MODEL_SETS.values() if m.get("workflow") == v), str(v or "-"))),
    "image_long_edge": ("Độ phân giải ảnh", lambda v: "1920 x 1088" if int(v or 0) == 1920 else "1344 x 768"),
    "music_backend": ("Nhạc nền", lambda v: {"comfyui": "Sinh bằng AI trên máy (ACE-Step)", "library": "Thư mục data/music", "api": "Qua API", "none": "Tắt"}.get(v, str(v))),
    "clip_height": ("Clip video AI", lambda v: f"{v}p"),
    "comfy_extra_args": ("Tham số ComfyUI", lambda v: v or "(không)"),
    "video_encoder": ("Bộ mã hoá video", lambda v: "Tự chọn" if v == "auto" else str(v)),
}


def plan(fresh: bool = False) -> dict:
    """The recommendation for this machine and what is left to do to be on it."""
    global _plan
    if fresh or _plan[1] is None or time.time() - _plan[0] > 120:
        rec = system.current_recommendation()
        want = rec["settings"]
        cur = config.load_settings()
        wf = want.get("image_workflow")
        face_key = next((k for k, m in system.MODEL_SETS.items() if m.get("workflow") == wf and m.get("keeps_faces")), None)
        local = bool(rec["models"])
        changes = [{"what": _LABELS[k][0], "now": _LABELS[k][1](cur.get(k)), "new": _LABELS[k][1](v)}
                   for k, v in want.items() if k in _LABELS and str(cur.get(k)) != str(v)]
        missing = list(rec["missing"])
        gated = next((system.MODEL_SETS[k]["gated"] for k in missing if system.MODEL_SETS[k].get("gated")), "")
        backend = cur.get("image_backend")
        api_needed = not local and (backend == "comfyui" or not providers.ready(backend)[0])
        edge = int(want.get("image_long_edge") or cur.get("image_long_edge") or 1344)
        title = system.MODEL_SETS[face_key]["title"].split(" (")[0] if face_key else ""
        label = (f"{title}, ảnh {'1920 x 1088' if edge == 1920 else '1344 x 768'}" if face_key
                 else _LABELS["image_workflow"][1](wf) if wf else "ảnh qua nhà cung cấp API")
        _plan = (time.time(), {
            "rec": rec, "settings": want, "local": local, "face_key": face_key, "workflow": wf, "title": title,
            "label": label, "image_long_edge": edge, "changes": changes, "missing": missing,
            "missing_titles": [f"{system.MODEL_SETS[k]['title'].split(' (')[0]} (~{system.MODEL_SETS[k].get('full_gb', system.MODEL_SETS[k]['size_gb'])} GB)" for k in missing],
            "need_gb": rec["need_gb"], "gated": gated or (system.MODEL_SETS[face_key].get("gated", "") if face_key else ""),
            "api_needed": api_needed, "gpu": rec["machine"]["gpu"], "ram_gb": rec["machine"].get("ram_gb"),
            "by": rec.get("by") or "quy tắc có sẵn", "notes": rec.get("notes", []),
        })
    return _plan[1]


def pending(pl: dict | None = None) -> bool:
    """Is this machine not yet on its recommended configuration? Never with "GPU thuê": every model runs on the rented
    machine, nothing is drawn here, so nothing is recommended, downloaded or asked for (no image API key either). Nor
    when other machines draw (comfy_helpers: the 4090 and 5070 draw for the 1660), for the same reason."""
    if config.rented() or str(config.get("comfy_helpers") or "").strip():
        return False
    pl = pl or plan()
    return bool(pl["changes"] or pl["missing"] or pl["api_needed"] or (pl["face_key"] and not config.get(KEY + "_done")))


def eligible() -> bool:
    """Something to set up (the banner shows) on this machine."""
    return pending()


def _set_state(state: str, msg: str = "") -> None:
    config.save_settings({KEY + "_state": state, KEY + "_msg": msg})


def find_comfy() -> Path | None:
    """An existing ComfyUI on this machine: the configured one, the app's own, then the usual places."""
    cands = [config.comfy_dir()]
    home = Path.home()
    cands += [home / "ComfyUI", home / "Documents" / "ComfyUI", home / "Desktop" / "ComfyUI", home / "Desktop" / "ComfyUI_windows_portable" / "ComfyUI"]
    drives = [Path(f"{d}:\\") for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")] if config.IS_WINDOWS else [Path("/opt"), home]
    for root in drives:
        try:
            tops = [p for p in root.iterdir() if p.is_dir() and "comfy" in p.name.lower()]
        except OSError:
            continue
        for t in tops:  # X:\ComfyUI, X:\ComfyUI_windows_portable\ComfyUI, X:\AI\ComfyUI...
            cands += [t, t / "ComfyUI"]
        try:
            for mid in [p for p in root.iterdir() if p.is_dir() and not p.name.startswith(("$", "."))][:60]:
                for t in (mid / "ComfyUI", mid / "ComfyUI_windows_portable" / "ComfyUI"):
                    cands.append(t)
        except OSError:
            pass
    for c in cands:
        if (c / "main.py").exists() and (c / "comfy").is_dir():
            return c
    return None


def _running_comfy_dir() -> Path | None:
    """The folder of a ComfyUI that runs at comfy_url but was started outside the app (Windows).
    Its python (or, for venv launchers, the parent process's python) sits in or next to that folder:
    ComfyUI/.venv, ComfyUI_windows_portable/python_embeded, a venv beside ComfyUI..."""
    from urllib.parse import urlparse

    pid = _owner_pid_on_port(urlparse(config.get("comfy_url")).port or 8188) if config.IS_WINDOWS else None
    if not pid:
        return None
    ps = (f"$p = Get-CimInstance Win32_Process -Filter 'ProcessId={pid}'; foreach ($i in 1..3) {{ if (-not $p) {{ break }}; "
          "$p.ExecutablePath; $p.CommandLine; $p = Get-CimInstance Win32_Process -Filter \"ProcessId=$($p.ParentProcessId)\" }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL).stdout
    except Exception:  # noqa: BLE001
        return None
    paths = [Path(m) for m in re.findall(r'([A-Za-z]:\\[^"\r\n]*?\.(?:exe|py))', out)]
    for p in paths:
        for anc in list(p.parents)[:5]:
            for c in (anc, anc / "ComfyUI"):
                if (c / "main.py").exists() and (c / "comfy").is_dir():
                    return c
    return None


def comfy_version(d: Path | None = None) -> str:
    f = (d or config.comfy_dir()) / "comfyui_version.py"
    m = re.search(r"__version__\s*=\s*['\"]([^'\"]+)", f.read_text(encoding="utf-8", errors="replace")) if f.exists() else None
    return m.group(1) if m else ""


def missing_nodes() -> list[str]:
    """Nodes the face workflow needs that the running ComfyUI does not have (empty = ready)."""
    from .. import http

    info = http.get_json(config.get("comfy_url").rstrip("/") + "/object_info", timeout=60)
    miss = [n for n in NEEDED_NODES if n not in info]
    clip = info.get("CLIPLoader", {}).get("input", {}).get("required", {}).get("type", [[]])
    types = clip[0] if clip and isinstance(clip[0], list) else (clip[1] or {}).get("options", []) if len(clip) > 1 and isinstance(clip[1], dict) else []
    if "CLIPLoader" in info and "flux3" not in types:
        miss.append("CLIPLoader type flux3")
    return miss


def model_files_missing() -> list[tuple[str, str, str]]:
    """Files of the recommended model sets that are not on disk yet."""
    seen, out = set(), []
    for k in plan()["missing"]:
        for f in system.MODEL_SETS[k]["files"]:
            if f[1] not in seen and not (comfy.models_dir() / f[2] / Path(f[1]).name).exists():
                seen.add(f[1])
                out.append(f)
    return out


def check_token() -> tuple[str, str]:
    """('ok'|'none'|'bad'|'terms'|'net', message), by asking for one byte of a model file."""
    tok = config.get("hf_token")
    if not tok:
        return "none", "Chưa có Hugging Face token."
    pl = plan()
    key = next((k for k in pl["missing"] if system.MODEL_SETS[k].get("gated")), pl["face_key"])
    repo, path, _ = system.MODEL_SETS[key]["files"][-1]
    req = urllib.request.Request(system.HF.format(repo=repo, path=path), headers={"User-Agent": "video-factory", "Range": "bytes=0-0", "Authorization": f"Bearer {tok}"})
    try:
        with tasks._opener.open(req, timeout=30):
            return "ok", "Token dùng được, đã có quyền tải model."
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return "bad", "Token Hugging Face không đúng hoặc đã bị xóa."
        if e.code == 403:
            return "terms", f"Tài khoản Hugging Face của token chưa được cấp quyền tải {system.MODEL_SETS[key]['title'].split(' (')[0]} (chưa bấm đồng ý điều khoản)."
        return "net", f"Hugging Face trả lỗi HTTP {e.code}."
    except Exception as e:  # noqa: BLE001
        return "net", f"Không kết nối được Hugging Face: {e}"


def status() -> dict:
    """What the banner shows: the recommendation, each step, and what the owner must do (if anything)."""
    pl = plan()
    t = next((x for x in tasks.all_tasks() if x["key"] == KEY), None)
    d = config.comfy_dir()
    have_comfy = (d / "main.py").exists()
    state = config.get(KEY + "_state") or ""
    todo = pending(pl)
    faces_done = bool(config.get(KEY + "_done"))
    needs_token = bool(pl["missing"] and any(system.MODEL_SETS[k].get("gated") for k in pl["missing"]))
    steps = [{"title": "Phân tích cấu hình máy", "ok": True, "detail": f"{pl['gpu']} · RAM {pl['ram_gb']} GB → {pl['label']} (đề xuất bởi {pl['by']})"}]
    if pl["local"]:
        steps.append({"title": "ComfyUI trên máy", "ok": True if have_comfy else None, "detail": f"{d} · bản {comfy_version() or '?'}" if have_comfy else "Sẽ tự tìm ComfyUI có sẵn, không có thì tự cài"})
    if pl["face_key"]:
        steps.append({"title": "ComfyUI đủ node cho model giữ mặt", "ok": True if config.get(KEY + "_nodes_ok") else None, "detail": "Đã kiểm tra" if config.get(KEY + "_nodes_ok") else "Sẽ tự kiểm tra, thiếu thì tự cập nhật ComfyUI"})
    if needs_token:
        steps.append({"title": "Token Hugging Face + quyền tải model", "ok": True if config.get(KEY + "_token_ok") and config.get("hf_token") else (False if state.startswith("token") else None),
                      "detail": config.get(KEY + "_msg") if state.startswith("token") else ("Đã có" if config.get("hf_token") else "Bạn cần dán token (hướng dẫn bên dưới)")})
    if pl["api_needed"]:
        steps.append({"title": "API key để tạo ảnh", "ok": False, "detail": "Card máy này không đủ vẽ ảnh trên máy: cần API key của một nhà cung cấp ảnh (hướng dẫn bên dưới)"})
    steps.append({"title": "Tải model đề xuất", "ok": True if not pl["missing"] else None, "detail": "Đủ model" if not pl["missing"] else "Sẽ tự tải: " + ", ".join(pl["missing_titles"])})
    if pl["face_key"]:
        steps.append({"title": "Chạy thử: vẽ chân dung rồi vẽ cảnh giữ đúng mặt", "ok": True if config.get(KEY + "_tested") else None, "detail": "Đạt" if config.get(KEY + "_tested") else "Sẽ tự chạy thử sau khi tải xong"})
    steps.append({"title": "Áp dụng cấu hình đề xuất" + (" và bật giữ mặt nhân vật cho các kênh" if pl["face_key"] else ""), "ok": True if not todo else None,
                  "detail": "Đã áp dụng" if not todo else ("Sẽ đổi: " + "; ".join(f"{c['what']}: {c['now']} → {c['new']}" for c in pl["changes"]) if pl["changes"] else "Tự áp dụng khi các bước trên xong")})
    from .. import providers as prov

    return {
        "eligible": todo, "pending": todo, "done": not todo, "faces": bool(pl["face_key"]), "faces_done": faces_done,
        "skipped": state == "skipped" and todo, "running": bool(t and t["status"] == "running"), "state": state,
        "msg": config.get(KEY + "_msg") or "", "steps": steps, "log": (t or {}).get("log", [])[-12:],
        "changes": pl["changes"], "notes": pl["notes"],
        "plan": {k: pl[k] for k in ("label", "title", "gpu", "ram_gb", "by", "need_gb", "missing_titles", "local", "api_needed")},
        "token_link": f"https://huggingface.co/{pl['gated']}" if pl["gated"] else "", "tokens_link": "https://huggingface.co/settings/tokens",
        "api_names": list(dict.fromkeys(x["key"] for x in prov.catalog("image"))) if pl["api_needed"] else [],
        "test_images": [x.name for x in sorted(TEST_DIR.glob("*.png"))] if TEST_DIR.exists() else [],
    }


# --- actions ------------------------------------------------------------------
def _owner_pid_on_port(port: int) -> int | None:
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL).stdout
    except Exception:  # noqa: BLE001
        return None
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3].upper() == "LISTENING":
            return int(parts[4])
    return None


def _stop_comfy(log) -> None:
    """Stop ComfyUI, the app's own child or one started outside the app from this ComfyUI folder."""
    comfy.stop()
    for _ in range(15):
        if not images.comfy_alive():
            return
        time.sleep(1)
    from urllib.parse import urlparse

    port = urlparse(config.get("comfy_url")).port or 8188
    pid = _owner_pid_on_port(port) if config.IS_WINDOWS else None
    if pid:
        cmd = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine"], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL).stdout
        if "main.py" in cmd or "comfy" in cmd.lower():
            log(f"Tắt ComfyUI đang chạy (PID {pid}) để cập nhật...")
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
            for _ in range(20):
                if not images.comfy_alive():
                    return
                time.sleep(1)
    if images.comfy_alive():
        raise Waiting("comfy_busy", f"Không tắt được ComfyUI đang chạy ở {config.get('comfy_url')} để cập nhật. Hãy tắt cửa sổ ComfyUI đó; app sẽ tự làm tiếp.")


def _start_comfy(log) -> None:
    if images.comfy_alive():
        return
    if not comfy.installed():
        raise RuntimeError("ComfyUI chưa có môi trường Python để chạy.")
    log("Bật ComfyUI...")
    comfy.start()
    for _ in range(240):
        time.sleep(2)
        if images.comfy_alive():
            return
        if comfy._proc and comfy._proc.poll() is not None:
            tail = comfy.LOG_FILE.read_text(encoding="utf-8", errors="replace")[-800:] if comfy.LOG_FILE.exists() else ""
            raise RuntimeError("ComfyUI tắt ngay sau khi khởi động:\n" + tail)
    raise RuntimeError("ComfyUI khởi động quá 8 phút chưa xong. Xem data/comfyui.log.")


def update_comfy(log) -> None:
    """Bring ComfyUI to the newest code the way it was installed: git, the portable updater, or the zip."""
    d = config.comfy_dir()
    _stop_comfy(log)
    log(f"Cập nhật ComfyUI (đang là bản {comfy_version() or '?'})...")
    done = False
    if (d / ".git").exists() and shutil.which("git"):
        try:
            tasks.shell(["git", "-C", d, "pull", "--ff-only"], log)
            done = True
        except Exception as e:  # noqa: BLE001
            log(f"git pull không được ({e}); tải bản mới dạng zip.")
    upd = d.parent / "update" / "update.py"
    if not done and upd.exists() and (d.parent / "python_embeded" / "python.exe").exists():
        try:
            tasks.shell([d.parent / "python_embeded" / "python.exe", upd.name, str(d) + os.sep], log, cwd=upd.parent)
            done = True
        except Exception as e:  # noqa: BLE001
            log(f"Bộ cập nhật của bản portable lỗi ({e}); tải bản mới dạng zip.")
    if not done:
        z = config.TOOLS / "comfyui_update.zip"
        tasks.download(system.COMFY_ZIP, z, log)
        log("Chép mã mới đè lên (giữ nguyên models, custom_nodes, input, output)...")
        tasks.unzip(z, d)
        z.unlink(missing_ok=True)
    py = comfy.python_exe()
    if py:
        log("Cài thư viện ComfyUI bản mới cần...")
        system._pip(py, ["-r", d / "requirements.txt"], log)
    log(f"ComfyUI đã lên bản {comfy_version() or '?'}.")


def _picture_ok(p: Path) -> bool:
    from PIL import Image, ImageStat

    with Image.open(p) as im:
        im = im.convert("RGB")
        return min(im.size) >= 256 and max(ImageStat.Stat(im).stddev) > 8  # not a black / flat (NaN) frame


def smoke_test(log) -> None:
    """A real run of what videos will do: a portrait, then a scene drawn from that portrait."""
    from .. import http

    TEST_DIR.mkdir(parents=True, exist_ok=True)
    for old in TEST_DIR.glob("*.png"):
        old.unlink()
    who = "a plump 8-year-old Vietnamese boy with a round face, buzz cut, faded light-blue T-shirt"
    style = "stylized 3D animated film still, soft cinematic lighting"
    t0 = time.time()
    log("Chạy thử 1/2: vẽ chân dung nhân vật mẫu...")
    wf = images.build_workflow(plan()["workflow"], {"%PROMPT%": f"{style}. Portrait of {who}, head and shoulders, facing the camera, plain light grey background", "%NEGATIVE%": images.ANATOMY_NEG, "%SEED%": 1234, "%WIDTH%": 768, "%HEIGHT%": 768})
    portrait = TEST_DIR / "1_chan_dung.png"
    portrait.write_bytes(images.comfy_run(wf, timeout=1200))
    if not _picture_ok(portrait):
        raise RuntimeError("Ảnh chân dung chạy thử bị đen hoặc trống: model hoặc ComfyUI chưa chạy đúng.")
    log(f"  xong sau {time.time() - t0:.0f} giây (lần đầu lâu vì nạp model)")
    t1 = time.time()
    log("Chạy thử 2/2: vẽ cảnh có nhân vật đó, dùng ảnh chân dung làm mẫu...")
    wf = images.build_workflow(plan()["workflow"], {"%PROMPT%": f"{style}. The same boy runs across a sunny village yard with a kite, full body, wide shot", "%NEGATIVE%": images.ANATOMY_NEG, "%SEED%": 99, "%WIDTH%": 1024, "%HEIGHT%": 576})
    try:
        wf = images.add_references(wf, images._upload_refs([portrait]))
        scene = TEST_DIR / "2_canh_giu_mat.png"
        scene.write_bytes(images.comfy_run(wf, timeout=1200))
    except http.HttpError as e:
        raise RuntimeError(f"ComfyUI từ chối workflow có ảnh tham chiếu: {e}") from e
    if not _picture_ok(scene):
        raise RuntimeError("Ảnh cảnh chạy thử bị đen hoặc trống.")
    log(f"  xong sau {time.time() - t1:.0f} giây. Ảnh chạy thử ở data/local_faces_test.")


def _videos_running() -> bool:
    return any(v["status"] == "running" for v in db.list_videos())


def enable_faces(log) -> None:
    """Every channel draws characters from their portraits on this machine's ComfyUI."""
    for ch in db.list_channels():
        cfg = dict(ch["config"])
        face = cfg.get("face_provider") or ""
        if face and face != "comfyui" and providers.takes_refs(face) and providers.ready(face)[0]:
            log(f"Kênh {ch['name']}: giữ nguyên model giữ mặt đang dùng ({face}).")
            continue
        changed = []
        if face != "comfyui":
            cfg["face_provider"] = "comfyui"
            changed.append("giữ mặt nhân vật = ComfyUI trên máy")
        if cfg.get("image_provider") not in ("", "comfyui", None):
            cfg["image_provider"] = ""  # follow the machine default (ComfyUI): every scene in the same model
            changed.append("nguồn ảnh = theo mặc định (ComfyUI)")
        if changed:
            db.save_channel(ch["id"], ch["name"], cfg)
            log(f"Kênh {ch['name']}: " + ", ".join(changed) + ".")


def apply(log) -> None:
    """Put the machine on its recommended configuration (and faces on, when the model keeps them)."""
    pl = plan(fresh=True)
    system.apply_recommendation(download=False)  # the recommended settings, as the "Áp dụng" button does
    for c in pl["changes"]:
        log(f"Cài đặt: {c['what']}: {c['now']} → {c['new']}")
    if pl["local"]:
        config.save_settings({"comfy_autostart": True})
    if pl["face_key"]:
        config.save_settings({"image_backend": "comfyui", KEY + "_done": True})
        enable_faces(log)


def run(log) -> None:
    if config.rented():
        log("GPU thuê đang bật: mọi model chạy trên máy thuê, máy này không cần tải hay cài model nào.")
        _set_state("", "")
        return
    try:
        _run(log)
    except Waiting as w:
        _set_state(w.state, str(w))
        log("TẠM DỪNG: " + str(w))
    except Exception as e:
        _set_state("error", str(e)[:600])
        raise


def _run(log) -> None:
    pl = plan(fresh=True)
    if not pending(pl):
        _set_state("done", "Máy đang dùng đúng cấu hình đề xuất.")
        log(config.get(KEY + "_msg"))
        return
    _set_state("running", "")
    log(f"Đề xuất cho {pl['gpu']}: {pl['label']}.")
    if pl["local"]:
        # 1) ComfyUI
        if not (config.comfy_dir() / "main.py").exists():
            found = (_running_comfy_dir() if images.comfy_alive() else None) or find_comfy()
            if found:
                log(f"Tìm thấy ComfyUI có sẵn: {found}")
                config.save_settings({"comfy_dir": str(found)})
        if not (config.comfy_dir() / "main.py").exists() and images.comfy_alive():
            raise Waiting("comfy_unknown", f"Có ComfyUI đang chạy ở {config.get('comfy_url')} nhưng app không tìm ra thư mục của nó (để tải model vào). Vào Cài đặt, ô \"Thư mục ComfyUI có sẵn\", dán đường dẫn thư mục chứa main.py rồi bấm Làm tiếp.")
        if not comfy.installed() and not images.comfy_alive():
            log("== Cài ComfyUI")
            system.install_comfy(log)
        log(f"ComfyUI: {config.comfy_dir()} (bản {comfy_version() or '?'})")
        # 2) the nodes the face workflow needs
        if pl["face_key"]:
            _start_comfy(log)
            miss = missing_nodes()
            if miss:
                log("ComfyUI thiếu: " + ", ".join(miss))
                update_comfy(log)
                _start_comfy(log)
                miss = missing_nodes()
                if miss:
                    raise RuntimeError("Đã cập nhật ComfyUI nhưng vẫn thiếu: " + ", ".join(miss) + ". Có thể custom node làm hỏng ComfyUI; xem data/comfyui.log.")
            config.save_settings({KEY + "_nodes_ok": True})
            log("ComfyUI đủ node cho model giữ mặt và ảnh tham chiếu.")
        # 3) token for gated models, disk, then the models
        if pl["missing"]:
            if any(system.MODEL_SETS[k].get("gated") for k in pl["missing"]):
                st, msg = check_token()
                if st != "ok":
                    config.save_settings({KEY + "_token_ok": False})
                    if st == "net":
                        raise RuntimeError(msg)
                    raise Waiting("token_" + st, msg)
                config.save_settings({KEY + "_token_ok": True})
                log(msg)
            need = pl["need_gb"] + 3
            where = comfy.models_dir() if comfy.models_dir().exists() else config.comfy_dir()
            free = shutil.disk_usage(where).free / 1e9
            if free < need:
                raise Waiting("disk", f"Ổ chứa ComfyUI còn {free:.0f} GB, cần khoảng {need:.0f} GB để tải model đề xuất. Dọn bớt ổ đĩa; app sẽ tự làm tiếp khi mở lại hoặc khi bấm Làm tiếp.")
            for k in pl["missing"]:
                log(f"== Tải {system.MODEL_SETS[k]['title'].split(' (')[0]}")
                system.install_models(k)(log)
        else:
            log("Đã có đủ model đề xuất.")
    if pl["api_needed"]:
        raise Waiting("apikey", "Card đồ họa máy này không đủ vẽ ảnh trên máy: nhập API key của một nhà cung cấp ảnh (vd Replicate) để tạo video.")
    # 4) switch only between videos (a video keeps one model from start to end), after a real test
    waited = False
    while _videos_running():
        if not waited:
            log("Chờ video đang làm xong rồi mới chạy thử và chuyển cấu hình (để cả video cùng một kiểu ảnh)...")
            waited = True
        time.sleep(30)
    if pl["face_key"]:
        _start_comfy(log)
        smoke_test(log)
        config.save_settings({KEY + "_tested": True})
    apply(log)
    _set_state("done", "Đã xong: máy đang dùng cấu hình đề xuất.")
    log("XONG." + (" Video mới sẽ vẽ chân dung từng nhân vật trước, rồi vẽ các cảnh theo đúng khuôn mặt đó." if pl["face_key"] else ""))


def start() -> dict:
    return tasks.start(KEY, "Tự thiết lập cấu hình đề xuất cho máy", run)


def auto_start() -> None:
    """Called once when the app starts: get on the recommended configuration without being asked."""
    if config.get(KEY + "_auto") is False or config.rented():
        return
    try:
        if pending(plan(fresh=True)):
            start()
    except Exception:  # noqa: BLE001
        pass


def save_token(token: str) -> dict:
    token = token.strip()
    if not re.fullmatch(r"hf_[A-Za-z0-9]{20,}", token):
        raise ValueError("Token Hugging Face phải bắt đầu bằng hf_ (chép đủ cả dòng ở trang huggingface.co/settings/tokens).")
    config.save_settings({"hf_token": token})
    st, msg = check_token()
    if st in ("bad", "terms"):
        _set_state("token_" + st, msg)
        config.save_settings({KEY + "_token_ok": False})
        return {"ok": False, "state": "token_" + st, "msg": msg}
    start()
    return {"ok": True, "msg": "Đã lưu token, đang thiết lập tiếp."}
