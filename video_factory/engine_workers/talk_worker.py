"""A speaking clip on a drawn picture: LivePortrait + JoyVASA (the audio drives the face), run in JoyVASA's own venv.
python talk_worker.py job.json

job: {"repo": <JoyVASA folder>, "ffmpeg_dir": <folder>, "cfg_scale": 2.0,
      "items": [{"image", "audio", "out", "face": [x0, y0, x1, y1] | null, "preset": {slider: value}, "seed", "blink_seed",
                 "lip_gain": 1.0}]}
Prints "DONE <n>" after each item.

What the owner saw on Tập 4 (2026-12-10) and what each setting answers (notes of the scene-128 study):
- the face too lively: JoyVASA's expression on every keypoint ("all") at driving 1.1. Here only the lip keypoints
  follow the audio (animation_region "lip"), the head's turn, position and scale stay those of frame 0;
- no blinks (JoyVASA makes none): a blink about every 2.5-4 s, from a seeded schedule;
- the mood: an AdvancedLivePortrait expression preset (calc_fe, its slider units) put on the picture's own expression,
  light (the owner chose "buồn vừa"), on top of a start frame already drawn with that mood;
- the speaker, not another face: the detected faces are kept to the box the 3D gives for the speaker's head.
Nothing in the JoyVASA folder is changed; everything is done by wrapping its functions here."""
import json
import os
import pathlib
import platform
import random
import shutil
import sys
import time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

job = json.load(open(sys.argv[1], encoding="utf-8"))
REPO = job["repo"]
os.chdir(REPO)
sys.path.insert(0, REPO)
if job.get("ffmpeg_dir"):
    os.environ["PATH"] = job["ffmpeg_dir"] + os.pathsep + os.environ["PATH"]
if platform.system() == "Windows":
    pathlib.PosixPath = pathlib.WindowsPath

import numpy as np  # noqa: E402
import torch  # noqa: E402
from src.config.argument_config import ArgumentConfig  # noqa: E402
from src.config.crop_config import CropConfig  # noqa: E402
from src.config.inference_config import InferenceConfig  # noqa: E402
from src.live_portrait_wmg_pipeline import LivePortraitPipeline  # noqa: E402


def calc_fe(x, eyes=0., eyebrow=0., wink=0., pupil_x=0., pupil_y=0., mouth=0., eee=0., woo=0., smile=0., rp=0., ry=0., rr=0.):
    """ComfyUI-AdvancedLivePortrait's expression editor (nodes.py calc_fe) on an exp tensor (1, 21, 3), in place.
    Axis 1 (y) points DOWN in the picture."""
    x[0, 20, 1] += smile * -0.01
    x[0, 14, 1] += smile * -0.02
    x[0, 17, 1] += smile * 0.0065
    x[0, 17, 2] += smile * 0.003
    x[0, 13, 1] += smile * -0.00275
    x[0, 16, 1] += smile * -0.00275
    x[0, 3, 1] += smile * -0.0035
    x[0, 7, 1] += smile * -0.0035
    x[0, 19, 1] += mouth * 0.001
    x[0, 19, 2] += mouth * 0.0001
    x[0, 17, 1] += mouth * -0.0001
    rp -= mouth * 0.05
    x[0, 20, 2] += eee * -0.001
    x[0, 20, 1] += eee * -0.001
    x[0, 14, 1] += eee * -0.001
    x[0, 14, 1] += woo * 0.001
    x[0, 3, 1] += woo * -0.0005
    x[0, 7, 1] += woo * -0.0005
    x[0, 17, 2] += woo * -0.0005
    x[0, 11, 1] += wink * 0.001
    x[0, 13, 1] += wink * -0.0003
    x[0, 17, 0] += wink * 0.0003
    x[0, 17, 1] += wink * 0.0003
    x[0, 3, 1] += wink * -0.0003
    rr -= wink * 0.1
    ry -= wink * 0.1
    if 0 < pupil_x:
        x[0, 11, 0] += pupil_x * 0.0007
        x[0, 15, 0] += pupil_x * 0.001
    else:
        x[0, 11, 0] += pupil_x * 0.001
        x[0, 15, 0] += pupil_x * 0.0007
    x[0, 11, 1] += pupil_y * -0.001
    x[0, 15, 1] += pupil_y * -0.001
    eyes = eyes - pupil_y / 2.   # looking down also opens the lids by |pupil_y|/2 in the original
    x[0, 11, 1] += eyes * -0.001
    x[0, 13, 1] += eyes * 0.0003
    x[0, 15, 1] += eyes * -0.001
    x[0, 16, 1] += eyes * 0.0003
    x[0, 1, 1] += eyes * -0.00025
    x[0, 2, 1] += eyes * 0.00025
    if 0 < eyebrow:
        x[0, 1, 1] += eyebrow * 0.001
        x[0, 2, 1] += eyebrow * -0.001
    else:
        x[0, 1, 0] += eyebrow * -0.001
        x[0, 2, 0] += eyebrow * 0.001
        x[0, 1, 1] += eyebrow * 0.0003
        x[0, 2, 1] += eyebrow * -0.0003
    return rp, ry, rr


CLOSE = -25.0     # the lid slider of a shut eye (-18 a slit)
FPS = 25
BLINK = [1 / 3, 2 / 3, 1.0, 2 / 3, 1 / 3, 0.0]


def blink_weights(n, seed):
    rng, t, w = random.Random(seed), 0.4, [0.0] * n
    while int(round(t * FPS)) + len(BLINK) <= n:
        s0 = int(round(t * FPS))
        for k, v in enumerate(BLINK):
            w[s0 + k] = v
        t += rng.uniform(2.5, 4.0)
    return w


def pf(cls, kw):
    return cls(**{k: v for k, v in kw.items() if hasattr(cls, k)})


def wav2vec_load(orig):
    def _load(*a, **k):
        d = orig(*a, **k)
        if isinstance(d, dict) and "args" in d:
            if isinstance(d["args"], dict):
                d["args"]["audio_model"] = "wav2vec2"
            else:
                d["args"].audio_model = "wav2vec2"
        return d
    return _load


items = job["items"]
tmp_dir = os.path.join(os.path.dirname(os.path.abspath(items[0]["out"])), "_talk_tmp")
base = dict(animation_mode="human", flag_do_crop=True, flag_stitching=True, flag_pasteback=True, cfg_scale=float(job.get("cfg_scale") or 2.0),
            source_max_dim=1344, output_dir=tmp_dir, animation_region="lip", driving_multiplier=1.0)
orig_load = torch.load
torch.load = wav2vec_load(orig_load)
first = ArgumentConfig(**{**base, "reference": items[0]["image"], "audio": items[0]["audio"]})
pipe = LivePortraitPipeline(inference_cfg=pf(InferenceConfig, first.__dict__), crop_cfg=pf(CropConfig, first.__dict__))
torch.load = orig_load
print("talk pipeline loaded", flush=True)

cur = {}
fa = pipe.cropper.face_analysis_wrapper
_fget = fa.get


def _get(*a, **k):
    faces = _fget(*a, **k)
    box = cur.get("face")
    if not box:
        return faces
    x0, y0, x1, y1 = box
    mine = [f for f in faces if x0 <= (f.bbox[0] + f.bbox[2]) / 2 <= x1 and y0 <= (f.bbox[1] + f.bbox[3]) / 2 <= y1]
    return mine or faces


fa.get = _get
pipe.cropper.crop_cfg.direction = "right-left"

W = pipe.live_portrait_wrapper
_gen, _gkp, _tk, _wd = W.gen_motion_sequence, W.get_kp_info, W.transform_keypoint, W.warp_decode


def gen(args):
    torch.manual_seed(int(cur.get("seed") or 1234))
    d = _gen(args)
    m = d["motion"]
    for x in m:   # the head where the picture has it: only the lips move
        for k in ("t", "scale", "pitch", "yaw", "roll", "R"):
            if k in x and k in m[0]:
                x[k] = m[0][k].copy()
    cur.update(armed=True, frame=0, w=blink_weights(d["n_frames"], int(cur.get("blink_seed") or 7)))
    return d


def gkp(x, **k):
    info = _gkp(x, **k)
    if cur.get("armed"):
        cur["info"], cur["armed"] = info, False
    return info


def tk(info, *a, **k):
    r = _tk(info, *a, **k)
    if info is cur.get("info"):   # the source's own expression, the mood added (after x_s: the warp starts neutral)
        cur["info"] = None
        p = cur.get("preset") or {}
        cur["scale"] = info["scale"]
        if p:
            calc_fe(info["exp"], **p)
        cur["eff"] = p.get("eyes", 0.) - p.get("pupil_y", 0.) / 2.
    return r


def wd(f_s, x_s, x_d):
    w = cur.get("w")
    if w is not None and cur.get("scale") is not None:
        i = min(cur["frame"], len(w) - 1)
        cur["frame"] += 1
        if w[i] > 0:
            off = torch.zeros_like(x_d)
            calc_fe(off, eyes=w[i] * (CLOSE - cur["eff"]))
            x_d = x_d + off * cur["scale"]
    return _wd(f_s, x_s, x_d)


W.gen_motion_sequence, W.get_kp_info, W.transform_keypoint, W.warp_decode = gen, gkp, tk, wd

failed = 0
for n, it in enumerate(items, 1):
    t0 = time.time()
    cur.clear()
    cur.update(face=it.get("face"), preset=it.get("preset") or {}, seed=it.get("seed") or 1234, blink_seed=it.get("blink_seed") or 7)
    try:
        args = ArgumentConfig(**{**base, "reference": it["image"], "audio": it["audio"]})
        W.inference_cfg.animation_region = "lip"
        # the lips' motion from the voice, made bigger: JoyVASA's is a real face's, hardly seen on a drawn one (the owner on
        # the Tập 5 demo: "Môi ô Cường cũng k lipsync mấy"); LivePortrait scales the driven motion only (x_s + (x_d - x_s)
        # * driving_multiplier): the mood and the blinks stay as they are
        W.inference_cfg.driving_multiplier = float(it.get("lip_gain") or 1.0)
        res = pipe.execute(args)
        os.makedirs(os.path.dirname(os.path.abspath(it["out"])), exist_ok=True)
        shutil.move(res, it["out"])
        print(f"talk {n}/{len(items)} {time.time() - t0:.1f}s -> {it['out']}", flush=True)
    except Exception as e:  # noqa: BLE001 - one line failed: the others still made
        import traceback
        failed += 1
        print(f"talk {n} FAILED: {type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}", flush=True)
    print(f"DONE {n}", flush=True)
shutil.rmtree(tmp_dir, ignore_errors=True)
sys.exit(1 if failed == len(items) else 0)
