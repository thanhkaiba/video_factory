"""The cut-out shots of app/cutout_scene.py, in Blender: the place's 3D blockout (blockout_bpy.py) with every surface a
holdout - the plate is laid behind afterwards, and a counter of the 3D hides whoever stands behind it - and each person
their own drawn sheet view (the side the camera sees) cut out, on a plane where they stand, turned to the camera, with
a three-bone puppet (hips, chest, head) that breathes, sways and nods. The one who speaks keeps their head still: their
talking face (LivePortrait) is laid on it afterwards. Writes <out>/NNN.png (transparent) and <out>_heads.json.
Run: blender -b --factory-startup --python cutout_bpy.py -- spec.json"""
import json
import math
import os
import shutil
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

SPEC = sys.argv[sys.argv.index("--") + 1]
spec = json.load(open(SPEC, encoding="utf-8"))
B = {}
exec(compile(open(spec["blockout_bpy"], encoding="utf-8").read().rsplit("\nmain()", 1)[0], "blockout_bpy", "exec"), B)

PLANT = {}   # app/plant.py: no one inside a drawn thing (beside blockout_bpy.py)
exec(compile(open(os.path.join(os.path.dirname(spec["blockout_bpy"]), "plant.py"), encoding="utf-8").read(), "plant", "exec"), PLANT)

VIEW_OF = {"front": "body", "back": "back", "left": "left", "right": "right"}


def holdout():
    m = bpy.data.materials.get("holdout") or bpy.data.materials.new("holdout")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    nt.links.new(nt.nodes.new("ShaderNodeHoldout").outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    return m


def plate_rays(j):
    """The plate camera's place and a ray for every point of the depth sheet (the plate drawn from the angle's camera:
    1.5 m up, level, its lens floorplan.HFOV wide)."""
    pc = j["plate_cam"]
    o = Vector((float(pc["x"]), float(pc["y"]), 1.5))
    a = math.atan2(float(pc["to_y"]) - float(pc["y"]), float(pc["to_x"]) - float(pc["x"]))
    f, r, up = Vector((math.cos(a), math.sin(a), 0)), Vector((math.sin(a), -math.cos(a), 0)), Vector((0, 0, 1))
    pw, ph = j["plate_size"]
    th = math.tan(math.radians(j.get("plate_hfov") or 62.0) / 2)
    tv = th * ph / pw
    return o, lambda u, v: (f + (2 * u - 1) * th * r + (1 - 2 * v) * tv * up).normalized()


def plate_sheet(j):
    """What the plate shows in front, as a holdout sheet: the plate's depth (Depth Anything, relative) fitted to the
    distances the 3D gives along the same rays (1/distance = (disparity - b) / a, the worst points left out twice),
    a vertex of the sheet on every ray at its distance. Torn where the depth jumps (an edge: nothing between) and left
    out on the ground (the floor hides nobody's feet). The drawn counter and the telephone on it then hide whoever
    stands behind them, as drawn. Returns how many points fitted (0: none built)."""
    import numpy as np

    D = np.load(j["plate_disp"])
    gh, gw = D.shape
    o, ray = plate_rays(j)
    dg = bpy.context.evaluated_depsgraph_get()
    sc = bpy.context.scene
    xs, ys = [], []
    for v in range(2, gh, 4):
        for u in range(2, gw, 4):
            hit, loc, *_ = sc.ray_cast(dg, o, ray((u + .5) / gw, (v + .5) / gh), distance=300)
            if hit:
                xs.append(float(D[v, u]))
                ys.append(1.0 / max(.3, (loc - o).length))
    if len(xs) < 50:
        return 0
    X, Y = np.array(xs), np.array(ys)
    keep = np.ones(len(X), bool)
    for _ in range(3):
        a, b = np.polyfit(Y[keep], X[keep], 1)   # disparity = a / distance + b
        err = np.abs(X - (a * Y + b))
        keep = err <= np.quantile(err, .7)
    if a <= 0:
        return 0
    inv = np.clip((D - b) / a, 1 / 300, 1 / .3)
    dist = 1.0 / inv
    verts, idx = [], -np.ones((gh, gw), int)
    for v in range(gh):
        for u in range(gw):
            d = float(dist[v, u])
            p = o + ray((u + .5) / gw, (v + .5) / gh) * (d + .15 + .03 * d)   # (a little behind what is drawn)
            if p.z < .06:
                continue   # the ground
            idx[v, u] = len(verts)
            verts.append(p)
    faces = []
    for v in range(gh - 1):
        for u in range(gw - 1):
            q = (idx[v, u], idx[v, u + 1], idx[v + 1, u + 1], idx[v + 1, u])
            if min(q) < 0:
                continue
            ds = [dist[v, u], dist[v, u + 1], dist[v + 1, u + 1], dist[v + 1, u]]
            if max(ds) / min(ds) > 1.12:
                continue   # an edge: the near thing and the far one are not joined
            faces.append(q)
    me = bpy.data.meshes.new("plate_sheet")
    me.from_pydata([tuple(p) for p in verts], [], faces)
    ob = bpy.data.objects.new("plate_sheet", me)
    bpy.context.collection.objects.link(ob)
    print("SHEET", j["out"], len(xs), int(keep.sum()), round(float(a), 3), round(float(b), 3), len(faces), flush=True)
    j["_plate_dist"] = dist.tolist()   # what the plate draws along each ray (plant: feet on its floor)
    return int(keep.sum())


def side_seen(p, cam):
    """Which of the person's sheet views faces the camera: front, back, or the profile turned left or right."""
    fx, fy = float(p.get("gx") or 0.0), float(p.get("gy") or 0.0)
    n = math.hypot(fx, fy)
    if n < 1e-6:
        return "front"
    fx, fy = fx / n, fy / n
    cx, cy = cam.location.x - p["x"], cam.location.y - p["y"]
    m = math.hypot(cx, cy) or 1
    dot = (fx * cx + fy * cy) / m
    if dot > .45:
        return "front"
    if dot < -.45:
        return "back"
    return "left" if fx * cy - fy * cx > 0 else "right"


def cut_person(p, cam, n):
    """The person's drawn view on a plane where they stand, turned to the camera, with its puppet; None without a sheet."""
    p["_seen"] = side_seen(p, cam)
    view = VIEW_OF[p["_seen"]]
    path = (p.get("cuts") or {}).get(view) or (p.get("cuts") or {}).get("body")
    if p["_seen"] == "front" and p.get("pose_cut") and os.path.exists(p["pose_cut"]):
        path = p["pose_cut"]   # the director's pose for this scene, drawn from the front (poses.py)
    if not path or not os.path.exists(path):
        return None
    seq = p.get("tex_frames") if p["_seen"] == "front" else None
    if seq:   # a speaker's drawn mouths (facekit.py): one picture a frame, as an image sequence
        d = p["_seq_dir"]
        os.makedirs(d, exist_ok=True)
        for k, src in enumerate(seq):
            dst = os.path.join(d, f"{k + 1:04d}.png")
            if os.path.exists(dst):
                os.remove(dst)
            try:
                os.link(src, dst)
            except OSError:
                shutil.copyfile(src, dst)
        path = os.path.join(d, "0001.png")
    img = bpy.data.images.load(path)
    w, h = img.size   # (read before it is a sequence: a sequence not shown yet has no size - 0 x 0)
    if seq:
        img.source = "SEQUENCE"
    H = float(p.get("height") or 1.6) * (.72 if p.get("pose") == "sit" else 1.0)
    Wd = H * w / h
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=24, y_subdivisions=48, size=1)
    pl = bpy.context.active_object
    pl.name = f"cut{n}"
    pl.scale = (Wd, H, 1)
    bpy.ops.object.transform_apply(scale=True)
    for v in pl.data.vertices:
        v.co.y += H / 2
    pl.rotation_euler = (math.pi / 2, 0, 0)
    bpy.ops.object.transform_apply(rotation=True)
    m = bpy.data.materials.new(f"cutm{n}")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    tx = nt.nodes.new("ShaderNodeTexImage")
    tx.image = img
    if seq:   # frame f+1 of the scene shows picture f+1
        tx.image_user.frame_duration = len(seq)
        tx.image_user.frame_start = 1
        tx.image_user.frame_offset = 0
        tx.image_user.use_auto_refresh = True
    em = nt.nodes.new("ShaderNodeEmission")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tx.outputs[0], em.inputs[0])
    nt.links.new(tx.outputs[1], mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], o.inputs[0])
    pl.data.materials.append(m)
    lift = float(p.get("base") or 0.0) if p.get("pose") == "sit" else 0.0
    base = Vector((p["x"], p["y"], float(p.get("base_floor") or 0.0) + lift))
    d = cam.location - base
    arm = bpy.data.armatures.new(f"pup{n}")
    ao = bpy.data.objects.new(f"pup{n}", arm)
    bpy.context.collection.objects.link(ao)
    ao.location, ao.rotation_euler = base, (0, 0, math.atan2(d.y, d.x) + math.pi / 2)
    bpy.context.view_layer.objects.active = ao
    bpy.ops.object.mode_set(mode="EDIT")
    e = arm.edit_bones
    hip = e.new("hips"); hip.head, hip.tail = (0, 0, 0), (0, 0, H * .5)
    ch = e.new("chest"); ch.head, ch.tail = (0, 0, H * .5), (0, 0, H * .84); ch.parent = hip
    hd = e.new("head"); hd.head, hd.tail = (0, 0, H * .84), (0, 0, H); hd.parent = ch
    bpy.ops.object.mode_set(mode="OBJECT")
    pl.location, pl.rotation_euler = (0, 0, 0), (0, 0, 0)
    pl.parent = ao
    md = pl.modifiers.new("arm", "ARMATURE")
    md.object = ao
    for bn, lo_, hi_ in (("hips", -1, .45), ("chest", .45, .82), ("head", .82, 2)):
        g = pl.vertex_groups.new(name=bn)
        for v in pl.data.vertices:
            t = v.co.z / H
            wgt = max(0.0, min(1.0, (min(t - lo_, hi_ - t) + .06) / .12))
            if wgt > 0:
                g.add([v.index], wgt, "REPLACE")
    return ao


def cut_prop(pr, cam, n):
    """A thing the story shows (poses.py: the incense stick on the counter), its cut-out on a plane standing where it
    is, its real height, turned to the camera."""
    if not os.path.exists(pr.get("cut") or ""):
        return None
    img = bpy.data.images.load(pr["cut"])
    w, h = img.size
    H = float(pr["height"])
    bpy.ops.mesh.primitive_plane_add(size=1)
    pl = bpy.context.active_object
    pl.name = f"prop{n}"
    pl.scale = (H * w / h, H, 1)
    bpy.ops.object.transform_apply(scale=True)
    for v in pl.data.vertices:
        v.co.y += H / 2
    pl.rotation_euler = (math.pi / 2, 0, 0)
    bpy.ops.object.transform_apply(rotation=True)
    base = Vector((pr["x"], pr["y"], pr["z"]))
    d = cam.location - base
    pl.location, pl.rotation_euler = base, (0, 0, math.atan2(d.y, d.x) + math.pi / 2)
    m = bpy.data.materials.new(f"propm{n}")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    tx = nt.nodes.new("ShaderNodeTexImage")
    tx.image = img
    em = nt.nodes.new("ShaderNodeEmission")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tx.outputs[0], em.inputs[0])
    nt.links.new(tx.outputs[1], mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], o.inputs[0])
    pl.data.materials.append(m)
    print("PROP", pr.get("what"), round(pr["x"], 2), round(pr["y"], 2), round(pr["z"], 2), flush=True)
    return pl


def puppet_frame(ao, f, seed, fps=16.0):
    """Standing alive, each on their own rhythm: the weight shifting from foot to foot (a lean from the feet, the chest
    leaning back against it), breathing, the head tilting and now and then a nod. The person is a flat cut-out facing
    the camera: only a turn in its own plane shows (about the bones' Z here, the line of sight). The owner, 2026-12-10,
    on three people in a wide shot: "đứng như tượng" - the sway and the breathing were turns towards the camera and
    about the body's own axis, 1-1.5 degrees: nothing to be seen."""
    t = f / fps
    P = ao.pose.bones
    for bn in ("hips", "chest", "head"):
        P[bn].rotation_mode = "XYZ"
    rate = .5 + .12 * (int(seed * 7) % 4)
    shift = math.sin(t * rate + seed)
    shift = math.copysign(abs(shift) ** .6, shift)   # stays on a foot, moves across, stays on the other
    P["hips"].rotation_euler = (0, 0, math.radians(2.2 * shift))
    P["chest"].rotation_euler = (math.radians(1.5 * math.sin(t * 1.3 + seed)), 0,
                                 math.radians(-1.6 * shift + 1.2 * math.sin(t * .8 + 2 * seed)))
    breath = math.sin(t * 2.1 + seed)
    P["chest"].scale = (1 + .012 * breath, 1 + .01 * breath, 1)   # (a bone's Y is its length: the shoulders rise)
    nod = 7 * max(0.0, math.sin(t * 1.05 + 3 * seed)) ** 8
    P["head"].rotation_euler = (math.radians(nod), 0, math.radians(4.0 * math.sin(t * .45 + 3 * seed) - 1.2 * shift))


def run(j):
    B["clear"]()
    for a in list(bpy.data.armatures):
        bpy.data.armatures.remove(a)
    s = j["size"]
    far = s + 60 if not j["indoor"] else s
    B["box"](s / 2, s / 2, -.02, far, far, .02, B["COLORS"][j.get("ground", "earth")], "ground")
    for n, m in enumerate(j["landmarks"]):
        B["landmark"](m, n)
    B["camera"](j["camera"], j["width"], j["height"])
    sc = bpy.context.scene
    cam = sc.camera
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = j["width"], j["height"], 100
    bpy.context.view_layer.update()
    boxes = [o for o in bpy.data.objects if o.type == "MESH"]
    if j.get("plate_disp") and j.get("plate_cam") and plate_sheet(j):
        # what hides the people is what the plate draws: the 3D's boxes only fitted its depth (the ground stays, under feet)
        for o in boxes:
            if o.name != "ground":
                o.hide_render = True
        # and no one stands inside a thing the plate draws (scene 11: Cường through the drawn counter)
        view = PLANT["PlateView"](j["plate_cam"], j["plate_size"], j.get("plate_hfov") or 62.0, j.pop("_plate_dist"))
        for p in j["people"]:
            if p.get("ots"):
                continue   # the shoulder the camera looks over stands where the shot frames it (cutout_scene.shoulder_at)
            to = PLANT["place"](view, p, j["people"], j["plate_cam"], j["landmarks"])
            if to:
                print("PLANT", j["out"], p["who"], round(float(p["x"]), 2), round(float(p["y"]), 2), "->", to[0], to[1], flush=True)
                p["x"], p["y"] = to
    ho = holdout()
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.materials.clear()
            o.data.materials.append(ho)
    pups = []
    for k, p in enumerate(j["people"]):
        p["_seq_dir"] = j["out"] + f"_tex{k}"
        ao = cut_person(p, cam, k)
        if ao:
            pups.append((p, ao, k * 1.7))
        else:
            print("CUT_NONE", p["who"], flush=True)
    for k, pr in enumerate(j.get("props") or []):
        cut_prop(pr, cam, k)
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            sc.render.engine = eng
            break
        except TypeError:
            pass
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Standard"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    bpy.context.view_layer.update()
    heads = {}
    for p, ao, _ in pups:
        pl = ao.children[0]
        top = max(v.co.z for v in pl.data.vertices)
        uv = [world_to_camera_view(sc, cam, pl.matrix_world @ v.co) for v in pl.data.vertices if v.co.z >= top * .78]
        if uv and all(q.z > 0 for q in uv):
            heads[p["who"]] = [min(q.x for q in uv) * j["width"], min(1 - q.y for q in uv) * j["height"],
                               max(q.x for q in uv) * j["width"], max(1 - q.y for q in uv) * j["height"]]
    json.dump(heads, open(j["out"] + "_heads.json", "w", encoding="utf-8"), ensure_ascii=False)
    # the faces that act (LivePortrait, laid on this clip's first frame afterwards): their heads stay where frame 0 has
    # them, as the speaker's; the others breathe and sway. One is a face seen from the front (a back or a profile gives
    # LivePortrait nothing to move), big enough, across the picture and with its top two thirds in it (a close-up's
    # box runs down past the chin, out of the frame: Bà Sửu's, Tập 5 demo scenes 15 and 19)
    fm = float(j.get("face_min") or 1e9)
    seen = {p["who"]: p.get("_seen") for p, _, _ in pups}
    # (a speaker with drawn mouths moves as everyone does: the mouth is in their picture - facekit.py)
    mouthed = {p["who"] for p, _, _ in pups if p.get("tex_frames") and p.get("_seen") == "front"}
    acts = sorted(w for w, b in heads.items() if seen.get(w) == "front" and b[2] - b[0] >= fm and b[0] >= 0 and b[1] >= 0
                  and b[2] <= j["width"] and b[1] + (b[3] - b[1]) * .67 <= j["height"] and w not in mouthed)
    json.dump(acts, open(j["out"] + "_faces.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(sorted(mouthed), open(j["out"] + "_mouthed.json", "w", encoding="utf-8"), ensure_ascii=False)
    talk = (set(j.get("talk") or []) - mouthed) | set(acts)
    os.makedirs(j["out"], exist_ok=True)
    fps = float(j.get("fps") or 16)
    for f in range(int(j.get("frames") or 49)):
        sc.frame_set(f + 1)
        for p, ao, seed in pups:
            if p["who"] not in talk:
                puppet_frame(ao, f, seed, fps)
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(j["out"], f"{f:03d}.png")
        bpy.ops.render.render(write_still=True)
    print("CUT_OK", j["out"], flush=True)


bpy.context.scene.world = bpy.context.scene.world or bpy.data.worlds.new("w")
for job in spec["jobs"]:
    try:
        run(job)
    except Exception as e:  # noqa: BLE001
        import traceback

        traceback.print_exc()
        print("CUT_FAIL", job["out"], repr(e)[:300], flush=True)
