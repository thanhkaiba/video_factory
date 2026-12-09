"""How many times each scene's picture has been drawn and checked, kept on disk so a restart does not count again
(owner, 2026-12-09, after Tập 4: scene 22 rejected 16 times, the tries counted from zero after every restart and every
redo; "Đặt trần số lần vẽ lại cho mỗi cảnh, lưu bền qua cả khởi động lại").

A scene that has used its tries is drawn again only when it has no picture at all, and then just once: its best try is
kept and the scene review page shows it as kept with a fault, for the owner to decide. The owner's own "vẽ lại" (a flag on
the scene) gives the scene its tries again. Setting redraw_cap: checked tries a scene may use in all (default 3: the
first and two redraws).
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from . import config

_lock = threading.Lock()


def cap() -> int:
    try:
        return max(1, int(config.get("redraw_cap") or 3))
    except (TypeError, ValueError):
        return 3


class Ledger:
    def __init__(self, path: Path):
        self.path = Path(path)
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.used = {int(k): int(v) for k, v in raw.items()}
        except (OSError, ValueError, TypeError, AttributeError):
            self.used = {}

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({str(k): v for k, v in sorted(self.used.items())}), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass   # a count not kept never stops the drawing

    def spend(self, i: int) -> int:
        """One checked try of scene i; returns how many it has used."""
        with _lock:
            self.used[i] = self.used.get(i, 0) + 1
            self._save()
            return self.used[i]

    def left(self, i: int) -> int:
        return max(0, cap() - self.used.get(i, 0))

    def may_redraw(self, i: int) -> bool:
        return self.left(i) > 0

    def tries(self, i: int, tries: int) -> int:
        """Tries for scene i in this run: what the run would give, cut to what is left - never under 1 (a scene with no
        picture is always drawn once)."""
        return max(1, min(tries, self.left(i)))

    def reset(self, i: int) -> None:
        """The owner asked for this scene again: its tries start over."""
        with _lock:
            if self.used.pop(i, None) is not None:
                self._save()


def of(project_images: Path) -> Ledger:
    """The ledger of a video's scene pictures (images/tries.json)."""
    return Ledger(Path(project_images) / "tries.json")
