"""The pod deletes itself when nobody has spoken to it for a while, so a rental the app forgot (a crash, a power cut,
no network) is never billed for long. The app destroys the pod itself when its batch is done; this is the second net.

RunPod puts RUNPOD_POD_ID and a key scoped to this pod (RUNPOD_API_KEY) in every pod; Vast.ai puts CONTAINER_ID and
CONTAINER_API_KEY in every instance. VF_DESTROY_KEY, when the app passes one, is used instead of the provider's key.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from typing import Callable

RUNPOD_REST = "https://rest.runpod.io/v1"
RUNPOD_GRAPHQL = "https://api.runpod.io/graphql"
VAST_API = "https://console.vast.ai/api/v0"


def _call(method: str, url: str, key: str, body: dict | None = None, timeout: float = 30) -> tuple[int, bytes]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                                                         "User-Agent": "vf-gpu"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:500]


class Destroyer:
    name = "none"
    ready = False

    def destroy(self) -> bool:
        return False

    def describe(self) -> str:
        return "no provider id or key: this pod cannot delete itself"


class RunPodDestroyer(Destroyer):
    name = "runpod"

    def __init__(self, pod_id: str, key: str, rest: str = RUNPOD_REST, graphql: str = RUNPOD_GRAPHQL):
        self.pod_id, self.key, self.rest, self.graphql = pod_id, key, rest.rstrip("/"), graphql
        self.ready = bool(pod_id and key)

    def destroy(self) -> bool:
        code, body = _call("DELETE", f"{self.rest}/pods/{self.pod_id}", self.key)
        if 200 <= code < 300 or code == 404:
            return True
        # the older GraphQL API, in case the REST one refuses this key
        q = {"query": "mutation($id: String!) { podTerminate(input: {podId: $id}) }", "variables": {"id": self.pod_id}}
        code2, body2 = _call("POST", self.graphql, self.key, q)
        ok = 200 <= code2 < 300 and b'"errors"' not in body2
        if not ok:
            print(f"[selfdestruct] RunPod refused: REST {code} {body[:200]!r}, GraphQL {code2} {body2[:200]!r}", flush=True)
        return ok

    def describe(self) -> str:
        return f"runpod pod {self.pod_id}" if self.ready else "runpod: RUNPOD_POD_ID or key missing"


class VastDestroyer(Destroyer):
    name = "vast"

    def __init__(self, instance_id: str, key: str, api: str = VAST_API):
        self.instance_id, self.key, self.api = instance_id, key, api.rstrip("/")
        self.ready = bool(instance_id and key)

    def destroy(self) -> bool:
        code, body = _call("DELETE", f"{self.api}/instances/{self.instance_id}/", self.key)
        ok = (200 <= code < 300 and b'"success": false' not in body and b'"success":false' not in body) or code == 404
        if not ok:
            print(f"[selfdestruct] Vast refused: {code} {body[:200]!r}", flush=True)
        return ok

    def describe(self) -> str:
        return f"vast instance {self.instance_id}" if self.ready else "vast: CONTAINER_ID or key missing"


def from_env(env: dict | None = None) -> Destroyer:
    e = os.environ if env is None else env
    provider = str(e.get("VF_PROVIDER") or "").lower()
    if not provider:
        provider = "runpod" if e.get("RUNPOD_POD_ID") else "vast" if e.get("CONTAINER_ID") else ""
    if provider == "runpod":
        return RunPodDestroyer(str(e.get("RUNPOD_POD_ID") or ""), str(e.get("VF_DESTROY_KEY") or e.get("RUNPOD_API_KEY") or ""),
                               rest=str(e.get("VF_RUNPOD_REST") or RUNPOD_REST), graphql=str(e.get("VF_RUNPOD_GRAPHQL") or RUNPOD_GRAPHQL))
    if provider == "vast":
        return VastDestroyer(str(e.get("VF_INSTANCE_ID") or e.get("CONTAINER_ID") or ""), str(e.get("VF_DESTROY_KEY") or e.get("CONTAINER_API_KEY") or ""),
                             api=str(e.get("VF_VAST_API") or VAST_API))
    return Destroyer()


class IdleWatch:
    """The pod deletes itself when it has nothing left to do and nobody has spoken to it for `minutes`: no job
    running or waiting (vf-gpu's, ComfyUI's), every result copied to R2. The owner's PC going away mid-batch (power cut,
    network) therefore costs only what was in flight: that work is finished and copied first. `max_hours` is a hard
    cap whatever happens (a job stuck forever is never billed forever). Tried again every minute until the provider
    agrees."""

    def __init__(self, minutes: float, destroyer: Destroyer, clock: Callable[[], float] = time.time, log=print,
                 busy: Callable[[], bool] | None = None, max_hours: float = 0.0):
        self.limit = minutes * 60
        self.destroyer = destroyer
        self.clock = clock
        self.log = log
        self.busy = busy or (lambda: False)
        self.cap = max_hours * 3600
        self.born = clock()
        self.last = clock()
        self.fired_at = 0.0
        self.gone = False
        self._stop = threading.Event()

    def touch(self) -> None:
        self.last = self.clock()

    def left(self) -> float:
        return max(0.0, self.limit - (self.clock() - self.last)) if self.limit > 0 else float("inf")

    def due(self) -> str:
        """Why the pod should go now ("" when it should not)."""
        now = self.clock()
        if self.cap > 0 and now - self.born >= self.cap:
            return f"running for {self.cap / 3600:.0f} h (the hard cap)"
        if self.limit <= 0 or now - self.last < self.limit:
            return ""
        try:
            if self.busy():
                return ""
        except Exception as e:  # noqa: BLE001 - cannot tell: keep it, the hard cap still holds
            self.log(f"[selfdestruct] busy check failed: {e}")
            return ""
        return f"no request for {self.limit / 60:.0f} min and nothing left to do"

    def check(self) -> bool:
        """True once the pod has been asked to go (and the provider agreed)."""
        if self.gone:
            return True
        why = self.due()
        if not why:
            return False
        if self.fired_at and self.clock() - self.fired_at < 60:
            return False
        self.fired_at = self.clock()
        self.log(f"[selfdestruct] {why}: deleting {self.destroyer.describe()}")
        try:
            self.gone = bool(self.destroyer.destroy())
        except Exception as e:  # noqa: BLE001 - tried again in a minute
            self.log(f"[selfdestruct] failed: {e}")
        return self.gone

    def start(self, every: float = 30) -> None:
        def loop():
            while not self._stop.wait(every):
                self.check()

        threading.Thread(target=loop, daemon=True, name="idle-watch").start()

    def stop(self) -> None:
        self._stop.set()
