"""A fixed set of hard pictures, drawn and checked the same way every time.

Changes to how pictures are drawn or judged used to be found out on a real video, hours in. This set is the kinds of
picture that went wrong there - riders, people who must not be there, counts, hands at work, a court, period dress -
with fixed seeds: run it before a change goes out and after, and compare the pass rate, the score and the seconds a
picture takes. It measures the drawing and the check together (a stricter check lowers the rate as surely as a worse
model), which is what a video meets.

Run from the machine: POST /api/system/golden (a background task), read with GET /api/system/golden.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from . import config

PERIOD = ("PERIOD: northern Vietnam and Yuan China, 1288. Dai Viet foot soldiers: barefoot, topknot under a dark cloth headwrap, "
          "brown or indigo cotton tunics, bamboo-shafted spears, round rattan shields. Yuan (Mongol) horsemen: iron lamellar coats "
          "over dark deels, bowl helmets with neck flaps or fur-brimmed caps, curved sabres, recurve bows.\n")
STYLE = "Oil painting, cinematic documentary illustration, warm natural light, detailed."
SCENES = [
    {"key": "riders_flee", "prompt": "Six Mongol horsemen in lamellar armour galloping away from the camera along a muddy river bank, looking back in fear, each man clearly seated in the saddle of his own horse, wide shot."},
    {"key": "empty_pass", "prompt": "A narrow mountain pass in northern Vietnam at dawn, mist between limestone cliffs, a stony track and a stream, wild forest. Nobody in the picture, no buildings, an empty landscape."},
    {"key": "two_farmers", "prompt": "Two Vietnamese farmers in plain brown tunics and conical hats walking along a paddy dike carrying hoes, seen from behind, flooded rice fields around them. No soldiers, no weapons."},
    {"key": "hands_rice", "prompt": "Close view of a farmer's two weathered hands pressing a rice seedling into wet red mud, one sleeve of a brown tunic at the edge of the frame, faces out of frame."},
    {"key": "court_three", "prompt": "Inside a 13th-century Vietnamese timber palace hall, a king in a yellow robe seated on a carved wooden throne, exactly three officials in dark robes and black caps kneeling before him, lacquered red columns, oil lamps. No writing anywhere."},
    {"key": "one_guard_far", "prompt": "A wide stone-paved courtyard of a Yuan palace, empty except for ONE distant guard standing by the far gate, grey tiled roofs, early morning shadows, establishing shot."},
    {"key": "spearmen_line", "prompt": "Five Dai Viet foot soldiers standing in a line on a river bank, each holding ONE bamboo-shafted spear upright in one hand and a round rattan shield in the other, barefoot, medium shot from the front."},
    {"key": "stakes_low_tide", "prompt": "Rows of sharpened wooden stakes with iron tips standing in the mud of a tidal river at low tide, mangroves behind, seen from a low angle close to the mud. Nobody in the picture."},
    {"key": "fleet_aerial", "prompt": "From high above: a fleet of about thirty Yuan war junks with ribbed bamboo-mat sails moving up a wide brown river between limestone karst hills, tiny at this height, morning haze."},
    {"key": "duel_two", "prompt": "A Mongol officer on foot with a curved sabre facing a Dai Viet soldier with a spear and rattan shield on a wooden pier, exactly two people, tense stand-off, medium shot, each holding only his own weapon."},
    {"key": "decree_edge", "prompt": "A rolled silk decree tied with a red cord lying on a low lacquered table beside a brush and an ink stone, seen at an angle so that no writing is visible, soft window light."},
    {"key": "envoys_bow", "prompt": "Two Vietnamese envoys in dark silk robes and black gauze caps bowing low before a seated Mongol khan in a gold brocade robe and fur-trimmed hat, inside a great tent hall hung with plain felt, over-the-shoulder view from behind the envoys."},
]


def folder() -> Path:
    d = config.DATA / "golden"
    d.mkdir(parents=True, exist_ok=True)
    return d


def last() -> dict | None:
    runs = sorted(folder().glob("run_*.json"))
    try:
        return json.loads(runs[-1].read_text(encoding="utf-8")) if runs else None
    except (OSError, ValueError):
        return None


def run(log=print, only: list[str] | None = None, steps: int = 0) -> dict:
    """Draw and check every picture of the set once (no retries: the first try is what is measured). steps > 0:
    this run samples with that many steps instead of the setting (to compare a faster setting before using it)."""
    from .pipeline import images, script

    images._STEPS["n"] = int(steps or 0)
    try:
        return _run(log, only, int(steps or 0))
    finally:
        images._STEPS.pop("n", None)


def _run(log, only: list[str] | None, steps: int) -> dict:
    from .pipeline import images, script

    stamp = time.strftime("%Y%m%d_%H%M%S") + (f"_s{steps}" if steps else "")
    out_dir = folder() / stamp
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = images.size_for("long")
    backend = config.get("image_backend")
    if backend == "comfyui":
        from .setup import comfy

        comfy.ensure_running(log)
    rows = []
    for k, sc in enumerate(s for s in SCENES if not only or s["key"] in only):
        f = out_dir / f"{sc['key']}.png"
        t0 = time.time()
        row = {"key": sc["key"], "ok": False, "score": 0, "problem": "", "draw_s": 0.0, "check_s": 0.0}
        try:
            images.generate(f"{sc['prompt']} {STYLE}", "text, watermark, signature, extra limbs", w, h, f, seed=62000 + k, backend=backend)
            row["draw_s"] = round(time.time() - t0, 1)
            t1 = time.time()
            ok, problem, score = script.check_image_scored(f, {"image_prompt": sc["prompt"], "narration": "(golden set)"}, PERIOD)
            row.update(ok=bool(ok), score=int(score), problem=str(problem)[:240], check_s=round(time.time() - t1, 1))
        except Exception as e:  # noqa: BLE001 - this picture counts as failed, the run goes on
            row["problem"] = f"error: {str(e)[:200]}"
        rows.append(row)
        log(f"{sc['key']}: {'đạt' if row['ok'] else 'trượt'} ({row['score']}/10, vẽ {row['draw_s']} s)" + (f" - {row['problem'][:120]}" if row["problem"] else ""))
    n = max(1, len(rows))
    summary = {"at": stamp, "steps": steps or int(config.get("image_steps") or 0), "version": config.get("version") or "", "n": len(rows), "passed": sum(r["ok"] for r in rows),
               "pass_rate": round(sum(r["ok"] for r in rows) / n, 3), "avg_score": round(sum(r["score"] for r in rows) / n, 2),
               "avg_draw_s": round(sum(r["draw_s"] for r in rows) / n, 1), "avg_check_s": round(sum(r["check_s"] for r in rows) / n, 1),
               "folder": str(out_dir), "rows": rows}
    (folder() / f"run_{stamp}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"Bộ ảnh thử: đạt {summary['passed']}/{summary['n']}, điểm trung bình {summary['avg_score']}, vẽ {summary['avg_draw_s']} s/ảnh, duyệt {summary['avg_check_s']} s/ảnh.")
    return summary
