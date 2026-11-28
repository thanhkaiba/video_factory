"""Entry point used by the packaged .exe (build.bat). Same as `python -m app`."""
import multiprocessing

from app.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # required so a frozen exe does not re-launch itself on any subprocess spawn
    main()
