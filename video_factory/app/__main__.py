"""python -m app  ->  starts the local web app and opens the browser."""
import socket
import threading
import time
import webbrowser

import uvicorn

from . import config


def _busy(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
        return True
    except OSError:
        return False


def _is_us(port: int) -> bool:
    """Is the program answering on this port a running copy of Video Factory?"""
    import urllib.request

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as r:
            return b"Video Factory" in r.read(4000)
    except Exception:  # noqa: BLE001
        return False


def main() -> None:
    import sys

    if "--guard" in sys.argv:   # the app's keeper (app/guard.py): a process of its own, no window, no server
        from . import guard

        guard.main(sys.argv)
        return
    if "--mcp" in sys.argv:     # Model Context Protocol stdio server (must run before windowless redirects stdout)
        from . import mcp_server

        mcp_server.main([a for a in sys.argv[1:] if a != "--mcp"])
        return
    if "--after" in sys.argv:   # started by an update put in from source (app/hotdeploy.py): the old app ends first
        from . import hotdeploy

        i = sys.argv.index("--after")
        hotdeploy.wait_for(int(sys.argv[i + 1]))
        del sys.argv[i:i + 2]
    from . import windowless

    windowless.setup()  # no console window (the packaged app): output to data/logs/app.log, no window for child programs
    from . import remote

    remote.no_quick_edit()  # a click in the console window must not freeze the app
    remote.stay_awake()  # nor may Windows put the machine to sleep while it works
    quiet = remote.background()  # started with Windows / by an update: no window, no browser tab
    if quiet:
        remote.hide_console()
    remote.ensure_autostart()
    wanted = port = int(config.get("port") or 8765)
    # The port may be taken. By a running copy of this app (double-clicked again): just open it.
    # By some other program: move to the next free port instead of showing an error page.
    while _busy(port):
        if _is_us(port):
            url = f"http://127.0.0.1:{port}"
            print(f"\n  Video Factory da chay san tai {url} - mo trinh duyet.\n")
            if quiet:
                return
            if config.get("worker_locked") and remote.already_running_box(port):  # say so, and open its page only if asked
                return
            webbrowser.open(url)
            return
        if port >= wanted + 20:
            print(f"\n  Cac cong {wanted}-{port} deu dang bi chuong trinh khac dung. Doi \"port\" trong data\\settings.json roi chay lai.\n")
            return
        port += 1
    url = f"http://127.0.0.1:{port}"
    if port != wanted:
        print(f"\n  Cong {wanted} dang bi chuong trinh khac dung, chuyen sang cong {port}.")
    print(f"\n  Video Factory dang chay tai {url}\n  (dong cua so nay de tat)\n")
    # the icon by the clock: open, log folder, quit. The packaged app no longer opens the browser by itself when it starts:
    # it says so by the clock, and the icon (or the portal) opens it.
    windowless.tray(url, hello=not quiet)
    def open_when_ready() -> None:  # a cold first start can take a while; a fixed delay shows "connection refused"
        for _ in range(120):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.5)
        webbrowser.open(url)

    if not quiet and not windowless.headless():   # run from source with a console: as before
        threading.Thread(target=open_when_ready, daemon=True).start()
    # Pass the app object, not the "app.main:app" import string: the string form fails to import
    # inside a PyInstaller .exe. (No reload/workers here, so the object form is fine.)
    from .main import app as asgi_app

    config.RUN_PORT = port   # told to the portal with the heartbeat: its link to this machine's screen uses it
    # lan_access: other PCs on the home network open the app by this machine's IP, signed in (main._lan_client)
    uvicorn.run(asgi_app, host="0.0.0.0" if config.get("lan_access") else "127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
