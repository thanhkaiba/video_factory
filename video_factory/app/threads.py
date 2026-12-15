"""Thread pools that keep working for the channel that started them.

Which AI answers (llm._ctx: the channel's writer/visual/... choice), where a step runs (config._run: this machine
or the rented GPU, the channel's image model) and the acting role (a contextvar) are kept per thread. A plain
ThreadPoolExecutor's threads start without them and fall back to the machine's own settings: 2026-12-15 the 4090's
picture checks (run in a pool) went to the machine's Claude Code, not logged in, while the tiengnhat channel
writes with Codex, and every check was skipped. Pool.submit (and so map) hands each task what its caller had.
"""
from __future__ import annotations

import contextvars
from concurrent.futures import ThreadPoolExecutor


def carry(fn):
    """`fn`, run later on another thread with the channel, the step's place and the context vars of this one."""
    from . import config, llm

    cfg = getattr(llm._ctx, "cfg", None)
    vals = getattr(config._run, "vals", None)
    ctx = contextvars.copy_context()

    def run(*a, **k):
        llm._ctx.cfg = cfg or {}
        config._run.vals = vals or {}
        return ctx.copy().run(fn, *a, **k)   # a copy: one Context cannot be entered by two threads at once

    return run


class Pool(ThreadPoolExecutor):
    """ThreadPoolExecutor whose tasks work for the caller's channel (see carry)."""

    def submit(self, fn, /, *args, **kwargs):
        return super().submit(carry(fn), *args, **kwargs)
