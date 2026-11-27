"""python -m app  ->  starts the local web app and opens the browser."""
import threading
import webbrowser

import uvicorn

from . import config


def main() -> None:
    port = int(config.get("port") or 8765)
    url = f"http://127.0.0.1:{port}"
    print(f"\n  Video Factory dang chay tai {url}\n  (dong cua so nay de tat)\n")
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
