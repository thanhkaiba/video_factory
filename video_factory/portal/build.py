"""Build the portal site into portal/public: the app's own screens plus the script that talks to Firebase.

    python portal/build.py        then        firebase deploy --only hosting,database,storage
"""
import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent / "app" / "static"
OUT = HERE / "public"


def main() -> None:
    (OUT / "static").mkdir(parents=True, exist_ok=True)
    for name in ("app.js", "style.css", "studio.js", "waifu.js", "waifu.css", "atlas.css"):
        shutil.copy2(STATIC / name, OUT / "static" / name)
    shutil.copy2(HERE / "portal.js", OUT / "portal.js")
    shutil.copy2(HERE / "plain.css", OUT / "static" / "plain.css")   # the portal's own last touches, after the app's look
    shutil.copy2(HERE / "hub.js", OUT / "hub.js")  # the admin pages: after app.js, whose form fields they reuse
    if (STATIC / "fonts").exists():
        shutil.copytree(STATIC / "fonts", OUT / "static" / "fonts", dirs_exist_ok=True)
    shutil.copytree(STATIC / "art", OUT / "static" / "art", dirs_exist_ok=True)
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    sdk = ('<script src="https://www.gstatic.com/firebasejs/10.14.1/firebase-app-compat.js"></script>\n'
           '<script src="https://www.gstatic.com/firebasejs/10.14.1/firebase-auth-compat.js"></script>\n'
           '<script src="/portal-config.js"></script>\n<script src="/portal.js"></script>\n')
    assert '<script src="/static/app.js"></script>' in html
    html = html.replace('<script src="/static/app.js"></script>', sdk + '<script src="/static/app.js"></script>\n<script src="/hub.js"></script>')
    assert '<link rel="stylesheet" href="/static/atlas.css">' in html
    html = html.replace('<link rel="stylesheet" href="/static/atlas.css">', '<link rel="stylesheet" href="/static/atlas.css">\n<link rel="stylesheet" href="/static/plain.css">', 1)
    html = re.sub(r"<title>[^<]*</title>", "<title>Video Factory · Portal</title>", html, count=1)
    # The portal can be installed as an app and push news to the phone (sw.js shows them; hub.js turns them on).
    # Added here, not in app/static/index.html, so the local desktop app stays as it is.
    shutil.copy2(HERE / "sw.js", OUT / "sw.js")
    shutil.copy2(HERE / "manifest.webmanifest", OUT / "manifest.webmanifest")
    shutil.copytree(HERE / "icons", OUT / "icons", dirs_exist_ok=True)  # drawn once by make_icons.py
    pwa = ('<link rel="manifest" href="/manifest.webmanifest">\n<meta name="theme-color" content="#0b0716">\n'
           '<link rel="icon" type="image/png" sizes="192x192" href="/icons/icon-192.png">\n<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">\n'
           '<meta name="mobile-web-app-capable" content="yes">\n<meta name="apple-mobile-web-app-title" content="Video Factory">\n')
    assert "</title>\n" in html
    html = html.replace("</title>\n", "</title>\n" + pwa, 1)
    # The opening screen: first thing in the body, all inline, so it is on screen before the stylesheets and scripts come.
    assert "<body>\n" in html
    splash = (HERE / "splash.html").read_text(encoding="utf-8")
    clips = len(list((STATIC / "art" / "clip").glob("c*.mp4")))  # numbered c1.mp4 ... with no gap
    assert "var CLIPS = 0;" in splash and all((STATIC / "art" / "clip" / f"c{i}.mp4").exists() for i in range(1, clips + 1))
    html = html.replace("<body>\n", "<body>\n" + splash.replace("var CLIPS = 0;", f"var CLIPS = {clips};"), 1)
    # what comes with the portal, for the theme library page (hub.js, "Kho hình theo theme"): its built-in pictures, GIFs and clips
    art = STATIC / "art"
    manifest = {"funny": sorted(p.name for p in (art / "funny").glob("*.webp")), "gif": sorted(p.name for p in (art / "gif").glob("*.webp")),
                "waifu": sorted(p.name for p in (art / "waifu").glob("*.webp")), "clips": clips}
    import json as _json
    try:   # the size of each funny picture (the library leaves the smallest out of its defaults)
        from PIL import Image
        manifest["funnySize"] = {p.name: list(Image.open(p).size) for p in (art / "funny").glob("*.webp")}
    except Exception:  # noqa: BLE001 - without Pillow: no sizes, every picture kept
        pass
    (OUT / "static" / "art" / "manifest.json").write_text(_json.dumps(manifest), encoding="utf-8")
    # This build's mark: every page asks /version.json now and then and reloads itself when the portal has changed
    # (a tab left open for days would otherwise run the old code), and the scripts and styles carry it in their address.
    import hashlib
    h = hashlib.sha1(html.encode("utf-8"))
    for f in sorted(p for p in OUT.rglob("*") if p.suffix in (".js", ".css") and p.is_file() and "art" not in p.parts):
        h.update(f.read_bytes())
    build = h.hexdigest()[:12]
    for src in ("/static/style.css", "/static/waifu.css", "/static/atlas.css", "/static/plain.css", "/static/studio.js", "/static/waifu.js", "/static/app.js", "/portal.js", "/hub.js"):
        assert f'"{src}"' in html, src
        html = html.replace(f'"{src}"', f'"{src}?b={build}"')
    html = html.replace("</title>\n", f'</title>\n<meta name="vf-build" content="{build}">\n', 1)
    (OUT / "version.json").write_text(_json.dumps({"build": build}), encoding="utf-8")
    (OUT / "index.html").write_text(html, encoding="utf-8")
    if not (OUT / "portal-config.js").exists():
        shutil.copy2(HERE / "portal-config.example.js", OUT / "portal-config.js")
        print("Created public/portal-config.js from the example: fill in your Firebase project's values.")
    print(f"Portal built in {OUT}")


if __name__ == "__main__":
    main()
