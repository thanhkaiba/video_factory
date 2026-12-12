"""The link between the portal and the workers (app/cloud.py, app/hub.py), tested without Firebase.

    python tests/test_link.py            # against a small stand-in for the Realtime Database's REST interface (below)
    VF_TEST_DB=http://127.0.0.1:9000 python tests/test_link.py     # against the Firebase database emulator instead

Standard library only. Nothing outside this process is touched: the app's data folder is a temporary one, and the
database is the stand-in (or the local emulator, in a namespace of its own; the tests that need a server whose clock
differs from this machine's are skipped there, as the emulator's clock is this machine's).
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import isolate  # noqa: E402

isolate.data("vf_link_test_")   # never the real data folder, even when the app was imported first (tests/isolate.py)

from app import cloud, hub  # noqa: E402

EMULATOR = os.environ.get("VF_TEST_DB", "").rstrip("/")
NS = "demo-vf-" + uuid.uuid4().hex[:8]
MIN = 60_000


# ---------------------------------------------------------------- a stand-in for the database
class FakeDB:
    """What the workers use of the Realtime Database's REST interface: GET / PUT / PATCH / POST / DELETE on a JSON
    tree, ETag + if-match (a conditional write), orderBy + equalTo + limitToFirst, and {".sv": "timestamp"}.
    `skew` (ms) is how far this server's clock is from the machine's the tests run on."""

    def __init__(self) -> None:
        self.tree: dict = {}
        self.skew = 0
        self.lock = threading.Lock()
        self.pushed = 0
        db = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # noqa: ANN002 - quiet
                pass

            def _go(self) -> None:
                u = urllib.parse.urlsplit(self.path)
                parts = [urllib.parse.unquote(p) for p in u.path.removesuffix(".json").strip("/").split("/") if p]
                query = dict(urllib.parse.parse_qsl(u.query))
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                with db.lock:
                    status, out, etag = db.handle(self.command, parts, query, body, self.headers.get("if-match"))
                raw = json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                if self.headers.get("X-Firebase-ETag") or status == 412:
                    self.send_header("ETag", etag)
                self.end_headers()
                self.wfile.write(raw)

            do_GET = do_PUT = do_PATCH = do_POST = do_DELETE = _go

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_address[1]}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def now(self) -> int:
        return int(time.time() * 1000) + self.skew

    def _resolve(self, x):
        if isinstance(x, dict):
            if x == {".sv": "timestamp"}:
                return self.now()
            return {k: v for k, v in ((k, self._resolve(v)) for k, v in x.items()) if v is not None}  # null is not stored
        return x

    def _at(self, parts: list[str]):
        node = self.tree
        for p in parts:
            node = node.get(p) if isinstance(node, dict) else None
        return None if node in ({}, None) else node

    def _set(self, parts: list[str], value) -> None:
        if not parts:
            self.tree = value or {}
            return
        node = self.tree
        for p in parts[:-1]:
            node = node.setdefault(p, {}) if isinstance(node.get(p), dict) or p not in node else node.__setitem__(p, {}) or node[p]
        if value in (None, {}):
            node.pop(parts[-1], None)
        else:
            node[parts[-1]] = value

    def handle(self, method: str, parts: list[str], query: dict, body, if_match):
        cur = self._at(parts)
        etag = hashlib.sha1(json.dumps(cur, sort_keys=True).encode()).hexdigest()
        if method == "GET":
            if "orderBy" in query and isinstance(cur, dict):
                child, want = json.loads(query["orderBy"]), json.loads(query["equalTo"])
                cur = {k: v for k, v in cur.items() if isinstance(v, dict) and v.get(child) == want}
                cur = dict(sorted(cur.items())[:int(query.get("limitToFirst") or 10**9)])
            return 200, cur, etag
        if if_match is not None and if_match != etag:
            return 412, cur, etag
        if method == "DELETE":
            self._set(parts, None)
            return 200, None, etag
        value = self._resolve(body)
        if method == "PUT":
            self._set(parts, value)
        elif method == "PATCH":
            for k, v in (body or {}).items():
                self._set(parts + k.split("/"), self._resolve(v))
        elif method == "POST":
            self.pushed += 1
            name = f"-N{self.pushed:06d}"
            self._set(parts + [name], value)
            return 200, {"name": name}, etag
        return 200, value, etag  # like the real one, the answer carries what was written (the server's time filled in)


FAKE = None if EMULATOR else FakeDB()
URL = EMULATOR or FAKE.url
UID = "owner1"
CFG = {"url": URL, "uid": UID, "query": "", "bucket": "", "base": f"{URL}/vf/{UID}/workers/me"}
BASE = f"{URL}/vf/{UID}"
if EMULATOR:  # the emulator wants the indexes the queries use: it gets the portal's own rules
    _rules = (Path(__file__).resolve().parent.parent / "portal" / "database.rules.json").read_bytes()
    urllib.request.urlopen(urllib.request.Request(f"{URL}/.settings/rules.json?ns={NS}", data=_rules, method="PUT", headers={"Authorization": "Bearer owner"}), timeout=30).read()
_who = threading.local()


def _request(url: str, method: str = "GET", data: bytes | None = None, headers: dict | None = None, storage: bool = False):
    url += ("&" if "?" in url else "?") + "ns=" + NS
    return urllib.request.Request(url, data=data, method=method, headers={**(headers or {}), "Authorization": "Bearer owner"})


def me() -> str:
    return getattr(_who, "id", "me")


class Link(unittest.TestCase):
    def setUp(self) -> None:
        for p in (mock.patch.object(cloud, "_request", _request), mock.patch.object(cloud, "worker_id", me), mock.patch.object(cloud, "_settings", lambda: CFG)):
            p.start()
            self.addCleanup(p.stop)
        cloud._clock["off"] = 0.0
        cloud._seen.clear()
        cloud._ans_cache.clear()   # answers kept a few seconds (to bill fewer bytes) must not carry from one test to another
        self.addCleanup(cloud._ans_cache.clear)
        if FAKE:
            FAKE.skew = 0
        cloud._db("DELETE", f"{URL}/vf")
        self.addCleanup(lambda: cloud._clock.update(off=0.0))

    def server_now(self) -> int:
        return FAKE.now() if FAKE else int(time.time() * 1000)

    def skewed(self, ms: int) -> None:
        """The server's clock runs `ms` ahead of this machine's (the same thing as this machine running behind)."""
        if not FAKE:
            self.skipTest("the emulator's clock is this machine's")
        FAKE.skew = ms


# ---------------------------------------------------------------- 1. where a video went on YouTube reaches the server
class JobView(Link):
    V = {"id": 7, "status": "scheduled", "stage": "", "progress": 1, "title": "T", "topic": "t", "error": "", "notes": "", "created_at": 1000.0, "meta": {}, "channel_id": 3}

    def test_youtube_id_and_publish_at_are_sent_when_set(self) -> None:
        out = hub._job_view({**self.V, "youtube_id": "abc123", "publish_at": "2026-12-01T10:00:00Z"}, False)
        self.assertEqual(out["youtube_id"], "abc123")
        self.assertEqual(out["publish_at"], "2026-12-01T10:00:00Z")
        for k in ("status", "stage", "progress", "title", "topic", "error", "worker", "local_id", "updated"):  # the rest stays
            self.assertIn(k, out)

    def test_without_a_value_nothing_is_stored(self) -> None:
        out = hub._job_view({**self.V, "youtube_id": None, "publish_at": ""}, True)
        self.assertIsNone(out["youtube_id"])
        self.assertIsNone(out["publish_at"])
        jid = cloud._db("POST", f"{BASE}/hub/jobs", out)["name"]
        self.assertFalse({"youtube_id", "publish_at"} & set(cloud._db("GET", f"{BASE}/hub/jobs/{jid}")))

    def test_sync_copies_them_to_the_job_and_takes_back_a_cancelled_schedule(self) -> None:
        cloud._db("PUT", f"{BASE}/hub/jobs/j1", {"channel": "k", "status": "running", "worker": "me", "local_id": 7})
        v = {**self.V, "youtube_id": "abc123", "publish_at": "2026-12-01T10:00:00Z", "meta": {"hub": "j1"}, "updated_at": time.time()}
        chans = [{"id": 3, "config": {"hub_key": "k"}}]
        hub._mem["synced"].clear()
        with mock.patch.object(hub.db, "list_channels", lambda: chans), mock.patch.object(hub.db, "list_videos", lambda: [v]):
            hub._sync(BASE)
            job = cloud._db("GET", f"{BASE}/hub/jobs/j1")
            self.assertEqual((job["youtube_id"], job["publish_at"], job["status"]), ("abc123", "2026-12-01T10:00:00Z", "scheduled"))
            v = {**v, "publish_at": None, "status": "published"}
            hub._sync(BASE)
        job = cloud._db("GET", f"{BASE}/hub/jobs/j1")
        self.assertEqual(job["youtube_id"], "abc123")
        self.assertNotIn("publish_at", job)


# ---------------------------------------------------------------- 2. a request is answered once
class Once(Link):
    def setUp(self) -> None:
        super().setUp()
        self.calls, self.db_calls, self.go = [], [], threading.Event()

        def local(method, path, body, files):
            self.calls.append(path)
            self.go.wait(10)
            return 200, "application/json", b'{"ok": true}'

        def db(method, url, data=None, **kw):
            self.db_calls.append((method, url.rsplit("/", 2)[-2] + "/" + url.rsplit("/", 1)[-1], data))

        for p in (mock.patch.object(cloud, "_local", local), mock.patch.object(cloud, "_db", db), mock.patch("app.remote.audit", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        self.req = {"method": "POST", "path": "/api/cloud/push", "at": int(time.time() * 1000)}

    def test_delivered_again_while_running_and_after(self) -> None:
        first = threading.Thread(target=cloud._handle, args=(CFG, "p1", dict(self.req)))
        first.start()
        for _ in range(200):
            if self.calls:
                break
            time.sleep(0.01)
        self.assertEqual(self.calls, ["/api/cloud/push"])
        cloud._handle(CFG, "p1", dict(self.req))  # the stream started again: the same request arrives a second time
        self.assertEqual(len(self.calls), 1, "a request that is still running must not start again")
        self.assertEqual(self.db_calls, [])
        self.go.set()
        first.join(10)
        self.assertEqual([c[:2] for c in self.db_calls], [("PUT", "res/p1"), ("DELETE", "req/p1")])
        cloud._handle(CFG, "p1", dict(self.req))  # and once more just after it finished (its removal did not get through)
        self.assertEqual(len(self.calls), 1, "a request just answered must not run again")
        self.assertEqual(self.db_calls[-1][:2], ("DELETE", "req/p1"))  # removed again instead
        self.assertEqual(len([c for c in self.db_calls if c[0] == "PUT"]), 1)

    def test_many_deliveries_at_once_run_it_once(self) -> None:
        self.go.set()
        ts = [threading.Thread(target=cloud._handle, args=(CFG, "p2", dict(self.req))) for _ in range(12)]
        [t.start() for t in ts]
        [t.join(10) for t in ts]
        self.assertEqual(len(self.calls), 1)

    def test_other_requests_still_run_and_a_failure_is_remembered_too(self) -> None:
        self.go.set()
        cloud._handle(CFG, "a", dict(self.req))
        cloud._handle(CFG, "b", dict(self.req))
        self.assertEqual(len(self.calls), 2)
        with mock.patch.object(cloud, "_answer", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                cloud._handle(CFG, "c", dict(self.req))
        self.assertEqual(cloud._admit("c"), "done")  # not left "running" for ever

    def test_memory_is_bounded(self) -> None:
        for i in range(1200):
            self.assertEqual(cloud._admit(f"r{i}"), "")
            cloud._finished(f"r{i}")
        self.assertLessEqual(len(cloud._seen), 500)
        self.assertEqual(cloud._admit("r1199"), "done")
        cloud._admit("running")  # one still being answered is never forgotten
        later = time.monotonic() + cloud.SEEN_KEEP + 5
        with mock.patch.object(cloud.time, "monotonic", lambda: later):
            cloud._finished("late")
        self.assertEqual(set(cloud._seen), {"running", "late"})
        self.assertEqual(cloud._admit("running"), "running")


# ---------------------------------------------------------------- 3. clocks that disagree
class Clock(Link):
    def test_offset_from_the_time_the_server_filled_in(self) -> None:
        cloud._set_clock(1_000_000_000_000, "", 999_999_400.0, 999_999_400.2)  # this machine is 599.9 s behind
        self.assertAlmostEqual(cloud._clock["off"], 599_900, delta=1)
        self.assertAlmostEqual(cloud.now_ms(), time.time() * 1000 + 599_900, delta=50)

    def test_offset_from_the_date_header_when_the_answer_has_no_time(self) -> None:
        here = calendar.timegm((2026, 11, 30, 9, 50, 0))  # 09:50:00 on this machine when the server says 10:00:00
        cloud._set_clock({".sv": "timestamp"}, "Mon, 30 Nov 2026 10:00:00 GMT", float(here), float(here))
        self.assertAlmostEqual(cloud._clock["off"], 600_500, delta=1)

    def test_nothing_learnt_from_a_slow_or_empty_answer(self) -> None:
        cloud._clock["off"] = 42.0
        cloud._set_clock(1_000_000_000_000, "", 100.0, 130.0)
        cloud._set_clock(None, "", 100.0, 100.1)
        cloud._set_clock(True, "not a date", 100.0, 100.1)
        self.assertEqual(cloud._clock["off"], 42.0)

    def test_heartbeat_is_stamped_by_the_server_and_teaches_the_offset(self) -> None:
        self.skewed(7 * MIN)
        with mock.patch("app.db.list_videos", lambda *a: []), mock.patch.object(hub, "state", lambda vids=None: {"state": "available"}), \
                mock.patch.object(cloud, "roles", lambda: ["gpu"]), mock.patch("app.jobs.working", lambda: False):
            cloud._heartbeat(CFG)
        info = cloud._db("GET", f"{CFG['base']}/info")
        self.assertAlmostEqual(info["at"], FAKE.now(), delta=3000)  # the server's time, not this machine's
        self.assertEqual(info["state"], "available")
        self.assertAlmostEqual(cloud._clock["off"], 7 * MIN, delta=3000)
        self.assertAlmostEqual(cloud.now_ms(), FAKE.now(), delta=3000)

    def test_the_database_answers_a_write_with_the_time_it_filled_in(self) -> None:
        got = cloud._db("PATCH", f"{CFG['base']}/info", {"name": "x", "at": cloud.SERVER_TIME})
        self.assertIsInstance(got["at"], int)
        self.assertAlmostEqual(got["at"], self.server_now(), delta=5000)


class Stale(Link):
    """A request carries the server's time; the worker judges its age by the server's clock."""

    def setUp(self) -> None:
        super().setUp()
        self.ran, self.wrote = [], {}

        def db(method, url, data=None, **kw):
            self.wrote[(method, url.rsplit("/", 2)[-2])] = data

        for p in (mock.patch.object(cloud, "_local", lambda m, p, b, f: self.ran.append(p) or (200, "application/json", b"{}")),
                  mock.patch.object(cloud, "_db", db), mock.patch("app.remote.audit", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_a_fresh_request_runs_on_a_machine_whose_clock_is_minutes_off(self) -> None:
        for off in (-10 * MIN, 10 * MIN):  # this machine runs 10 minutes fast / slow, and knows it from its heartbeat
            self.ran.clear()
            cloud._clock["off"] = off
            server = time.time() * 1000 + off
            cloud._ans_cache.clear()
            cloud._handle(CFG, f"r{off}", {"method": "GET", "path": "/api/state", "at": server - 2000})
            self.assertEqual(self.ran, ["/api/state"], f"clock off by {off} ms")
            self.assertEqual(self.wrote[("PUT", "res")]["status"], 200)
            self.assertAlmostEqual(self.wrote[("PUT", "res")]["at"], server, delta=2000)  # answers are stamped by the same clock

    def test_an_old_request_is_refused_out_loud_and_removed(self) -> None:
        cloud._clock["off"] = 10 * MIN
        cloud._handle(CFG, "old", {"method": "POST", "path": "/api/cloud/push", "at": time.time() * 1000 + 10 * MIN - 300_000})
        self.assertEqual(self.ran, [])
        self.assertEqual(self.wrote[("PUT", "res")]["status"], 408)
        self.assertRegex(json.loads(self.wrote[("PUT", "res")]["body"])["detail"], r"gửi từ (299|300) giây trước")
        self.assertIn(("DELETE", "req"), self.wrote)

    def test_without_an_offset_it_behaves_as_before(self) -> None:
        cloud._handle(CFG, "n1", {"method": "GET", "path": "/api/state", "at": int(time.time() * 1000)})  # an old portal page: the browser's clock
        cloud._handle(CFG, "n2", {"method": "GET", "path": "/api/x", "at": int(time.time() * 1000) - 200_000})
        self.assertEqual(self.ran, ["/api/state"])


# ---------------------------------------------------------------- 4. a job its machine left behind
class Abandoned(Link):
    def job(self, **kw) -> dict:
        t = self.server_now()
        j = {"channel": "k", "topic": "x", "kind": "video", "status": "claimed", "worker": "dead", "claimed": t - 20 * MIN, "updated": t - 20 * MIN, "created": t - 30 * MIN, **kw}
        cloud._db("PUT", f"{BASE}/hub/jobs/j1", j)
        return j

    def beat(self, who: str, ago_ms: int) -> None:
        cloud._db("PUT", f"{BASE}/workers/{who}/info", {"name": who, "at": self.server_now() - ago_ms})

    def test_taken_over_when_its_machine_is_silent(self) -> None:
        self.job()
        self.beat("dead", 10 * MIN)
        got = hub._take(BASE, "j1", abandoned=True)
        self.assertEqual((got["worker"], got["status"]), ("me", "claimed"))
        now = cloud._db("GET", f"{BASE}/hub/jobs/j1")
        self.assertEqual((now["worker"], now["status"], now["topic"]), ("me", "claimed", "x"))
        self.assertAlmostEqual(now["claimed"], self.server_now(), delta=5000)

    def test_also_when_that_machine_never_reported(self) -> None:
        self.job()
        self.assertIsNotNone(hub._take(BASE, "j1", abandoned=True))

    def test_left_alone(self) -> None:
        cases = {"its machine still reports": (dict(), 20_000), "claimed a moment ago": (dict(claimed=self.server_now() - 5 * MIN), 10 * MIN),
                 "already started there": (dict(status="running", local_id=4), 10 * MIN), "claimed, tied to a video there": (dict(local_id=4), 10 * MIN),
                 "given to another machine by hand": (dict(moved="j2"), 10 * MIN), "this machine's own": (dict(worker="me"), 10 * MIN)}
        for why, (change, silent) in cases.items():
            j = self.job(**change)
            self.beat(j["worker"], silent)
            self.assertIsNone(hub._take(BASE, "j1", abandoned=True), why)
            self.assertEqual(cloud._db("GET", f"{BASE}/hub/jobs/j1")["worker"], j["worker"], why)

    def test_a_normal_claim_never_takes_one(self) -> None:
        self.job()
        self.beat("dead", 10 * MIN)
        self.assertIsNone(hub._take(BASE, "j1"))

    def test_a_queued_job_is_claimed_as_before(self) -> None:
        cloud._db("PUT", f"{BASE}/hub/jobs/j1", {"channel": "k", "q": "k", "status": "queued", "created": 1})
        for flag in (False, True):
            got = hub._take(BASE, "j1", abandoned=flag)
            self.assertEqual((got["worker"], got["status"]), ("me", "claimed"))
            self.assertNotIn("q", cloud._db("GET", f"{BASE}/hub/jobs/j1"))
            self.assertIsNone(hub._take(BASE, "j1", abandoned=flag))  # and not a second time
            cloud._db("PUT", f"{BASE}/hub/jobs/j1", {"channel": "k", "q": "k", "status": "queued", "created": 1})

    def test_the_first_machine_starting_it_meanwhile_wins(self) -> None:
        self.job()
        self.beat("dead", 10 * MIN)
        real = hub._abandoned

        def late(base, j):  # between this machine's look and its write, the first machine comes back and starts the video
            ok = real(base, j)
            cloud._db("PATCH", f"{BASE}/hub/jobs/j1", {"status": "running", "local_id": 9})
            return ok

        with mock.patch.object(hub, "_abandoned", late):
            self.assertIsNone(hub._take(BASE, "j1", abandoned=True))
        now = cloud._db("GET", f"{BASE}/hub/jobs/j1")
        self.assertEqual((now["worker"], now["status"]), ("dead", "running"))

    def test_of_many_machines_one_gets_it(self) -> None:
        self.job()
        self.beat("dead", 10 * MIN)
        won, gate = [], threading.Barrier(8)

        def go(i: int) -> None:
            _who.id = f"w{i}"
            gate.wait(10)
            if hub._take(BASE, "j1", abandoned=True):
                won.append(f"w{i}")

        ts = [threading.Thread(target=go, args=(i,)) for i in range(8)]
        [t.start() for t in ts]
        [t.join(20) for t in ts]
        self.assertEqual(len(won), 1, won)
        self.assertEqual(cloud._db("GET", f"{BASE}/hub/jobs/j1")["worker"], won[0])

    def test_judged_by_the_servers_clock(self) -> None:
        self.skewed(-40 * MIN)  # this machine's clock runs 40 minutes fast
        cloud._clock["off"] = -40 * MIN  # ... which its heartbeat told it
        self.job(claimed=self.server_now() - 5 * MIN)  # by its own clock this claim would look 45 minutes old
        self.beat("dead", 10 * MIN)
        self.assertIsNone(hub._take(BASE, "j1", abandoned=True))
        self.skewed(40 * MIN)  # and 40 minutes slow: a claim 20 minutes old would look made in the future
        cloud._clock["off"] = 40 * MIN
        self.job()
        self.beat("dead", 10 * MIN)
        self.assertIsNotNone(hub._take(BASE, "j1", abandoned=True))

    def claim_next(self) -> list:
        started = []
        hub._claim.clear()   # a fresh look: the queue stamp (qrev) seen by an earlier test would say "nothing new"
        hub._mem["channels"] = {"k": {"name": "Kênh", "at": 1}, "other": {"name": "Khác", "workers": {"someone": True}}}
        with mock.patch.object(cloud, "status", lambda: {"connected": True}), mock.patch.object(cloud, "gate", lambda: ""), mock.patch.object(cloud, "mode", lambda: ""), \
                mock.patch.object(hub, "_setting_up", lambda: []), mock.patch.object(hub, "missing", lambda cfg, c=None: []), \
                mock.patch.object(hub, "_start", lambda base, jid, job, key, e: started.append((jid, key, job["worker"])) or True):
            hub.claim_next()
        return started

    def test_claim_next_picks_it_up(self) -> None:
        self.job()
        self.beat("dead", 10 * MIN)
        self.assertEqual(self.claim_next(), [("j1", "k", "me")])
        self.assertEqual(cloud._db("GET", f"{BASE}/hub/jobs/j1")["worker"], "me")

    def test_claim_next_leaves_other_channels_and_live_machines_alone(self) -> None:
        self.job(channel="other")  # a channel this machine is not allowed to run
        self.beat("dead", 10 * MIN)
        self.assertEqual(self.claim_next(), [])
        self.job()
        self.beat("dead", 20_000)  # its machine is on
        self.assertEqual(self.claim_next(), [])
        self.assertEqual(cloud._db("GET", f"{BASE}/hub/jobs/j1")["worker"], "dead")

    def test_claim_next_takes_the_older_waiting_job_first(self) -> None:
        self.job()
        self.beat("dead", 10 * MIN)
        cloud._db("PUT", f"{BASE}/hub/jobs/j0", {"channel": "k", "q": "k", "status": "queued", "created": self.server_now() - 60 * MIN})
        self.assertEqual(self.claim_next(), [("j0", "k", "me")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
