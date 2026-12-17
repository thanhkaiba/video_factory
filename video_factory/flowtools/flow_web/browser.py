"""The Flow browser: a normal Chrome on its own profile (flow_web/profile), started once with a local debugging port,
and Playwright attached to it. The owner signs in to Google in that window by hand, once; the tools then reuse it.

    ..\\dreamina_web\\venv\\Scripts\\python.exe browser.py          # start it (or say it runs) and show the sign-in state
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import os
# FLOW_HOME: where the signed-in Chrome profile and the uploads live (kept out of git); this folder when unset
HERE = Path(os.environ.get("FLOW_HOME") or Path(__file__).resolve().parent)
PROFILE = HERE / "profile"
PORT = 9333
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
HOME = "https://labs.google/fx/tools/flow"


def _up() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=2) as r:
            return bool(json.load(r))
    except OSError:
        return False


def start() -> None:
    """Chrome on the Flow profile with the debugging port bound to this machine only (127.0.0.1)."""
    if _up():
        return
    PROFILE.mkdir(exist_ok=True)
    subprocess.Popen([CHROME, f"--user-data-dir={PROFILE}", f"--remote-debugging-port={PORT}",
                      "--remote-debugging-address=127.0.0.1", "--no-first-run", "--no-default-browser-check",
                      "--window-size=1500,1000",
                      # a covered or background window is not slowed down: the agent's price question and the
                      # screenshots timed out behind another window (2026-12-17); takes effect the next time it starts
                      "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                      "--disable-background-timer-throttling", HOME],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x00000008)  # DETACHED
    for _ in range(40):
        if _up():
            return
        time.sleep(0.5)
    raise RuntimeError("Chrome của Flow không mở được cổng điều khiển")


def connect(p):
    """(browser, context, page): the running Flow Chrome, its first tab."""
    start()
    br = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
    ctx = br.contexts[0]
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    return br, ctx, page


def signed_in(page) -> bool:
    """Flow shows the Google account button (aria-label "Google Account: <name>") only when signed in; the /about
    landing page shown signed out has none."""
    return page.locator('[aria-label^="Google Account"]').count() > 0


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        br, ctx, page = connect(p)
        page.wait_for_timeout(4000)
        print(json.dumps({"url": page.url, "title": page.title(), "signed_in": signed_in(page)}, ensure_ascii=False))
    sys.exit(0)


def tab(ctx, role: str, fallback: int):
    """The tab kept for one job (submit, collect, pictures), found by the name it was given (window.name lasts across
    page loads): picking by position sent the picture tool into the submit tab once a tab moved, its search left the
    sidebar hidden and every later clip timed out (Tập 5, 22:00). A tab is named the first time; never closed."""
    names = {}
    for pg in ctx.pages:
        try:
            names[pg] = pg.evaluate("window.name")
        except Exception:  # noqa: BLE001
            names[pg] = "?"
    for pg, n in names.items():
        if n == f"vf_{role}":
            return pg
    free = [pg for pg, n in names.items() if "flow.google.com" in pg.url and not str(n).startswith("vf_")]
    pick = ctx.pages[fallback] if fallback < len(ctx.pages) and ctx.pages[fallback] in free else (free[0] if free else ctx.new_page())
    pick.evaluate(f"window.name = 'vf_{role}'")
    return pick
