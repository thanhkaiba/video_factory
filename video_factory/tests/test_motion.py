

def test_the_graphics_version_changes_with_the_code_even_without_source_files(monkeypatch):
    """The release the peers run is packed (no .py files): its version came from nothing and never changed."""
    from pathlib import Path
    from app.pipeline import motion

    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: (_ for _ in ()).throw(OSError()) if self.name in ("motion.py", "geomap.py") else real(self))
    if hasattr(motion.code_rev, "v"):
        monkeypatch.delattr(motion.code_rev, "v")
    v = motion.code_rev()
    assert v and v != __import__("hashlib").sha256().hexdigest()[:12]
