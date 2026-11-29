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
    for name in ("app.js", "style.css", "studio.js", "waifu.js", "waifu.css"):
        shutil.copy2(STATIC / name, OUT / "static" / name)
    shutil.copy2(HERE / "portal.js", OUT / "portal.js")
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
    html = re.sub(r"<title>[^<]*</title>", "<title>Video Factory · Portal</title>", html, count=1)
    (OUT / "index.html").write_text(html, encoding="utf-8")
    if not (OUT / "portal-config.js").exists():
        shutil.copy2(HERE / "portal-config.example.js", OUT / "portal-config.js")
        print("Created public/portal-config.js from the example: fill in your Firebase project's values.")
    print(f"Portal built in {OUT}")


if __name__ == "__main__":
    main()
