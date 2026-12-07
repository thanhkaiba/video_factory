"""Every test that writes channels or videos does it in a folder of its own, never in the app's real data.

2026-12-08: test_gates and test_idle_work took VF_DATA_DIR with setdefault, so a run with VF_DATA_DIR set to the live
data (to read a storyboard) made 42 "Kênh thử" / "auto" channels with a queued video each in the owner's app; the
queue then wrote a script for one of them. test_regions set its own folder, but too late when app.config was
already imported. Call data() before using db: it moves config.DATA and db.DB_FILE whatever was imported first."""
import os
import tempfile
from pathlib import Path


def data(prefix: str = "vf_test_") -> Path:
    d = Path(tempfile.mkdtemp(prefix=prefix))
    os.environ["VF_DATA_DIR"] = str(d)
    from app import config, db

    config.DATA = d
    db.DB_FILE = d / "factory.db"
    db.init()
    return d
