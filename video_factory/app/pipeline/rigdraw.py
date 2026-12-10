"""The ComfyUI work of the 3D way (app/rig.py), on whichever ComfyUI the step was given (images.drawing_on):

  control()  the start frame drawn on the 3D: Z-Image Turbo with the Fun ControlNet Union patch, the pose map (0.85)
             and the depth (0.5) chained - the people where the 3D puts them, in its poses (Tập 4 trial: with depth
             alone the bodies melted into the place, with the pose alone the props went)
  repaint()  that drawing painted again by FLUX 3 Klein from the characters' sheets and the place's plate (denoise
             0.55): their faces and clothes, the channel's look, the composition kept
  vace()     the clip: Wan 2.2 VACE Fun (14B fp8, the 4-step LoRA), frame 0 the start frame kept as it is (mask 0),
             the frames after it drawn on the 3D's control frames (mask 1)"""
from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from pathlib import Path

from PIL import Image

from .. import config, http
from . import images

WF = config.BUNDLE / "workflows"
CTL_PATCH = "Z-Image-Turbo-Fun-Controlnet-Union-2.1-2602-8steps.safetensors"
VACE_W, VACE_H = 832, 464


def _send(path: Path, ext: str = "") -> str:
    """A file put into the leased ComfyUI's input folder, under a fresh name."""
    path = Path(path)
    name = f"vfrig_{uuid.uuid4().hex[:10]}{ext or path.suffix}"
    try:
        got = http.upload_file(images._base() + "/upload/image", "image", name, path.read_bytes(), {"overwrite": "true"})
    except http.HttpError as e:
        raise images.ImageError(f"Không gửi được {path.name} sang ComfyUI: {e}") from e
    return got.get("name", name)


def _fill(g: dict, prompt: str, width: int, height: int, seed: int) -> dict:
    txt = json.dumps(g).replace('"%PROMPT%"', json.dumps(prompt)).replace('"%NEGATIVE%"', json.dumps("")) \
        .replace('"%WIDTH%"', str(width)).replace('"%HEIGHT%"', str(height)).replace('"%SEED%"', str(seed))
    return json.loads(txt)


def _save_png(raw: bytes, out: Path) -> None:
    tmp = out.with_name(out.stem + ".part.png")
    tmp.write_bytes(raw)
    try:
        Image.open(tmp).convert("RGB").save(tmp, "PNG")
    except OSError as e:
        tmp.unlink(missing_ok=True)
        raise images.ImageError("ComfyUI trả về file không phải ảnh.") from e
    tmp.replace(out)


def control(pose: Path | None, depth: Path, prompt: str, width: int, height: int, seed: int, out: Path, strength: float | None = None) -> None:
    """(pose None: nobody in the shot, the depth alone, a little stronger - the place's shapes; `strength`: the depth's
    own, for a place picture that must keep its 3D's layout)"""
    g = json.loads((WF / "z_image_turbo.json").read_text(encoding="utf-8"))
    g = _fill(g, prompt, width, height, seed)
    g["20"] = {"class_type": "ModelPatchLoader", "inputs": {"name": CTL_PATCH}}
    first = ["1", 0]
    if pose:
        g["21"] = {"class_type": "LoadImage", "inputs": {"image": _send(pose)}}
        g["22"] = {"class_type": "ZImageFunControlnet", "inputs": {"model": ["1", 0], "model_patch": ["20", 0], "vae": ["3", 0], "strength": .85,
                                                                 "image": ["21", 0], "start_percent": 0.0, "end_percent": 1.0}}
        first = ["22", 0]
    g["23"] = {"class_type": "LoadImage", "inputs": {"image": _send(depth)}}
    g["24"] = {"class_type": "ZImageFunControlnet", "inputs": {"model": first, "model_patch": ["20", 0], "vae": ["3", 0],
                                                             "strength": strength if strength is not None else .5 if pose else .6,
                                                             "image": ["23", 0], "start_percent": 0.0, "end_percent": 1.0}}
    g["4"]["inputs"]["model"] = ["24", 0]
    g["10"]["inputs"]["filename_prefix"] = "vf_rig_ctl"
    _save_png(images.comfy_run(g, "images"), out)


def repaint(src: Path, prompt: str, refs: list[Path], width: int, height: int, seed: int, out: Path, denoise: float = .55) -> None:
    g = json.loads((WF / "flux3_klein_int8.json").read_text(encoding="utf-8"))
    g = _fill(g, prompt, width, height, seed)
    g["30"] = {"class_type": "LoadImage", "inputs": {"image": _send(src)}}
    g["31"] = {"class_type": "ImageScale", "inputs": {"image": ["30", 0], "upscale_method": "lanczos", "width": width, "height": height, "crop": "center"}}
    g["32"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["31", 0], "vae": ["3", 0]}}
    g["7"]["inputs"]["latent_image"] = ["32", 0]
    g["7"]["inputs"]["denoise"] = denoise
    cond, n = ["4", 0], 40
    for f in refs:
        g[str(n)] = {"class_type": "LoadImage", "inputs": {"image": _send(f)}}
        g[str(n + 1)] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": [str(n), 0], "upscale_method": "lanczos",
                                                                              "megapixels": round(max(.3, 1.5 / len(refs)), 2), "resolution_steps": 16}}
        g[str(n + 2)] = {"class_type": "VAEEncode", "inputs": {"pixels": [str(n + 1), 0], "vae": ["3", 0]}}
        g[str(n + 3)] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": cond, "latent": [str(n + 2), 0]}}
        cond, n = [str(n + 3), 0], n + 4
    g["7"]["inputs"]["positive"] = cond
    g["9"]["inputs"]["filename_prefix"] = "vf_rig_p2"
    _save_png(images.comfy_run(g, "images"), out)


PERSON_SIDE = 1024   # the long side a person's crop is drawn at


def person(src: Path, mask: Image.Image, prompt: str, sheet: Path, seed: int, out: Path, denoise: float = .8) -> bool:
    """One person of the start frame painted again from their own sheet alone, inside their own outline from the 3D:
    cropped round them, drawn large, pasted back softly. The repaint gives FLUX 3 Klein every sheet at once and it
    mixes them up (Tập 5 trial: Cường in Bà Sửu's mustard shirt, Bà Tư in a brown headscarf), and Z-Image's hair and
    build mostly stay at 0.55; here each person sees one sheet, strong enough to change the hair and the clothes, the
    way a face detailer goes round the faces one by one. False: the person is too small to be worth it."""
    from PIL import ImageFilter

    pic = Image.open(src).convert("RGB")
    W, H = pic.size
    box = mask.getbbox()
    if not box or (box[2] - box[0]) * (box[3] - box[1]) < W * H * .004:
        return False
    bw, bh = box[2] - box[0], box[3] - box[1]
    m = max(48, int(max(bw, bh) * .3))
    x0, y0, x1, y1 = max(0, box[0] - m), max(0, box[1] - m), min(W, box[2] + m), min(H, box[3] + m)
    crop, cm = pic.crop((x0, y0, x1, y1)), mask.crop((x0, y0, x1, y1))
    k = PERSON_SIDE / max(crop.size)
    cw, ch = max(256, round(crop.width * k / 16) * 16), max(256, round(crop.height * k / 16) * 16)
    grow = max(3, int(max(cw, ch) * .025)) | 1
    cm_big = cm.resize((cw, ch), Image.NEAREST).filter(ImageFilter.MaxFilter(grow))   # the hair and the clothes reach past the 3D's body
    tmp = out.with_name(out.stem + "_pcrop.png")
    tmpm = out.with_name(out.stem + "_pmask.png")
    crop.resize((cw, ch), Image.LANCZOS).save(tmp)
    cm_big.convert("RGB").save(tmpm)
    try:
        g = json.loads((WF / "flux3_klein_int8.json").read_text(encoding="utf-8"))
        g = _fill(g, prompt, cw, ch, seed)
        g["30"] = {"class_type": "LoadImage", "inputs": {"image": _send(tmp)}}
        g["32"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["30", 0], "vae": ["3", 0]}}
        g["33"] = {"class_type": "LoadImageMask", "inputs": {"image": _send(tmpm), "channel": "red"}}
        g["34"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["32", 0], "mask": ["33", 0]}}
        g["7"]["inputs"]["latent_image"] = ["34", 0]
        g["7"]["inputs"]["denoise"] = denoise
        g["40"] = {"class_type": "LoadImage", "inputs": {"image": _send(sheet)}}
        g["41"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["40", 0], "upscale_method": "lanczos", "megapixels": 1.0, "resolution_steps": 16}}
        g["42"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["41", 0], "vae": ["3", 0]}}
        g["43"] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": ["4", 0], "latent": ["42", 0]}}
        g["7"]["inputs"]["positive"] = ["43", 0]
        g["9"]["inputs"]["filename_prefix"] = "vf_rig_person"
        _save_png(images.comfy_run(g, "images"), tmp)
        drawn = Image.open(tmp).convert("RGB").resize(crop.size, Image.LANCZOS)
    finally:
        tmpm.unlink(missing_ok=True)
    tmp.unlink(missing_ok=True)
    soft = cm.filter(ImageFilter.MaxFilter(max(3, int(max(crop.size) * .02)) | 1)).filter(ImageFilter.GaussianBlur(max(2, max(crop.size) * .012)))
    pic.paste(Image.composite(drawn, crop, soft), (x0, y0))
    part = out.with_name(out.stem + ".part.png")
    pic.save(part)
    part.replace(out)
    return True


def _video(frames: list[Path], dst: Path, lossless: bool = False) -> None:
    ff = config.find_tool("ffmpeg")
    tmp = dst.with_name(dst.stem + "_frames")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for k, f in enumerate(frames):
        shutil.copyfile(f, tmp / f"{k:03d}.png")
    subprocess.run([ff, "-y", "-v", "error", "-framerate", "16", "-i", str(tmp / "%03d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-crf", "0" if lossless else "10", str(dst)], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    shutil.rmtree(tmp, ignore_errors=True)


def control_video(start: Path, control: list[Path], work: Path) -> tuple[Path, Path]:
    """(control.mp4, mask.mp4): frame 0 the start picture kept (black mask), then the control frames to draw on
    (white mask), all at VACE's size."""
    work.mkdir(parents=True, exist_ok=True)
    c, m = work / "c", work / "m"
    for d in (c, m):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
    cs, ms = [], []
    for k, f in enumerate([start, *control]):
        Image.open(f).convert("RGB").resize((VACE_W, VACE_H), Image.LANCZOS).save(c / f"{k:03d}.png")
        Image.new("RGB", (VACE_W, VACE_H), (0, 0, 0) if k == 0 else (255, 255, 255)).save(m / f"{k:03d}.png")
        cs.append(c / f"{k:03d}.png")
        ms.append(m / f"{k:03d}.png")
    _video(cs, work / "control.mp4")
    _video(ms, work / "mask.mp4", lossless=True)
    shutil.rmtree(c, ignore_errors=True)
    shutil.rmtree(m, ignore_errors=True)
    return work / "control.mp4", work / "mask.mp4"


VACE_NEG = "static picture, frozen, blurry, distorted face, extra limbs, deformed hands, text, watermark"


def vace(start: Path, control: Path, mask: Path, prompt: str, frames: int, seed: int, out: Path) -> None:
    img, vid, msk = _send(start), _send(control), _send(mask)
    g = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.2_fun_vace_high_noise_14B_fp8_scaled.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.2_fun_vace_low_noise_14B_fp8_scaled.safetensors", "weight_dtype": "default"}},
        "3": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors", "strength_model": 1.0}},
        "4": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["2", 0], "lora_name": "wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors", "strength_model": 1.0}},
        "5": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["3", 0], "shift": 5.0}},
        "6": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["4", 0], "shift": 5.0}},
        "7": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "8": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["7", 0], "text": prompt}},
        "10": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["7", 0], "text": VACE_NEG}},
        "11": {"class_type": "LoadImage", "inputs": {"image": img}},
        "20": {"class_type": "ImageScale", "inputs": {"image": ["11", 0], "upscale_method": "lanczos", "width": VACE_W, "height": VACE_H, "crop": "center"}},
        "21": {"class_type": "LoadVideo", "inputs": {"file": vid}},
        "22": {"class_type": "GetVideoComponents", "inputs": {"video": ["21", 0]}},
        "23": {"class_type": "ImageScale", "inputs": {"image": ["22", 0], "upscale_method": "lanczos", "width": VACE_W, "height": VACE_H, "crop": "center"}},
        "31": {"class_type": "LoadVideo", "inputs": {"file": msk}},
        "32": {"class_type": "GetVideoComponents", "inputs": {"video": ["31", 0]}},
        "33": {"class_type": "ImageScale", "inputs": {"image": ["32", 0], "upscale_method": "nearest-exact", "width": VACE_W, "height": VACE_H, "crop": "center"}},
        "34": {"class_type": "ImageToMask", "inputs": {"image": ["33", 0], "channel": "red"}},
        "12": {"class_type": "WanVaceToVideo", "inputs": {"positive": ["9", 0], "negative": ["10", 0], "vae": ["8", 0], "width": VACE_W, "height": VACE_H,
                                                          "length": frames, "batch_size": 1, "strength": 1.0, "reference_image": ["20", 0],
                                                          "control_video": ["23", 0], "control_masks": ["34", 0]}},
        "13": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["5", 0], "add_noise": "enable", "noise_seed": seed, "steps": 4, "cfg": 1.0,
                                                            "sampler_name": "euler", "scheduler": "simple", "positive": ["12", 0], "negative": ["12", 1],
                                                            "latent_image": ["12", 2], "start_at_step": 0, "end_at_step": 2, "return_with_leftover_noise": "enable"}},
        "14": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["6", 0], "add_noise": "disable", "noise_seed": 0, "steps": 4, "cfg": 1.0,
                                                            "sampler_name": "euler", "scheduler": "simple", "positive": ["12", 0], "negative": ["12", 1],
                                                            "latent_image": ["13", 0], "start_at_step": 2, "end_at_step": 10000, "return_with_leftover_noise": "disable"}},
        "30": {"class_type": "TrimVideoLatent", "inputs": {"samples": ["14", 0], "trim_amount": ["12", 3]}},
        "15": {"class_type": "VAEDecode", "inputs": {"samples": ["30", 0], "vae": ["8", 0]}},
        "16": {"class_type": "CreateVideo", "inputs": {"images": ["15", 0], "fps": 16.0}},
        "17": {"class_type": "SaveVideo", "inputs": {"video": ["16", 0], "filename_prefix": "video/vf_rig_vace", "format": "auto", "codec": "auto"}},
    }
    tmp = out.with_name(out.stem + ".part.mp4")
    tmp.write_bytes(images.comfy_run(g, "images", timeout=3600))
    if tmp.stat().st_size < 1000:
        tmp.unlink(missing_ok=True)
        raise images.ImageError("ComfyUI không trả về clip.")
    tmp.replace(out)
