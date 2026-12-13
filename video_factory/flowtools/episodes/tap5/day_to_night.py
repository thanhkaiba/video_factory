import sys, glob, os
import numpy as np
from PIL import Image, ImageFilter
from rembg import new_session, remove
sess = new_session("u2net_human_seg")
files = sorted(glob.glob("f/*.png"))
only = sys.argv[1:]  # optional frame list for a trial
for i, f in enumerate(files):
    if only and os.path.basename(f) not in only:
        continue
    im = Image.open(f).convert("RGB")
    m = remove(im, session=sess, only_mask=True).filter(ImageFilter.GaussianBlur(3))
    a = np.asarray(im).astype(np.float32) / 255
    k = np.clip((np.asarray(m).astype(np.float32) / 255 - 0.35) / 0.5, 0, 1)[..., None]
    H = a.shape[0]
    # background: day for night - dark, blue, less colour, darker toward the sky
    g = a.mean(axis=2, keepdims=True)
    bg = 0.45 * a + 0.55 * g
    bg = bg ** 1.6 * np.array([0.42, 0.52, 0.78])
    ramp = (0.55 + 0.45 * np.clip(np.arange(H) / (H * 0.65), 0, 1) ** 1.3)[:, None, None]
    bg = bg * ramp
    # the man: lit by the kerosene lamp at the right - warm, a little darker, darker on the left side
    W = a.shape[1]
    side = (0.86 + 0.14 * np.arange(W) / W)[None, :, None]
    fg = (a ** 1.05) * np.array([1.0, 0.93, 0.8]) * side
    out = fg * k + bg * (1 - k)
    Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).save("o/" + os.path.basename(f))
    print(i, end=" ", flush=True)
