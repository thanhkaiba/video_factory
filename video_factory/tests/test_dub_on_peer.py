"""A Vietsub dub's heavy parts on another of the owner's machines (the owner, 2026-12-21: #143's 19-minute film was
dubbed on the 1660's CPU): the film's sound split into music and speech, and the lines read by VieNeu, as peer jobs."""
import hashlib
import shutil
from pathlib import Path

import numpy as np
import pytest

from app import config, peerjob
from app.pipeline import dub


class FakeBox:
    """The borrower's client for a machine that runs the job with the lender's own runner (no network)."""
    peer = "DESKTOP-TEST"

    def __init__(self, lender_dir: Path, runner):
        self.lender, self.runner, self.jobs, self.sent = lender_dir, runner, {}, []

    def blob(self, path):
        data = Path(path).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        dest = peerjob._blob_path(sha)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        self.sent.append(Path(path).name)
        return {"blob": sha, "ext": Path(path).suffix.lower()}

    def submit(self, kind, spec):
        peerjob.plan(kind, spec)
        jid = f"j{len(self.jobs)}"
        work = self.lender / jid
        (work / "out").mkdir(parents=True)
        res = self.runner(spec, work, work / "out", lambda n: None)
        self.jobs[jid] = (work / "out", res)
        return jid

    def wait(self, jid, on_progress=None, timeout=0):
        out, res = self.jobs[jid]
        return {"status": "done", "files": res.get("files") or [], "done": 1}

    def fetch(self, jid, name, dest):
        shutil.copy(self.jobs[jid][0] / name, dest)
        return Path(dest)

    def drop(self, jid):
        pass


@pytest.fixture
def lender(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path / "lender_data")
    return tmp_path / "lender_jobs"


def _tone(path: Path, seconds: float = 0.5) -> Path:
    dub._write(np.full(int(dub.RATE * seconds), 0.25, np.float32), path)
    return path


def test_the_dub_stage_is_the_voice_steps():
    assert config.STEP_OF_STAGE["dub"] == "voice"


def test_the_new_kinds_are_checked():
    peerjob.plan("vieneu", {"voice": "Trúc Ly", "items": [{"name": "line_0000.wav", "text": "Xin chào"}]})
    with pytest.raises(peerjob.JobError):
        peerjob.plan("vieneu", {"voice": "", "items": [{"name": "a.wav", "text": "x"}]})
    with pytest.raises(peerjob.JobError):
        peerjob.plan("vieneu", {"voice": "v", "items": [{"name": "../a.wav", "text": "x"}]})
    with pytest.raises(peerjob.JobError):
        peerjob.plan("separate", {"audio": {"blob": "0" * 64, "ext": ".flac"}, "stem": "drums", "model": dub.MODEL})
    with pytest.raises(peerjob.JobError):   # the file was not sent
        peerjob.plan("separate", {"audio": {"blob": "0" * 64, "ext": ".flac"}, "stem": "both", "model": dub.MODEL})
    assert {"separate", "vieneu"} <= set(peerjob.KINDS) and {"separate", "vieneu"} <= set(peerjob.RUNNERS)


def test_a_machine_without_the_engine_does_not_get_it():
    assert not peerjob._runs({"can": {"separate": False}}, "separate")
    assert peerjob._runs({"can": {"vieneu": True}}, "vieneu")


def test_done_here_when_the_voice_step_is_here(monkeypatch):
    monkeypatch.setattr(peerjob, "target", lambda: None)
    assert dub._peer_box("separate") is None


def test_the_film_is_split_on_the_other_machine(tmp_path, lender, monkeypatch):
    from app.pipeline import vietsub

    def worker(job, work, tick):   # the lender's audio-separator: both stems as wav files
        d = Path(job["out_dir"])
        d.mkdir(parents=True, exist_ok=True)
        assert Path(job["audio"]).suffix == ".flac" and job["stem"] == "both"
        return {"background": str(_tone(d / "x_(Instrumental).wav")), "vocals": str(_tone(d / "x_(Vocals).wav"))}

    monkeypatch.setattr(vietsub, "_worker", worker)
    monkeypatch.setattr(vietsub, "installed", lambda: True)
    box = FakeBox(lender, peerjob._run_separate)
    monkeypatch.setattr(dub, "_peer_box", lambda kind, log=print: box)
    work = tmp_path / "dub"
    work.mkdir()
    got = dub._separate(_tone(work / "orig.wav"), work, "both", "sep_both", lambda n: None, lambda m: None)
    assert box.sent == ["orig_send.flac"]   # FLAC over the tailnet, not the wav
    for key in ("background", "vocals"):
        assert Path(got[key]).suffix == ".wav" and Path(got[key]).stat().st_size > 1000


def test_the_lines_are_read_on_the_other_machine(tmp_path, lender, monkeypatch):
    from app.pipeline import tts

    def synth(name, script, job, job_file, tick):   # the lender's VieNeu: one wav per line
        assert name == "vieneu" and job["voice"] == "Trúc Ly"
        for it in job["items"]:
            _tone(Path(it["out"]))

    monkeypatch.setattr(tts, "_run_worker", synth)
    monkeypatch.setattr(tts, "engine_python", lambda name: Path(__file__))
    box = FakeBox(lender, peerjob._run_vieneu)
    monkeypatch.setattr(dub, "_peer_box", lambda kind, log=print: box)
    monkeypatch.setattr(tts, "_vieneu_synth", lambda *a, **k: pytest.fail("read here, not there"))
    files = dub._speak_vieneu({3: "Một", 7: "Hai"}, {"dub_voice": dub.VIENEU + "Trúc Ly"}, tmp_path / "lines")
    assert sorted(files) == [3, 7] and all(f.stat().st_size > 1000 for f in files.values())


def test_many_lines_are_read_together_and_stay_in_their_order(tmp_path, monkeypatch):
    import numpy as np

    from app.pipeline import dub

    monkeypatch.setattr(dub, "_decode", lambda f, speed=1.0: np.zeros(int(dub.RATE * int(f.stem) / 100), dtype=np.float32))
    files = {k: tmp_path / f"{k + 1}.wav" for k in range(450)}
    d = dub._durations(files)
    assert list(d) == list(files) and all(abs(d[k] - (k + 1) / 100) < 1e-3 for k in d)
