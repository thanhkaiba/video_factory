"""Rent one Vast box for H3 + Klein pictures (owner 2026-12-13: "Gen ảnh trên vast.ai luôn cho đẹp" ... "Ok") and leave it
up: its address and token go to vast_box2.json; the box deletes itself at VF_MAX_HOURS (1.5) or 15 idle minutes, and
box_run.py returns it when its work is done."""
import os, sys, time, json
from pathlib import Path
os.environ.setdefault("VF_DATA_DIR", "D:/VideoFactory/data")
sys.path.insert(0, str(Path(__file__).resolve().parents[2])); sys.stdout.reconfigure(encoding="utf-8")
from app import config, rent
S = Path(__file__).parent
OVR = {"gpu_image": "ghcr.io/thanhkaiba/vf-gpu:sha-c16afc2e54fd", "gpu_type": "RTX PRO 6000 WS, RTX PRO 6000 S", "gpu_max_price": 1.6,
       "gpu_max_hours": 1.5, "gpu_idle_minutes": 15, "gpu_min_ram_gb": 96, "gpu_min_inet_mbps": 1000, "gpu_disk_gb": 250, "gpu_rank_hours": 1.5,
       "gpu_image_model": "flux3"}
_get = config.get; config.get = lambda k: OVR[k] if k in OVR else _get(k)
rent.STATE = S / "vast_box2.json"; rent.enabled = lambda: True; rent.needed_features = lambda *a, **k: set()
def log(m): print(time.strftime("%H:%M:%S"), m, flush=True)
t0 = time.time()
try:
    rent.ensure(log, features={"h3", "images"})
    log(f"sẵn sàng sau {(time.time() - t0) / 60:.1f} phút")
    # wait for the pictures' models too (pulled after the boot)
    for _ in range(60):
        h = rent._health(rent._s["base"], rent._s["token"])
        if {"h3", "images"} <= set(h.get("features") or []): log("có đủ h3 + images"); break
        time.sleep(20)
    rent._write_state()
except Exception as e:  # noqa: BLE001
    log(f"LỖI: {type(e).__name__}: {str(e)[:400]}")
