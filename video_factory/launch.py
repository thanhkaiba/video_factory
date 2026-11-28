"""Entry point used by the packaged .exe (build.bat). Same as `python -m app`."""
import multiprocessing
import sys

from app.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # required so a frozen exe does not re-launch itself on any subprocess spawn
    if len(sys.argv) > 1 and sys.argv[1] in ("-m", "-c"):
        # Something treated VideoFactory.exe as a Python interpreter (sys.executable in the frozen app).
        # Fail loudly instead of starting a second copy of the app and exiting 0 as if the command worked.
        sys.exit(f"VideoFactory.exe khong phai Python, khong chay duoc: {' '.join(sys.argv[1:])[:200]}")
    main()
