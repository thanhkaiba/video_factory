"""The render of a video made on another of the owner's machines (the owner, 2026-12-20: "thêm chức năng dựng hộ" -
the 1660 took hours on JP #133 and RO #136 while the 4090 sat idle).

The borrower sends what render.assemble reads - the timeline (its file paths turned into references), the pictures,
voices, music, subtitles, badge and fonts, each file once (a picture held through forty scenes is one upload; what the
lender already has from an earlier try is not sent again) - and the lender runs the same render.assemble in a project
folder of its own (kept, so a second try reuses the clips it made), then hands back final.mp4.

Job kind "render" (app/peerjob.py):
  {"project": name, "files": [{"rel", "blob", "ext"}], "fonts": [{"name", "blob", "ext"}], "timeline": [...],
   "music": ref | null, "fx": {...}, "width", "height", "subs"}   -> file final.mp4, result {"seconds", "bytes"}
A path in the timeline, fx or music is {"@f": rel}: the file `rel` of the project (ext/... for one from elsewhere).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config

REF = "@f"


# ---------------------------------------------------------------- borrower: what is sent
def _refs(obj, proj: Path, files: dict[str, Path]):
    """`obj` with every path of an existing file replaced by {"@f": rel}; `files` collects rel -> path."""
    if isinstance(obj, (str, Path)):
        s = str(obj)
        if len(s) < 400 and (":" in s or "/" in s or "\\" in s):
            p = Path(s)
            try:
                if p.is_file():
                    try:
                        rel = p.resolve().relative_to(proj.resolve()).as_posix()
                    except ValueError:
                        rel = f"ext/{hashlib.sha1(str(p.resolve()).encode()).hexdigest()[:10]}_{p.name}"
                    files[rel] = p
                    return {REF: rel}
            except OSError:
                pass
        return obj
    if isinstance(obj, dict):
        return {k: _refs(v, proj, files) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_refs(v, proj, files) for v in obj]
    return obj


_SHA_LOCK = __import__("threading").Lock()


def _sha(p: Path) -> str:
    """The file's sha256, remembered by its size and time (a video sent again is not read again: 1.4 GB took a
    minute to hash each time, 2026-12-20)."""
    from .gpu_remote import sha256_file

    st = p.stat()
    key = f"{p.resolve()}|{st.st_size}|{st.st_mtime_ns}"
    cache = Path(config.DATA) / "peerjobs" / "sha_cache.json"
    with _SHA_LOCK:
        if not hasattr(_sha, "memo"):
            try:
                _sha.memo = json.loads(cache.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _sha.memo = {}
        got = _sha.memo.get(key)
    if got:
        return got
    got = sha256_file(p)
    with _SHA_LOCK:
        _sha.memo[key] = got
        if len(_sha.memo) % 200 == 0 or len(_sha.memo) < 5:
            _save_sha(cache)
    return got


def _save_sha(cache: Path) -> None:
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(list(_sha.memo.items())[-50000:])), encoding="utf-8")
        tmp.replace(cache)
    except OSError:
        pass


def _me() -> str:
    from . import peers

    return "".join(c if c.isalnum() or c in "-_" else "_" for c in peers.card_name())[:60] or "peer"


def _fetch_big(b, jid: str, name: str, dest: Path, log) -> Path:
    """A large file of the job, streamed and resumed where a broken connection stopped (a final video is 1-2 GB)."""
    url = f"{b.base}/jobs/{jid}/files/{name}"
    tmp = dest.with_name(dest.name + ".dl")
    tries, last = 0, 0.0
    while True:
        have = tmp.stat().st_size if tmp.exists() else 0
        req = urllib.request.Request(url, headers={**b.headers, **({"Range": f"bytes={have}-"} if have else {})})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                if have and r.status != 206:
                    have = 0   # the lender sent the whole file: start again
                total = have + int(r.headers.get("Content-Length") or 0)
                with open(tmp, "ab" if have else "wb") as f:
                    while True:
                        chunk = r.read(4 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        have += len(chunk)
                        if time.time() - last > 30:
                            last = time.time()
                            log(f"Tải video về: {have / 2**20:.0f}/{total / 2**20:.0f} MB")
            break
        except Exception as e:  # noqa: BLE001 - resumed
            tries += 1
            if tries > 20:
                raise RuntimeError(f"không tải về được {name}: {e}") from e
            time.sleep(min(30, 3 * tries))
    tmp.replace(dest)
    return dest


def _get_ranges(url: str, dest: Path, size: int, log, parts: int = 4) -> Path:
    """A large file fetched in `parts` byte ranges at once (one connection is often capped well below the line)."""
    if size <= 0:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=0-0"}), timeout=60) as r:
            size = int(str(r.headers.get("Content-Range") or "/0").rsplit("/", 1)[-1])   # (a URL signed for GET only)
    tmp = dest.with_name(dest.name + ".dl")
    with open(tmp, "wb") as f:
        f.truncate(size)
    step = -(-size // parts)
    done = [0]
    last = [time.time()]
    lock = __import__("threading").Lock()

    def one(i: int) -> None:
        a, z = i * step, min(size, (i + 1) * step) - 1
        pos, tries = a, 0
        while pos <= z:
            try:
                req = urllib.request.Request(url, headers={"Range": f"bytes={pos}-{z}"})
                with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "r+b") as f:
                    f.seek(pos)
                    while True:
                        c = r.read(4 << 20)
                        if not c:
                            break
                        f.write(c)
                        pos += len(c)
                        with lock:
                            done[0] += len(c)
                            if time.time() - last[0] > 30:
                                last[0] = time.time()
                                log(f"Tải video từ R2: {done[0] / 2**20:.0f}/{size / 2**20:.0f} MB")
            except Exception:  # noqa: BLE001 - resumed where it stopped
                tries += 1
                if tries > 10:
                    raise
                time.sleep(3 * tries)

    with ThreadPoolExecutor(max_workers=parts) as pool:
        list(pool.map(one, range(parts)))
    if tmp.stat().st_size != size:
        raise RuntimeError("video tải về không đủ dung lượng")
    tmp.replace(dest)
    return dest


def render_remote(name: str, proj: Path, timeline: list[dict], width: int, height: int, subs: bool, music: Path | None,
                  fx: dict, log=print, tick=lambda f: None, key: str = "") -> Path:
    """render.assemble on the machine `name` around: returns proj/final.mp4, made there and brought back."""
    # made already (on that machine or here) from exactly these inputs, and brought back: not sent again (2026-12-20:
    # after a restart RO, already back and only waiting for its check, was sent to the 4090 again - 14 min of Wi-Fi)
    from .pipeline import render as _render

    proj = Path(proj)
    vkey = _render.video_key(proj, timeline, width, height, subs, music, fx)
    if _render._kept(proj / "final.mp4", vkey):
        log(f"Video đã dựng xong trên máy {name} ở lần trước và đã về máy này (cùng ảnh, giọng, âm thanh, phụ đề): dùng lại.")
        tick(1.0)
        return proj / "final.mp4"
    from . import peerjob

    proj = Path(proj)
    files: dict[str, Path] = {}
    tl = _refs(timeline, proj, files)
    fx_s = _refs({k: v for k, v in (fx or {}).items() if k in (
        "transition", "look", "motion_strength", "voice_master", "parallax", "language", "motion_graphics", "music_db",
        "watermark", "watermark_pos", "puppet_files")}, proj, files)
    mus = _refs(str(music), proj, files) if music else None
    if subs and (proj / "subs.ass").is_file():
        files["subs.ass"] = proj / "subs.ass"
    fonts = [p for p in (Path(config.DATA) / "fonts").glob("*") if p.suffix.lower() in (".ttf", ".otf", ".ttc")]
    p = peerjob.find(name, "render")
    if "motion" not in (p.get("can") or {}):   # (a card from before the render job has none of these)
        raise peerjob.PeerError(f"Máy {name} chạy bản cũ, chưa dựng hộ được: cập nhật máy đó trước.")
    mine, theirs = peerjob.render_parts(), p.get("can") or {}
    if not (fx or {}).get("parallax"):   # depth only matters to a video that asks for it (2026-12-21: installing it
        mine.pop("depth", None)          # here stopped every render sent to the 4090, depth or not)
    lack = [k for k, v in mine.items() if v and not theirs.get(k)]
    if lack:   # its pictures would not be this machine's: the maps flat, the charts still, no depth
        names = {"motion": "đồ hoạ chuyển động", "maps": "bản đồ", "relief": "nền địa hình bản đồ", "sea": "đường biển",
                 "depth": "chiều sâu 2.5D"}
        raise peerjob.PeerError(f"Máy {name} chưa có: {', '.join(names[k] for k in lack)} (video sẽ khác video dựng ở đây).")
    b = peerjob.box(name, "render")
    t0 = time.time()
    items = sorted(files.items()) + [(None, f) for f in fonts]
    with ThreadPoolExecutor(max_workers=4) as pool:
        shas = list(pool.map(lambda it: _sha(it[1]), items))
    with _SHA_LOCK:
        _save_sha(Path(config.DATA) / "peerjobs" / "sha_cache.json")
    lack = b.missing(sorted(set(shas)))
    if lack is None:   # an older lender: asked file by file
        lack = set(shas)
        asked = False
    else:
        lack = set(lack)
        asked = True
    by_path = {str(p): sha for (_, p), sha in zip(items, shas)}
    refs = [{"rel": rel, "blob": by_path[str(p)], "ext": p.suffix.lower()} for rel, p in sorted(files.items())]
    font_refs = [{"name": p.name, "blob": by_path[str(p)], "ext": p.suffix.lower()} for p in fonts]
    spec = {"project": key or f"{_me()}_{proj.name}", "files": refs, "fonts": font_refs, "timeline": tl,
            "music": mus, "fx": fx_s, "width": width, "height": height, "subs": bool(subs),
            "fps": int(config.get("fps") or 30), "crossfade": float(config.get("crossfade") or 0)}
    # The same render sent again (this app restarted, its run was stopped and queued again) joins the job the lender
    # has under this key - queued, rendering or done, its video already on R2 - instead of a second job behind it
    # (2026-12-20: a restart meant dropping JP's and the German video's jobs on the 4090 and sending them again).
    jkey = "render-" + hashlib.sha256(json.dumps(spec, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:32]
    spec["key"] = jkey
    r2_key = ""
    try:
        from . import r2

        if r2.enabled():
            r2_key = f"render/{spec['project']}/{jkey[7:19]}.mp4"
    except Exception:  # noqa: BLE001 - fetched from the lender, as before
        r2_key = ""
    jid = b.by_key(jkey)
    if jid and jid in _dropped():
        # a job this machine gave up (cancelled) that the lender still holds: its drop did not get through (2026-12-20:
        # the 4090's Wi-Fi was full with an upload, the DELETE timed out, and #133 joined the stale job's old video)
        b.drop(jid)
        jid = None
    if jid:
        log(f"Máy {name} đã có việc dựng này từ lần gửi trước: theo tiếp việc đó, không gửi lại.")
        lack = set()
    send = {sha: p for (_, p), sha in zip(items, shas) if sha in lack}
    mb = sum(p.stat().st_size for p in send.values()) / 2**20
    if not jid:
        log(f"Dựng hộ trên máy {name}: {len(items)} tệp ({len(fonts)} phông chữ), "
            + (f"máy đó đã có {len(set(shas)) - len(send)}, gửi {len(send)} tệp mới ({mb:.0f} MB)..." if asked else "kiểm tra từng tệp, gửi tệp nó chưa có..."))
    done = [0]

    def up(sha):
        b.blob(send[sha], sha=sha, known_missing=asked)
        done[0] += 1
        if done[0] % 50 == 0:
            log(f"{'Đã gửi' if asked else 'Đã kiểm tra'} {done[0]}/{len(send)} tệp{' mới' if asked else ''} ({time.time() - t0:.0f} giây).")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(up, sorted(send)))
    if not jid:
        log(f"Tệp đã đủ trên máy {name} sau {time.time() - t0:.0f} giây; máy đó nhận việc dựng.")
        if r2_key:
            from . import r2

            spec["upload_url"] = r2.presign("PUT", r2_key, 12 * 3600)
        jid = b.submit("render", spec)
    seen = [0]

    def show(j: dict) -> None:
        tick(min(0.97, float(j.get("done") or 0) / 100.0))
        if "log.txt" not in (j.get("files") or []):
            return
        try:
            tmp = proj / f".peer_render_{jid}.txt"
            lines = b.fetch(jid, "log.txt", tmp).read_text(encoding="utf-8", errors="replace").splitlines()
            tmp.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001
            return
        for line in lines[seen[0]:]:
            log(f"[{name}] {line}")
        seen[0] = len(lines)

    try:
        j = b.wait(jid, show, timeout=8 * 3600)
        show(j)
        out = proj / "final.mp4"
        out.with_suffix(".key").unlink(missing_ok=True)
        got = False
        if r2_key and (j.get("result") or {}).get("r2"):
            from . import r2

            try:
                t0 = time.time()
                _get_ranges(r2.presign("GET", r2_key, 6 * 3600), out, int((j.get("result") or {}).get("bytes") or 0), log)
                log(f"Tải video từ R2 xong sau {time.time() - t0:.0f} giây.")
                got = True
            except Exception as e:  # noqa: BLE001
                log(f"Tải từ R2 không được ({str(e)[:200]}): tải trực tiếp từ máy {name}.")
            finally:
                r2.remove(r2_key)
        if not got:
            _fetch_big(b, jid, "final.mp4", out, log)
        _render._keep(out, vkey)
        log(f"Video dựng trên máy {name} đã về máy này ({out.stat().st_size / 2**20:.0f} MB).")
        return out
    finally:
        _dropped(jid)
        b.drop(jid)


def _dropped(jid: str = "") -> set[str]:
    """The jobs this machine has given up on a lender (done and fetched, or cancelled), kept so that a drop that did not
    get through is never taken for a job to follow. With `jid`: that one is added."""
    f = Path(config.DATA) / "peerjobs" / "dropped.json"
    try:
        got = list(json.loads(f.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        got = []
    if jid and jid not in got:
        got = (got + [jid])[-500:]
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(got), encoding="utf-8")
        except OSError:
            pass
    return set(got)


# ---------------------------------------------------------------- lender: the render itself
def _back(obj, proj: Path):
    if isinstance(obj, dict):
        if set(obj) == {REF}:
            return str(proj / obj[REF])
        return {k: _back(v, proj) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_back(v, proj) for v in obj]
    return obj


def plan(spec: dict) -> int:
    from . import peerjob

    if not peerjob.NAME_RE.match(str(spec.get("project") or "")):
        raise peerjob.JobError("bad project name")
    if not isinstance(spec.get("timeline"), list) or not spec["timeline"]:
        raise peerjob.JobError("render needs a timeline")
    for f in spec.get("files") or []:
        peerjob._rel(f.get("rel"))
    for f in spec.get("fonts") or []:
        peerjob._name(f.get("name"))
    peerjob._need(list(spec.get("files") or []) + list(spec.get("fonts") or []))
    return 100


def run(spec: dict, work: Path, out: Path, progress) -> dict:
    from . import peerjob
    from .pipeline import render

    proj = config.PROJECTS / f"peer_{spec['project']}"
    proj.mkdir(parents=True, exist_ok=True)
    logf = out / "log.txt"

    def log(m: str) -> None:
        with open(logf, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {m}\n")

    # the files, where the borrower has them in its project (a file already there with the same content is kept)
    have = {}
    try:
        have = json.loads((proj / ".peer_files.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    for f in spec.get("files") or []:
        rel = peerjob._rel(f["rel"])
        dst = proj / rel
        if have.get(rel) == f["blob"] and dst.is_file():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(dst.name + ".part")
        shutil.copyfile(peerjob._blob_path(f["blob"]), tmp)
        tmp.replace(dst)
        have[rel] = f["blob"]
    (proj / ".peer_files.json").write_text(json.dumps(have), encoding="utf-8")
    fonts = Path(config.DATA) / "fonts"
    fonts.mkdir(parents=True, exist_ok=True)
    for f in spec.get("fonts") or []:
        dst = fonts / peerjob._name(f["name"])
        if not dst.exists():
            shutil.copyfile(peerjob._blob_path(f["blob"]), dst)
    timeline = _back(spec["timeline"], proj)
    fx = _back(spec.get("fx") or {}, proj)
    music = _back(spec.get("music"), proj) if spec.get("music") else None
    for k in ("fps", "crossfade"):   # the borrower's, so the video is the one it would have made
        if spec.get(k) is not None and config.get(k) != spec[k]:
            log(f"{k}: {spec[k]} (máy này đặt {config.get(k)})")
    log(f"Dựng {len(timeline)} cảnh cho máy khác...")
    final = render.assemble(proj, timeline, int(spec["width"]), int(spec["height"]), bool(spec.get("subs")),
                            Path(music) if music else None, log, lambda f: progress(int(f * 100)), fx=fx)
    dst = out / "final.mp4"
    try:
        os.link(final, dst)   # the same disk: no second copy of a 2 GB file
    except OSError:
        shutil.copyfile(final, dst)
    from .proc import media_duration

    out_info = {"seconds": round(media_duration(dst), 2), "bytes": dst.stat().st_size}
    if spec.get("upload_url"):   # straight to the owner's R2 (fast both ways), not back through the tailnet relay
        try:
            t0 = time.time()
            _put(str(spec["upload_url"]), dst)
            log(f"Đã đưa video lên R2 ({out_info['bytes'] / 2**20:.0f} MB, {time.time() - t0:.0f} giây).")
            out_info["r2"] = True
        except Exception as e:  # noqa: BLE001 - the borrower fetches it from here instead
            log(f"Chưa đưa lên R2 được ({str(e)[:200]}): máy kia tải trực tiếp từ máy này.")
            out_info["r2"] = False
    log("Xong: video sẵn sàng để máy kia tải về.")
    return out_info


def _put(url: str, path: Path, tries: int = 3) -> None:
    """The file PUT to a presigned URL, streamed (a 2 GB video is never held in memory)."""
    size = path.stat().st_size
    for k in range(tries):
        try:
            with open(path, "rb") as f:
                req = urllib.request.Request(url, data=f, method="PUT", headers={"Content-Length": str(size),
                                                                                  "Content-Type": "video/mp4"})
                with urllib.request.urlopen(req, timeout=1800) as r:
                    r.read()
            return
        except Exception:  # noqa: BLE001
            if k == tries - 1:
                raise
            time.sleep(5 * (k + 1))
