"""vf-gpu's HTTP side: the only port of the rented machine that is open (8000).

Every request carries `Authorization: Bearer <VF_GPU_TOKEN>` (a random token the app made for this rental) or is
refused with 401 before anything else happens; each accepted request resets the idle self-destruct timer.

  GET  /health                      ready or not (models pulled, ComfyUI up), what it can do, the card, the idle timer
  HEAD /blobs/<sha256>              200 when that file was uploaded already, else 404
  PUT  /blobs/<sha256>              upload a file (body = its bytes; refused if its hash differs)
  POST /tts | /sfx | /align         a job (JSON) -> 202 {"id"}; POST /jobs/<kind> is the same
  GET  /jobs/<id>                   status, items done, result, files made
  GET  /jobs/<id>/files/<name>      one file the job made
  GET  /keys/job/<key>              the job asked for under that key, if this pod has it (the app came back)
  GET  /keys/comfy/<key>            the ComfyUI prompt with that key: its prompt_id, done, copied to R2
  DELETE /jobs/<id>                 the app has its files: the job's folder goes
  *    /comfy/<path>                ComfyUI on 127.0.0.1 (prompt, history, view, upload/image, system_stats, object_info...)
"""
from __future__ import annotations

import asyncio
import hmac
import json
import shutil
import subprocess
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.background import BackgroundTask

from . import __version__
from .backup import Backup, ComfyWatch, view_token
from .jobs import BlobStore, Engine, JobError, JobStore
from .selfdestruct import Destroyer, IdleWatch, from_env
from .settings import Settings

COMFY_FEATURES = {"images", "clips", "music", "lipsync", "h3"}
# what of ComfyUI's API goes through (its websocket and its web page do not)
COMFY_PATHS = ("prompt", "history", "view", "upload/image", "upload/mask", "system_stats", "object_info", "queue", "free",
               "interrupt", "models", "embeddings")
HOP = {"host", "authorization", "content-length", "connection", "keep-alive", "transfer-encoding", "te", "upgrade",
       "proxy-authorization", "accept-encoding"}


def _gpu() -> dict:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {}
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total,memory.used,temperature.gpu,driver_version", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout.strip().splitlines()
        name, total, used, temp, driver = [x.strip() for x in out[0].split(",")]
        return {"name": name, "vram_gb": round(float(total) / 1024, 1), "used_gb": round(float(used) / 1024, 1), "temp": float(temp), "driver": driver}
    except Exception:  # noqa: BLE001
        return {}


def _read_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def create_app(s: Settings, engines: dict[str, Engine] | None = None, destroyer: Destroyer | None = None,
               clock=time.time, comfy_transport: httpx.AsyncBaseTransport | None = None, start_threads: bool = True,
               backup: Backup | None = None, comfy_get=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app):
        if start_threads:
            watch.start()
            if (s.features | s.later) & COMFY_FEATURES:
                cwatch.start()
        try:
            yield
        finally:
            watch.stop()
            cwatch.stop()
            await comfy.aclose()

    app = FastAPI(title="vf-gpu", version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.state_dir.mkdir(parents=True, exist_ok=True)
    blobs = BlobStore(s.blobs_dir, s.max_blob_mb * 1024 * 1024)
    pulled: set[str] = set()

    def on_pulled(feats: set) -> None:
        pulled.update(feats)

    if engines is None:
        from .engines import real_engines

        engines = real_engines(s, on_pulled)

    def free_comfy() -> None:
        # ComfyUI keeps its models on the card; a voice or a sound model needs the room
        if (s.features | s.later) & COMFY_FEATURES:
            httpx.post(s.comfy_url + "/free", json={"unload_models": True, "free_memory": True}, timeout=30)

    backup = backup if backup is not None else Backup.from_env()
    jobs = JobStore(s.jobs_dir, engines, blobs, s.job_keep_hours, before_gpu=free_comfy,
                    on_done=lambda j: backup.job(str(j.spec.get("key") or ""), j.dir / "out", j.result))
    cwatch = ComfyWatch(s.comfy_url, backup, get=comfy_get)

    def busy() -> bool:
        """Work under way or results not yet in R2: the pod does not delete itself (the owner's PC may be gone)."""
        if jobs.busy() or backup.pending():
            return True
        if (s.features | s.later) & COMFY_FEATURES:
            cwatch.scan()
            uncopied = backup.enabled and any(r.get("done") and not r.get("copied") and not r.get("error") for r in cwatch.keys.values())
            return cwatch.busy or uncopied
        return False

    watch = IdleWatch(s.idle_minutes, destroyer if destroyer is not None else from_env(), clock=clock, busy=busy, max_hours=s.max_hours)
    comfy = httpx.AsyncClient(base_url=s.comfy_url, timeout=httpx.Timeout(90.0, connect=5.0), transport=comfy_transport)
    app.state.jobs, app.state.watch, app.state.blobs, app.state.settings = jobs, watch, blobs, s
    app.state.backup, app.state.cwatch = backup, cwatch
    gpu_cache: dict = {}

    @app.middleware("http")
    async def auth(request: Request, call_next):
        got = request.headers.get("authorization", "")
        if not hmac.compare_digest(got.encode(), f"Bearer {s.token}".encode()):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        request.state.idle_s = clock() - watch.last   # since the request before this one (the app's "is it in use?")
        watch.touch()
        if len(jobs.all()) and clock() - gpu_cache.get("cleaned", 0) > 600:
            gpu_cache["cleaned"] = clock()
            jobs.cleanup()
        return await call_next(request)

    async def comfy_alive() -> bool:
        try:
            r = await comfy.get("/system_stats", timeout=3)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    @app.get("/health")
    async def health(request: Request):
        boot = _read_json(s.state_dir / "boot.json")
        pull = _read_json(s.state_dir / "pull.json")
        more = _read_json(s.state_dir / "pull_more.json")   # a pull asked for later (Wan, beside the pictures)
        needs_comfy = bool(s.features & COMFY_FEATURES)
        up = await comfy_alive() if needs_comfy else False
        pull_ok = bool(pull.get("finished")) and not pull.get("errors")
        if clock() - gpu_cache.get("at", 0) > 30:
            gpu_cache.update(at=clock(), v=_gpu())
        return {
            "ok": True, "version": __version__,
            "ready": pull_ok and (up or not needs_comfy),
            "features": sorted((s.features | pulled) - (set(pull.get("failed") or []) - pulled)), "comfy": up, "stage": boot.get("stage") or ("ready" if pull_ok else "pulling"),
            "pull": {k: pull.get(k) for k in ("started", "finished", "seconds", "bytes_total", "bytes_done", "files", "errors", "mbps", "warnings", "failed")},
            "pull_more": {k: more.get(k) for k in ("features", "started", "finished", "bytes_total", "bytes_done", "errors", "failed", "mbps")} if more else {},
            "boot": boot, "gpu": gpu_cache.get("v") or {}, "jobs": jobs.counts(),
            "idle_left_s": round(watch.left()) if watch.limit > 0 else None, "idle_s": round(getattr(request.state, "idle_s", 0.0), 1),
            "self_destruct": watch.destroyer.describe(), "self_destruct_ready": bool(watch.destroyer.ready),
            "url": _read_json(s.state_dir / "url.json").get("url") or "",
            "backup": {"on": backup.enabled, "pending": backup.pending(), "done": backup.done, "failed": backup.failed, "skipped": backup.skipped},
            "max_hours": s.max_hours,
        }

    @app.post("/comfy/restart")
    async def comfy_restart():
        """A fresh ComfyUI: hours of Wan clips left its CUDA state broken twice ("CUDA driver version is insufficient"
        on the music after them, on hosts where a fresh process makes music fine). boot.sh starts it again at once;
        the app waits for it and runs the failed workflow once more."""
        if not (s.features | s.later) & COMFY_FEATURES:
            return JSONResponse({"error": "no ComfyUI on this machine"}, status_code=404)
        r = subprocess.run(["pkill", "-f", "main.py --listen 127.0.0.1 --port 8188"], capture_output=True)
        return {"ok": r.returncode == 0}

    # ------------------------------------------------------------------ files, uploaded once
    @app.head("/blobs/{sha}")
    @app.get("/blobs/{sha}")
    async def blob_has(sha: str):
        if not blobs.has(sha):
            return JSONResponse({"error": "not here"}, status_code=404)
        return {"sha": sha, "size": blobs.size(sha)}

    @app.put("/blobs/{sha}")
    async def blob_put(sha: str, request: Request):
        try:
            if blobs.has(sha):
                return {"sha": sha, "size": blobs.size(sha), "had": True}
            w = blobs.begin(sha)
            try:
                async for chunk in request.stream():
                    w.write(chunk)
            except BaseException:
                w.abort()
                raise
            n = w.finish()
        except JobError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        return {"sha": sha, "size": n, "had": False}

    # ------------------------------------------------------------------ jobs
    async def submit(kind: str, request: Request):
        try:
            spec = await request.json()
        except ValueError:
            return JSONResponse({"error": "the body must be JSON"}, status_code=400)
        try:
            job = jobs.submit(kind, spec)
        except KeyError:
            return JSONResponse({"error": f"no engine {kind!r} here"}, status_code=404)
        except JobError as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        return JSONResponse({"id": job.id, "status": job.status, "total": job.total}, status_code=202)

    @app.post("/jobs/{kind}")
    async def post_job(kind: str, request: Request):
        return await submit(kind, request)

    for _kind in ("tts", "sfx", "align"):
        async def _post(request: Request, kind: str = _kind):
            return await submit(kind, request)

        app.add_api_route(f"/{_kind}", _post, methods=["POST"])

    @app.get("/jobs/{jid}")
    async def get_job(jid: str):
        job = jobs.get(jid)
        if not job:
            return JSONResponse({"error": "no such job"}, status_code=404)
        return job.view()

    @app.get("/jobs/{jid}/files/{name}")
    async def get_file(jid: str, name: str):
        p = jobs.file(jid, name)
        if not p:
            return JSONResponse({"error": "no such file"}, status_code=404)
        key = str((jobs.get(jid).spec or {}).get("key") or "")
        # sent whole: the app has it, its copy to R2 is not needed (backup.py; a broken download runs no background)
        return FileResponse(p, filename=name, background=BackgroundTask(backup.mark_served, f"job/{key}/{name}") if key else None)

    @app.get("/keys/job/{key}")
    async def job_by_key(key: str):
        job = jobs.find_key(key)
        if not job:
            return JSONResponse({"error": "no such key"}, status_code=404)
        return job.view()

    @app.get("/keys/comfy/{key}")
    async def comfy_by_key(key: str):
        await asyncio.to_thread(cwatch.scan)
        row = cwatch.keys.get(key)
        if not row:
            return JSONResponse({"error": "no such key"}, status_code=404)
        return {"key": key, **row}

    @app.delete("/jobs/{jid}")
    async def drop_job(jid: str):
        return {"ok": jobs.drop(jid)}

    # ------------------------------------------------------------------ ComfyUI, behind the token
    @app.api_route("/comfy/{path:path}", methods=["GET", "POST", "DELETE"])
    async def comfy_proxy(path: str, request: Request):
        if not any(path == p or path.startswith(p + "/") for p in COMFY_PATHS):
            return JSONResponse({"error": "not allowed"}, status_code=404)
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP}
        body = await request.body()
        try:
            req = comfy.build_request(request.method, "/" + path, params=request.query_params, content=body or None, headers=headers)
            r = await comfy.send(req, stream=True)
        except httpx.HTTPError as e:
            return JSONResponse({"error": f"ComfyUI not reachable: {e}"}, status_code=502)
        keep = {k: v for k, v in r.headers.items() if k.lower() not in HOP and k.lower() != "content-encoding"}
        token = view_token(request.query_params.get("subfolder", ""), request.query_params.get("filename", ""))             if path == "view" and request.method == "GET" and r.status_code == 200 and request.query_params.get("filename") else ""

        async def after() -> None:
            await r.aclose()
            if token:   # an output the app now has whole: not copied to R2 (backup.py)
                backup.mark_served(token)

        return StreamingResponse(r.aiter_raw(), status_code=r.status_code, headers=keep, background=BackgroundTask(after))

    @app.get("/")
    async def root():
        return Response("vf-gpu\n", media_type="text/plain")

    return app
