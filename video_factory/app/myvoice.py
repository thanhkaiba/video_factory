"""My voices: a set of the owner's own recordings, one per feeling, read by VoxCPM2.

A voice is a zip of short recordings, each with the exact words said in it:
    nam_ke_thuong.mp3 + nam_ke_thuong.txt, nam_buon.mp3 + nam_buon.txt, ...
The feeling is the end of the file name (EMOTIONS); what comes before it is free. ke_thuong (plain telling)
is required, the others are optional. When a line is read, the director's delivery for it picks the recording
of the matching feeling (DELIVERY_EMO), and the plain one stands in for a feeling the voice has no recording of.

On a machine a voice is the folder config.VOICES/<name>/: the recordings as given, a .wav copy of each for the
model, and voice.json ({"files": {feeling: {"file", "wav", "text", "dur", "hash", ...}}, "hash", ...}).

The portal keeps the owner's voices as files in Storage and their small description in the database:
    vfv/<uid>/_i/<name>              {"hash", "at", "gender", "age", "emos"}   the small index every machine reads
    vfv/<uid>/<name>/m               the manifest: the voice.json above, without local paths; each recording's
                                     "path" is its file in Storage (vf/<uid>/voices/<name>/<feeling>-<hash>.<ext>)
    (vfv/<uid>/<name>/f/<feeling>    a voice saved before: the recording base64 in parts - still read)
A machine reads the index now and then, and downloads only a voice it does not have with that hash - and of it
only the recordings whose hash it does not already hold, to its own disk. The database carries a few KB a voice.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import zipfile
from pathlib import Path, PurePosixPath

from . import config

EMOTIONS = ["ke_thuong", "buon", "so_hai", "cang_thang", "vui", "diu_dang", "gian", "thi_tham", "khoc"]
EMO_LABEL = {"ke_thuong": "Kể thường", "buon": "Buồn", "so_hai": "Sợ hãi", "cang_thang": "Căng thẳng", "vui": "Vui",
             "diu_dang": "Dịu dàng", "gian": "Giận", "thi_tham": "Thì thầm", "khoc": "Khóc"}
PLAIN = "ke_thuong"
# the director's deliveries (script.DELIVERIES) -> the recording that carries that feeling
DELIVERY_EMO = {"": PLAIN, "curious": PLAIN, "sad": "buon", "sighs": "buon", "scared": "so_hai", "tense": "cang_thang",
                "excited": "vui", "playful": "vui", "laughs": "vui", "tender": "diu_dang", "soft": "diu_dang",
                "angry": "gian", "loud": "gian", "shouts": "gian", "whispers": "thi_tham", "crying": "khoc"}
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".flac")
MAX_ZIP = 30 * 1024 * 1024       # the zip, and everything in it once unpacked
MIN_SEC, MAX_SEC = 5.0, 30.0     # a recording shorter gives the model too little of the voice; longer slows every line
CLIP_DB = -0.5                   # a peak at or above this is a recording that hit the ceiling (distorted)
NAME_RE = re.compile(r"^[a-z0-9_-]{1,40}$")
GENDERS = ("", "male", "female")
AGES = ("", "child", "young", "adult", "old")
PART = 512 * 1024                # bytes of a recording per database entry (base64 makes it ~680 KB)


class VoiceError(ValueError):
    pass


# ------------------------------------------------------------------ feelings
def emotion_of(filename: str) -> str:
    """The feeling a file is for, from the end of its name ("nam_so_hai.mp3" -> "so_hai"); "" when none fits."""
    stem = PurePosixPath(filename).stem.lower().replace("-", "_").replace(" ", "_")
    for emo in sorted(EMOTIONS, key=len, reverse=True):  # the longest first: "_cang_thang" before a shorter one
        if stem == emo or stem.endswith("_" + emo):
            return emo
    return ""


def emotion_for(delivery: str) -> str:
    return DELIVERY_EMO.get(str(delivery or "").strip().lower(), PLAIN)


def pick(voice: dict, delivery: str) -> tuple[str, dict]:
    """The recording a line with this delivery is read from: (feeling, entry). A feeling the voice has no
    recording of is read from the plain one."""
    files = voice.get("files") or {}
    emo = emotion_for(delivery)
    if emo in files:
        return emo, files[emo]
    if PLAIN in files:
        return PLAIN, files[PLAIN]
    raise VoiceError(f"Giọng '{voice.get('name', '')}' không có file kể thường (ke_thuong).")


# ------------------------------------------------------------------ reading a zip
def _text_of(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            return re.sub(r"\s+", " ", raw.decode(enc)).strip()
        except UnicodeDecodeError:
            continue
    raise VoiceError("không đọc được chữ (hãy lưu file .txt dạng UTF-8)")


def measure(path: Path) -> tuple[float, float]:
    """(seconds, loudest peak in dB) of a recording, as ffmpeg hears it."""
    ff = config.find_tool("ffmpeg")
    r = subprocess.run([ff, "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    peak = re.search(r"max_volume:\s*(-?[\d.]+|-inf) dB", r.stderr)
    if r.returncode != 0 or not dur or not peak:
        raise VoiceError("không đọc được âm thanh")
    secs = int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3))
    return secs, (-99.0 if peak.group(1) == "-inf" else float(peak.group(1)))


def _members(z: zipfile.ZipFile) -> tuple[list[tuple[zipfile.ZipInfo, str]], list[str]]:
    """The files of a zip that may be taken: [(entry, plain name)], and what was left out and why.
    Only files at the top of the zip (or, when everything sits in one folder, at the top of that folder);
    no path that climbs out (..), starts at a root or a drive, or hides in a deeper folder."""
    skipped, files = [], []
    for info in z.infolist():
        name = info.filename.replace("\\", "/")
        if info.is_dir() or name.startswith("__MACOSX/") or PurePosixPath(name).name.startswith("._") or PurePosixPath(name).name in (".DS_Store", "Thumbs.db"):
            continue
        parts = [p for p in name.split("/") if p]
        if not parts or name.startswith("/") or ".." in parts or re.match(r"^[A-Za-z]:", parts[0]):
            skipped.append(f"{info.filename}: đường dẫn lạ, bỏ qua")
            continue
        files.append((info, parts))
    tops = {tuple(p[:-1]) for _, p in files}
    root = () if () in tops or len(tops) != 1 else next(iter(tops))  # the zip of a folder: that one folder counts as the top
    if root and len(root) > 1:
        root = None
    out = []
    for info, parts in files:
        if root is None or tuple(parts[:-1]) != root:
            skipped.append(f"{'/'.join(parts)}: nằm trong thư mục con, bỏ qua")
            continue
        out.append((info, parts[-1]))
    return out, skipped


def read_zip(raw: bytes, work: Path | None = None) -> dict:
    """Check a zip of recordings and say what is in it, file by file:
    {"ok": can be saved, "problems": [about the whole zip], "skipped": [...],
     "files": [{"file", "emotion", "label", "text", "dur", "peak", "size", "problems": [...], "ok"}]}.
    The recordings themselves are left in `work` (a temporary folder) for save()."""
    if len(raw) > MAX_ZIP:
        raise VoiceError(f"File zip {len(raw) / 1e6:.1f} MB, tối đa {MAX_ZIP // (1024 * 1024)} MB.")
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as e:
        raise VoiceError("Đây không phải file zip hợp lệ.") from e
    members, skipped = _members(z)
    if sum(i.file_size for i, _ in members) > MAX_ZIP:
        raise VoiceError(f"Giải nén ra quá {MAX_ZIP // (1024 * 1024)} MB.")
    work = work or Path(config.DATA) / "tmp" / f"myvoice_{int(time.time() * 1000)}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    texts, audios, total = {}, [], 0
    for info, name in members:
        ext = PurePosixPath(name).suffix.lower()
        if ext not in AUDIO_EXT and ext != ".txt":
            skipped.append(f"{name}: không phải file âm thanh hay .txt, bỏ qua")
            continue
        with z.open(info) as f:  # read with a limit: the sizes written in a zip can lie
            data = f.read(MAX_ZIP + 1 - total)
        total += len(data)
        if total > MAX_ZIP:
            raise VoiceError(f"Giải nén ra quá {MAX_ZIP // (1024 * 1024)} MB.")
        if ext == ".txt":
            texts[PurePosixPath(name).stem.lower()] = data
        else:
            audios.append((name, data))
    files, seen = [], {}
    for name, data in sorted(audios, key=lambda a: a[0].lower()):
        stem = PurePosixPath(name).stem.lower()
        emo = emotion_of(name)
        row = {"file": name, "emotion": emo, "label": EMO_LABEL.get(emo, ""), "text": "", "dur": 0.0, "peak": 0.0, "size": len(data),
               "hash": hashlib.sha256(data).hexdigest(), "problems": []}
        if not emo:
            row["problems"].append("tên file không kết thúc bằng một cảm xúc (" + ", ".join(EMOTIONS) + ")")
        elif emo in seen:
            row["problems"].append(f"trùng cảm xúc với {seen[emo]}")
        else:
            seen[emo] = name
        if stem not in texts:
            row["problems"].append(f"thiếu file lời {PurePosixPath(name).stem}.txt")
        else:
            try:
                row["text"] = _text_of(texts.pop(stem))
                if not row["text"]:
                    row["problems"].append("file .txt trống")
            except VoiceError as e:
                row["problems"].append(str(e))
                texts.pop(stem, None)
        local = work / f"{len(files):02d}{PurePosixPath(name).suffix.lower()}"
        local.write_bytes(data)
        row["_path"] = str(local)
        try:
            row["dur"], row["peak"] = measure(local)
            row["dur"], row["peak"] = round(row["dur"], 2), round(row["peak"], 1)
            if row["dur"] < MIN_SEC:
                row["problems"].append(f"ngắn quá ({row['dur']:.1f} s, cần ít nhất {MIN_SEC:.0f} s)")
            elif row["dur"] > MAX_SEC:
                row["problems"].append(f"dài quá ({row['dur']:.1f} s, tối đa {MAX_SEC:.0f} s)")
            if row["peak"] >= CLIP_DB:
                row["problems"].append(f"bị rè: đỉnh {row['peak']:.1f} dB chạm trần (cần dưới {CLIP_DB} dB, thu nhỏ âm lượng lại)")
        except VoiceError as e:
            row["problems"].append(str(e))
        row["ok"] = not row["problems"]
        files.append(row)
    for stem in texts:
        skipped.append(f"{stem}.txt: không có file âm thanh cùng tên, bỏ qua")
    problems = []
    if not audios:
        problems.append("Trong zip không có file âm thanh nào (.mp3, .wav, .m4a, .flac) ở cấp gốc.")
    elif not any(r["ok"] and r["emotion"] == PLAIN for r in files):
        problems.append("Bắt buộc có một file kể thường hợp lệ (tên kết thúc bằng _ke_thuong, kèm .txt).")
    return {"ok": not problems, "problems": problems, "skipped": skipped, "files": files, "work": str(work)}


def public(report: dict) -> dict:
    """A report without the machine's own paths."""
    return {**{k: v for k, v in report.items() if k != "work"}, "files": [{k: v for k, v in f.items() if not k.startswith("_")} for f in report["files"]]}


# ------------------------------------------------------------------ voices on this machine
def folder(name: str) -> Path:
    if not NAME_RE.match(name or ""):
        raise VoiceError("Tên giọng chỉ gồm chữ thường không dấu, số, _ và - (tối đa 40 ký tự), ví dụ anh_nam.")
    return config.VOICES / name


def voice_hash(files: dict) -> str:
    return hashlib.sha256("\n".join(f"{e}|{f['hash']}|{f['text']}" for e, f in sorted(files.items())).encode()).hexdigest()


def _wav(src: Path, dst: Path) -> None:
    """The copy the model reads: mono 16-bit wav at the recording's own rate."""
    tmp = dst.with_suffix(".tmp.wav")
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-ac", "1", "-c:a", "pcm_s16le", str(tmp)], check=True, capture_output=True, timeout=120)
    tmp.replace(dst)


def save(name: str, report: dict, gender: str = "", age: str = "", source: str = "local") -> dict:
    """Keep the valid recordings of a checked zip as the voice `name` (replacing one of that name)."""
    d = folder(name)
    rows = [r for r in report["files"] if r.get("ok")]
    if not any(r["emotion"] == PLAIN for r in rows):
        raise VoiceError("Bắt buộc có một file kể thường hợp lệ (ke_thuong).")
    tmp = d.with_name(d.name + ".new")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    files = {}
    for r in rows:
        ext = PurePosixPath(r["file"]).suffix.lower()
        shutil.copyfile(r["_path"], tmp / f"{r['emotion']}{ext}")
        if ext != ".wav":
            _wav(tmp / f"{r['emotion']}{ext}", tmp / f"{r['emotion']}.wav")
        files[r["emotion"]] = {"file": f"{r['emotion']}{ext}", "wav": f"{r['emotion']}.wav", "orig": r["file"], "text": r["text"],
                               "dur": r["dur"], "peak": r["peak"], "size": r["size"], "hash": r["hash"]}
    meta = {"name": name, "gender": gender if gender in GENDERS else "", "age": age if age in AGES else "", "files": files,
            "hash": voice_hash(files), "at": int(time.time()), "from": source}
    (tmp / "voice.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    old = d.with_name(d.name + ".old")
    shutil.rmtree(old, ignore_errors=True)
    if d.exists():
        d.rename(old)
    tmp.rename(d)
    shutil.rmtree(old, ignore_errors=True)
    if report.get("work"):
        shutil.rmtree(report["work"], ignore_errors=True)
    return meta


def load(name: str) -> dict | None:
    try:
        meta = json.loads((folder(name) / "voice.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, VoiceError):
        return None
    meta["dir"] = str(folder(name))
    return meta


def names() -> list[str]:
    return sorted(p.name for p in config.VOICES.iterdir() if p.is_dir() and NAME_RE.match(p.name) and (p / "voice.json").exists()) if config.VOICES.exists() else []


def voices() -> list[dict]:
    """For the channel's voice list and the casting: [{"id", "name", "gender", "age", "note", "emotions"}]."""
    sync(wait=False)
    out = []
    for n in names():
        v = load(n)
        if not v:
            continue
        emos = [e for e in EMOTIONS if e in v["files"]]
        age = {"adult": "adult", "young": "young", "old": "old", "child": "young"}.get(v.get("age") or "", "")
        out.append({"id": n, "name": f"{n} ({len(emos)} cảm xúc)", "gender": v.get("gender") or "", "age": age,
                    "note": ", ".join(EMO_LABEL[e] for e in emos), "emotions": emos, "hash": v["hash"]})
    return out


def delete(name: str) -> None:
    shutil.rmtree(folder(name), ignore_errors=True)


def job_refs(name: str) -> dict:
    """For the reading worker: {feeling: {"wav", "text"}} of the voice, with absolute paths."""
    v = load(name)
    if not v:
        sync(wait=True)
        v = load(name)
    if not v:
        raise VoiceError(f"Máy này chưa có giọng '{name}'. Tải giọng lên ở portal (Giọng của tôi) rồi chờ máy nhận về.")
    d = Path(v["dir"])
    return {e: {"wav": str(d / (f.get("wav") or f["file"])), "text": f["text"]} for e, f in v["files"].items()}


# ------------------------------------------------------------------ from the portal (database), once per machine
_sync = {"at": 0.0, "lock": threading.Lock(), "error": ""}
SYNC_EVERY = 600


def _cloud_base() -> str | None:
    if config.rented():   # "GPU thuê" runs with the portal off: the voices on this machine are the ones read
        return None
    from . import cloud

    try:
        if cloud.gate() or not cloud.pairing():
            return None
        s = cloud._settings()
    except Exception:  # noqa: BLE001 - not paired, nothing to fetch
        return None
    return f"{s['url']}/vfv/{urllib.parse.quote(s['uid'], safe='')}"


def _fetch(base: str, name: str, entry: dict, log) -> None:
    from . import cloud

    q = urllib.parse.quote
    man = cloud._db("GET", f"{base}/{q(name, safe='')}/m", timeout=60)
    if not isinstance(man, dict) or not isinstance(man.get("files"), dict) or man.get("hash") != entry.get("hash"):
        raise VoiceError("bản trên server chưa ghi xong")
    have = load(name) or {}
    have_dir = Path(have["dir"]) if have.get("dir") else None
    tmp = folder(name).with_name(name + ".sync")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    files = {}
    for emo, f in man["files"].items():
        if emo not in EMOTIONS or not re.fullmatch(r"[0-9a-f]{64}", str(f.get("hash") or "")):
            continue
        ext = str(f.get("ext") or ".mp3").lower()
        ext = ext if ext in AUDIO_EXT else ".mp3"
        old = (have.get("files") or {}).get(emo)
        dst = tmp / f"{emo}{ext}"
        if old and old.get("hash") == f["hash"] and have_dir and (have_dir / old["file"]).exists():
            shutil.copyfile(have_dir / old["file"], dst)  # the same recording is here already: not downloaded again
        else:
            if f.get("path"):   # the file in Storage, downloaded to this machine
                cloud.get_file(str(f["path"]), dst)
                raw = dst.read_bytes()
            else:   # a voice saved before recordings went to Storage: base64 parts in the database
                parts = cloud._db("GET", f"{base}/{q(name, safe='')}/f/{emo}", timeout=180)
                seq = parts if isinstance(parts, list) else [parts[k] for k in sorted(parts, key=int)] if isinstance(parts, dict) else []
                raw = b"".join(base64.b64decode(str(p or "")) for p in seq)  # each part is encoded on its own (with its padding)
            if hashlib.sha256(raw).hexdigest() != f["hash"]:
                raise VoiceError(f"file {emo} tải về không khớp mã kiểm tra")
            dst.write_bytes(raw)
            log(f"Giọng {name}: nhận {EMO_LABEL.get(emo, emo)} ({len(raw) / 1e3:.0f} KB).")
        if ext != ".wav":
            _wav(dst, tmp / f"{emo}.wav")
        files[emo] = {"file": dst.name, "wav": f"{emo}.wav", "orig": str(f.get("orig") or "")[:120], "text": str(f.get("text") or "")[:2000],
                      "dur": float(f.get("dur") or 0), "peak": float(f.get("peak") or 0), "size": int(f.get("size") or 0), "hash": f["hash"]}
    if PLAIN not in files or voice_hash(files) != man["hash"]:
        shutil.rmtree(tmp, ignore_errors=True)
        raise VoiceError("bản trên server không đủ hoặc không khớp")
    meta = {"name": name, "gender": man.get("gender") if man.get("gender") in GENDERS else "", "age": man.get("age") if man.get("age") in AGES else "",
            "files": files, "hash": man["hash"], "at": int(man.get("at") or time.time()), "from": "cloud"}
    (tmp / "voice.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    d = folder(name)
    old_dir = d.with_name(name + ".old")
    shutil.rmtree(old_dir, ignore_errors=True)
    if d.exists():
        d.rename(old_dir)
    tmp.rename(d)
    shutil.rmtree(old_dir, ignore_errors=True)


def sync(wait: bool = True, force: bool = False, log=lambda m: None) -> dict:
    """Bring this machine's voices in line with the portal's: new or changed ones downloaded (only what differs),
    ones the owner removed there removed here (only those that came from there). Reads the small index at most
    every SYNC_EVERY seconds unless forced; wait=False runs it in the background."""
    if not wait:
        if force or time.time() - _sync["at"] >= SYNC_EVERY:
            threading.Thread(target=sync, kwargs={"force": force, "log": log}, daemon=True).start()
        return {}
    if not _sync["lock"].acquire(blocking=False):
        return {}
    try:
        if not force and time.time() - _sync["at"] < SYNC_EVERY:
            return {}
        _sync["at"] = time.time()
        base = _cloud_base()
        if not base:
            return {}
        from . import cloud

        index = cloud._db("GET", f"{base}/_i", timeout=30) or {}
        got, failed = [], {}
        for name, entry in index.items() if isinstance(index, dict) else []:
            if not NAME_RE.match(name) or not isinstance(entry, dict):
                continue
            have = load(name)
            if have and have.get("hash") == entry.get("hash"):
                continue
            try:
                _fetch(base, name, entry, log)
                got.append(name)
            except Exception as e:  # noqa: BLE001 - one voice must not stop the others; tried again next time
                failed[name] = str(e)[:200]
                shutil.rmtree(config.VOICES / f"{name}.sync", ignore_errors=True)
        gone = [n for n in names() if n not in index and (load(n) or {}).get("from") == "cloud"]
        for n in gone:
            delete(n)
        _sync["error"] = "; ".join(f"{k}: {v}" for k, v in failed.items())
        if failed:
            _sync["at"] = time.time() - SYNC_EVERY + 120  # a voice half-written on the server: look again in two minutes
        return {"got": got, "removed": gone, "failed": failed}
    finally:
        _sync["lock"].release()


def mine() -> dict:
    """For the heartbeat: {name: hash} of the voices on this machine (the portal shows which machine has which)."""
    out = {}
    for n in names():
        v = load(n)
        if v:
            out[n] = v["hash"][:12]
    return out


def _loop() -> None:
    time.sleep(20)
    while True:
        try:
            sync(force=True)
        except Exception:  # noqa: BLE001 - never let the loop die; the next round tries again
            pass
        time.sleep(SYNC_EVERY)


def start() -> None:
    threading.Thread(target=_loop, daemon=True).start()


# ------------------------------------------------------------------ text in parts
_SENT = re.compile(r"(?<=[.!?…;:])\s+|(?<=[.!?…][\"”’)\]])\s+")


def chunk_text(text: str, limit: int = 300) -> list[str]:
    """A line in parts of about `limit` characters, cut between sentences (a sentence longer than that between
    its clauses, then between words), so the model reads each part in one steady breath."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return []
    pieces = []
    for sent in _SENT.split(text):
        sent = sent.strip()
        while len(sent) > limit:
            cut = max(sent.rfind(", ", 0, limit), sent.rfind("; ", 0, limit))
            cut = cut + 1 if cut > limit // 3 else (sent.rfind(" ", 0, limit) if sent.rfind(" ", 0, limit) > limit // 3 else limit)
            pieces.append(sent[:cut].strip())
            sent = sent[cut:].strip()
        if sent:
            pieces.append(sent)
    out = []
    for p in pieces:  # sentences next to each other share a part while it stays under the limit
        if out and len(out[-1]) + 1 + len(p) <= limit:
            out[-1] += " " + p
        else:
            out.append(p)
    return out
