"""The finished file looked at once more before it can go out: one FFmpeg pass over the whole of it.

It catches what a render can leave behind without failing: a stretch of black picture, a long silence (a voice file
that came out empty, music that did not mix in), a level far too quiet or too loud, a file cut short, a missing
picture or sound track. A video with a problem is not published by itself: it waits for the owner with the reason.
"""
from __future__ import annotations

import re
from pathlib import Path

from .. import config
from ..proc import call

BLACK_SEC = 3.0     # picture black this long or longer (a fade between scenes is well under a second)
SILENCE_SEC = 6.0   # no sound this long or longer (the longest planned pause is about three seconds)


def _clock(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


def check(path: Path, expected: float = 0.0, *, film: bool = False) -> tuple[list[str], dict]:
    """(problems in plain words - empty when the file is fine, what was measured)."""
    ff = config.find_tool("ffmpeg")
    vf = f"blackdetect=d={BLACK_SEC}:pix_th=0.05"
    if film:
        vf += ",scale=320:-2,freezedetect=n=-50dB:d=1.45"
    p = call([ff, "-hide_banner", "-nostats", "-i", str(path),
              "-vf", vf,
              "-af", f"silencedetect=n=-50dB:d={SILENCE_SEC},ebur128=framelog=quiet",
              "-f", "null", "-"], timeout=3600)
    err = p.stderr or ""
    if p.returncode != 0:
        last = err.strip().splitlines()[-1][:200] if err.strip() else "FFmpeg báo lỗi"
        return [f"không đọc hết được file video ({last})"], {}
    problems: list[str] = []
    found = {}
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    found["duration"] = round(dur, 1)
    if film:
        start = None
        freezes = []
        for kind, at in re.findall(r"freeze_(start|end):\s*([\d.]+)", err):
            if kind == "start":
                start = float(at)
            elif start is not None:
                freezes.append((start, float(at)))
                start = None
        if start is not None:
            freezes.append((start, dur))
        found["freezes"] = freezes
    from .render import frames_in   # the pictures' own length: the file is as long as its sound (JP #144: 27 s of them missing)

    rate = re.search(r"Video:.*?([\d.]+) fps", err)
    pics = frames_in(path) if rate and dur else -1
    if pics > 0:
        found["picture"] = round(pics / float(rate.group(1)), 1)
        if found["picture"] < dur - 2.0:
            problems.append(f"phần hình ngắn hơn phần tiếng {dur - found['picture']:.0f} giây: hình chạy trước lời ở đoạn sau")
    if not re.search(r"Stream #\S+.*Video:", err):
        problems.append("file không có hình")
    if not re.search(r"Stream #\S+.*Audio:", err):
        problems.append("file không có tiếng")
    # transitions overlap the scenes, so the file is a little shorter than the plan: only a file cut well short counts
    if expected and dur and dur < expected * 0.85:
        problems.append(f"video chỉ dài {_clock(dur)}, đúng ra khoảng {_clock(expected)} (bị cắt cụt)")
    blacks = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]
    found["black"] = blacks[:5]
    if blacks:
        a, b = blacks[0]
        problems.append(f"{len(blacks)} đoạn hình đen (đoạn đầu từ {_clock(a)} tới {_clock(b)})")
    quiet = [float(x) for x in re.findall(r"silence_duration: ([\d.]+)", err)]
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    found["silence"] = list(zip(starts, quiet))[:5]
    if quiet:
        at = f" từ {_clock(starts[0])}" if starts else ""
        problems.append(f"{len(quiet)} đoạn mất tiếng dài trên {int(SILENCE_SEC)} giây (đoạn đầu{at}, dài {quiet[0]:.0f} giây)")
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    if lufs:
        level = float(lufs[-1])
        found["lufs"] = level
        if level < -30:
            problems.append(f"âm lượng quá nhỏ ({level:.0f} LUFS, nên khoảng -14 tới -18)")
        elif level > -8:
            problems.append(f"âm lượng quá to, dễ rè ({level:.0f} LUFS, nên khoảng -14 tới -18)")
    return problems, found
