"""The channels' YouTube numbers read in the background (owner, 2026-12-09: no refresh button, the numbers keep
themselves fresh). Every few minutes each connected channel's profile (subscribers, views, its uploads) and its
videos' stats are read again; the page only reads what is kept here, every 10 seconds, and never calls YouTube itself.

Why not every 10 seconds at YouTube: one reading costs about 4 units of the project's 10 000 a day, and uploads come
out of the same quota. Every 10 minutes is ~600 a day; on a quota error the loop waits half an hour.

"Today" is the views now minus the first reading of the Vietnamese day (ytprofile.gains): reading right after midnight
is what makes it right; the first reading used to wait until someone opened the page."""
import threading
import time

from . import db

EVERY = 600          # seconds between readings (owner: "10 phút/lần")
QUIET = 1800         # after a quota or login error


def _due(last: float, now: float) -> bool:
    from . import ytprofile

    # a new Vietnamese day since the last reading: read now, so the day's base is taken at its start
    return now - last >= EVERY or ytprofile.today(now) != ytprofile.today(last)


def read_all(log=print) -> int:
    """One pass over the connected channels. Returns how many were read."""
    from . import jobs, ytprofile

    n = 0
    for ch in db.list_channels():
        if not ch.get("yt_connected"):
            continue
        try:
            ytprofile.refresh(ch["id"])
            jobs.refresh_stats(ch["id"])
            n += 1
        except Exception as e:  # noqa: BLE001 - the next pass tries again
            msg = str(e)
            # the project's quota is shared by every channel: stop the pass. A login lost on one channel is that
            # channel's alone: the others go on (Rơm Vàng's revoked token stopped every channel's numbers, 2026-12-17)
            if "quota" in msg.lower():
                raise
            log(f"Số liệu YouTube kênh {ch.get('name')}: {msg[:160]}")
    return n


def _loop() -> None:
    last, wait_until = 0.0, 0.0
    while True:
        now = time.time()
        if now >= wait_until and _due(last, now):
            try:
                read_all()
            except Exception as e:  # noqa: BLE001
                print(f"Tạm ngừng đọc số liệu YouTube 30 phút: {str(e)[:160]}", flush=True)
                wait_until = now + QUIET
            last = now
        time.sleep(10)


def start() -> None:
    threading.Thread(target=_loop, daemon=True, name="ytwatch").start()
