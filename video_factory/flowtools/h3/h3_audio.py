import os
"""MiniMax H3 image-to-video on the 4090 with a given soundtrack anchored at frame 0 (MiniMaxH3AddGuide audio):
the picture is made to that audio (lip sync to an existing line).
    h3_audio.py <first frame png> <prompt txt> <audio wav> <seconds> <out mp4> [WxH] [steps] [seed]"""
import json, re, sys, time, uuid, urllib.request, urllib.parse
from pathlib import Path
C = os.environ.get("VF_COMFY") or "http://100.98.156.11:8188"
if os.environ.get("VF_COMFY_TOKEN"):   # the rented box: its ComfyUI behind the box's bearer token
    _op = urllib.request.build_opener(); _op.addheaders = [("Authorization", "Bearer " + os.environ["VF_COMFY_TOKEN"]), ("User-Agent", "vf-1660")]
    urllib.request.install_opener(_op)
BOX = bool(os.environ.get("VF_COMFY_TOKEN"))   # the box has the bf16 model, the int8 text encoder and the fp16 video VAE
img, pf, au, secs, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), float(sys.argv[4]), Path(sys.argv[5])
w, h = (int(x) for x in (sys.argv[6] if len(sys.argv) > 6 else "1344x768").split("x"))
steps = int(sys.argv[7]) if len(sys.argv) > 7 else 8
seed = int(sys.argv[8]) if len(sys.argv) > 8 else 1
body = " ".join(l.strip() for l in pf.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#"))
body = re.sub(r"@\w+ is (\w[\w ]*)", r"\1", body)
body = " ".join(re.sub(r"@\w+", "the place picture", body).split())
n = max(5, round(secs * 24)); n += (5 - n % 17) % 17
def upload(p):
    bnd = uuid.uuid4().hex
    data = (f"--{bnd}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{p.name}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode() + p.read_bytes() + f"\r\n--{bnd}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{bnd}--\r\n".encode()
    return json.loads(urllib.request.urlopen(urllib.request.Request(C + "/upload/image", data=data, headers={"Content-Type": f"multipart/form-data; boundary={bnd}"}), timeout=120).read())["name"]
iname, aname = upload(img), upload(au)
g = {
 "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "minimax_h3_fl2va_pruned_bf16.safetensors" if BOX else "minimax_h3_fl2va_pruned_int8_convrot.safetensors", "weight_dtype": "default"}},
 "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": ("minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors" if steps <= 4 else "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors"), "strength_model": 1.0}},
 "3": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_32b_minimax_h3_int8_convrot.safetensors" if BOX else "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "type": "minimax", "device": "default"}},
 "4": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_video_vae_fp16.safetensors" if BOX else "minimax_h3_video_vae_int8_convrot.safetensors"}},
 "5": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}},
 "6": {"class_type": "LoadImage", "inputs": {"image": iname}},
 "7": {"class_type": "MiniMaxH3ImageToVideo", "inputs": {"clip": ["3", 0], "vae": ["4", 0], "prompt": body, "width": w, "height": h, "length": n, "first_frame": ["6", 0]}},
 "22": {"class_type": "RepeatImageBatch", "inputs": {"image": ["6", 0], "amount": 5}},
 "20": {"class_type": "LoadAudio", "inputs": {"audio": aname}},
 "21": {"class_type": "MiniMaxH3AddGuide", "inputs": {"positive": ["7", 0], "latent": ["7", 1], "frame_idx": 0, "vae": ["4", 0], "image": ["22", 0], "audio_vae": ["5", 0], "audio": ["20", 0]}},
 "8": {"class_type": "BasicGuider", "inputs": {"model": ["2", 0], "conditioning": ["21", 0]}},
 "9": {"class_type": "BasicScheduler", "inputs": {"model": ["2", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}},
 "10": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
 "11": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
 "12": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["11", 0], "guider": ["8", 0], "sampler": ["10", 0], "sigmas": ["9", 0], "latent_image": ["7", 1]}},
 "13": {"class_type": "VAEDecode", "inputs": {"samples": ["12", 0], "vae": ["4", 0]}},
 "14": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["12", 0], "vae": ["5", 0]}},
 "15": {"class_type": "CreateVideo", "inputs": {"images": ["13", 0], "fps": 24.0, "audio": ["14", 0]}},
 "16": {"class_type": "SaveVideo", "inputs": {"video": ["15", 0], "filename_prefix": "video/h3_audio", "format": "auto", "codec": "auto"}},
}
if steps > 8:   # full model, no turbo LoRA (ComfyUI's own H3 i2v template: 20 steps, BasicGuider, LoRA switched off)
    del g["2"]
    g["8"]["inputs"]["model"] = ["1", 0]; g["9"]["inputs"]["model"] = ["1", 0]
t0 = time.time()
if os.environ.get("RESUME_PID"):   # a job already queued by an earlier run that lost its connection
    pid = os.environ["RESUME_PID"]; r = None
else:
  r = urllib.request.Request(C + "/prompt", data=json.dumps({"prompt": g, "client_id": "vf-1660"}).encode(), headers={"Content-Type": "application/json"})
  try:
      pid = json.loads(urllib.request.urlopen(r, timeout=60).read())["prompt_id"]
  except urllib.error.HTTPError as e:
      print("REFUSED", e.read().decode()[:2000]); sys.exit(1)
print("queued", pid, f"{w}x{h}", n, "frames", steps, "steps", flush=True)
while True:
    time.sleep(15)
    try:
        hist = json.loads(urllib.request.urlopen(f"{C}/history/{pid}", timeout=60).read())
    except Exception as e:   # a dropped tailnet call: the job keeps running on the 4090, ask again
        print("poll retry", type(e).__name__, flush=True); continue
    if pid not in hist:
        continue
    st = hist[pid].get("status", {})
    msgs = [m for m in st.get("messages", []) if m[0] == "execution_error"]
    if msgs:
        print("ERROR", json.dumps(msgs)[:2000]); sys.exit(1)
    for o in hist[pid].get("outputs", {}).values():
        for k in ("images", "gifs", "videos"):
            for f in o.get(k, []):
                q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": f.get("type", "output")})
                out.write_bytes(urllib.request.urlopen(f"{C}/view?{q}", timeout=300).read())
                print("DONE", out, round(time.time() - t0), "s", flush=True); sys.exit(0)
    if st.get("completed"):
        print("NO OUTPUT"); sys.exit(1)
