"""Shared work kept on the portal's server: channels and videos live there, and whichever allowed machine is
free makes the next video.

    vf/<uid>/channels/<key>            a channel (see handover.py); `workers` = machines the portal allowed for it
    vf/<uid>/hub/rev                   changes whenever a channel changes
    vf/<uid>/hub/catalog               {data, hash, version, by, at}: the choices the portal's forms offer
    vf/<uid>/hub/jobs/<id>             one video: {channel, topic, notes, kind, count, status, worker, local_id,
                                       stage, progress, title, error, youtube_id, publish_at, created, updated}
    vf/<uid>/workers/<wid>/caps        what this machine has (GPU, models, voices, AI, API keys)
    vf/<uid>/workers/<wid>/fit/<key>   {ok, missing, rev}: whether this machine can make that channel's videos

A job is "queued" until a machine takes it (one conditional write, so two machines never take the same one).
From then on it lives on that machine like any of its own videos (the review steps happen there, through
the portal), and this module copies its progress back to the job.

The portal and the machines read little: a machine asks for the channel list only when `hub/rev` changed,
writes what it can do only when that changed, and copies a video's progress only when it moved.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import cloud, config, db

# local status -> the job's status on the server ("queued" there means: no machine has it yet)
STATUS = {"queued": "waiting"}
FINAL = ("published", "cancelled")
_mem: dict = {"caps": None, "caps_at": 0.0, "caps_sent": "", "tasks": None, "rev": "unset", "channels": {}, "fit_sent": "", "cat_at": 0.0, "synced": {}, "known": set()}
_claim = {"at": 0.0}
_lock = threading.Lock()


def _ms() -> int:
    """Now, by the server's clock: these times are compared by other machines and by the portal."""
    return cloud.now_ms()


def _base(cfg: dict) -> str:
    return f"{cfg['url']}/vf/{urllib.parse.quote(cfg['uid'], safe='')}"


def _hash(x) -> str:
    return hashlib.sha1(json.dumps(x, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _myvoices() -> dict:
    try:
        from . import myvoice

        return myvoice.mine()
    except Exception:  # noqa: BLE001
        return {}


def _setting(key: str):
    """This machine's own setting, not the one a channel is overriding for the video being made."""
    return config.load_settings().get(key, config.DEFAULTS.get(key))


# ------------------------------------------------------------------ what this machine can do
def caps() -> dict:
    from . import llm, providers
    from .pipeline import images, tts, vietsub
    from .setup import comfy, system

    g = system.gpu()
    comfy_ok = bool(comfy.installed() or images.comfy_alive())
    models = {k: bool(comfy_ok and system._models_status(k)["ok"]) for k in system.MODEL_SETS}
    owner = {m["workflow"]: k for k, m in system.MODEL_SETS.items() if m.get("workflow")}
    # the image workflows whose models are all here (a list: database keys may not contain ".")
    workflows = sorted(w for w in images.list_workflows() if (models.get(owner[w], False) if w in owner else comfy_ok))
    voices = {}
    for e in tts.ENGINES:
        if e == "dummy":
            continue
        try:
            voices[e] = bool(tts.health(e)[0])
        except Exception:  # noqa: BLE001
            voices[e] = False
    ready = sorted({p["id"] for kind in ("image", "voice", "music", "sfx") for p in providers.catalog(kind) if providers.ready(p["id"])[0]})
    try:
        free = round(shutil.disk_usage(config.DATA).free / 1e9, 1)
    except Exception:  # noqa: BLE001
        free = 0.0
    from . import _version

    return {
        "gpu": g.get("detail", ""), "vram": float(g.get("vram_gb") or 0), "disk_free_gb": free, "version": getattr(_version, "VERSION", ""),
        "comfy": comfy_ok, "models": models, "workflows": workflows, "voices": voices,
        "myvoices": _myvoices(),   # {name: short hash} of "Giọng của tôi" this machine holds
        "musicgen": tts.engine_python("musicgen").exists(), "vietsub": bool(vietsub.installed()),
        "llm": {p: bool(llm.available(p)[0]) for p in llm.PROVIDERS}, "providers": ready,
        "defaults": {**{k: _setting(k) or "" for k in ("image_backend", "image_workflow", "music_backend", "image_long_edge")}, **_ai_defaults()},
        "ai": _ai_status(),
        "one_job": _setting("overlap_jobs") is False and _setting("write_ahead") is False,
        "keep_cool": {"on": bool(_setting("keep_cool")), "hot": _setting("keep_cool_hot") or 85, "ok": _setting("keep_cool_ok") or 78},
    }


def _ai_status() -> dict:
    from . import llm

    try:
        return llm.status()
    except Exception:  # noqa: BLE001 - the portal just does not show it
        return {}



def _ai_defaults() -> dict:
    """The AI this machine writes and reviews with when a channel says "the machine's default"."""
    from . import llm

    try:
        return {"writer": llm.provider_for("writer"), "reviewer": llm.provider_for("reviewer")}
    except Exception:  # noqa: BLE001 - an unreadable setting: the portal just does not name it
        return {}

def missing(cfg: dict, c: dict | None = None) -> list[str]:
    """What this machine lacks to make a video of a channel with these settings ([] = it can)."""
    return list(dict.fromkeys(p["text"] for p in problems(cfg, c)))


def problems(cfg: dict, c: dict | None = None) -> list[dict]:
    """What this machine lacks for a channel, each with what would fix it:
    {"text", "install": installer key or "", "set": {channel setting: value} or {}, "set_label": what that switch means}.
    "install" is something this machine can install by itself; "set" switches the channel to something it has."""
    from . import llm

    c = c or _mem["caps"] or caps()
    cfg = {**db.CHANNEL_DEFAULTS, **cfg}
    out: list[dict] = []
    if cfg.get("content_type") == "vietsub":  # a foreign video with subtitles: no voice, pictures or music are made
        if not c["vietsub"]:
            out.append(_p("Sub video: chưa cài yt-dlp + faster-whisper", "vietsub"))
    elif cfg.get("content_type") == "audiostory":  # an audio story: Whisper (the vietsub engine) and ElevenLabs only
        if not c["vietsub"]:
            out.append(_p("Truyện audio: chưa cài faster-whisper (bộ Sub video)", "vietsub"))
    else:
        _media_problems(cfg, c, out)
    with llm.channel(cfg):
        usable = [p for p in llm.PROVIDERS if c["llm"].get(p)]
        for role, what, key in (("writer", "AI viết", "writer_ai"), ("reviewer", "AI duyệt", "reviewer_ai")):
            p = llm.provider_for(role)
            if not c["llm"].get(p):
                alt = usable[0] if usable else ""
                out.append(_p(f"{what}: {llm.PROVIDERS.get(p, p)} chưa dùng được trên máy", "claude_code" if p == "claude_code" else "",
                              {key: alt} if alt else {}, f"Dùng {llm.PROVIDERS.get(alt, alt).split(' (')[0]} (máy có sẵn)" if alt else ""))
    seen, uniq = set(), []
    for p in out:
        if p["text"] not in seen:
            seen.add(p["text"])
            uniq.append(p)
    return uniq


def _p(text: str, install: str = "", change: dict | None = None, label: str = "") -> dict:
    return {"text": text, "install": install, "set": change or {}, "set_label": label if change else ""}


def _media_problems(cfg: dict, c: dict, out: list[dict]) -> None:
    """Pictures, faces, voice and music."""
    from . import languages, providers
    from .pipeline import images, tts
    from .setup import system

    ready = set(c["providers"])
    api_of = lambda kind: [p for p in providers.catalog(kind) if p["id"] in ready]  # noqa: E731 - providers this machine has a key for
    owner = {m["workflow"]: k for k, m in system.MODEL_SETS.items() if m.get("workflow")}

    def api(pid: str, what: str, key: str, kind: str, extra: list | None = None) -> None:
        if pid in ready:
            return
        alts = (extra or []) + [(p["id"], p["label"]) for p in api_of(kind)]
        alt = alts[0] if alts else None
        out.append(_p(f"{what}: chưa có API key cho {pid}", "", {key: alt[0]} if alt else {}, f"Dùng {alt[1]} (máy có sẵn)" if alt else ""))

    img = cfg.get("image_provider") or c["defaults"]["image_backend"] or "placeholder"
    wf = cfg.get("image_workflow") or c["defaults"]["image_workflow"]
    img_api = api_of("image")
    if img == "comfyui":
        if not c["comfy"]:
            alt = img_api[0] if img_api else None
            out.append(_p("Ảnh: chưa cài ComfyUI", "comfyui", {"image_provider": alt["id"]} if alt else {}, f"Vẽ ảnh qua {alt['label']} (máy có key)" if alt else ""))
        elif wf not in c["workflows"]:
            have = c["workflows"][0] if c["workflows"] else ""
            out.append(_p(f"Ảnh: thiếu model của workflow {wf or '(chưa chọn)'}", f"model_{owner[wf]}" if wf in owner else "",
                          {"image_workflow": have} if have else {}, f"Dùng model ảnh {have} (máy đã có)" if have else ""))
        if cfg.get("quality") == "fhd" and c["vram"] < 24:
            out.append(_p(f"Chất lượng 1920 px cần card ≥ 24 GB VRAM (máy này {c['vram']:.0f} GB)", "", {"quality": "hd"}, "Hạ chất lượng kênh xuống HD"))
        if int(cfg.get("ai_clips") or 0) > 0 and not c["models"].get("wan22_i2v"):
            out.append(_p("Clip AI: thiếu model Wan 2.2", "model_wan22_i2v", {"ai_clips": 0}, "Tắt clip AI của kênh"))
    elif img == "flow":   # Google Flow through the Playwright tool on this machine's Chrome (app/flowdraw.py): no key
        from . import flowdraw

        if not flowdraw.tool_python().exists():
            out.append(_p("Ảnh: chưa cài công cụ Google Flow (tools/flow_web) trên máy này"))
    elif img != "placeholder":
        api(img, "Ảnh", "image_provider", "image", [("comfyui", "ComfyUI trên máy")] if c["comfy"] and c["workflows"] else [])
    face = cfg.get("face_provider") if img != "flow" else ""   # Flow draws the faces from the characters' own pictures
    if face == "comfyui":
        if not (c["comfy"] and wf in images.REF_WORKFLOWS and wf in c["workflows"]):
            out.append(_p("Giữ mặt nhân vật: cần workflow FLUX 3 Klein và đủ model trên máy", "model_flux3", {"face_provider": ""}, "Tắt giữ mặt nhân vật"))
    elif face:
        api(face, "Giữ mặt nhân vật", "face_provider", "image", [("", "tắt giữ mặt")])
    try:
        eng = tts.engine_for(cfg)
        lang_engines = [e for e in languages.get(cfg["language"])["engines"] if c["voices"].get(e)]
    except Exception:  # noqa: BLE001 - a language this version does not know
        eng, lang_engines = cfg.get("tts_engine") or "", []
        out.append(_p(f"Ngôn ngữ {cfg.get('language')} chưa có trên bản app của máy này"))
    voice_alts = [(e, tts.ENGINES.get(e, {}).get("label", e)) for e in lang_engines if e != eng] + [(p["id"], p["label"]) for p in api_of("voice") if p["id"] != eng]
    if eng in c["voices"]:
        # Kokoro is installed by the machine itself the first time a video needs it (tts.ensure_engine): a machine
        # without it yet still takes the channel's videos, or it never gets one to install it for
        if not c["voices"][eng] and eng != "kokoro":
            alt = voice_alts[0] if voice_alts else None
            out.append(_p(f"Giọng đọc: chưa cài/chưa chạy {eng}", f"tts_{eng}" if eng in ("vieneu", "f5vi", "kokoro") else "",
                          {"tts_engine": alt[0], "tts_voice": ""} if alt else {}, f"Đọc bằng {alt[1]} (máy có sẵn)" if alt else ""))
        ref = cfg.get("tts_ref_audio")
        if ref and eng in ("vieneu", "f5vi") and not (config.DATA / "voices" / ref).exists():
            out.append(_p(f"Giọng đọc: thiếu file giọng mẫu {ref} trên máy", "", {"tts_ref_audio": ""}, "Bỏ giọng mẫu, dùng giọng có sẵn"))
    elif eng and eng != "dummy" and eng not in ready:
        alt = voice_alts[0] if voice_alts else None
        out.append(_p(f"Giọng đọc: chưa có API key cho {eng}", "", {"tts_engine": alt[0], "tts_voice": ""} if alt else {}, f"Đọc bằng {alt[1]} (máy có sẵn)" if alt else ""))
    mus = cfg.get("music_provider") or c["defaults"]["music_backend"] or "none"
    music_alts = ([("comfyui", "ACE-Step trên máy")] if c["comfy"] and c["models"].get("ace_step") else []) \
        + ([("local_musicgen", "MusicGen trên máy")] if c["musicgen"] else []) + [(p["id"], p["label"]) for p in api_of("music")] + [("library", "thư mục nhạc data/music của máy")]
    music_alts = [a for a in music_alts if a[0] != mus]
    m_alt = music_alts[0] if music_alts else None
    m_set, m_label = ({"music_provider": m_alt[0]}, f"Dùng {m_alt[1]}") if m_alt else ({}, "")
    if mus == "comfyui" and not (c["comfy"] and c["models"].get("ace_step")):
        out.append(_p("Nhạc: thiếu model ACE-Step", "model_ace_step" if c["comfy"] else "comfyui", m_set, m_label))
    elif mus == "local_musicgen" and not c["musicgen"]:
        out.append(_p("Nhạc: chưa cài MusicGen", "music_local", m_set, m_label))
    elif mus not in ("comfyui", "library", "none", "local_musicgen", "") and mus not in ready:
        out.append(_p(f"Nhạc: chưa có API key cho {mus}", "", m_set, m_label))


def _setting_up() -> list[str]:
    from .setup import tasks

    return [t["title"] for t in tasks.all_tasks() if t["status"] == "running"]


def state(vids: list[dict] | None = None) -> dict:
    """For the heartbeat: setup (installing), busy (making a video), available (free for the next one)."""
    from . import jobs

    vids = db.list_videos() if vids is None else vids
    setup = _setting_up()
    cur = int(jobs.working() or 0)
    v = next((x for x in vids if x["id"] == cur), None) if cur else None
    st = "setup" if setup else "busy" if cur or any(x["status"] == "queued" for x in vids) else "available"
    from . import remote

    p = jobs.pause_state()
    alert = (p.get("reason") or "") if p.get("until") else ""
    from . import updater

    u = updater.status()   # an update under way (or one that failed): the portal shows how far it got
    upd = {"step": str(u.get("step") or "")[:120], "percent": u.get("percent") or 0, "error": str(u.get("error") or "")[:200], "since": u.get("since") or 0} if u.get("running") or u.get("error") else None
    doing = {"title": (v.get("title") or v.get("topic") or "")[:120], "stage": v.get("stage") or "", "step": v.get("step") or "", "progress": round(float(v.get("progress") or 0), 2), "hub": v["meta"].get("hub", "")} if v else None
    from .pipeline import images

    helping = None if cur else images.serving()   # drawing pictures for another machine's video (images.helpers)
    if helping and st == "available":
        st = "busy"
    out = {"state": st, "helping": helping, "lend": bool(config.get("lend_gpu")), "task": setup[0] if setup else "", "m": remote.metrics(), "alert": alert[:300], "round_error": str(cloud._state.get("round_error") or "")[:300], "update": upd, "doing": doing}
    try:
        pace = jobs.stage_pace(vids)
        if doing:   # seconds left on the video being made, and where it stops (done, or waiting for the owner)
            ch = db.get_channel(v["channel_id"])
            e = jobs.eta(v, ch["config"], pace) if ch else None
            if e:
                doing.update(eta=int(e["sec"]), until=e["until"])
        est = _estimates(vids, pace)
        if est != _est_sent.get("v"):   # sent only when it changes: a few bytes a round otherwise
            out["est"] = est or None
            _est_sent["v"] = est
    except Exception:  # noqa: BLE001 - an estimate is never worth a missed heartbeat
        pass
    return out


_est_sent: dict = {}


def _estimates(vids: list[dict], pace: dict) -> dict:
    """{channel key on the server: seconds a new video takes on this machine with the channel's settings now}, rounded to
    five minutes so that it does not change every round."""
    from . import jobs

    out = {}
    for ch in db.list_channels():
        key = (ch.get("config") or {}).get("hub_key")
        if key:
            out[key] = int(round(jobs.new_video_seconds(ch, pace, vids) / 300) * 300) or 300
    return out


# ------------------------------------------------------------------ the regular round (every 30 s, from cloud.py)
def beat(cfg: dict) -> None:
    from .setup import tasks

    with _lock:
        base = _base(cfg)
        sig = [(t["id"], t["status"]) for t in tasks.all_tasks()]
        if not _mem["caps"] or time.time() - _mem["caps_at"] > 300 or sig != _mem["tasks"]:  # an install just ended: look again
            c = caps()
            _mem.update(caps=c, caps_at=time.time(), tasks=sig)
            if _hash(c) != _mem["caps_sent"]:
                cloud._db("PUT", f"{cfg['base']}/caps", {**c, "at": _ms()})
                _mem["caps_sent"], _mem["rev"] = _hash(c), "unset"  # what fits may have changed too
        rev = cloud._db("GET", f"{base}/hub/rev")
        if rev != _mem["rev"]:
            chans = cloud._db("GET", f"{base}/channels") or {}
            _mem["channels"] = chans if isinstance(chans, dict) else {}
            _mem["rev"] = rev
            _fit(cfg)
            _refresh_copies()
        if time.time() - _mem["cat_at"] > 600:
            _mem["cat_at"] = time.time()
            _catalog(base)
            _release_stale(base)
            from . import handover

            handover.push_logins(_mem["channels"])  # logins the server lacks for its channels: sent up from here
        if cloud.mode() == "sync":
            _sync_up()
        _sync(base)
        _keep_serving()
        try:   # videos this machine handed over: offered on the local network, put in Storage if asked, dropped once taken
            from . import handoff

            handoff.tend()
        except Exception:  # noqa: BLE001 - tried again next round
            pass
        from . import remote

        if remote._audit_rev["n"] != _mem.get("audit_sent", -1):  # the newest of what happened here, for the portal
            cloud._put_or_drop(f"{cfg['base']}/audit", remote.audit_tail(30))
            _mem["audit_sent"] = remote._audit_rev["n"]
        try:  # the full log as a file: once a day, and soon after something failed
            from . import logbundle

            logbundle.auto()
        except Exception:  # noqa: BLE001 - logs are a courtesy, never a reason to drop the link
            pass


def _keep_serving() -> None:
    """A machine whose ComfyUI is open to the network (--listen: it draws pictures for another machine, images.helpers)
    keeps it running, also after the app restarts; otherwise it starts only when a video of its own needs it."""
    if "--listen" not in str(config.get("comfy_extra_args") or "") or time.time() - _mem.get("serve_at", 0.0) < 120:
        return
    _mem["serve_at"] = time.time()
    from . import jobs
    from .pipeline import images
    from .setup import comfy

    try:
        if not jobs.working() and not _setting_up() and comfy.installed() and not images.comfy_alive():
            comfy.start()
    except Exception:  # noqa: BLE001 - tried again in two minutes
        pass


def _sync_up() -> None:
    """A machine paired only to sync: its own channels go up (settings, cast, book plan, logins) whenever they
    change, at most every 5 minutes; it stays their owner and makes their videos itself."""
    from . import handover

    chans = [c for c in db.list_channels() if not c["config"].get("handed_over")]
    sig = _hash([(c["id"], c["name"], {k: v for k, v in c["config"].items() if k not in handover.LOCAL_KEYS}, c.get("yt_title"), bool(c.get("yt_connected"))) for c in chans])
    if sig == _mem.get("synced_up") and time.time() - _mem.get("synced_up_at", 0) < 6 * 3600:
        return
    if time.time() - _mem.get("synced_up_at", 0) < 300 and _mem.get("synced_up"):
        return
    if chans:
        handover.push(logins=True, hand_over=False, only=[c["id"] for c in chans], keep_owner=True)
    _mem.update(synced_up=sig, synced_up_at=time.time())


def _cfg_of(entry: dict) -> dict:
    try:
        return json.loads(entry.get("config") or "{}")
    except ValueError:
        return {}


def _fit(cfg: dict) -> None:
    fit = {}
    for key, e in _mem["channels"].items():
        if isinstance(e, dict) and e.get("name"):
            probs = problems(_cfg_of(e))
            fit[key] = {"ok": not probs, "missing": [x["text"] for x in probs], "fixes": probs}  # (fixes: what to install, or what to switch the channel to)
    sig = _hash([fit, _mem["rev"]])   # written for every change of the channels, even when the answer stays the same:
    if sig != _mem["fit_sent"]:        # the portal waits for an answer newer than the change ("Đang kiểm tra lại...")
        cloud._put_or_drop(f"{cfg['base']}/fit", {k: {**v, "rev": _mem["rev"] or 0} for k, v in fit.items()})
        _mem["fit_sent"] = sig


def _refresh_copies() -> None:
    """A channel changed on the server: the working copy here takes the new settings."""
    from . import handover

    for ch in db.list_channels():
        key = ch["config"].get("hub_key") if ch["config"].get("handed_over") else None  # a channel taken back here is left alone
        e = _mem["channels"].get(key) if key else None
        if isinstance(e, dict) and int(e.get("at") or 0) != int(ch["config"].get("hub_at") or 0):
            try:
                handover.pull(key, entry=e, hub=True)
            except Exception:  # noqa: BLE001 - tried again at the next change
                pass


def catalog() -> dict:
    """The lists the portal's channel form offers, as this machine's app version knows them."""
    from . import languages, llm, providers
    from .pipeline import fonts, images, tts
    from .setup import system

    return {
        "channel_defaults": db.CHANNEL_DEFAULTS, "engines": tts.ENGINES,
        "languages": {code: {"label": lang["label"], "engines": [*lang["engines"], *tts.ANY_LANGUAGE], "default_engine": lang["default_engine"]} for code, lang in languages.all().items()},
        "workflows": images.list_workflows(), "ref_workflows": list(images.REF_WORKFLOWS),
        "api_providers": {kind: providers.catalog(kind) for kind in ("image", "voice", "music", "sfx")},
        "llm": llm.PROVIDERS, "codex_models": llm.codex_models(),
        "model_sets": {k: {"title": m["title"], "min_vram": m["min_vram"], "size_gb": m.get("size_gb"), "workflow": m.get("workflow", ""), "group": m.get("group", "Hình ảnh")} for k, m in system.MODEL_SETS.items()},
        "installers": list(system.INSTALLERS), "thumb_fonts": {k: v[1] for k, v in fonts.THUMB_FONTS.items()},
        "quality": {"": "Theo máy", "hd": "HD — ảnh 1344 x 768, clip 480p", "fhd": "Full HD — ảnh 1920 x 1088, clip 720p (card ≥ 24 GB)"},
    }


def _catalog(base: str) -> None:
    from . import _version

    data = catalog()
    h = _hash(data)
    cur = cloud._db("GET", f"{base}/hub/catalog/hash")
    if cur == h:
        return
    mine = getattr(_version, "VERSION", "")
    try:  # versions are commit ids, not ordered: a newer app is one that knows every channel setting the stored list has
        have = json.loads((cloud._db("GET", f"{base}/hub/catalog/data", timeout=60) or "{}"))
    except ValueError:
        have = {}
    if not set(have.get("channel_defaults") or {}) <= set(data["channel_defaults"]):
        return  # written by a newer app; this older one does not take it back
    cloud._db("PUT", f"{base}/hub/catalog", {"data": json.dumps(data, ensure_ascii=False), "hash": h, "version": mine, "by": cloud.worker_id(), "at": _ms()}, timeout=60)


# ------------------------------------------------------------------ copying progress back to the server
_heard: dict = {}   # machine id -> (when asked, when it was last heard from)


def _may_stand_in(base: str, e: dict, me: str) -> bool:
    """A channel with a main machine (e["prefer"]): the others take its videos only once that machine has been silent
    for e["standby_min"] minutes (60 by default) - off, asleep, or gone."""
    main = str(e.get("prefer") or "")
    if not main or main == me:
        return True
    hit = _heard.get(main)
    if not hit or time.time() - hit[0] > 60:
        try:
            at = cloud._db("GET", f"{base}/workers/{urllib.parse.quote(main, safe='')}/info/at")
        except Exception:  # noqa: BLE001 - not known: the main machine is taken to be there
            return False
        hit = _heard[main] = (time.time(), float(at or 0))
    wait = max(5, int(e.get("standby_min") or 60)) * 60000
    return bool(hit[1]) and _ms() - hit[1] > wait or not hit[1]


def _job_view(v: dict, full: bool) -> dict:
    out = {"status": STATUS.get(v["status"], v["status"]), "stage": v.get("stage") or "", "step": v.get("step") or "", "progress": round(float(v.get("progress") or 0), 2),
           "title": v.get("title") or "", "topic": v.get("topic") or "", "error": (v.get("error") or "")[:500],  # (the topic the AI picked, as soon as it does)
           # where it went on YouTube and when it is due: the portal tells its own videos from the channel's others by
           # youtube_id. Without a value they are null, which the database does not store (and which takes away a
           # value that is no longer true: a schedule cancelled, an upload removed).
           "youtube_id": v.get("youtube_id") or None, "publish_at": v.get("publish_at") or None,
           "teaser": (v.get("meta") or {}).get("teaser_id") or None,   # its Short, shown beside it in the portal
           "worker": cloud.worker_id(), "local_id": v["id"], "pillar": (v.get("meta") or {}).get("pillar") or None,   # its playlist (the director chose)
           "later": True if v["status"] in ("queued", "script_review", "refs") and (v.get("meta") or {}).get("later") else None,   # paused: made after other channels
           # when the video itself last changed, not when it was copied: after a restart every recent video is copied
           # again, and they all read "36 minutes ago" on the portal
           "updated": int(float(v.get("updated_at") or 0) * 1000) or _ms()}
    # how long the machine has worked on it: the stretches already finished, and since when the one running now
    # (waiting for the owner or for its turn is not work)
    from . import jobs as _jobs

    done = float(((v.get("meta") or {}).get("cost") or {}).get("work_sec") or 0)
    since = _jobs.WORKING_SINCE.get(v["id"])
    out["work_s"] = int(done) or None
    out["work_at"] = int(since * 1000) if since else None
    if full:
        out.update(notes=v.get("notes") or "", created=int(float(v.get("created_at") or time.time()) * 1000))
        # what makes the video this video, so that another machine can make it again ("Giao máy khác")
        if v["meta"].get("episode"):
            out["episode"] = int(v["meta"]["episode"])
        src = v["meta"].get("source") or {}
        if src.get("url"):
            out["source"] = {k: src[k] for k in ("url", "key", "title", "platform", "id", "uploader", "duration") if src.get(k) not in (None, "")}
    return out


def _sync(base: str) -> None:
    hub_chan = {c["id"]: c["config"].get("hub_key") for c in db.list_channels() if c["config"].get("hub_key")}
    if not hub_chan:
        return
    for v in db.list_videos():
        key = hub_chan.get(v["channel_id"])
        if not key:
            continue
        jid = v["meta"].get("hub")
        if not jid:
            if v["status"] in FINAL or v["status"] == "error":
                continue  # an old video from before the channel moved to the server: not worth listing
            if time.time() - float(v.get("created_at") or 0) < 15:
                continue  # just made: its details (episode, source, the job it belongs to) may still be on their way
            r = cloud._db("POST", f"{base}/hub/jobs", {**_job_view(v, True), "channel": key, "kind": "video", "by": cloud.worker_id()})
            jid = (r or {}).get("name")
            if jid:  # made on this machine (a scan of the sources, a book episode): now the server lists it too
                db.update_video(v["id"], meta={**v["meta"], "hub": jid})
                _mem["synced"][jid] = _hash(_job_view(v, False) | {"updated": 0})
            continue
        snap = _hash(_job_view(v, False) | {"updated": 0})
        if _mem["synced"].get(jid) == snap:
            continue
        if v["status"] in FINAL and jid not in _mem["synced"] and time.time() - float(v.get("updated_at") or 0) > 7 * 86400:
            _mem["synced"][jid] = snap  # long finished: nothing to tell after a restart
            continue
        full = jid not in _mem["synced"]
        cloud._db("PATCH", f"{base}/hub/jobs/{jid}", {**_job_view(v, full), **({"channel": key} if full else {})})
        _mem["synced"][jid] = snap


STALE_CLAIM = 15 * 60


def _release_stale(base: str) -> None:
    """A job this machine claimed but never started (the app was closed, the copy of the channel failed) goes
    back to the shared queue, so another machine can take it."""
    # only the jobs taken and not started (status claimed), not every job this machine ever made
    mine = cloud._db("GET", f"{base}/hub/jobs", params={"orderBy": '"status"', "equalTo": '"claimed"', "limitToFirst": 50}) or {}
    mine = {k: j for k, j in mine.items() if isinstance(j, dict) and j.get("worker") == cloud.worker_id()}
    here = {v["meta"].get("hub") for v in db.list_videos() if v["meta"].get("hub")}
    for jid, j in mine.items():
        if isinstance(j, dict) and j.get("status") == "claimed" and not j.get("moved") and jid not in here and _ms() - int(j.get("claimed") or 0) > STALE_CLAIM * 1000:
            cloud._db("PATCH", f"{base}/hub/jobs/{jid}", {"status": "queued", "worker": None, "claimed": None, "q": j.get("channel"), "updated": _ms()})
            cloud._db("PUT", f"{base}/hub/qrev", _ms())   # back in the queue: the machines look again


# ------------------------------------------------------------------ one episode / source video made once
def _cas_create(url: str, value) -> bool:
    """Write `value` at url only if nothing is there yet (ETag of the empty node). False if something is."""
    get = cloud._request(url, headers={"X-Firebase-ETag": "true"})
    with urllib.request.urlopen(get, timeout=30) as r:
        etag, cur = r.headers.get("ETag", ""), json.loads(r.read() or b"null")
    if cur is not None:
        return False
    put = cloud._request(url, "PUT", json.dumps(value).encode(), {"Content-Type": "application/json", "if-match": etag})
    try:
        urllib.request.urlopen(put, timeout=30).read()
        return True
    except urllib.error.HTTPError as e:
        if e.code == 412:
            return False
        raise


def reserver(cid: int):
    """For a channel kept on the server: reserve(name) -> bool claims a book episode ("ep3") or a source video
    (its key) for this machine, so that no other machine makes it too. None for a channel of this machine only."""
    from .handover import taken_id

    ch = db.get_channel(cid)
    key = (ch or {}).get("config", {}).get("hub_key")
    if not key or not (cloud.pairing() or config.get("cloud_enabled")):
        return None
    base = _base(cloud._settings())

    def reserve(raw: str) -> bool:
        return _cas_create(f"{base}/hub/taken/{key}/{taken_id(raw)}.json", {"by": cloud.worker_id(), "at": _ms()})

    return reserve


# ------------------------------------------------------------------ taking the next video from the server
STALE_BEAT = 180  # a machine heard from within this time (it reports every 30 s) is on


def _abandoned(base: str, j: dict) -> bool:
    """True for a job another machine took long ago and never started, when that machine no longer reports:
    it was switched off (or lost its network) between taking the job and starting it, and only it would give
    the job back. A machine that still reports is left alone: it gives back what it cannot start by itself."""
    who = str(j.get("worker") or "")
    if j.get("status") != "claimed" or j.get("moved") or j.get("local_id") or not who or who == cloud.worker_id():
        return False
    if _ms() - int(j.get("claimed") or j.get("updated") or 0) <= STALE_CLAIM * 1000:
        return False
    beat = cloud._db("GET", f"{base}/workers/{urllib.parse.quote(who, safe='')}/info/at")
    return _ms() - float(beat or 0) > STALE_BEAT * 1000


def _take(base: str, jid: str, abandoned: bool = False) -> dict | None:
    """Claim a job: the write succeeds only if nobody changed the job since it was read (ETag). With
    `abandoned`, a job another machine left behind may be taken too (see _abandoned): by the same conditional
    write, so of two machines that try only one gets it, and not at all if its first machine just started it."""
    url = f"{base}/hub/jobs/{jid}.json"
    get = cloud._request(url, headers={"X-Firebase-ETag": "true"})
    with urllib.request.urlopen(get, timeout=30) as r:
        etag, cur = r.headers.get("ETag", ""), json.loads(r.read() or b"null")
    if not isinstance(cur, dict) or cur.get("moved"):
        return None
    handed = cur.get("status") == "handoff" and cur.get("pin") == cloud.worker_id() and cur.get("pack")   # finished from another machine's pictures
    if not handed and (cur.get("status") != "queued" or cur.get("worker")):
        if not (abandoned and _abandoned(base, cur)):
            return None
    new = {**cur, "status": "claimed", "worker": cloud.worker_id(), "claimed": _ms(), "updated": _ms()}
    new.pop("q", None)  # out of the waiting list
    put = cloud._request(url, "PUT", json.dumps(new).encode(), {"Content-Type": "application/json", "if-match": etag})
    try:
        urllib.request.urlopen(put, timeout=30).read()
        return new
    except urllib.error.HTTPError as e:
        if e.code == 412:  # another machine was faster
            return None
        raise


def turn_key(job: dict, channel: str, served: dict) -> tuple:
    """The order in which waiting videos are taken, smallest first.

    1. Videos moved to the front on the portal (prio > 0), the most recently moved first.
    2. The rest, channel by channel in turn: the channel that has waited longest since a machine last took one of
       its videos goes first (so twenty videos of one channel do not make every other channel wait), and within
       a channel the oldest video.
    3. Videos moved to the back (prio < 0), oldest first."""
    try:
        p = float(job.get("prio") or 0)
    except (TypeError, ValueError):
        p = 0.0
    created = job.get("created") or 0
    if p > 0:
        return (0, -p, 0, created)
    if p < 0:
        return (2, 0, 0, created)
    try:
        last = float((served or {}).get(channel) or 0)
    except (TypeError, ValueError):
        last = 0.0
    return (1, 0, last, created)


def claim_next(only=None) -> bool:
    """Called by the job runner when this machine has nothing queued. Returns True if it took a video.

    only(key, entry, job) -> bool: take only a job it accepts (the made-ahead thread writing the scripts of a channel that
    asks for them first, while the GPU is busy). Such a look keeps its own pace and stamp and says nothing about whether
    the server is empty, so the free machine's own look (which takes anything) is never skipped because of it."""
    if not cloud.status().get("connected"):
        return False
    from .pipeline import images

    if images.serving():   # its ComfyUI is drawing another machine's video: no video of its own meanwhile
        return False
    at, qkey, fkey = ("ahead_at", "ahead_qrev", "ahead_full") if only else ("at", "qrev", "full")
    if time.time() - _claim.get(at, 0.0) < (60 if only else 20):  # ask the server at most every 20 s (60 s for a filtered look)
        return False
    _claim[at] = time.time()
    if _setting_up() or cloud.gate():
        return False  # installing (or not allowed to work): not free for new videos
    cfg = cloud._settings()
    base = _base(cfg)
    # The portal stamps hub/qrev whenever it puts a video in the queue: when the stamp has not moved, there is nothing
    # new to take (a full look still every 10 minutes, for videos released by another machine).
    qrev = cloud._db("GET", f"{base}/hub/qrev")
    if qrev == _claim.get(qkey) and time.time() - _claim.get(fkey, 0) < 600:
        if not only:
            _claim["empty"] = time.time()  # nothing new on the server: a video kept for later may run
        return False
    _claim.update({qkey: qrev, fkey: time.time()})
    with _lock:
        if not _mem["channels"]:
            _mem["channels"] = cloud._db("GET", f"{base}/channels") or {}
        chans = dict(_mem["channels"])
    me = cloud.worker_id()
    # Only the channels this machine may and can run are asked about: a long queue of another channel's
    # videos never hides the ones it could make. Waiting jobs carry q = their channel (cleared once taken).
    todo, mine, prep_only = [], {}, set()
    for key, e in chans.items():
        if not isinstance(e, dict) or not e.get("name"):
            continue
        allowed = e.get("workers") or {}
        run_by = e.get("owner") or ""  # a channel a machine runs itself and only syncs up: its videos are made there
        if (run_by and run_by != me) or (cloud.mode() == "sync" and run_by != me):
            continue
        if allowed and not allowed.get(me):
            continue
        if missing(_cfg_of(e)):
            if missing({**_cfg_of(e), "ai_clips": 0}):
                continue
            prep_only.add(key)   # it lacks only the AI-clip model: it may make such a video up to its pictures, for another machine

        if not _may_stand_in(base, e, me):
            continue
        mine[key] = e
        got = cloud._db("GET", f"{base}/hub/jobs", params={"orderBy": '"q"', "equalTo": json.dumps(key), "limitToFirst": 5}) or {}
        todo += [(jid, j, key, e, False) for jid, j in got.items() if isinstance(j, dict)]
    if mine:
        # Videos another machine made up to their pictures for this one (handoff): no q, found by their status
        try:
            handed = cloud._db("GET", f"{base}/hub/jobs", params={"orderBy": '"status"', "equalTo": '"handoff"', "limitToFirst": 20}) or {}
        except Exception:  # noqa: BLE001
            handed = {}
        todo += [(jid, j, j.get("channel"), mine[j.get("channel")], False) for jid, j in handed.items()
                 if isinstance(j, dict) and j.get("pin") == me and j.get("pack") and j.get("channel") in mine and j.get("channel") not in prep_only]
    if mine:
        # Jobs a machine took and never started are no longer in the waiting list (no q). When that machine
        # went silent they would wait for somebody to press "Giao máy khác": this machine takes them instead.
        held = cloud._db("GET", f"{base}/hub/jobs", params={"orderBy": '"status"', "equalTo": '"claimed"', "limitToFirst": 20}) or {}
        todo += [(jid, j, j.get("channel"), mine[j.get("channel")], True) for jid, j in held.items()
                 if isinstance(j, dict) and j.get("channel") in mine and j.get("worker") != me and _ms() - int(j.get("claimed") or j.get("updated") or 0) > STALE_CLAIM * 1000]
    if mine:
        # Videos the owner moved to the front (prio > 0, set on the portal) may sit far down their channel's list.
        try:
            front = cloud._db("GET", f"{base}/hub/jobs", params={"orderBy": '"prio"', "startAt": 1, "limitToLast": 10}) or {}
        except Exception:  # noqa: BLE001 - an older server without this index: the plain order still works
            front = {}
        todo += [(jid, j, j.get("channel"), mine[j.get("channel")], False) for jid, j in front.items()
                 if isinstance(j, dict) and j.get("channel") in mine and j.get("status") == "queued" and not j.get("worker")]
    try:
        served = cloud._db("GET", f"{base}/hub/served") or {}
    except Exception:  # noqa: BLE001
        served = {}
    seen: set = set()
    for jid, j, key, e, left in sorted(todo, key=lambda x: turn_key(x[1], x[2], served)):
        if jid in seen:
            continue
        seen.add(jid)
        if j.get("pin") and j.get("pin") != me:   # put on another machine's rail on the portal: that one makes it
            continue
        if key in prep_only and not (j.get("prep_for") and j.get("prep_for") != me and j.get("pin") == me and j.get("status") == "queued"):
            continue   # a channel it can only prepare: only a video put on its rail to be prepared for another machine
        if only and (left or not only(key, e, j)):
            continue
        job = _take(base, jid, abandoned=left)
        if not job:
            continue
        try:
            cloud._db("PUT", f"{base}/hub/served/{urllib.parse.quote(str(key), safe='')}", _ms())  # this channel has just had its turn
        except Exception:  # noqa: BLE001 - only the fairness of the next turn depends on it
            pass
        try:
            return _start(base, jid, job, key, e)
        except Exception as ex:  # noqa: BLE001
            if job.get("pack"):   # a packed video it could not unpack: it stays handed over (its zip is still in Storage), with why
                cloud._db("PATCH", f"{base}/hub/jobs/{jid}", {"status": "handoff", "worker": None, "claimed": None, "error": f"Máy {me} chưa nhận được gói: {str(ex)[:300]}", "updated": _ms()})
                return False
            cloud._db("PATCH", f"{base}/hub/jobs/{jid}", {"status": "error", "error": f"Máy {me} không bắt đầu được: {str(ex)[:300]}", "updated": _ms()})
            return False
    if not only:
        _claim["empty"] = time.time()  # the server had nothing this machine could take
    return False


def mine_only(key: str, entry: dict, job: dict) -> bool:
    """A job no other machine would make: put on this machine's rail, or of a channel only this machine may run."""
    me = cloud.worker_id()
    allowed = {k for k, v in (entry.get("workers") or {}).items() if v}
    return job.get("pin") == me or allowed == {me}


def any_script_first() -> bool:
    """Does a channel on the server write its scripts first? (From the channel list already in memory: no read.)"""
    with _lock:
        chans = dict(_mem["channels"])
    return any(isinstance(e, dict) and _cfg_of(e).get("script_first") for e in chans.values())


def script_first(key: str, entry: dict, job: dict) -> bool:
    """For the made-ahead thread: a job of a channel that writes its scripts first (script_first), that only this
    machine would make. Taking a job another machine could start now would make it wait here instead."""
    return bool(_cfg_of(entry).get("script_first")) and mine_only(key, entry, job)


def server_empty(within: float = 90) -> bool:
    """Did the server have nothing for this machine when it last looked (a video kept for later may then run)?"""
    return time.time() - _claim.get("empty", 0) < within


def _start(base: str, jid: str, job: dict, key: str, entry: dict) -> bool:
    from . import handoff, handover, jobs

    with _lock:  # the regular round (_sync) must not list the new video on its own before it is tied to this job
        local = next((c for c in db.list_channels() if c["config"].get("hub_key") == key), None)
        if local and not local["config"].get("handed_over"):
            cid = local["id"]  # this machine's own channel, only synced up: used as it is here
        elif not local or int(local["config"].get("hub_at") or 0) != int(entry.get("at") or 0):
            cid = handover.pull(key, entry=entry, hub=True)["id"]  # the channel's working copy here (settings, cast, book plan, logins)
        else:
            cid = local["id"]
        ch = db.get_channel(cid)
        kind = job.get("kind") or "video"
        with jobs._channel_lock(cid):
            if kind == "crawl":  # a subtitle channel: look at its sources here; what is found is listed back by _sync
                found = jobs._crawl(cid, int(job.get("count") or 3), reserver(cid))
                cloud._db("PATCH", f"{base}/hub/jobs/{jid}", {"status": "done", "title": f"Quét nguồn: thêm {len(found.get('added') or [])} video",
                                                             "error": "; ".join(found.get("errors") or [])[:500], "updated": _ms()})
                return bool(found.get("ids"))
            meta: dict = {}
            if job.get("prep_for") and job.get("prep_for") != cloud.worker_id() and not job.get("pack"):
                meta["prep_for"] = str(job["prep_for"])   # made here up to its pictures, then handed over (handoff.py)
            if job.get("pack"):   # taken as "handoff" (_take): the packed video goes on here
                vid = db.create_video(cid, job.get("topic") or "", job.get("notes") or "")
                db.update_video(vid, status="unpacking")   # (a new row is "queued": the queue must not start it from its script meanwhile)
            elif job.get("source"):  # a source video given again ("Giao máy khác"): it was reserved when first taken
                meta["source"] = dict(job["source"])
                vid = db.create_video(cid, job.get("topic") or job["source"].get("title") or job["source"].get("url") or "", job.get("notes") or "")
            elif job.get("episode"):
                meta["episode"] = int(job["episode"])
                vid = db.create_video(cid, job.get("topic") or f"Tập {job['episode']}", job.get("notes") or "")
            elif ch["config"].get("content_type") == "book" and not (job.get("topic") or "").strip():
                vid = jobs._next_episodes(cid, 1, reserver(cid))[0]
            else:
                vid = db.create_video(cid, job.get("topic") or "", job.get("notes") or "")
            v = db.get_video(vid)
            db.update_video(vid, meta={**v["meta"], **meta, "hub": jid})
            if job.get("pack"):
                try:
                    handoff.unpack(vid, job, lambda m, _v=vid: db.log(_v, m))
                except Exception:
                    db.delete_video(vid)
                    raise
        v = db.get_video(vid)
        _mem["synced"][jid] = _hash(_job_view(v, False) | {"updated": 0})
    jobs.enqueue(vid)
    cloud._db("PATCH", f"{base}/hub/jobs/{jid}", {**_job_view(v, True), "channel": key, "created": job.get("created") or _ms()})  # keeps its place in the list
    from . import remote

    remote.audit("video", f"Nhận video từ server: {v.get('topic') or '(AI tự chọn chủ đề)'} · kênh {entry.get('name', key)}", "ok")
    return True
