"""Every test that writes channels or videos does it in a folder of its own, never in the app's real data.

2026-12-08: test_gates and test_idle_work took VF_DATA_DIR with setdefault, so a run with VF_DATA_DIR set to the live
data (to read a storyboard) made 42 "Kênh thử" / "auto" channels with a queued video each in the owner's app; the
queue then wrote a script for one of them. test_regions set its own folder, but too late when app.config was
already imported. Call data() before using the app: every path an app module already built from the old data folder
(config.PROJECTS, db.DB_FILE, jobs.HOLD, the settings file...) is moved to the new one."""
import os
import sys
import tempfile
from pathlib import Path


def data(prefix: str = "vf_test_") -> Path:
    d = Path(tempfile.mkdtemp(prefix=prefix))
    os.environ["VF_DATA_DIR"] = str(d)
    from app import config, db

    old = Path(config.DATA)
    for name, mod in list(sys.modules.items()):
        if not (name == "app" or name.startswith("app.")) or mod is None:
            continue
        for attr, val in list(vars(mod).items()):
            if isinstance(val, Path):
                try:
                    rel = val.relative_to(old)
                except ValueError:
                    continue
                setattr(mod, attr, d / rel)
    config.DATA = d
    db.init()
    return d
