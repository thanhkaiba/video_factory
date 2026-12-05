"""python -m vf_gpu [--host 0.0.0.0] [--port 8000] [--fake]

--fake runs the server with fake engines (no GPU, no models): for trying the app's "GPU thuê" mode on any PC.
"""
from __future__ import annotations

import argparse


def main() -> None:
    ap = argparse.ArgumentParser(prog="vf_gpu")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--fake", action="store_true", help="fake engines, for testing without a GPU")
    a = ap.parse_args()
    import uvicorn

    from .server import create_app
    from .settings import Settings

    s = Settings.from_env()
    engines = None
    if a.fake:
        from .fake import fake_engines, mark_ready

        engines = fake_engines()
        mark_ready(s)
    uvicorn.run(create_app(s, engines), host=a.host, port=a.port, log_level="info", proxy_headers=True)


if __name__ == "__main__":
    main()
