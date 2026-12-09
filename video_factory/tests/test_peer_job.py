"""The voice, the sounds and the music made on another of the owner's machines (app/peerjob.py): the lender takes a
job only from the machine it is lent to, runs it with its own engines and gives the files back; the borrower sends
the very job the rented GPU would get and finds each file where its own engine would have written it. No network:
the "peer" here is this process's own job store behind a fake client."""
import asyncio
import hashlib
import json
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import isolate  # noqa: E402

DATA = isolate.data("vf_peerjob_test_")

from app import config, gpu_remote, peerjob, peers  # noqa: E402


def _wait(store: peerjob.Store, jid: str, secs: float = 10) -> dict:
    end = time.time() + secs
    while time.time() < end:
        v = store.view(jid)
        if v["status"] in ("done", "error"):
            return v
        time.sleep(0.02)
    raise AssertionError("job did not end")


class FakePeerBox(gpu_remote.Box):
    """gpu_remote.Box talking to a peerjob.Store in this process instead of over the tailnet."""
    peer = "may-4090"

    def __init__(self, store: peerjob.Store, who: str = "may-1660"):
        super().__init__("https://may-4090.example:8765/api/peer/gpu", "", poll=0.01)
        self.store, self.who, self.uploads = store, who, 0

    def blob(self, path):
        path = Path(path)
        sha = gpu_remote.sha256_file(path)
        if not peerjob.has_blob(sha):
            peerjob.admit(self.who)
            peerjob.put_blob(sha, [path.read_bytes()])
            self.uploads += 1
        return {"blob": sha, "ext": path.suffix.lower()}

    def submit(self, kind, spec):
        peerjob.admit(self.who)
        return self.store.submit(kind, spec, self.who)["id"]

    def _get(self, path, timeout=30, tries=6):
        return self.store.view(path.rsplit("/", 1)[-1])

    def fetch(self, jid, name, dest):
        Path(dest).write_bytes(self.store.file(jid, name).read_bytes())
        return Path(dest)

    def by_key(self, key):
        j = self.store.by_key(key, self.who)
        return j["id"] if j else None

    def drop(self, jid):
        self.store.drop(jid)


def _fake_tts(spec, work, out, progress):
    """The lender's VoxCPM2, faked: one file per line, named as asked, saying which recording it was read with."""
    for k, it in enumerate(spec["items"]):
        ref = spec["refs"][it["ref"]]
        (out / it["name"]).write_bytes(f"{it['ref']}|{ref['text']}|{' '.join(it['parts'])}".encode())
        progress(k + 1)
    return {"files": [it["name"] for it in spec["items"]]}


def _fake_sfx(spec, work, out, progress):
    res = {}
    for it in spec["items"]:
        (out / f"{it['key']}.wav").write_bytes(b"RIFF" + str(it["prompt"]).encode())
        res[str(it["key"])] = {"ok": True}
    return res


class Lender(unittest.TestCase):
    def setUp(self):
        peers._lease.update(who="", until=0.0, at=0.0)
        self.store = peerjob.Store({"tts": _fake_tts, "sfx": _fake_sfx, "listen": lambda *a: {"0": {"p": 0.9}}, "music": lambda *a: {}})

    def lend_to(self, who="may-1660"):
        peers._lease.update(who=who, until=time.time() + 3600, at=time.time())

    def test_a_file_is_kept_only_under_its_own_hash(self):
        data = b"a reference voice"
        sha = hashlib.sha256(data).hexdigest()
        with self.assertRaises(peerjob.JobError):
            peerjob.put_blob(hashlib.sha256(b"other").hexdigest(), [data])
        self.assertFalse(peerjob.has_blob(hashlib.sha256(b"other").hexdigest()))
        peerjob.put_blob(sha, [data])
        self.assertTrue(peerjob.has_blob(sha))
        with self.assertRaises(peerjob.JobError):
            peerjob.put_blob("../../etc", [data])

    def test_a_job_naming_a_file_not_sent_is_refused(self):
        spec = {"refs": {"nam/calm": {"blob": "0" * 64, "ext": ".wav", "text": "x"}},
                "items": [{"name": "0000.wav", "ref": "nam/calm", "parts": ["xin chào"]}]}
        with self.assertRaises(peerjob.JobError):
            self.store.submit("tts", spec, "may-1660")
        with self.assertRaises(KeyError):
            self.store.submit("clip", {}, "may-1660")

    def test_only_the_machine_it_is_lent_to(self):
        self.lend_to("may-khac")
        with mock.patch.object(peers, "grant", side_effect=ValueError("Máy này đang cho may-khac mượn.")):
            with self.assertRaises(peerjob.Refused):
                peerjob.admit("may-1660")
        peerjob.admit("may-khac")
        with self.assertRaises(peerjob.Refused):
            peerjob.admit("")

    def test_not_lent_yet_it_is_asked_for_the_hour(self):
        with mock.patch.object(peers, "grant", return_value={"until": time.time() + 3600}) as g:
            peerjob.admit("may-1660")
        g.assert_called_once_with("may-1660", 60)

    def test_a_running_job_keeps_the_lease(self):
        self.lend_to()
        peers._lease["at"] = time.time() - peers.IDLE_END - 5   # nothing drawn for longer than the idle end
        with mock.patch.object(peers, "_drawing_for_others", return_value=False), \
                mock.patch.object(peerjob.STORE, "busy", return_value=True):
            self.assertEqual(peers.lent(), "may-1660")

    def test_the_card_says_it_takes_jobs(self):
        with mock.patch("app.jobs.working", return_value=0), mock.patch.object(peers, "_comfy_alive", return_value=True), \
                mock.patch.object(peerjob, "can", return_value={"voxcpm": True, "mmaudio": False, "clap": False, "comfy": True}):
            c = peers.card()
        self.assertEqual(c["jobs"], peerjob.VERSION)
        self.assertTrue(c["can"]["voxcpm"])
        with mock.patch.object(peers, "_get", return_value={**c, "lend": True}), mock.patch.object(peers, "card", return_value={"name": "me"}):
            row = peers._look({"dns": "may-4090.ts.net", "host": "may-4090", "ip": "100.1.1.1"})
        self.assertEqual(row["jobs"], peerjob.VERSION)
        self.assertTrue(row["can"]["voxcpm"])


class Borrower(unittest.TestCase):
    def setUp(self):
        peers._lease.update(who="may-1660", until=time.time() + 3600, at=time.time())   # lent to us (the fake peer is us)
        self.store = peerjob.Store({"tts": _fake_tts, "sfx": _fake_sfx})
        self.box = FakePeerBox(self.store)
        self.dir = Path(DATA) / "borrower"
        self.dir.mkdir(parents=True, exist_ok=True)

    def test_the_voice_job_comes_back_where_the_local_reader_writes(self):
        ref = self.dir / "calm.wav"
        ref.write_bytes(b"RIFF reference")
        outs = [self.dir / f"{i:03d}.raw.wav" for i in range(3)]
        job = {"model_dir": "x", "refs": {"nam/calm": {"wav": str(ref), "text": "lời mẫu"}},
               "items": [{"out": str(o), "ref": "nam/calm", "parts": [f"câu {i}"]} for i, o in enumerate(outs)], "cfg_value": 2.0, "steps": 10}
        ticks = []
        with mock.patch.object(gpu_remote, "_note") as note, mock.patch("app.rent.doing") as doing:
            gpu_remote.tts(job, ticks.append, box=self.box)
        self.assertEqual(ticks, [1, 2, 3])
        self.assertEqual(outs[2].read_bytes().decode(), "nam/calm|lời mẫu|câu 2")
        note.assert_not_called()      # a peer's work is not booked as the rented GPU's
        doing.assert_not_called()
        # the same recording again: not sent twice
        gpu_remote.tts(job, lambda n: None, box=self.box)
        self.assertEqual(self.box.uploads, 1)

    def test_tts_routes_the_voice_step_to_the_chosen_machine(self):
        from app.pipeline import tts

        ref = self.dir / "vui.wav"
        ref.write_bytes(b"RIFF vui")
        out = self.dir / "000.raw.wav"
        vals = {"peer_step": True, "peer_pick": "may-4090"}
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))), \
                mock.patch.object(config, "rented", return_value=False), \
                mock.patch.object(tts, "voxcpm_installed", return_value=False), \
                mock.patch("app.myvoice.job_refs", return_value={"vui": {"wav": str(ref), "text": "mẫu"}}), \
                mock.patch("app.myvoice.pick", return_value=("vui", None)), \
                mock.patch("app.myvoice.chunk_text", side_effect=lambda t: [t]), \
                mock.patch.object(peerjob, "box", return_value=self.box) as pick, \
                mock.patch.object(tts, "_run_worker") as local:
            tts._voxcpm_synth([("⟪nam⟫ Xin chào.", out)], {"tts_voice": "nam"}, lambda n: None)
        pick.assert_called_once_with("may-4090", "tts")
        local.assert_not_called()
        self.assertTrue(out.read_bytes().startswith(b"nam/vui"))

    def test_mmaudio_on_the_chosen_machine(self):
        from app.pipeline import sfx

        pic = self.dir / "005.png"
        pic.write_bytes(b"PNG")
        items = [{"key": "5", "prompt": "a dog barks", "negative": "", "seconds": 4, "seed": 1, "video": "", "image": str(pic),
                  "out": str(self.dir / "5.wav")}]
        vals = {"peer_step": True, "peer_pick": "*"}
        with mock.patch.object(config, "get", side_effect=lambda k: vals.get(k, config.DEFAULTS.get(k))), \
                mock.patch.object(config, "rented", return_value=False), \
                mock.patch.object(peerjob, "box", return_value=self.box) as pick:
            self.assertTrue(sfx.mm_ready())
            got = sfx.mm_run(items)
            self.assertEqual(sfx._generators(), [])   # no Stable Audio here when the step runs elsewhere
        pick.assert_called_once_with("*", "sfx")
        self.assertTrue(got["5"]["ok"])
        self.assertEqual((self.dir / "5.wav").read_bytes(), b"RIFFa dog barks")

    def test_a_peer_gone_or_old_is_said_plainly(self):
        old = {"name": "may-5070", "url": "https://b", "free": True, "jobs": 0}
        with mock.patch.object(peers, "scan", return_value=[old]):
            with self.assertRaises(peerjob.PeerError) as e:
                peerjob.find("may-5070")
            self.assertIn("cập nhật", str(e.exception))
            with self.assertRaises(peerjob.PeerError):
                peerjob.find("may-4090")
        busy = {"name": "may-4090", "url": "https://a", "free": False, "why": "đang làm video của nó", "jobs": 1, "lent_to": ""}
        with mock.patch.object(peers, "scan", return_value=[busy]), mock.patch.object(peers, "card_name", return_value="may-1660"):
            with self.assertRaises(peerjob.PeerError) as e:
                peerjob.find("may-4090")
            self.assertIn("bận", str(e.exception))

    def test_any_free_peer_that_has_the_engine(self):
        rows = [{"name": "a", "free": True, "jobs": 1, "can": {"voxcpm": False}}, {"name": "b", "free": True, "jobs": 1, "can": {"voxcpm": True}}]
        with mock.patch.object(peers, "scan", return_value=rows):
            self.assertEqual(peerjob.find("*", "tts")["name"], "b")


class Endpoints(unittest.TestCase):
    """The lender's HTTP side (main.py), called as functions (no test client in this install)."""

    class Req:
        def __init__(self, who, body=b""):
            self.headers = {"x-vf-peer": who} if who else {}
            self._body = body

        async def body(self):
            return self._body

    def setUp(self):
        from app import main

        self.main = main
        peers._lease.update(who="may-1660", until=time.time() + 3600, at=time.time())
        self.store = peerjob.Store({"tts": _fake_tts})
        p = mock.patch.object(peerjob, "STORE", self.store)
        p.start()
        self.addCleanup(p.stop)

    def test_send_run_fetch_drop(self):
        from fastapi import HTTPException

        data = b"RIFF a voice"
        sha = hashlib.sha256(data).hexdigest()
        self.assertEqual(self.main.peer_blob_head(sha, self.Req("may-1660")).status_code, 404)
        asyncio.run(self.main.peer_blob_put(sha, self.Req("may-1660", data)))
        self.assertEqual(self.main.peer_blob_head(sha, self.Req("may-1660")).status_code, 200)
        spec = {"refs": {"v/calm": {"blob": sha, "ext": ".wav", "text": "t"}}, "items": [{"name": "0000.wav", "ref": "v/calm", "parts": ["a"]}], "key": "k1"}
        jid = self.main.peer_job_submit("tts", spec, self.Req("may-1660"))["id"]
        self.assertEqual(_wait(self.store, jid)["status"], "done")
        self.assertEqual(self.main.peer_job_view(jid, self.Req("may-1660"))["files"], ["0000.wav"])
        self.assertEqual(self.main.peer_job_by_key("k1", self.Req("may-1660"))["id"], jid)
        self.assertTrue(Path(self.main.peer_job_file(jid, "0000.wav", self.Req("may-1660")).path).exists())
        with self.assertRaises(HTTPException) as e:   # another machine never sees this one's work
            self.main.peer_job_view(jid, self.Req("may-khac"))
        self.assertEqual(e.exception.status_code, 404)
        with self.assertRaises(HTTPException) as e:   # nor gives work while it is lent to another
            with mock.patch.object(peers, "grant", side_effect=ValueError("Máy này đang cho may-1660 mượn.")):
                self.main.peer_job_submit("tts", spec, self.Req("may-khac"))
        self.assertEqual(e.exception.status_code, 409)
        with self.assertRaises(HTTPException) as e:
            self.main.peer_job_submit("tts", spec, self.Req(""))
        self.assertEqual(e.exception.status_code, 403)
        self.assertTrue(self.main.peer_job_drop(jid, self.Req("may-1660"))["ok"])
        self.assertIsNone(self.store.get(jid))


if __name__ == "__main__":
    unittest.main()
