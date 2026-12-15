"""A pool's tasks keep the caller's channel: 2026-12-15 the 4090's picture checks ran in a pool and used the machine's
Claude Code (not logged in) instead of the channel's Codex."""
from app import config, llm
from app.threads import Pool


def test_pool_tasks_see_the_callers_channel():
    with llm.channel({"writer_ai": "codex/gpt-x"}):
        config._run.vals = {"image_workflow": "chan.json"}
        try:
            with Pool(2) as pool:
                got = list(pool.map(lambda _: (llm.provider_for("writer"), config._run.vals.get("image_workflow")), range(3)))
                plain = pool.submit(lambda: llm.provider_for("visual")).result()
        finally:
            config._run.vals = {}
    assert got == [("codex", "chan.json")] * 3
    assert plain == "codex"   # an empty visual role follows the channel's writer
