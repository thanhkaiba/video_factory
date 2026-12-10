"""The cut-out shots of app/cutout_scene.py, in Blender: the place's 3D blockout (blockout_bpy.py) with every surface a
holdout - the plate is laid behind afterwards, and a counter of the 3D hides whoever stands behind it - and each person
their own drawn sheet view (the side the camera sees) cut out, on a plane where they stand, turned to the camera, with
a three-bone puppet (hips, chest, head) that breathes, sways and nods. The one who speaks keeps their head still: their
talking face (LivePortrait) is laid on it afterwards. Writes <out>/NNN.png (transparent) and <out>_heads.json.
Run: blender -b --factory-startup --python cutout_bpy.py -- spec.json"""
import json
import math
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

SPEC = sys.argv[sys.argv.index("--") + 1]
spec = json.load(open(SPEC, encoding="utf-8"))
B = {}
exec(compile(open(spec["blockout_bpy"], encoding="utf-8").read().rsplit("\nmain()", 1)[0], "blockout_bpy", "exec"), B)

VIEW_OF = {"front": "body", "back": "back", "left": "left", "right": "right"}


def holdout():
    m = bpy.data.materials.get("holdout") or bpy.data.materials.new("holdout")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    nt.links.new(nt.nodes.new("ShaderNodeHoldout").outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])
    return m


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
    view = VIEW_OF[side_seen(p, cam)]
    path = (p.get("cuts") or {}).get(view) or (p.get("cuts") or {}).get("body")
    if not path or not os.path.exists(path):
        return None
    img = bpy.data.images.load(path)
    w, h = img.size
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


def puppet_frame(ao, f, seed):
    """Small motion: breathing, a slow sway, a nod now and then."""
    t = f / 16.0
    P = ao.pose.bones
    P["chest"].rotation_mode = P["head"].rotation_mode = "XYZ"
    P["chest"].rotation_euler = (math.radians(1.2 * math.sin(t * 1.3 + seed)), math.radians(1.5 * math.sin(t * .9 + seed)), 0)
    P["chest"].scale = (1 + .008 * math.sin(t * 2.2 + seed), 1, 1)
    nod = 7 * max(0.0, math.sin(t * 2.4 + seed)) ** 6
    P["head"].rotation_euler = (math.radians(nod), math.radians(1.5 * math.sin(t * .8 + seed)), 0)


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
    ho = holdout()
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.data.materials.clear()
            o.data.materials.append(ho)
    pups = []
    for k, p in enumerate(j["people"]):
        ao = cut_person(p, cam, k)
        if ao:
            pups.append((p, ao, k * 1.7))
        else:
            print("CUT_NONE", p["who"], flush=True)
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
    talk = set(j.get("talk") or [])
    os.makedirs(j["out"], exist_ok=True)
    for f in range(int(j.get("frames") or 49)):
        for p, ao, seed in pups:
            if p["who"] not in talk:
                puppet_frame(ao, f, seed)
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
