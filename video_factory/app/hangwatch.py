"""Is this app still answering, here and on the owner's Tailscale network?

On 2026-12-10 (21:16-21:40) the 4090's app took every connection and answered none: the 1660's lip sync found "no free
machine", ComfyUI on the same machine answered all along, and its log said nothing (nothing was printed). Nobody could
tell afterwards whether the app itself was stuck or only the way to it (tailscale serve), and what held it.

Every PERIOD seconds this thread asks the app for /api/alive twice:
  - at 127.0.0.1: through the app's own request threads. Two misses in a row: every thread's stack is written to
    data/logs/hang-<time>.txt (at most one every 15 minutes) - what each thread was waiting on, the cause, next time;
  - at this machine's Tailscale name (when it shares the app there): answered here but not there, twice in a row, means
    the tailnet's way in is stuck, not the app: `tailscale serve` is set again (at most every 10 minutes), which is
    what the restart at 21:40 did by itself.
It never restarts the app (a restart mid-video loses work and was never tested on a frozen app)."""
from __future__ import annotations

import ssl
import sys
import threading
import time
import traceback
import urllib.request

from . import config

PERIOD = 30.0
ASK_S = 15.0
DUMP_EVERY = 900.0
RESHARE_EVERY = 600.0
_state = {"local_miss": 0, "net_miss": 0, "dumped": 0.0, "reshared": 0.0, "started": False}


def _ok(url: str) -> bool:
    try:
        ctx = ssl.create_default_context() if url.startswith("https") else None
        with urllib.request.urlopen(url, timeout=ASK_S, context=ctx) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def stacks() -> str:
    """Every thread of the app, where it is now."""
    names = {t.ident: f"{t.name}{' (daemon)' if t.daemon else ''}" for t in threading.enumerate()}
    out = [f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {len(names)} threads\n"]
    for ident, frame in sys._current_frames().items():
        out.append(f"\n--- {names.get(ident, '?')} [{ident}]\n" + "".join(traceback.format_stack(frame)))
    return "".join(out)


def dump(why: str) -> str:
    folder = config.DATA / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"hang-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    f.write_text(f"{why}\n\n{stacks()}", encoding="utf-8")
    print(f"[hang] {why}: các luồng của app ghi ở {f}")
    return str(f)


def check(local: str, net: str, reshare, now: float | None = None) -> str:
    """One round: `local`/`net` the two addresses ("" net = not shared on the tailnet), `reshare` sets tailscale serve
    again. Returns what was done ("" / "dumped" / "reshared"), for the tests."""
    now = time.time() if now is None else now
    here = _ok(local)
    _state["local_miss"] = 0 if here else _state["local_miss"] + 1
    if _state["local_miss"] >= 2:
        if now - _state["dumped"] >= DUMP_EVERY:
            _state["dumped"] = now
            dump(f"App không trả lời {local} {_state['local_miss']} lần liền (mỗi lần chờ {ASK_S:.0f} s)")
            return "dumped"
        return ""
    if not here or not net:
        return ""
    _state["net_miss"] = 0 if _ok(net) else _state["net_miss"] + 1
    if _state["net_miss"] >= 2 and now - _state["reshared"] >= RESHARE_EVERY:
        _state["reshared"], _state["net_miss"] = now, 0
        print(f"[hang] App trả lời ở máy này nhưng không trả lời qua Tailscale ({net}): đặt lại tailscale serve.")
        try:
            reshare()
        except Exception as e:  # noqa: BLE001
            print(f"[hang] Không đặt lại được tailscale serve: {e}")
        return "reshared"
    return ""


def start(port: int) -> None:
    """Started once with the app."""
    if _state["started"]:
        return
    _state["started"] = True

    def run() -> None:
        from . import tailnet

        local = f"http://127.0.0.1:{port}/api/alive"
        name, asked = "", 0.0
        while True:
            time.sleep(PERIOD)
            try:
                if time.time() - asked > 600:   # the machine's tailnet name, looked up again now and then
                    asked = time.time()
                    st = tailnet.status()
                    name = st["name"] if st.get("online") else ""
                net = f"https://{name}:{tailnet.APP_PORT}/api/alive" if name else ""

                def reshare() -> None:
                    try:
                        comfy = int(str(config.get("comfy_url") or "").rsplit(":", 1)[-1].strip("/") or 8188)
                    except ValueError:
                        comfy = 8188
                    tailnet.share(port, comfy)

                check(local, net, reshare)
            except Exception as e:  # noqa: BLE001 - the watch itself never stops
                print(f"[hang] {e}")

    threading.Thread(target=run, daemon=True, name="hangwatch").start()
