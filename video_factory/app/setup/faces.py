"""Self-setup of free, local face keeping (FLUX 3 Klein + ReferenceLatent on this machine's ComfyUI).

It follows the recommendation for this machine (setup/system.py): when that recommends an image model
that reads character portraits (FLUX 3 Klein on 20-31 GB cards, Klein Base at 1920 px from 32 GB), the app does every step by itself,
in the background, as soon as it starts: find (or install) ComfyUI, update it when it lacks the nodes
the workflow needs, check the Hugging Face token and model access, download the model, run a real
two-picture test (a portrait, then a scene drawn from it), and only then switch the image workflow and
turn face keeping on for the channels. The owner's only part is the token, and the page tells them
exactly how to get it; saving it resumes the setup. Nothing is switched before the test passes.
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


def plan(fresh: bool = False) -> dict | None:
    """What the recommendation for this machine says about images, when it keeps faces locally; else None."""
    global _plan
    if fresh or time.time() - _plan[0] > 120:
        rec = system.current_recommendation()
        wf = rec["settings"].get("image_workflow")
        key = next((k for k, m in system.MODEL_SETS.items() if m.get("workflow") == wf and m.get("keeps_faces")), None)
        p = None
        if key:
            m = system.MODEL_SETS[key]
            edge = int(rec["settings"].get("image_long_edge") or 1344)
            p = {"key": key, "workflow": wf, "title": m["title"].split(" (")[0], "image_long_edge": edge,
                 "comfy_extra_args": rec["settings"].get("comfy_extra_args", ""), "gated": m.get("gated", ""),
                 "full_gb": m.get("full_gb", m["size_gb"]), "gpu": rec["machine"]["gpu"], "by": rec.get("by") or "quy tắc có sẵn",
                 "label": f"{m['title'].split(' (')[0]}, ảnh {'1920 x 1088' if edge == 1920 else '1344 x 768'}"}
        _plan = (time.time(), p)
    return _plan[1]


def eligible() -> bool:
    return plan() is not None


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
    return [f for f in system.MODEL_SETS[plan()["key"]]["files"] if not (comfy.models_dir() / f[2] / Path(f[1]).name).exists()]


def check_token() -> tuple[str, str]:
    """('ok'|'none'|'bad'|'terms'|'net', message), by asking for one byte of a model file."""
    tok = config.get("hf_token")
    if not tok:
        return "none", "Chưa có Hugging Face token."
    repo, path, _ = system.MODEL_SETS[plan()["key"]]["files"][-1]
    req = urllib.request.Request(system.HF.format(repo=repo, path=path), headers={"User-Agent": "video-factory", "Range": "bytes=0-0", "Authorization": f"Bearer {tok}"})
    try:
        with tasks._opener.open(req, timeout=30):
            return "ok", "Token dùng được, đã có quyền tải model."
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return "bad", "Token Hugging Face không đúng hoặc đã bị xóa."
        if e.code == 403:
            return "terms", "Tài khoản Hugging Face của token chưa được cấp quyền tải FLUX 3 Klein (chưa bấm đồng ý điều khoản)."
        return "net", f"Hugging Face trả lỗi HTTP {e.code}."
    except Exception as e:  # noqa: BLE001
        return "net", f"Không kết nối được Hugging Face: {e}"


def status() -> dict:
    """What the page shows: each step, done or not, and what the owner must do (if anything)."""
    pl = plan()
    el = pl is not None
    t = next((x for x in tasks.all_tasks() if x["key"] == KEY), None)
    d = config.comfy_dir()
    have_comfy = (d / "main.py").exists()
    miss_files = (model_files_missing() if have_comfy else system.MODEL_SETS[pl["key"]]["files"]) if el else []
    state = config.get(KEY + "_state") or ""
    done = bool(config.get(KEY + "_done"))
    steps = [
        {"title": "Cấu hình đề xuất cho máy này", "ok": el, "detail": f"{pl['gpu']} → {pl['label']} (đề xuất bởi {pl['by']})" if el else ""},
        {"title": "ComfyUI trên máy", "ok": True if have_comfy else None, "detail": f"{d} · bản {comfy_version() or '?'}" if have_comfy else "Sẽ tự tìm ComfyUI có sẵn, không có thì tự cài"},
        {"title": "ComfyUI đủ node cho model giữ mặt", "ok": True if config.get(KEY + "_nodes_ok") else None, "detail": "Đã kiểm tra" if config.get(KEY + "_nodes_ok") else "Sẽ tự kiểm tra, thiếu thì tự cập nhật ComfyUI"},
        {"title": "Token Hugging Face + quyền tải model", "ok": True if config.get(KEY + "_token_ok") and config.get("hf_token") else (False if state in ("token_none", "token_bad", "token_terms") else None), "detail": config.get(KEY + "_msg") if state.startswith("token") else ("Đã có" if config.get("hf_token") else "Bạn cần dán token (hướng dẫn bên dưới)")},
        {"title": f"Model {pl['title'] if el else ''} (~{pl['full_gb'] if el else 0} GB)", "ok": True if not miss_files else None, "detail": "Đủ file" if not miss_files else f"Còn {len(miss_files)} file sẽ tự tải"},
        {"title": "Chạy thử: vẽ chân dung rồi vẽ cảnh giữ đúng mặt", "ok": True if config.get(KEY + "_tested") else None, "detail": "Đạt" if config.get(KEY + "_tested") else "Sẽ tự chạy thử sau khi tải xong"},
        {"title": "Bật cho các kênh", "ok": True if done else None, "detail": "Đã bật: ảnh vẽ trên máy, giữ mặt nhân vật bằng ComfyUI" if done else "Tự bật sau khi chạy thử đạt"},
    ]
    return {
        "eligible": el, "done": done, "skipped": state == "skipped" and not done, "running": bool(t and t["status"] == "running"), "state": state,
        "msg": config.get(KEY + "_msg") or "", "steps": steps, "log": (t or {}).get("log", [])[-12:],
        "token_link": f"https://huggingface.co/{pl['gated'] if el else ''}", "plan": pl, "tokens_link": "https://huggingface.co/settings/tokens",
        "test_images": [p.name for p in sorted(TEST_DIR.glob("*.png"))] if TEST_DIR.exists() else [],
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


def enable(log) -> None:
    """Switch the machine and every channel to local images with local face keeping."""
    pl = plan()
    config.save_settings({"image_backend": "comfyui", "image_workflow": pl["workflow"], "image_long_edge": pl["image_long_edge"],
                          "comfy_extra_args": pl["comfy_extra_args"], "comfy_autostart": True, KEY + "_done": True})
    log(f"Cài đặt theo đề xuất cho máy này: ảnh vẽ trên máy bằng {pl['label']} ({pl['workflow']}).")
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


def run(log) -> None:
    try:
        _run(log)
    except Waiting as w:
        _set_state(w.state, str(w))
        log("TẠM DỪNG: " + str(w))
    except Exception as e:
        _set_state("error", str(e)[:600])
        raise


def _run(log) -> None:
    if plan(fresh=True) is None:
        _set_state("not_eligible", "Đề xuất cho máy này không có model giữ mặt nhân vật chạy trên máy (cần card từ 20 GB VRAM).")
        log(config.get(KEY + "_msg"))
        return
    _set_state("running", "")
    log(f"Theo đề xuất cho {plan()['gpu']}: {plan()['label']}.")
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
    # 2) the nodes the workflow needs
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
    log("ComfyUI đủ node cho FLUX 3 Klein và ảnh tham chiếu.")
    # 3) token and model access
    if model_files_missing():
        st, msg = check_token()
        if st != "ok":
            config.save_settings({KEY + "_token_ok": False})
            if st == "net":
                raise RuntimeError(msg)
            raise Waiting("token_" + st, msg)
        config.save_settings({KEY + "_token_ok": True})
        log(msg)
        # 4) disk, then the model
        pl = plan()
        need = pl["full_gb"] * len(model_files_missing()) / len(system.MODEL_SETS[pl["key"]]["files"]) + 3
        free = shutil.disk_usage(comfy.models_dir() if comfy.models_dir().exists() else config.comfy_dir()).free / 1e9
        if free < need:
            raise Waiting("disk", f"Ổ chứa ComfyUI còn {free:.0f} GB, cần khoảng {need:.0f} GB để tải model. Dọn bớt ổ đĩa; app sẽ tự làm tiếp khi mở lại hoặc khi bấm Làm tiếp.")
        log(f"== Tải model {pl['title']}")
        system.install_models(pl["key"])(log)
    else:
        config.save_settings({KEY + "_token_ok": bool(config.get("hf_token"))})
        log(f"Đã có đủ file model {plan()['title']}.")
    # 5) a real test, while no video is drawing (the switch must not land in the middle of a video)
    waited = False
    while _videos_running():
        if not waited:
            log("Chờ video đang làm xong rồi mới chạy thử và chuyển model (để cả video cùng một kiểu ảnh)...")
            waited = True
        time.sleep(30)
    _start_comfy(log)
    smoke_test(log)
    config.save_settings({KEY + "_tested": True})
    # 6) switch
    enable(log)
    _set_state("done", "Đã xong: các video mới vẽ ảnh trên máy và giữ mặt nhân vật.")
    log("XONG. Video mới sẽ vẽ chân dung từng nhân vật trước, rồi vẽ các cảnh theo đúng khuôn mặt đó.")


def start() -> dict:
    return tasks.start(KEY, "Tự thiết lập giữ mặt nhân vật trên máy", run)


def auto_start() -> None:
    """Called once when the app starts: do the whole setup without being asked, on machines that can."""
    if config.get(KEY + "_done") or config.get(KEY + "_auto") is False:
        return
    try:
        if eligible():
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
