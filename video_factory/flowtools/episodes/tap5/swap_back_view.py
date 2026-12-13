import glob, os, sys, numpy as np
from PIL import Image, ImageDraw, ImageFilter
sheet = Image.open("D:/VideoFactory/data/cast/1/cuong_ao_may_o_back.jpg").convert("RGB")
# cut the sheet out of its flat grey background
bg = sheet.copy(); ImageDraw.floodfill(bg, (2, 2), (255, 0, 255), thresh=22); ImageDraw.floodfill(bg, (sheet.width - 3, 2), (255, 0, 255), thresh=22)
al = (np.asarray(bg) != [255, 0, 255]).any(2)
alpha = Image.fromarray((al * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1))
sh = np.asarray(sheet).astype(np.float32)
# sheet hair box
hl = sh.mean(2); sx = (hl > 120) & (np.abs(sh[..., 0] - sh[..., 2]) < 20); sx &= al; sx[200:] = False; sx[:, :300] = False; sx[:, 540:] = False
ys, xs = np.nonzero(sx); SH = (xs.min(), ys.min(), xs.max()); print("sheet hair", SH)
files = sorted(glob.glob("f/*.png"))
boxes = []
for f in files:
    a = np.asarray(Image.open(f).convert("RGB")).astype(np.float32); l = a.mean(2)
    m = l > 70; m[260:] = False; m[:, :860] = False
    ys, xs = np.nonzero(m)
    boxes.append((np.percentile(xs, 2), np.percentile(ys, 1), np.percentile(xs, 98)))
B = np.array(boxes)
k = 9; Bs = np.array([B[max(0, i - k):i + k + 1].mean(0) for i in range(len(B))])
os.makedirs("o", exist_ok=True)
# grade: night, lamp from the left
def grade(img, W):
    x = np.linspace(1.0, 0.55, W)[None, :, None]
    return img * np.array([0.52, 0.5, 0.5]) * x
for i, f in enumerate(files):
    if [x for x in sys.argv[1:] if not x.startswith('--')] and os.path.basename(f) not in [x for x in sys.argv[1:] if not x.startswith('--')]:
        continue
    fr = Image.open(f).convert("RGB"); a = np.asarray(fr).astype(np.float32)
    x0, y0, x1 = Bs[i]
    s = (x1 - x0) / (SH[2] - SH[0]) * 1.2
    W, H = int(sheet.width * s), int(sheet.height * s)
    sp = np.asarray(sheet.resize((W, H), Image.LANCZOS)).astype(np.float32); ap = np.asarray(alpha.resize((W, H), Image.LANCZOS)).astype(np.float32) / 255
    sp = grade(sp, W)
    ox, oy = int(x0 - SH[0] * s - 0.06 * (x1 - x0)), int(y0 - SH[1] * s - 0.05 * (x1 - x0))
    # old figure: bright in the right part, removed with dark wall colour first
    l = a.mean(2); old = (l > 55); old[:, :840] = False
    om = np.asarray(Image.fromarray((old * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(2))).astype(np.float32)[..., None] / 255
    dark = np.array([30, 28, 27], np.float32)
    if "--clear" in sys.argv: a = a * (1 - om) + dark * om
    # paste
    X0, Y0 = max(ox, 0), max(oy, 0); X1, Y1 = min(ox + W, a.shape[1]), min(oy + H, a.shape[0])
    p = sp[Y0 - oy:Y1 - oy, X0 - ox:X1 - ox]; q = ap[Y0 - oy:Y1 - oy, X0 - ox:X1 - ox][..., None]
    a[Y0:Y1, X0:X1] = a[Y0:Y1, X0:X1] * (1 - q) + p * q
    Image.fromarray(a.clip(0, 255).astype(np.uint8)).save("o/" + os.path.basename(f))
