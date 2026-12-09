"""A character who speaks a line, with the mouth moving on the words: InfiniteTalk (Wan 2.1 I2V 14B 480p + its audio
patch, ComfyUI's own nodes) makes the clip from the scene's picture and the scene's voice.

Only the character's words move the mouth: the narrator's "Huệ nói:" before them is made silent in the audio the
model hears (the clip itself plays under the scene's real voice, as every clip does). The model works in windows of
81 frames at 25 fps; a longer line is made of more windows, each one continuing from all the frames before it.
"""
from __future__ import annotations

import math
import random
import re
import subprocess
import wave
from pathlib import Path

from .. import config, http
from .images import ImageError, _base, clip_size, comfy_run

FPS = 25
WINDOW, MOTION = 81, 9                  # frames per window, and the frames each window takes over from the one before
MODEL = "Wan2_1-I2V-14B-480p_fp8_e4m3fn_scaled_KJ.safetensors"
LORA = "lightx2v_I2V_14B_480p_cfg_step_distill_rank64_bf16.safetensors"
PATCH = "wan2.1_infiniteTalk_single_fp16.safetensors"
PATCH_MULTI = "wan2.1_infiniteTalk_multi_fp16.safetensors"   # the two-speaker mode's own patch (ComfyUI's InfiniteTalk tutorial)
AUDIO_ENCODER = "wav2vec2-chinese-base_fp16.safetensors"
TEXT_ENCODER = "umt5_xxl_fp8_e4m3fn_scaled.safetensors"
VAE = "wan_2.1_vae.safetensors"
MAX_SECONDS = 12.0                       # a line longer than this is no longer one shot of one person speaking

_SAYS = re.compile(r"^[^:“\"]{1,60}?\b(nói|hỏi|đáp|bảo|quát|gắt|thưa|kêu|cười|thở dài|chốt|buông|thều thào|lẩm bẩm|"
                   r"gọi|than|rít|nhắc|cắt lời|ngắt lời|tiếp|dặn|hét|cãi|van)\b[^:“\"]{0,40}:\s*", re.I)
_QUOTE = re.compile(r"[“\"]([^”\"]+)[”\"]")


def speech(narration: str) -> tuple[float, float] | None:
    """Where in the scene's narration a character speaks, as fractions of its length: the quoted words, or the words
    after "X nói:". None when the scene is narration only."""
    t = str(narration or "").strip()
    if not t:
        return None
    q = list(_QUOTE.finditer(t))
    if q:
        return q[0].start() / len(t), 1.0 if q[-1].end() >= len(t) - 2 else q[-1].end() / len(t)
    m = _SAYS.match(t)
    if m and len(t) - m.end() >= 2:
        return m.end() / len(t), 1.0
    if t.startswith(("“", '"')):
        return 0.0, 1.0
    return None


# Framings where the speaker's mouth is not seen (hands, backs, the speaker's own view) or too small to read (wide, from
# above): a speaking clip there costs ~3 GPU minutes for nothing; the scene gets a plain clip or its still instead
NO_MOUTH_SHOTS = ("hands", "group_back", "pov", "wide", "aerial", "establishing", "object")


def wanted(sc: dict) -> bool:
    """A scene for a speaking clip: a character speaks, is in the picture, and their mouth can be seen."""
    return bool(sc.get("cast")) and str(sc.get("shot") or "") not in NO_MOUTH_SHOTS and speech(sc.get("narration", "")) is not None


def _seconds(wav: Path) -> float:
    with wave.open(str(wav), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def _heard(audio: Path, span: tuple[float, float], out: Path) -> float:
    """The scene's voice as the model hears it: 16 kHz mono, silent outside the character's words. Its length."""
    try:
        dur = _seconds(audio)
    except (wave.Error, OSError):
        dur = float(subprocess.run([config.find_tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(audio)],
                                   capture_output=True, text=True, timeout=60).stdout.strip() or 0)
    if dur <= 0:
        raise ImageError("Không đọc được độ dài giọng của cảnh.")
    s, e = max(0.0, span[0] * dur - 0.12), min(dur, span[1] * dur + 0.15)
    vol = f"volume=enable='not(between(t,{s:.3f},{e:.3f}))':volume=0"
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(audio), "-af", vol, "-ac", "1", "-ar", "16000", str(out)],
                   check=True, timeout=120)
    return dur


_CAMERA_MOVE = re.compile(r"[,;]?\s*(the\s+)?camera\s+(is\s+)?(slowly\s+)?(push(es|ing)?|zoom(s|ing)?|mov(es|ing)|dolly(ing)?|track(s|ing)?)"
                          r"(\s+(slowly|gently))?(\s+(in|forward|closer|toward[^,.;]*))?|[,;]?\s*slow(ly)?\s+push(ing)?\s+in", re.I)


def steady_camera(motion: str) -> str:
    """A lip-sync clip's words with any camera move made 'the camera steady': InfiniteTalk turns 'the camera slowly
    pushing in' into a sudden jump to a close-up halfway through (Tập 4 scenes 2, 32, 37, 86, 171; none of the 16
    clips with a steady camera jumped)."""
    if not motion or not _CAMERA_MOVE.search(motion):
        return motion
    out = _CAMERA_MOVE.sub("", motion).rstrip(" ,;.")
    return (out + ", the camera steady.") if out else "The camera steady."


def masks(people: list[dict] | None, speaker: str, width: int, height: int, folder: Path) -> tuple[Path, Path] | None:
    """Where the speaker is and where everyone else whose face shows is, as two mask pictures (white = there), from
    the director's blocking. In single-speaker mode InfiniteTalk moves every mouth it sees: Huệ spoke and Bà Nhung, by
    her side, spoke with her (Tập 4 scene 13). None when nobody else's face shows or the speaker is not blocked."""
    from PIL import Image, ImageDraw

    from .. import layout

    figs = layout.people(people)
    me = [f for f in figs if f["who"] == speaker]
    rest = [f for f in figs if f["who"] != speaker and f["facing"] != "back"]
    if not me or not rest:
        return None
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for name, group in (("speaker", me[:1]), ("others", rest)):
        m = Image.new("L", (width, height), 0)
        d = ImageDraw.Draw(m)
        for f in group:
            d.rectangle(layout.box(f, width, height, 0.1), fill=255)
        if name == "others":   # the speaker's own box wins where they overlap
            d.rectangle(layout.box(me[0], width, height, 0.1), fill=0)
        p = folder / f"{name}_mask.png"
        m.convert("RGB").save(p)
        out.append(p)
    return out[0], out[1]


def _silence(out: Path, seconds: float = 0.4) -> Path:
    """A short silence: the voice of the ones who do not speak (their mouths given nothing to say)."""
    subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
                    "-t", f"{seconds:.2f}", str(out)], check=True, timeout=60)
    return out


def workflow(image_name: str, audio_name: str, prompt: str, width: int, height: int, seconds: float, seed: int | None = None,
             two: tuple[str, str, str] | None = None) -> dict:
    """The API graph: loaders, the voice encoded once, then one InfiniteTalk window per 72 frames after the first 81,
    each fed every frame made so far (the node reads its place in the audio from how many there are). With `two` (the
    speaker's mask, the others' mask, a silence: uploaded names) the node runs in two-speaker mode: the voice moves
    only the speaker's mouth, the silence holds everyone else's (ComfyUI: mask_1 goes with audio 1, mask_2 with 2)."""
    frames = int(math.ceil(seconds * FPS)) + 1
    windows = 1 + max(0, math.ceil((frames - WINDOW) / (WINDOW - MOTION)))
    seed = seed if seed is not None else random.randint(1, 2**31 - 1)
    wf: dict = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": MODEL, "weight_dtype": "default"}},
        "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": LORA, "strength_model": 1.0}},
        "3": {"class_type": "ModelPatchLoader", "inputs": {"name": PATCH}},
        "4": {"class_type": "CLIPLoader", "inputs": {"clip_name": TEXT_ENCODER, "type": "wan", "device": "default"}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
        "6": {"class_type": "AudioEncoderLoader", "inputs": {"audio_encoder_name": AUDIO_ENCODER}},
        "7": {"class_type": "LoadAudio", "inputs": {"audio": audio_name}},
        "8": {"class_type": "AudioEncoderEncode", "inputs": {"audio_encoder": ["6", 0], "audio": ["7", 0]}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 0], "text": prompt}},
        "10": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["9", 0]}},
        "11": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "12": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
    }
    if two:
        wf["3"]["inputs"]["name"] = PATCH_MULTI
        wf["13"] = {"class_type": "LoadAudio", "inputs": {"audio": two[2]}}
        wf["14"] = {"class_type": "AudioEncoderEncode", "inputs": {"audio_encoder": ["6", 0], "audio": ["13", 0]}}
        for k, name in (("15", two[0]), ("17", two[1])):
            wf[k] = {"class_type": "LoadImage", "inputs": {"image": name}}
            wf[str(int(k) + 1)] = {"class_type": "ImageToMask", "inputs": {"image": [k, 0], "channel": "red"}}
    acc = None
    for k in range(windows):
        b = 100 + 10 * k
        a, sch, gd, nz, smp, dec = (str(b + j) for j in range(6))
        talk = {"mode": "single_speaker", "model": ["2", 0], "model_patch": ["3", 0], "positive": ["9", 0], "negative": ["10", 0],
                "vae": ["5", 0], "width": width, "height": height, "length": WINDOW, "start_image": ["11", 0],
                "audio_encoder_output_1": ["8", 0], "motion_frame_count": MOTION, "audio_scale": 1.0}
        if two:   # a DynamicCombo: its option's own inputs are named "<combo>.<input>" in the API prompt
            talk.update({"mode": "two_speakers", "mode.audio_encoder_output_2": ["14", 0], "mode.mask_1": ["16", 0], "mode.mask_2": ["18", 0]})
        if acc:
            talk["previous_frames"] = acc
        wf[a] = {"class_type": "WanInfiniteTalkToVideo", "inputs": talk}
        wf[sch] = {"class_type": "BasicScheduler", "inputs": {"model": [a, 0], "scheduler": "normal", "steps": 6, "denoise": 1.0}}
        wf[gd] = {"class_type": "CFGGuider", "inputs": {"model": [a, 0], "positive": [a, 1], "negative": [a, 2], "cfg": 1.0}}
        wf[nz] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed + k}}
        wf[smp] = {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": [nz, 0], "guider": [gd, 0], "sampler": ["12", 0], "sigmas": [sch, 0], "latent_image": [a, 3]}}
        wf[dec] = {"class_type": "VAEDecode", "inputs": {"samples": [smp, 0], "vae": ["5", 0]}}
        if acc is None:
            acc = [dec, 0]
        else:   # the new window without the frames it took over, after everything before it
            cut, join = str(b + 6), str(b + 7)
            wf[cut] = {"class_type": "ImageFromBatch", "inputs": {"image": [dec, 0], "batch_index": [a, 4], "length": 4096}}
            wf[join] = {"class_type": "ImageBatch", "inputs": {"image1": acc, "image2": [cut, 0]}}
            acc = [join, 0]
    wf["900"] = {"class_type": "CreateVideo", "inputs": {"images": acc, "fps": float(FPS)}}
    wf["901"] = {"class_type": "SaveVideo", "inputs": {"video": ["900", 0], "filename_prefix": "video/vf_talk", "format": "auto", "codec": "auto"}}
    return wf


def make(image: Path, audio: Path, narration: str, fmt: str, out: Path, motion: str = "", seed: int | None = None,
         people: list[dict] | None = None, speaker: str = "") -> None:
    """The speaking clip of one scene, written to `out` (mp4, 25 fps, as long as the scene's voice). With the scene's
    blocking (`people`) and who speaks, only the speaker's mouth moves when others' faces show (masks)."""
    span = speech(narration)
    if span is None:
        raise ImageError("Cảnh này không có lời nhân vật để nhép miệng.")
    heard = out.with_suffix(".talk.wav")
    try:
        dur = _heard(audio, span, heard)
        if dur > MAX_SECONDS:
            raise ImageError(f"Lời thoại dài {dur:.0f} giây: quá dài cho một cảnh nhép miệng.")
        base = _base()
        stem = f"vf_{image.parent.parent.name}_{image.stem}"
        try:
            up_i = http.upload_file(base + "/upload/image", "image", stem + ".png", image.read_bytes(), {"overwrite": "true"})
            up_a = http.upload_file(base + "/upload/image", "image", stem + "_talk.wav", heard.read_bytes(), {"overwrite": "true"})
        except http.HttpError as e:
            raise ImageError(f"Không gửi được ảnh/giọng sang ComfyUI: {e}") from e
        w, h = clip_size(fmt, most=480)   # InfiniteTalk is Wan 2.1 480p: the channel's 720p clip tier is for Wan 2.2 motion clips
        from .images import positive

        # The body acts the line, not only the mouth: "small head movements, everything else exactly as in the first
        # frame" gave clips that stood still apart from the lips (owner, Tập 4, 2026-12-07); InfiniteTalk animates the
        # whole body with the voice when the words ask for it (Wan guides: name the movement, its speed and direction)
        motion = steady_camera(motion)
        prompt = ((positive(motion).rstrip(". ") + ". ") if motion else "") + ("The person speaks with their whole body, as an actor says this "
                  "line: the mouth moving clearly with the words, the head and shoulders moving with the feeling of each phrase, a "
                  "lean, or a hand gesture when the hands are in the picture, where the words push, the eyes towards the one they talk to, blinking; the face, hair, "
                  "clothes and drawing style stay as in the picture; anyone else in it listens with the mouth closed, breathing "
                  "and blinking; leaves, smoke or cloth stir a little; the camera holds still, the framing exactly as in the "
                  "picture from the first frame to the last; 2D hand-drawn animation.")
        two = None
        mk = masks(people, speaker, w, h, config.DATA / "tmp" / "talk_masks" / stem) if people and speaker else None
        if mk:
            try:
                quiet = _silence(out.with_suffix(".quiet.wav"))
                names = [http.upload_file(base + "/upload/image", "image", f"{stem}_{p.name}", p.read_bytes(), {"overwrite": "true"}).get("name", f"{stem}_{p.name}")
                         for p in (*mk, quiet)]
                two = (names[0], names[1], names[2])
            except (http.HttpError, OSError, subprocess.SubprocessError):
                two = None
        wf = workflow(up_i.get("name", stem + ".png"), up_a.get("name", stem + "_talk.wav"), prompt, w, h, dur, seed, two)
        try:
            out.write_bytes(comfy_run(wf, "images", timeout=3600))
        except ImageError:
            if not two:
                raise
            # the two-speaker graph not taken (an older ComfyUI): the clip as before, every mouth moving
            out.write_bytes(comfy_run(workflow(up_i.get("name", stem + ".png"), up_a.get("name", stem + "_talk.wav"), prompt, w, h, dur, seed), "images", timeout=3600))
    finally:
        heard.unlink(missing_ok=True)
        out.with_suffix(".quiet.wav").unlink(missing_ok=True)
