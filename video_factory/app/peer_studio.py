"""Interactive Peer GPU Borrowing (multi-hour leases + remote ComfyUI Prompt Studio)
and Multi-Platform Channel Branding (Cover / Avatar generator, sync, and AI Suggest).
"""
from __future__ import annotations

import base64
import io
import json
import random
import re
import threading
import time
import urllib.request
import uuid
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from . import config, db, http, llm, peers, providers, ytprofile
from .pipeline import facebook, fonts, images

_lock = threading.Lock()
_keeper_started = False
_active_draws: dict[str, dict] = {}
_brand_tasks: dict[str, dict] = {}

# ------------------------------------------------------------------ Catalogs
WORKFLOW_CATALOG = [
    {
        "id": "z_image_turbo_fp8.json",
        "label": "Z-Image Turbo FP8",
        "desc": "Nhanh, nhẹ (~12GB VRAM), hợp vẽ thử nghiệm & số lượng nhiều",
        "supports_refs": False,
    },
    {
        "id": "z_image_turbo.json",
        "label": "Z-Image Turbo BF16",
        "desc": "Sắc nét, tốc độ nhanh (16GB+ VRAM)",
        "supports_refs": False,
    },
    {
        "id": "flux3_klein_int8.json",
        "label": "FLUX 3 Klein INT8",
        "desc": "Giữ khuôn mặt theo ảnh mẫu, chi tiết tốt (12–16GB VRAM)",
        "supports_refs": True,
    },
    {
        "id": "flux3_klein.json",
        "label": "FLUX 3 Klein BF16",
        "desc": "Chất lượng FLUX 3 cao, hỗ trợ ảnh tham chiếu (20GB+ VRAM)",
        "supports_refs": True,
    },
    {
        "id": "flux3_klein_base.json",
        "label": "FLUX 3 Klein Base (50 steps)",
        "desc": "Bản đầy đủ 50 bước, ánh sáng & chi tiết sâu (20GB+ VRAM)",
        "supports_refs": True,
    },
    {
        "id": "qwen_image_2_1_turbo.json",
        "label": "Qwen-Image 2.1 Turbo",
        "desc": "8 bước siêu nhanh, bố cục chuẩn & hỗ trợ ảnh mẫu",
        "supports_refs": True,
    },
    {
        "id": "qwen_image_2_1.json",
        "label": "Qwen-Image 2.1 INT8",
        "desc": "Ảnh rất đẹp, hiểu prompt phức tạp & vẽ chữ tốt",
        "supports_refs": True,
    },
    {
        "id": "qwen_image_2_1_bf16.json",
        "label": "Qwen-Image 2.1 BF16",
        "desc": "Bản đầy đủ chất lượng tối đa (24GB+ VRAM)",
        "supports_refs": True,
    },
]

PROMPT_STYLES = [
    {"id": "raw", "label": "Tự do (Giữ nguyên prompt)", "suffix": ""},
    {
        "id": "cinematic",
        "label": "Điện ảnh thực tế (Cinematic)",
        "suffix": "cinematic film still, dramatic natural lighting, 35mm lens, shallow depth of field, rich realistic textures, high contrast, ultra-detailed",
    },
    {
        "id": "3d_pixar",
        "label": "Hoạt hình 3D ấm áp (Pixar / Animation)",
        "suffix": "stylized 3D animated feature film look, warm expressive studio lighting, tactile materials, charming character appeal, crisp depth",
    },
    {
        "id": "anime",
        "label": "Anime / Minh hoạ Ghibli sắc nét",
        "suffix": "masterpiece anime illustration, lush hand-painted background, atmospheric golden-hour light, crisp clean linework, vibrant palette",
    },
    {
        "id": "youtube_banner",
        "label": "Ảnh bìa / Poster Kênh nổi bật",
        "suffix": "wide panoramic channel banner key art, main subject centered inside the middle horizontal safe band, calm clean edges, vivid colors",
    },
    {
        "id": "avatar_logo",
        "label": "Avatar / Biểu tượng Kênh tối giản",
        "suffix": "square centered iconic emblem portrait, bold clean silhouette, strong contrast, readable at tiny avatar size, studio rim light",
    },
    {
        "id": "historical",
        "label": "Cổ trang / Lịch sử sơn dầu",
        "suffix": "epic historical painting, authentic period details, chiaroscuro lighting, rich atmospheric depth, fine brushwork",
    },
    {
        "id": "explainer",
        "label": "Đồ hoạ Khoa học / Kinh tế hiện đại",
        "suffix": "clean modern editorial concept illustration, crisp lighting, clear focal subject, rich contrast, magazine cover quality",
    },
]

ASPECT_PRESETS = [
    {"id": "16:9", "label": "16:9 Ngang · Video / Ảnh bìa (1344×768)", "width": 1344, "height": 768},
    {"id": "16:9_hd", "label": "16:9 Full HD (1920×1088)", "width": 1920, "height": 1088},
    {"id": "9:16", "label": "9:16 Dọc · Shorts / Reels / TikTok (768×1344)", "width": 768, "height": 1344},
    {"id": "1:1", "label": "1:1 Vuông · Avatar / Post (1024×1024)", "width": 1024, "height": 1024},
    {"id": "21:9", "label": "21:9 Điện ảnh rộng (1536×640)", "width": 1536, "height": 640},
    {"id": "3:1", "label": "3:1 Header X / Banner ngang (1536×512)", "width": 1536, "height": 512},
]

PLATFORM_BRAND_SPECS = {
    "youtube": {
        "cover_draw": (1344, 768),
        "cover_out": (2560, 1440),
        "avatar_out": (800, 800),
        "cover_hint": "2560×1440 (16:9 · vùng an toàn giữa)",
        "avatar_hint": "800×800 (1:1)",
    },
    "facebook": {
        "cover_draw": (1344, 768),
        "cover_out": (1640, 924),
        "avatar_out": (800, 800),
        "cover_hint": "1640×924 (Bìa Fanpage HD)",
        "avatar_hint": "800×800 (1:1)",
    },
    "tiktok": {
        "cover_draw": (1344, 768),
        "cover_out": (1600, 900),
        "avatar_out": (800, 800),
        "cover_hint": "1600×900 (Header / Promo kênh)",
        "avatar_hint": "800×800 (1:1)",
    },
    "spotify": {
        "cover_draw": (1344, 768),
        "cover_out": (1600, 900),
        "avatar_out": (1400, 1400),
        "cover_hint": "1600×900 (Banner Show)",
        "avatar_hint": "1400×1400 (Bìa Podcast chuẩn)",
    },
    "apple_music": {
        "cover_draw": (1344, 768),
        "cover_out": (1600, 900),
        "avatar_out": (1400, 1400),
        "cover_hint": "1600×900 (Banner Kênh)",
        "avatar_hint": "1400×1400 (Podcast Art chuẩn)",
    },
    "instagram": {
        "cover_draw": (1344, 768),
        "cover_out": (1600, 900),
        "avatar_out": (800, 800),
        "cover_hint": "1600×900 (Ảnh bìa nhận diện)",
        "avatar_hint": "800×800 (1:1)",
    },
    "x": {
        "cover_draw": (1536, 512),
        "cover_out": (1500, 500),
        "avatar_out": (800, 800),
        "cover_hint": "1500×500 (3:1 Header X)",
        "avatar_hint": "800×800 (1:1)",
    },
}


def _draws_dir() -> Path:
    d = Path(config.DATA) / "peer_draws"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _leases_file() -> Path:
    return _draws_dir() / "leases.json"


def _history_file() -> Path:
    return _draws_dir() / "history.json"


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _fmt_remaining(sec: float) -> str:
    s = max(0, int(sec))
    h, rem = divmod(s, 3600)
    m = rem // 60
    if h > 0:
        return f"{h}h {m:02d}p"
    if m > 0:
        return f"{m} phút"
    return f"{s}s"


# ------------------------------------------------------------------ 1. Multi-hour Peer Borrowing
def _load_raw_leases() -> dict[str, dict]:
    raw = _read_json(_leases_file(), {})
    return raw if isinstance(raw, dict) else {}


def _save_raw_leases(data: dict[str, dict]) -> None:
    _write_json(_leases_file(), data)


def _find_peer(url_or_name: str, force: bool = False) -> dict | None:
    target = str(url_or_name or "").strip().rstrip("/")
    if not target:
        return None
    for attempt in ([force] if force else [False, True]):
        for p in peers.scan(force=attempt):
            if p.get("url", "").rstrip("/") == target or p.get("name") == target or p.get("ip") == target:
                return p
    return None


def _peer_headers() -> dict:
    me = peers.card_name()
    return {"X-VF-Peer": me.encode("ascii", "replace").decode()}


def _renew_one(entry: dict) -> bool:
    """Send a lease renewal to the lender so older builds (1h cap / 10m idle timeout) stay held until target_until."""
    now = time.time()
    left_min = max(1.0, (float(entry.get("target_until") or 0) - now) / 60.0)
    me = peers.card_name()
    url = str(entry.get("url") or "").rstrip("/")
    if not url:
        return False
    try:
        got = peers._post(
            f"{url}/api/peer/lease",
            {"who": me, "minutes": round(left_min, 1), "manual": True},
            _peer_headers(),
            timeout=15,
        )
        until = float(got.get("until") or (now + 3600))
        entry["lender_until"] = until
        entry["renewed_at"] = now
        entry["last_error"] = ""
        peers._mine[url] = max(until, float(entry.get("target_until") or until))
        peers._granted[url] = now
        return True
    except Exception as e:  # noqa: BLE001
        entry["last_error"] = str(e)[:200]
        return False


def _ensure_keeper() -> None:
    global _keeper_started
    if _keeper_started:
        return
    _keeper_started = True

    def loop() -> None:
        while True:
            time.sleep(90)
            now = time.time()
            with _lock:
                leases = _load_raw_leases()
                to_check = [dict(v) for k, v in leases.items() if float(v.get("target_until") or 0) > now]
            changed = []
            for item in to_check:
                # Renew every 4 minutes or whenever lender_until is <3 minutes away
                if (now - float(item.get("renewed_at") or 0) >= 240) or (float(item.get("lender_until") or 0) - now <= 180):
                    # (still borrowed? the owner may have returned it since the list was read: a renewal then would lend
                    # the machine again with nothing here that knows it)
                    with _lock:
                        cur = _load_raw_leases().get(item["url"])
                        if not cur or float(cur.get("target_until") or 0) <= time.time():
                            continue
                        if _renew_one(item):
                            changed.append(item)
            if changed:
                with _lock:
                    cur = _load_raw_leases()
                    for item in changed:
                        u = item["url"]
                        if u in cur and float(cur[u].get("target_until") or 0) > time.time():
                            cur[u].update(lender_until=item["lender_until"], renewed_at=item["renewed_at"], last_error="")
                    _save_raw_leases(cur)

    threading.Thread(target=loop, daemon=True, name="peer-lease-keeper").start()


def borrow_peer(url_or_name: str, hours: float = 2.0) -> dict:
    """Borrow a peer machine around for `hours` (0.25 to 24 hours)."""
    try:
        hours = float(hours or 2.0)
    except (TypeError, ValueError):
        hours = 2.0
    hours = max(0.25, min(24.0, hours))
    peer = _find_peer(url_or_name)
    if not peer:
        raise ValueError("Không tìm thấy máy này trong mạng Tailscale. Hãy bấm 'Tìm lại' rồi thử lại.")

    me = peers.card_name()
    url = peer["url"].rstrip("/")
    minutes = round(hours * 60, 1)
    try:
        got = peers._post(
            f"{url}/api/peer/lease",
            {"who": me, "minutes": minutes, "manual": True},
            _peer_headers(),
            timeout=20,
        )
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001 - the machine did not answer, or refused: said on the page
        raise ValueError(f"Máy {peer.get('name') or url} không cho mượn được: {str(e)[:160]}") from None
    now = time.time()
    target_until = now + hours * 3600.0
    lender_until = float(got.get("until") or (now + min(hours * 3600.0, 3600.0)))
    entry = {
        "url": url,
        "name": peer.get("name") or peer.get("host") or url,
        "host": peer.get("host") or "",
        "ip": peer.get("ip") or "",
        "comfy_url": peer.get("comfy_url") or "",
        "gpu": peer.get("gpu") or "",
        "version": peer.get("version") or "",
        "hours": hours,
        "started_at": now,
        "renewed_at": now,
        "target_until": target_until,
        "lender_until": lender_until,
        "last_error": "",
    }
    with _lock:
        leases = _load_raw_leases()
        leases[url] = entry
        _save_raw_leases(leases)
    peers._mine[url] = max(lender_until, target_until)
    peers._granted[url] = now
    _ensure_keeper()
    # Force quick refresh of peer cache in background so UI reflects `lent_to`
    threading.Thread(target=lambda: peers.scan(force=True), daemon=True).start()
    return _enrich_lease(entry)


def return_peer(url_or_name: str) -> dict:
    """Release an active manual lease early."""
    target = str(url_or_name or "").strip().rstrip("/")
    removed = None
    with _lock:
        leases = _load_raw_leases()
        for k, v in list(leases.items()):
            if k.rstrip("/") == target or v.get("name") == target or v.get("ip") == target:
                removed = leases.pop(k)
        _save_raw_leases(leases)
    url = (removed or {}).get("url") or (target if target.startswith("http") else "")
    if url:
        peers._mine.pop(url, None)
        try:
            peers._post(f"{url}/api/peer/release", {"who": peers.card_name()}, _peer_headers(), timeout=8)
        except Exception:  # noqa: BLE001 - older peers have no /api/peer/release; lease expires on idle
            pass
    return {"ok": True, "released": (removed or {}).get("name") or target}


def _enrich_lease(entry: dict) -> dict:
    now = time.time()
    rem = max(0.0, float(entry.get("target_until") or 0) - now)
    around = {p["url"].rstrip("/"): p for p in peers.scan(force=False)}
    board_map = {b.get("name"): b for b in (peers._board.get("rows") or [])}
    live = around.get(entry["url"].rstrip("/")) or {}
    b_row = board_map.get(entry.get("name")) or {}
    g = ((b_row.get("stats") or {}).get("gpus") or [{}])[0]
    return {
        **entry,
        "online": bool(live),
        "comfy_up": bool(live.get("comfy_up", True)),
        "comfy_url": live.get("comfy_url") or entry.get("comfy_url") or "",
        "gpu": (g.get("name", "").replace("NVIDIA GeForce ", "").replace("NVIDIA ", "") or live.get("gpu") or entry.get("gpu") or ""),
        "gpu_temp": g.get("temp"),
        "gpu_util": g.get("util"),
        "vram_used_gb": g.get("mem_used_gb"),
        "vram_total_gb": g.get("mem_total_gb"),
        "remaining_sec": int(rem),
        "remaining_text": _fmt_remaining(rem),
    }


def list_leases() -> list[dict]:
    now = time.time()
    changed = False
    with _lock:
        leases = _load_raw_leases()
        for k in list(leases.keys()):
            if float(leases[k].get("target_until") or 0) <= now:
                leases.pop(k, None)
                changed = True
        if changed:
            _save_raw_leases(leases)
        active = list(leases.values())
    if active:
        _ensure_keeper()
    out = [_enrich_lease(e) for e in active]
    out.sort(key=lambda x: -float(x.get("target_until") or 0))
    return out


# ------------------------------------------------------------------ 2. Remote Model Probing & Prompt Studio
def _workflow_entries() -> list[dict]:
    known = {w["id"]: dict(w) for w in WORKFLOW_CATALOG}
    out = []
    for wid in images.list_workflows("image"):
        if wid in known:
            out.append(known[wid])
        else:
            out.append({
                "id": wid,
                "label": wid.replace(".json", "").replace("_", " ").title(),
                "desc": "Workflow ComfyUI tuỳ chỉnh",
                "supports_refs": wid in images.REF_WORKFLOWS,
            })
    return out


def probe_comfy_models(comfy_url: str) -> dict:
    """Check which image workflows are ready on `comfy_url` (either a borrowed peer or local ComfyUI)."""
    comfy_url = str(comfy_url or "").strip().rstrip("/")
    entries = _workflow_entries()
    if not comfy_url:
        return {"comfy_up": False, "vram_gb": 0, "models": entries, "recommended": entries[0]["id"] if entries else ""}
    comfy_up = False
    vram_gb = 0.0
    try:
        st = http.get_json(comfy_url + "/system_stats", timeout=3.5)
        comfy_up = True
        tot = float(((st.get("devices") or [{}])[0]).get("vram_total") or 0)
        if tot > 0:
            vram_gb = round(tot / (1024 ** 3), 1)
    except Exception:  # noqa: BLE001
        comfy_up = False

    models_out = []
    for w in entries:
        item = {**w, "ready": False, "missing": []}
        if comfy_up:
            try:
                wf = images.build_workflow(w["id"], {"%PROMPT%": "test", "%NEGATIVE%": "", "%SEED%": 1, "%WIDTH%": 1024, "%HEIGHT%": 1024})
                lacks = images._missing_models(comfy_url, wf)
                item["missing"] = lacks
                item["ready"] = len(lacks) == 0
            except Exception as e:  # noqa: BLE001
                item["missing"] = [str(e)[:120]]
        models_out.append(item)

    models_out.sort(key=lambda x: (0 if x["ready"] else 1))
    default_wf = str(config.get("image_workflow") or "")
    rec = next((m["id"] for m in models_out if m["ready"] and m["id"] == default_wf), "")
    if not rec:
        rec = next((m["id"] for m in models_out if m["ready"]), default_wf or (models_out[0]["id"] if models_out else ""))
    return {
        "comfy_up": comfy_up,
        "vram_gb": vram_gb,
        "models": models_out,
        "recommended": rec,
    }


def peer_models(url_or_name: str) -> dict:
    leases = list_leases()
    lease = next((x for x in leases if x["url"].rstrip("/") == str(url_or_name or "").rstrip("/") or x["name"] == url_or_name), None)
    peer = _find_peer(url_or_name) if not lease else None
    comfy_url = (lease or peer or {}).get("comfy_url") or ""
    res = probe_comfy_models(comfy_url)
    return {
        **res,
        "peer": (lease or peer or {}).get("name") or url_or_name,
        "comfy_url": comfy_url,
    }


def enhance_prompt(raw_prompt: str, style_id: str = "raw", cid: int = 0) -> dict:
    """Turn a short Vietnamese or English description into a rich English visual prompt."""
    idea = " ".join(str(raw_prompt or "").split())[:1000]
    if not idea:
        raise ValueError("Hãy nhập ý tưởng hoặc mô tả ngắn trước khi bấm AI tối ưu.")
    style_obj = next((s for s in PROMPT_STYLES if s["id"] == style_id), PROMPT_STYLES[0])
    ch = db.get_channel(int(cid)) if cid else None
    ch_style = str((ch or {}).get("config", {}).get("style_prompt") or "").strip()
    sys_msg = "You are an expert visual director writing vivid, concrete English prompts for FLUX / Qwen image models."
    usr_msg = (
        "Convert and enrich the user's image idea (often in Vietnamese) into ONE clear, concrete English image prompt "
        "(50-95 words). Describe subject, composition, setting, lighting, mood, camera angle, and texture. "
        "Do NOT include markdown or commentary.\n"
        + (f"Target visual preset: {style_obj['suffix']}\n" if style_obj["suffix"] else "")
        + (f"Channel visual style hint: {ch_style}\n" if ch_style else "")
        + f"\nUser idea:\n{idea}"
    )
    try:
        ans = llm.ask_as(
            "visual",
            sys_msg,
            usr_msg,
            {"type": "object", "properties": {"prompt": {"type": "string"}}, "required": ["prompt"]},
            max_tokens=700,
        )
        out = str(ans.get("prompt") or "").strip()
        if len(out) >= 12:
            return {"prompt": out, "by": "ai"}
    except Exception:  # noqa: BLE001
        pass
    parts = [idea]
    if style_obj["suffix"]:
        parts.append(style_obj["suffix"])
    elif ch_style:
        parts.append(ch_style)
    return {"prompt": ", ".join(parts), "by": "template"}


MAX_UPLOAD = 20 * 1024 * 1024   # a picture sent up from the page (a reference, an avatar, a cover)


def _decode_data_url(data_url: str) -> bytes:
    raw = str(data_url or "").split(",", 1)[-1]
    if len(raw) > MAX_UPLOAD * 4 // 3 + 4:
        raise ValueError("Ảnh quá lớn (tối đa 20 MB).")
    return base64.b64decode(raw)


def _draw_on_comfy_endpoint(
    comfy_url: str,
    workflow_name: str,
    prompt: str,
    negative: str,
    width: int,
    height: int,
    seed: int,
    steps: int = 0,
    ref_bytes: bytes | None = None,
    label: str = "Prompt Studio",
) -> bytes:
    """Execute one ComfyUI image workflow strictly on `comfy_url` (never silently falling back to another machine)."""
    width = max(256, min(2560, (int(width) // 16) * 16))
    height = max(256, min(2560, (int(height) // 16) * 16))
    clean_prompt = images.positive(prompt)
    neg_parts = [x for x in [negative.strip().rstrip(","), images.ANATOMY_NEG, images.OBJECT_NEG] if x]
    full_neg = ", ".join(neg_parts)
    wf = images.build_workflow(
        workflow_name,
        {"%PROMPT%": clean_prompt, "%NEGATIVE%": full_neg, "%SEED%": int(seed), "%WIDTH%": width, "%HEIGHT%": height},
    )
    if int(steps or 0) > 0:
        for node in wf.values():
            if isinstance(node, dict) and "Sampler" in str(node.get("class_type")) and isinstance(node.get("inputs", {}).get("steps"), int):
                node["inputs"]["steps"] = int(steps)

    prev_base = getattr(images._tls, "base", None)
    prev_lbl = getattr(images._tls, "label", None)
    own = str(config.get("comfy_url") or "").rstrip("/")
    images._tls.base = comfy_url.rstrip("/") if comfy_url.rstrip("/") != own else None
    images._tls.label = label
    ref_tmp = None
    try:
        if ref_bytes:
            if workflow_name not in images.REF_WORKFLOWS:
                raise ValueError(f"Model {workflow_name} không hỗ trợ ảnh tham chiếu. Hãy chọn FLUX 3 Klein hoặc Qwen-Image 2.1.")
            ref_tmp = _draws_dir() / f"_ref_{uuid.uuid4().hex[:10]}.png"
            Image.open(io.BytesIO(ref_bytes)).convert("RGB").save(ref_tmp, "PNG")
            uploaded_names = images._upload_refs([ref_tmp])
            wf = images.add_references(wf, uploaded_names)
        raw = images._comfy_run(wf, "images", timeout=1800)
        # Validate & normalize to PNG bytes
        buf = io.BytesIO()
        Image.open(io.BytesIO(raw)).convert("RGB").save(buf, "PNG")
        return buf.getvalue()
    finally:
        images._tls.base = prev_base
        images._tls.label = prev_lbl
        if ref_tmp:
            ref_tmp.unlink(missing_ok=True)


def _load_draw_history() -> list[dict]:
    items = _read_json(_history_file(), [])
    return items if isinstance(items, list) else []


def _save_draw_history(items: list[dict]) -> None:
    _write_json(_history_file(), items[:120])


def start_peer_draw(body: dict) -> dict:
    """Queue 1..4 images to be rendered on a borrowed peer machine, HF Token, Rented GPU, Local ComfyUI, API, or Flow."""
    source = str(body.get("source") or "").strip()
    peer_key = str(body.get("peer_url") or body.get("peer") or "").strip()
    if source.startswith("peer:"):
        peer_key = source.split("peer:", 1)[1].strip()
    elif peer_key and not source:
        source = f"peer:{peer_key}"

    lease = None
    target: dict = {}
    comfy_url = ""
    source_label = ""
    model_label_override = ""

    if not source or source.startswith("peer:"):
        if not peer_key:
            raise ValueError("Hãy chọn máy đang mượn hoặc nguồn vẽ ảnh để gửi vẽ.")
        leases = list_leases()
        lease = next(
            (x for x in leases if x["url"].rstrip("/") == peer_key.rstrip("/") or x["name"] == peer_key),
            None,
        )
        target = lease or {}   # only a machine borrowed now: never one making its own video (no experiments on busy workers)
        if not target:
            raise ValueError("Máy này chưa được mượn (hoặc đã hết giờ mượn): hãy mượn máy trước khi vẽ.")
        comfy_url = str(target.get("comfy_url") or "").strip()
        if not comfy_url:
            raise ValueError("Máy mượn chưa có địa chỉ ComfyUI.")
        source = f"peer:{target.get('url') or peer_key}"
        source_label = str(target.get("name") or peer_key)
    elif source == "local":
        comfy_url = str(config.get("comfy_url") or "http://127.0.0.1:8188").strip()
        source_label = "ComfyUI (Máy này)"
    elif source == "rent":
        source_label = "GPU thuê (Vast.ai / RunPod)"
        model_label_override = "FLUX Klein · GPU thuê"
    elif source.startswith("api:"):
        prov_id = source.split("api:", 1)[1].strip()
        prov = providers.get(prov_id)
        if not prov:
            raise ValueError(f"Không tìm thấy nguồn ảnh API '{prov_id}'.")
        ok_ready, why_ready = providers.ready(prov_id)
        if not ok_ready:
            raise ValueError(why_ready)
        source_label = prov.get("label") or prov_id
        model_label_override = prov.get("label") or prov_id
    elif source in ("flow", "flow_auto"):
        source_label = "Google Flow (0 credit)"
        model_label_override = "Nano Banana · Google Flow"
    else:
        raise ValueError(f"Nguồn vẽ ảnh không hợp lệ: {source}")

    raw_prompt = " ".join(str(body.get("prompt") or "").split())[:2000]
    if not raw_prompt:
        raise ValueError("Hãy nhập nội dung Prompt muốn vẽ.")

    style_id = str(body.get("style") or "raw")
    style_obj = next((s for s in PROMPT_STYLES if s["id"] == style_id), PROMPT_STYLES[0])
    ch_id = int(body.get("cid") or 0)
    ch_obj = db.get_channel(ch_id) if ch_id else None
    extra_style = ""
    if style_id == "channel" and ch_obj:
        extra_style = str((ch_obj.get("config") or {}).get("style_prompt") or "").strip()
    elif style_obj["suffix"]:
        extra_style = style_obj["suffix"]

    final_prompt = f"{raw_prompt}, {extra_style}" if extra_style else raw_prompt
    negative = str(body.get("negative_prompt") or "").strip()[:1000]
    workflow = str(body.get("workflow") or config.get("image_workflow") or "z_image_turbo_fp8.json").strip()
    if source.startswith("peer:") or source == "local":
        if not (config.WORKFLOWS / workflow).exists():
            avail = images.list_workflows("image")
            if not avail:
                raise ValueError("Không tìm thấy workflow ảnh nào trong thư mục workflows/.")
            workflow = avail[0]

    aspect_id = str(body.get("aspect") or "")
    preset = next((a for a in ASPECT_PRESETS if a["id"] == aspect_id), None)
    width = int(body.get("width") or (preset["width"] if preset else 1344))
    height = int(body.get("height") or (preset["height"] if preset else 768))
    steps = max(0, min(80, int(body.get("steps") or 0)))
    count = max(1, min(4, int(body.get("count") or 1)))
    base_seed = int(body.get("seed") or 0)
    ref_data = str(body.get("ref_data_url") or "")
    ref_bytes = _decode_data_url(ref_data) if ref_data else None

    created_ids = []
    for idx in range(count):
        did = uuid.uuid4().hex[:12]
        seed = (base_seed + idx) if base_seed > 0 else random.randint(1, 2**31 - 1)
        wf_meta = next((w for w in WORKFLOW_CATALOG if w["id"] == workflow), None)
        rec = {
            "id": did,
            "status": "running",
            "source": source,
            "peer_name": source_label,
            "peer_url": target.get("url") or peer_key or source,
            "comfy_url": comfy_url,
            "workflow": workflow,
            "model_label": model_label_override or (wf_meta["label"] if wf_meta else workflow.replace(".json", "")),
            "style": style_id,
            "prompt": raw_prompt,
            "final_prompt": final_prompt,
            "negative_prompt": negative,
            "width": (width // 16) * 16,
            "height": (height // 16) * 16,
            "steps": steps,
            "seed": seed,
            "started_at": time.time(),
            "ended_at": 0.0,
            "error": "",
            "image_url": "",
        }
        with _lock:
            _active_draws[did] = rec
        created_ids.append(did)

        def worker(job: dict, rbytes: bytes | None = ref_bytes) -> None:
            ref_tmp: Path | None = None
            out_path = _draws_dir() / f"{job['id']}.png"
            try:
                j_src = str(job.get("source") or "")
                if j_src.startswith("peer:"):
                    if lease:
                        _renew_one(dict(lease))
                    for wait_i in range(8):
                        if http.alive(job["comfy_url"].rstrip("/") + "/system_stats"):
                            break
                        if wait_i == 7:
                            raise RuntimeError(f"ComfyUI trên máy {job['peer_name']} chưa bật xong hoặc chưa mở cổng Tailscale. Đợi 15 giây rồi gửi lại.")
                        time.sleep(4.5)
                    png = _draw_on_comfy_endpoint(
                        comfy_url=job["comfy_url"],
                        workflow_name=job["workflow"],
                        prompt=job["final_prompt"],
                        negative=job["negative_prompt"],
                        width=job["width"],
                        height=job["height"],
                        seed=job["seed"],
                        steps=job["steps"],
                        ref_bytes=rbytes,
                        label=f"Prompt Studio: {job['prompt'][:32]}",
                    )
                    out_path.write_bytes(png)
                elif j_src == "local":
                    from .setup import comfy

                    comfy.ensure_running(lambda *_: None)
                    png = _draw_on_comfy_endpoint(
                        comfy_url=job["comfy_url"],
                        workflow_name=job["workflow"],
                        prompt=job["final_prompt"],
                        negative=job["negative_prompt"],
                        width=job["width"],
                        height=job["height"],
                        seed=job["seed"],
                        steps=job["steps"],
                        ref_bytes=rbytes,
                        label=f"Prompt Studio: {job['prompt'][:32]}",
                    )
                    out_path.write_bytes(png)
                elif j_src == "rent":
                    from . import rent

                    rent.ensure(lambda *_: None, {"images"})
                    if rbytes:
                        ref_tmp = _draws_dir() / f"_ref_{job['id']}.png"
                        Image.open(io.BytesIO(rbytes)).convert("RGB").save(ref_tmp, "PNG")
                    prev = getattr(config._run, "vals", None)
                    config._run.vals = {**(config.channel_overrides(ch_obj["config"]) if ch_obj else {}), "gpu_rent": True}
                    try:
                        images.generate(
                            job["final_prompt"],
                            job["negative_prompt"],
                            job["width"],
                            job["height"],
                            out_path,
                            seed=job["seed"],
                            backend="comfyui",
                            refs=[ref_tmp] if ref_tmp else None,
                        )
                    finally:
                        config._run.vals = prev
                elif j_src.startswith("api:"):
                    prov_id = j_src.split("api:", 1)[1].strip()
                    if rbytes:
                        ref_tmp = _draws_dir() / f"_ref_{job['id']}.png"
                        Image.open(io.BytesIO(rbytes)).convert("RGB").save(ref_tmp, "PNG")
                    providers.generate_image(
                        prov_id,
                        job["final_prompt"],
                        job["negative_prompt"],
                        job["width"],
                        job["height"],
                        out_path,
                        refs=[ref_tmp] if ref_tmp else None,
                    )
                elif j_src in ("flow", "flow_auto"):
                    from . import flowdraw

                    if not ch_obj:
                        raise RuntimeError("Chọn một kênh có cấu hình Google Flow (flow_url) để chạy Flow tự động, hoặc dùng chế độ Prompt thủ công Flow để copy/dán ảnh.")
                    if rbytes:
                        ref_tmp = _draws_dir() / f"_ref_{job['id']}.png"
                        Image.open(io.BytesIO(rbytes)).convert("RGB").save(ref_tmp, "PNG")
                    flowdraw.draw(
                        ch_id,
                        ch_obj.get("config") or {},
                        job["final_prompt"],
                        job["width"],
                        job["height"],
                        out_path,
                        refs=[ref_tmp] if ref_tmp else None,
                    )
                job["status"] = "done"
                job["ended_at"] = time.time()
                job["image_url"] = f"/api/studio/peers/draws/{job['id']}/image"
            except Exception as e:  # noqa: BLE001
                job["status"] = "error"
                job["ended_at"] = time.time()
                job["error"] = str(e)[:450]
            finally:
                if ref_tmp:
                    ref_tmp.unlink(missing_ok=True)
                with _lock:
                    hist = [x for x in _load_draw_history() if x.get("id") != job["id"]]
                    hist.insert(0, dict(job))
                    _save_draw_history(hist)
                    _active_draws.pop(job["id"], None)

        threading.Thread(target=worker, args=(rec,), daemon=True, name=f"peer-draw-{did}").start()

    return {"ok": True, "ids": created_ids, "draws": list_peer_draws(limit=24)}


def list_peer_draws(limit: int = 30) -> list[dict]:
    now = time.time()
    with _lock:
        running = [
            {**v, "elapsed": round(now - float(v.get("started_at") or now), 1)}
            for v in _active_draws.values()
        ]
        hist = _load_draw_history()
    running_ids = {r["id"] for r in running}
    finished = []
    for h in hist:
        if h.get("id") in running_ids:
            continue
        if h.get("status") == "done" and not (_draws_dir() / f"{h['id']}.png").exists():
            continue
        elapsed = round(max(0.0, float(h.get("ended_at") or 0) - float(h.get("started_at") or 0)), 1)
        finished.append({**h, "elapsed": elapsed})
    running.sort(key=lambda x: -float(x.get("started_at") or 0))
    return (running + finished)[:limit]


def draw_image_path(draw_id: str) -> Path | None:
    if not re.match(r"^[0-9a-f]{8,24}$", str(draw_id or "")):
        return None
    p = _draws_dir() / f"{draw_id}.png"
    return p if p.is_file() else None


def delete_peer_draw(draw_id: str) -> dict:
    p = draw_image_path(draw_id)
    if p:
        p.unlink(missing_ok=True)
    with _lock:
        _active_draws.pop(draw_id, None)
        hist = [x for x in _load_draw_history() if x.get("id") != draw_id]
        _save_draw_history(hist)
    return {"ok": True}


# ------------------------------------------------------------------ 3. Multi-Platform Channel Branding & AI Suggest
def _brand_dir(cid: int) -> Path:
    d = Path(config.DATA) / "brand" / str(cid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _extract_fb_page_id(url: str, fb_info: dict) -> str:
    if fb_info.get("page_id"):
        return str(fb_info["page_id"])
    m = re.search(r"facebook\.com/(?:profile\.php\?id=)?(\d{8,24})", str(url or ""))
    return m.group(1) if m else ""


def _extract_yt_channel_id(url: str, ch: dict, yt_data: dict) -> str:
    if ch.get("yt_channel_id"):
        return str(ch["yt_channel_id"])
    if yt_data.get("channel_id"):
        return str(yt_data["channel_id"])
    m = re.search(r"(UC[\w-]{20,})", str(url or ""))
    return m.group(1) if m else ""


def platform_art_info(cid: int, pid: str, url: str = "", ch: dict | None = None, fb_info: dict | None = None, yt_data: dict | None = None) -> dict:
    """Resolve current avatar & cover URLs (own or shared fallback) and dimensions for one platform card."""
    ch = ch or db.get_channel(cid) or {}
    fb_info = fb_info if fb_info is not None else facebook.info(cid)
    yt_data = yt_data if yt_data is not None else (ytprofile.load(cid) or {})
    bdir = Path(config.DATA) / "brand" / str(cid)
    ytdir = Path(config.DATA) / "channels" / str(cid)
    spec = PLATFORM_BRAND_SPECS.get(pid, PLATFORM_BRAND_SPECS["youtube"])

    def asset_url(area: str, folder: Path, names: list[str]) -> tuple[str, bool]:
        for nm in names:
            f = folder / nm
            if f.is_file() and f.stat().st_size > 32:
                mt = int(f.stat().st_mtime)
                if area == "yt":
                    stem = Path(nm).stem
                    return f"/api/channels/{cid}/yt/{stem}.jpg?t={mt}", True
                return f"/api/channels/{cid}/asset/{area}/{nm}?t={mt}", True
        return "", False

    # 1. Own avatar
    own_av_candidates = [f"{pid}_avatar.jpg", f"{pid}_avatar.png"]
    if pid == "facebook":
        own_av_candidates.append("fb_avatar.png")
    avatar_url, own_avatar = asset_url("brand", bdir, own_av_candidates)
    if not avatar_url and pid == "youtube":
        avatar_url, own_avatar = asset_url("yt", ytdir, ["avatar.jpg"])
        if not avatar_url and yt_data.get("avatar_url"):
            avatar_url, own_avatar = str(yt_data["avatar_url"]), True
    if not avatar_url and pid == "facebook":
        fb_id = _extract_fb_page_id(url, fb_info)
        if fb_id:
            avatar_url, own_avatar = f"https://graph.facebook.com/{fb_id}/picture?type=large", True

    # Shared channel fallback avatar
    if not avatar_url:
        avatar_url, _ = asset_url("brand", bdir, ["avatar.png", "avatar.jpg", "youtube_avatar.jpg", "fb_avatar.png"])
        if not avatar_url:
            avatar_url, _ = asset_url("yt", ytdir, ["avatar.jpg"])
        if not avatar_url and yt_data.get("avatar_url"):
            avatar_url = str(yt_data["avatar_url"])
        own_avatar = False

    # 2. Own cover / banner
    own_cv_candidates = [f"{pid}_cover.jpg", f"{pid}_cover.png"]
    if pid == "facebook":
        own_cv_candidates.append("fb_cover.png")
    cover_url, own_cover = asset_url("brand", bdir, own_cv_candidates)
    if not cover_url and pid == "youtube":
        cover_url, own_cover = asset_url("yt", ytdir, ["banner.jpg"])
        if not cover_url and yt_data.get("banner_url"):
            cover_url, own_cover = str(yt_data["banner_url"]), True

    # Shared channel fallback cover
    if not cover_url:
        cover_url, _ = asset_url("brand", bdir, ["cover.png", "cover.jpg", "youtube_cover.jpg", "fb_cover.png"])
        if not cover_url:
            cover_url, _ = asset_url("yt", ytdir, ["banner.jpg"])
        if not cover_url and yt_data.get("banner_url"):
            cover_url = str(yt_data["banner_url"])
        own_cover = False

    return {
        "avatar_url": avatar_url,
        "own_avatar": own_avatar,
        "cover_url": cover_url,
        "own_cover": own_cover,
        "cover_hint": spec["cover_hint"],
        "avatar_hint": spec["avatar_hint"],
    }


def ai_suggest_platform(cid: int, pid: str, platform_name: str = "") -> dict:
    """Generate tailored branding & growth suggestions for one channel on a specific social platform."""
    ch = db.get_channel(cid)
    if not ch:
        raise ValueError("Không tìm thấy kênh.")
    cfg = dict(ch.get("config") or {})
    lang = str(cfg.get("language") or "vi")
    niche = str(cfg.get("niche") or cfg.get("topics") or "nội dung sáng tạo").strip()[:400]
    ctype = str(cfg.get("content_type") or "facts")
    style = str(cfg.get("style_prompt") or "").strip()[:300]
    spec = PLATFORM_BRAND_SPECS.get(pid, PLATFORM_BRAND_SPECS["youtube"])
    plat_lbl = platform_name or pid.upper()

    schema = {
        "type": "object",
        "properties": {
            "suggested_handle": {"type": "string"},
            "tagline": {"type": "string"},
            "bio": {"type": "string"},
            "avatar_prompt": {"type": "string"},
            "cover_prompt": {"type": "string"},
            "strategy_tip": {"type": "string"},
        },
        "required": ["suggested_handle", "tagline", "bio", "avatar_prompt", "cover_prompt", "strategy_tip"],
    }
    sys_msg = (
        "You are a multi-platform social media brand director for YouTube, Facebook, TikTok, Instagram, Spotify, "
        "Apple Podcasts and X. Produce crisp, high-converting branding assets."
    )
    usr_msg = (
        f"Channel Name: {ch['name']}\n"
        f"Target Platform: {plat_lbl} (id={pid}, cover size={spec['cover_hint']}, avatar={spec['avatar_hint']})\n"
        f"Audience Language code: {lang}\n"
        f"Content Type: {ctype}\n"
        f"Niche / Pillars: {niche}\n"
        f"Visual Style: {style or 'modern vivid cinematic'}\n\n"
        "Return JSON with:\n"
        "1. `suggested_handle`: clean memorable handle or page title fitting this platform (e.g. @Handle).\n"
        f"2. `tagline`: punchy 3-7 word banner tagline written in language `{lang}`.\n"
        f"3. `bio`: platform-optimized bio/intro (max 160 chars) written in language `{lang}`.\n"
        "4. `avatar_prompt`: 45-70 word ENGLISH image prompt for a square 1:1 profile avatar (bold centered icon/character, readable at small size, no text).\n"
        "5. `cover_prompt`: 55-85 word ENGLISH image prompt for the platform cover/banner (main focal scene centered in the middle safe band, calm edges, no text).\n"
        "6. `strategy_tip`: 1-2 practical sentences in VIETNAMESE advising format, hook, and posting strategy on this platform."
    )
    result = None
    try:
        ans = llm.ask_as("writer", sys_msg, usr_msg, schema, max_tokens=1100)
        if isinstance(ans, dict) and ans.get("avatar_prompt") and ans.get("cover_prompt"):
            result = {
                "suggested_handle": str(ans.get("suggested_handle") or "").strip()[:80],
                "tagline": str(ans.get("tagline") or "").strip()[:90],
                "bio": str(ans.get("bio") or "").strip()[:260],
                "avatar_prompt": str(ans.get("avatar_prompt") or "").strip()[:900],
                "cover_prompt": str(ans.get("cover_prompt") or "").strip()[:900],
                "strategy_tip": str(ans.get("strategy_tip") or "").strip()[:360],
                "by": "ai",
                "updated_at": int(time.time()),
            }
    except Exception:  # noqa: BLE001
        result = None

    if not result:
        slug = re.sub(r"[^A-Za-z0-9]+", "", ch["name"].encode("ascii", "ignore").decode()) or f"Channel{cid}"
        vis = style or ("clean editorial map and data aesthetic, rich dark navy and glowing gold accents" if ctype == "facts"
                        else "warm cinematic story illustration, expressive lighting, rich colors")
        tips = {
            "youtube": "Đăng video dài ≥8 phút với 3 mốc chương rõ ràng; giữ bố cục ảnh bìa tập trung vào dải ngang chính giữa để hiển thị đẹp trên cả TV và điện thoại.",
            "facebook": "Kết hợp đăng Video ngang native và cắt Reels 45–60s gắn link tập đầy đủ dưới bình luận đầu tiên để kéo tương tác tự nhiên.",
            "tiktok": "Mở đầu 2 giây đầu bằng câu hỏi hoặc tình huống cao trào, phụ đề chữ lớn giữa khung hình 9:16.",
            "instagram": "Đồng bộ Reels từ TikTok/Shorts, ghim 3 Reels nhiều view nhất lên đầu lưới trang cá nhân.",
            "spotify": "Xuất chuẩn âm lượng -16 LUFS, dùng ảnh đại diện Podcast có độ tương phản cao dễ nhận diện trên màn hình xe hơi & điện thoại.",
            "apple_music": "Đặt tên tập kèm từ khoá chủ đề rõ ràng để tối ưu tìm kiếm tự nhiên trên Apple Podcasts.",
            "x": "Đăng clip trích đoạn 30–45s kèm 1 nhận định sắc bén và dẫn link tập gốc ở tweet phản hồi.",
        }
        result = {
            "suggested_handle": f"@{slug}" if pid != "facebook" else ch["name"],
            "tagline": (niche.splitlines()[0][:52] if niche else ch["name"]),
            "bio": f"{ch['name']} · {niche.splitlines()[0][:120]}",
            "avatar_prompt": (
                f"Iconic square channel emblem for '{ch['name']}' about {niche[:140]}, {vis}, "
                "one bold centered subject on a clean contrasting backdrop, crisp rim lighting, ultra-readable at small avatar size, no text, no letters"
            ),
            "cover_prompt": (
                f"Wide panoramic channel cover art for '{ch['name']}' about {niche[:160]}, {vis}, "
                "focal subject and storytelling scene composed neatly inside the central horizontal safe band, calm atmospheric outer edges, studio quality, no text, no watermark"
            ),
            "strategy_tip": tips.get(pid, "Đồng bộ nhận diện màu sắc avatar và ảnh bìa xuyên suốt các nền tảng để tăng tỷ lệ nhận diện thương hiệu."),
            "by": "template",
            "updated_at": int(time.time()),
        }

    # Persist suggestion into channel config["platforms"][pid]["suggest"] - read again now: the AI took a while, and a
    # setting saved meanwhile is kept (the old copy saved back would have wiped it)
    ch = db.get_channel(cid) or ch
    cfg = dict(ch.get("config") or {})
    platforms_cfg = dict(cfg.get("platforms") or {}) if isinstance(cfg.get("platforms"), dict) else {}
    cur_entry = dict(platforms_cfg.get(pid) or {}) if isinstance(platforms_cfg.get(pid), dict) else {}
    cur_entry["suggest"] = result
    platforms_cfg[pid] = cur_entry
    cfg["platforms"] = platforms_cfg
    db.save_channel(cid, ch["name"], cfg)
    return result


def _overlay_cover_typography(img: Image.Image, title: str, tagline: str, lang: str, accent: str = "#FFD23F") -> Image.Image:
    """Optionally stamp clean, readable channel title & tagline inside the central safe band of a cover banner."""
    title = " ".join(str(title or "").split())[:48]
    tagline = " ".join(str(tagline or "").split())[:72]
    if not title:
        return img
    w, h = img.size
    rgba = img.convert("RGBA")
    # YouTube shows only the middle 1546x423 of a 2560x1440 banner on every screen: the words fill that band, big
    # enough for a phone, on a soft dark panel cut to the words themselves (2026-12-20: small words on a too-big panel)
    safe_w, safe_h = int(w * 0.60), int(h * 0.29)
    probe = ImageDraw.Draw(rgba)
    font_path, _ = fonts.thumbnail_pick(lang, "")

    def font(px: int):
        return ImageFont.truetype(str(font_path), px) if font_path else ImageFont.load_default()

    title_sz = int(safe_h * (0.46 if tagline else 0.6))
    while title_sz > 24 and probe.textlength(title, font=font(title_sz)) > safe_w * 0.90:
        title_sz = int(title_sz * 0.94)
    tf = font(title_sz)
    sub_sz = max(18, int(title_sz * 0.40))
    sf = font(sub_sz)
    while tagline and sub_sz > 16 and probe.textlength(tagline, font=sf) > safe_w * 0.90:
        sub_sz = int(sub_sz * 0.94)
        sf = font(sub_sz)
    gap = int(title_sz * 0.18)
    tb = probe.textbbox((0, 0), title, font=tf, anchor="lt")
    sb = probe.textbbox((0, 0), tagline, font=sf, anchor="lt") if tagline else (0, 0, 0, 0)
    block_w = max(tb[2] - tb[0], sb[2] - sb[0])
    block_h = (tb[3] - tb[1]) + ((sb[3] - sb[1]) + gap if tagline else 0)
    top = (h - block_h) // 2
    pad_x, pad_y = int(title_sz * 0.55), int(title_sz * 0.32)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(overlay).rounded_rectangle(
        [(w - block_w) // 2 - pad_x, top - pad_y, (w + block_w) // 2 + pad_x, top + block_h + pad_y],
        radius=max(16, title_sz // 3), fill=(8, 12, 22, 150))
    overlay = overlay.filter(ImageFilter.GaussianBlur(max(6, title_sz // 10)))
    rgba = Image.alpha_composite(rgba, overlay)
    draw = ImageDraw.Draw(rgba)
    draw.text((w / 2, top - tb[1]), title, font=tf, anchor="mt", fill="#FFFFFF",
              stroke_width=max(2, title_sz // 22), stroke_fill="#090D16")
    if tagline:
        draw.text((w / 2, top + (tb[3] - tb[1]) + gap - sb[1]), tagline, font=sf, anchor="mt", fill=accent or "#FFD23F",
                  stroke_width=max(1, sub_sz // 18), stroke_fill="#090D16")
    return rgba.convert("RGB")


def _fit_and_encode_jpeg(raw_bytes: bytes, out_size: tuple[int, int], overlay_title: str = "", overlay_tagline: str = "", lang: str = "vi", accent: str = "#FFD23F") -> bytes:
    im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    im = ImageOps.fit(im, out_size, Image.LANCZOS)
    im = ImageEnhance.Color(im).enhance(1.08)
    im = ImageEnhance.Contrast(im).enhance(1.05)
    if overlay_title:
        im = _overlay_cover_typography(im, overlay_title, overlay_tagline, lang, accent)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=91, optimize=True)
    return buf.getvalue()


def save_platform_art_bytes(
    cid: int,
    pid: str,
    kind: str,
    raw_bytes: bytes,
    apply_all: bool = False,
    push_youtube: bool = False,
    overlay_title: str = "",
    overlay_tagline: str = "",
) -> dict:
    """Save uploaded or generated avatar/cover bytes for platform `pid` (and optionally all platforms / YouTube)."""
    ch = db.get_channel(cid)
    if not ch:
        raise ValueError("Không tìm thấy kênh.")
    if kind not in ("avatar", "cover"):
        raise ValueError("Loại ảnh phải là avatar hoặc cover.")
    cfg = ch.get("config") or {}
    lang = str(cfg.get("language") or "vi")
    accent = str(cfg.get("thumb_color") or "#FFD23F")
    bdir = _brand_dir(cid)

    targets = list(PLATFORM_BRAND_SPECS.keys()) if apply_all else [pid]
    saved_urls = {}
    yt_note = ""
    for t_pid in targets:
        spec = PLATFORM_BRAND_SPECS.get(t_pid, PLATFORM_BRAND_SPECS["youtube"])
        out_sz = spec["avatar_out"] if kind == "avatar" else spec["cover_out"]
        jpg = _fit_and_encode_jpeg(
            raw_bytes,
            out_sz,
            overlay_title=overlay_title if kind == "cover" else "",
            overlay_tagline=overlay_tagline if kind == "cover" else "",
            lang=lang,
            accent=accent,
        )
        fname = f"{t_pid}_{kind}.jpg"
        dst = bdir / fname
        dst.write_bytes(jpg)
        saved_urls[t_pid] = f"/api/channels/{cid}/asset/brand/{fname}?t={int(time.time())}"

        if t_pid == "youtube":
            yt_dst = ytprofile.folder(cid) / ("avatar.jpg" if kind == "avatar" else "banner.jpg")
            yt_dst.write_bytes(jpg)
            yd = ytprofile.load(cid)
            yd["avatar" if kind == "avatar" else "banner"] = yt_dst.name
            ytprofile._save(cid, yd)
            if kind == "cover" and push_youtube and ch.get("yt_connected"):
                from .pipeline import youtube

                try:
                    youtube.set_banner(cid, yt_dst)
                    yt_note = "Đã cập nhật ảnh bìa trực tiếp lên kênh YouTube!"
                except Exception as e:  # noqa: BLE001
                    yt_note = f"Đã lưu ảnh bìa tại xưởng (YouTube trả lời: {str(e)[:180]})"

    return {
        "ok": True,
        "kind": kind,
        "platform": pid,
        "urls": saved_urls,
        "url": saved_urls.get(pid) or next(iter(saved_urls.values()), ""),
        "youtube_note": yt_note,
    }


def start_platform_art(cid: int, pid: str, body: dict) -> dict:
    """Start async generation of `avatar` or `cover` for channel `cid` & platform `pid`."""
    ch = db.get_channel(cid)
    if not ch:
        raise ValueError("Không tìm thấy kênh.")
    kind = str(body.get("kind") or "cover")
    if kind not in ("avatar", "cover"):
        raise ValueError("kind phải là avatar hoặc cover.")

    cfg = dict(ch.get("config") or {})
    spec = PLATFORM_BRAND_SPECS.get(pid, PLATFORM_BRAND_SPECS["youtube"])
    prompt = " ".join(str(body.get("prompt") or "").split())[:1600]
    if not prompt:
        niche = str(cfg.get("niche") or cfg.get("topics") or "its main topics")[:200]
        vis = str(cfg.get("style_prompt") or "modern vivid studio aesthetic")[:220]
        if kind == "avatar":
            prompt = f"Iconic square channel avatar emblem for '{ch['name']}' about {niche}, {vis}, one bold centered subject, high contrast, readable at tiny size"
        else:
            prompt = f"Wide panoramic channel cover banner for '{ch['name']}' about {niche}, {vis}, main focal subject inside the central horizontal safe band, calm atmospheric edges"

    tail = (
        "square 1:1 composition, bold centered focal subject, high contrast, readable at small avatar size, no text, no watermark"
        if kind == "avatar"
        else "wide panoramic banner composition, main subject kept inside the central horizontal safe band, calm outer edges, no text, no watermark"
    )
    full_prompt = f"{prompt}, {tail}"
    negative = "text, letters, watermark, logo, signature, frame, border, blurry, low quality"
    draw_w, draw_h = (1024, 1024) if kind == "avatar" else spec["cover_draw"]

    source = str(body.get("source") or "auto").strip()  # "auto" | "local" | "peer:<url>" | "api:<id>" | "rent"
    workflow = str(body.get("workflow") or config.get("image_workflow") or "z_image_turbo_fp8.json").strip()
    apply_all = bool(body.get("apply_all"))
    push_youtube = bool(body.get("push_youtube"))
    overlay_text = bool(body.get("overlay_text"))
    overlay_title = str(body.get("overlay_title") or ch["name"]).strip() if overlay_text else ""
    overlay_tagline = str(body.get("overlay_tagline") or "").strip() if overlay_text else ""

    # Auto-pick active borrowed peer first if source == "auto"
    leases = list_leases()
    if source == "auto":
        if leases:
            source = f"peer:{leases[0]['url']}"
        elif str(config.get("image_backend") or "comfyui") not in ("", "comfyui", "placeholder", "flow"):
            source = f"api:{config.get('image_backend')}"
        else:
            source = "local"

    tid = uuid.uuid4().hex[:12]
    task = {
        "id": tid,
        "cid": cid,
        "pid": pid,
        "kind": kind,
        "source": source,
        "workflow": workflow,
        "prompt": prompt,
        "status": "running",
        "started_at": time.time(),
        "ended_at": 0.0,
        "error": "",
        "url": "",
        "youtube_note": "",
    }
    with _lock:
        _brand_tasks[tid] = task

    def run_task() -> None:
        try:
            raw_bytes: bytes | None = None
            if source.startswith("peer:"):
                p_url = source.split("peer:", 1)[1]
                lease = next((x for x in list_leases() if x["url"].rstrip("/") == p_url.rstrip("/") or x["name"] == p_url), None)
                peer = lease   # only a machine borrowed now (see start_peer_draw)
                if not peer or not peer.get("comfy_url"):
                    raise RuntimeError("Máy này chưa được mượn (hoặc đã hết giờ mượn): hãy mượn máy trước khi vẽ.")
                if lease:
                    _renew_one(dict(lease))
                wf_use = workflow
                if not (config.WORKFLOWS / wf_use).exists():
                    wf_use = images.list_workflows("image")[0]
                raw_bytes = _draw_on_comfy_endpoint(
                    comfy_url=peer["comfy_url"],
                    workflow_name=wf_use,
                    prompt=full_prompt,
                    negative=negative,
                    width=draw_w,
                    height=draw_h,
                    seed=random.randint(1, 2**31 - 1),
                    label=f"Brand {kind}: {ch['name']}",
                )
            elif source.startswith("api:"):
                prov_id = source.split("api:", 1)[1]
                tmp = _draws_dir() / f"_brand_{tid}.png"
                try:
                    providers.generate_image(prov_id, full_prompt, negative, draw_w, draw_h, tmp)
                    raw_bytes = tmp.read_bytes()
                finally:
                    tmp.unlink(missing_ok=True)
            elif source == "rent":
                from . import rent

                rent.ensure(lambda *_: None, {"images"})
                tmp = _draws_dir() / f"_brand_{tid}.png"
                try:
                    prev = getattr(config._run, "vals", None)
                    config._run.vals = {**config.channel_overrides(cfg), "gpu_rent": True}
                    try:
                        images.generate(full_prompt, negative, draw_w, draw_h, tmp, backend="comfyui")
                        raw_bytes = tmp.read_bytes()
                    finally:
                        config._run.vals = prev
                finally:
                    tmp.unlink(missing_ok=True)
            elif source in ("flow", "flow_auto"):
                from . import art as _art

                tmp = _draws_dir() / f"_brand_{tid}.png"
                try:
                    _art._flow(
                        {
                            "cid": cid,
                            "cfg": cfg,
                            "kind": "banner" if kind == "cover" else "avatar",
                            "idea": prompt,
                            "tagline": overlay_tagline,
                        },
                        tmp,
                    )
                    raw_bytes = tmp.read_bytes()
                finally:
                    tmp.unlink(missing_ok=True)
            else:
                from .setup import comfy

                comfy.ensure_running(lambda *_: None)
                wf_use = workflow if (config.WORKFLOWS / workflow).exists() else str(config.get("image_workflow") or "z_image_turbo_fp8.json")
                raw_bytes = _draw_on_comfy_endpoint(
                    comfy_url=str(config.get("comfy_url") or "http://127.0.0.1:8188"),
                    workflow_name=wf_use,
                    prompt=full_prompt,
                    negative=negative,
                    width=draw_w,
                    height=draw_h,
                    seed=random.randint(1, 2**31 - 1),
                    label=f"Brand {kind}: {ch['name']}",
                )

            saved = save_platform_art_bytes(
                cid=cid,
                pid=pid,
                kind=kind,
                raw_bytes=raw_bytes,
                apply_all=apply_all,
                push_youtube=push_youtube,
                overlay_title=overlay_title,
                overlay_tagline=overlay_tagline,
            )
            task["url"] = saved["url"]
            task["youtube_note"] = saved.get("youtube_note") or ""
            task["status"] = "done"
        except Exception as e:  # noqa: BLE001
            task["status"] = "error"
            task["error"] = str(e)[:450]
        finally:
            task["ended_at"] = time.time()

    threading.Thread(target=run_task, daemon=True, name=f"brand-art-{tid}").start()
    return {"ok": True, "task_id": tid, "task": get_platform_art_task(tid)}


def get_platform_art_task(tid: str) -> dict:
    with _lock:
        t = _brand_tasks.get(tid)
        if not t:
            return {"status": "missing"}
        now = time.time()
        elapsed = round((float(t.get("ended_at") or now) - float(t.get("started_at") or now)), 1)
        return {**t, "elapsed": elapsed}


def sync_platform_art(cid: int, pid: str, url: str = "") -> dict:
    """Fetch live avatar & cover from YouTube or Facebook Page into local cache."""
    ch = db.get_channel(cid)
    if not ch:
        raise ValueError("Không tìm thấy kênh.")
    if pid == "youtube":
        yt_id = _extract_yt_channel_id(url, ch, ytprofile.load(cid) or {})
        if yt_id and not ch.get("yt_channel_id"):
            cfg = dict(ch.get("config") or {})
            cfg["yt_public_id"] = yt_id
            db.save_channel(cid, ch["name"], cfg)
        ytprofile.refresh(cid)
        return {"ok": True, "art": platform_art_info(cid, "youtube", url=url)}

    if pid == "facebook":
        p = facebook.page(cid) or {}
        fb_id = _extract_fb_page_id(url, facebook.info(cid))
        if not fb_id:
            raise ValueError("Chưa tìm thấy Page ID của Trang Facebook.")
        bdir = _brand_dir(cid)
        # Fetch public/token avatar
        req = urllib.request.Request(f"https://graph.facebook.com/{fb_id}/picture?type=large&width=800&height=800", headers={"User-Agent": "VideoFactory"})
        with urllib.request.urlopen(req, timeout=15) as r:
            av_bytes = r.read()
        if av_bytes:
            (bdir / "facebook_avatar.jpg").write_bytes(_fit_and_encode_jpeg(av_bytes, (800, 800)))
        if p.get("token"):
            try:
                meta = facebook.call("GET", fb_id, {"fields": "cover"}, p["token"], cid=cid)
                cov_src = ((meta.get("cover") or {}).get("source") or "").strip()
                if cov_src:
                    with urllib.request.urlopen(urllib.request.Request(cov_src, headers={"User-Agent": "VideoFactory"}), timeout=15) as r:
                        cv_bytes = r.read()
                    if cv_bytes:
                        (bdir / "facebook_cover.jpg").write_bytes(_fit_and_encode_jpeg(cv_bytes, (1640, 924)))
            except Exception:  # noqa: BLE001
                pass
        return {"ok": True, "art": platform_art_info(cid, "facebook", url=url)}

    raise ValueError("Đồng bộ tự động hiện hỗ trợ YouTube và Facebook Page; các nền tảng khác hãy bấm Gen hoặc Tải ảnh lên.")


def apply_studio_image(body: dict) -> dict:
    """Save a pasted/uploaded image (e.g. from manual Google Flow) or apply a Prompt Studio draw to a channel/video target."""
    from PIL import ImageOps
    from . import cast, jobs

    target = str(body.get("target") or "save_only").strip()
    draw_id = str(body.get("draw_id") or "").strip()
    data_url = str(body.get("data_url") or "").strip()
    raw_bytes = b""

    if draw_id:
        p = draw_image_path(draw_id)
        if not p:
            raise ValueError("Không tìm thấy ảnh đã vẽ này.")
        raw_bytes = p.read_bytes()
    elif data_url:
        raw_bytes = _decode_data_url(data_url)
    else:
        raise ValueError("Chưa có dữ liệu ảnh (hãy chọn ảnh vừa vẽ hoặc dán ảnh Ctrl+V).")

    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_bytes))).convert("RGB")
    except Exception as e:  # noqa: BLE001
        raise ValueError("File gửi lên không phải định dạng ảnh hợp lệ.") from e

    saved_did = draw_id
    if not saved_did and (target == "save_only" or body.get("save_to_gallery", True)):
        saved_did = uuid.uuid4().hex[:12]
        png_buf = io.BytesIO()
        im.save(png_buf, "PNG")
        (_draws_dir() / f"{saved_did}.png").write_bytes(png_buf.getvalue())
        now = time.time()
        rec = {
            "id": saved_did,
            "status": "done",
            "source": "flow_manual",
            "peer_name": str(body.get("source_label") or "Google Flow / Tải lên")[:60],
            "peer_url": "flow_manual",
            "comfy_url": "",
            "workflow": "manual",
            "model_label": str(body.get("model_label") or "Prompt thủ công · Flow")[:60],
            "style": "raw",
            "prompt": " ".join(str(body.get("prompt") or "Ảnh dán từ Google Flow / máy tính").split())[:500],
            "final_prompt": " ".join(str(body.get("prompt") or "").split())[:500],
            "negative_prompt": "",
            "width": im.width,
            "height": im.height,
            "steps": 0,
            "seed": 0,
            "started_at": now,
            "ended_at": now,
            "error": "",
            "image_url": f"/api/studio/peers/draws/{saved_did}/image",
        }
        with _lock:
            hist = [x for x in _load_draw_history() if x.get("id") != saved_did]
            hist.insert(0, rec)
            _save_draw_history(hist)

    if target == "save_only":
        return {
            "ok": True,
            "target": "save_only",
            "draw_id": saved_did,
            "image_url": f"/api/studio/peers/draws/{saved_did}/image",
            "draws": list_peer_draws(limit=24),
        }

    if target == "brand":
        cid = int(body.get("cid") or 0)
        pid = str(body.get("pid") or "youtube").strip()
        kind = str(body.get("kind") or "cover").strip()
        overlay_on = bool(body.get("overlay_text"))
        ch = db.get_channel(cid)
        if not ch:
            raise ValueError("Không tìm thấy kênh.")
        res = save_platform_art_bytes(
            cid=cid,
            pid=pid,
            kind=kind,
            raw_bytes=raw_bytes,
            apply_all=bool(body.get("apply_all")),
            push_youtube=bool(body.get("push_youtube")),
            overlay_title=str(body.get("overlay_title") or ch["name"]).strip() if overlay_on else "",
            overlay_tagline=str(body.get("overlay_tagline") or "").strip() if overlay_on else "",
        )
        return {**res, "target": "brand", "draw_id": saved_did}

    if target == "scene":
        vid = int(body.get("vid") or 0)
        idx = int(body.get("idx") if body.get("idx") is not None else -1)
        v = db.get_video(vid)
        if not v:
            raise ValueError("Không tìm thấy video.")
        if v.get("status") in ("running", "uploading"):
            raise ValueError("Video đang chạy hoặc đang upload. Tạm dừng / chờ xong rồi áp ảnh cảnh.")
        sb = jobs.load_storyboard(vid)
        if not sb or not (0 <= idx < len(sb.get("scenes") or [])):
            raise ValueError("Không tìm thấy cảnh này trong kịch bản.")
        ch = db.get_channel(v["channel_id"])
        fmt = (ch or {}).get("config", {}).get("format") or "long"
        sz = images.size_for(fmt)
        scene_img = jobs.scene_files(vid, idx)[1]
        scene_img.parent.mkdir(parents=True, exist_ok=True)
        if scene_img.exists():
            jobs.keep_version(scene_img, "studio-draw")
        ImageOps.fit(im, sz, Image.LANCZOS).save(scene_img, "PNG")
        jobs.clip_file(vid, idx).unlink(missing_ok=True)
        db.update_video(vid)
        return {"ok": True, "target": "scene", "vid": vid, "idx": idx, "draw_id": saved_did}

    if target == "thumbnail":
        vid = int(body.get("vid") or 0)
        v = db.get_video(vid)
        if not v:
            raise ValueError("Không tìm thấy video.")
        if v.get("status") == "uploading":
            raise ValueError("Video đang upload. Chờ xong rồi đổi thumbnail.")
        ch = db.get_channel(v["channel_id"])
        short = ((ch or {}).get("config", {}).get("format") == "short")
        sz = (720, 1280) if short else (1280, 720)
        proj = jobs.project_dir(vid)
        proj.mkdir(parents=True, exist_ok=True)
        fitted = ImageOps.fit(im, sz, Image.LANCZOS)
        thumb_jpg = proj / "thumbnail.jpg"
        thumb_bg = proj / "thumb_bg.png"
        if thumb_jpg.exists():
            jobs.keep_version(thumb_jpg, "studio-draw")
        fitted.save(thumb_bg, "PNG")
        fitted.save(thumb_jpg, "JPEG", quality=92, optimize=True)
        db.update_video(vid)
        return {"ok": True, "target": "thumbnail", "vid": vid, "draw_id": saved_did}

    if target == "portrait":
        cid = int(body.get("cid") or 0)
        slug_key = str(body.get("slug") or "").strip()
        who = next((c for c in cast.load(cid) if cast.slug(c["name"]) == slug_key or c["name"] == slug_key), None)
        if not who:
            raise ValueError("Không tìm thấy nhân vật này trong kênh.")
        dst = cast.portrait(cid, who["name"])
        dst.parent.mkdir(parents=True, exist_ok=True)
        ImageOps.fit(im, (1024, 1024), Image.LANCZOS).save(dst, "JPEG", quality=92, optimize=True)
        return {"ok": True, "target": "portrait", "cid": cid, "slug": cast.slug(who["name"]), "draw_id": saved_did}

    raise ValueError(f"Mục tiêu áp ảnh không hợp lệ: {target}")
