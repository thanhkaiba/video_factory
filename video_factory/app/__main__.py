"""python -m app  ->  starts the local web app and opens the browser."""
import socket
import threading
import time
import webbrowser

import uvicorn

from . import config


def main() -> None:
    port = int(config.get("port") or 8765)
    url = f"http://127.0.0.1:{port}"
    try:  # started twice (run.bat double-clicked again): open the running copy instead of failing on the busy port
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
        print(f"\n  Video Factory da chay san tai {url} - mo trinh duyet.\n  (Neu day la chuong trinh khac dang dung cong {port}, hay doi \"port\" trong data\\settings.json)\n")
        webbrowser.open(url)
        return
    except OSError:
        pass
    print(f"\n  Video Factory dang chay tai {url}\n  (dong cua so nay de tat)\n")
    def open_when_ready() -> None:  # a cold first start can take a while; a fixed delay shows "connection refused"
        for _ in range(120):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.5)
        webbrowser.open(url)

    threading.Thread(target=open_when_ready, daemon=True).start()
    # Pass the app object, not the "app.main:app" import string: the string form fails to import
    # inside a PyInstaller .exe. (No reload/workers here, so the object form is fine.)
    from .main import app as asgi_app

    uvicorn.run(asgi_app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
