"""Run inside Blender (blender -b --factory-startup --python blockout_bpy.py -- spec.json): each job of the spec builds
a place from its floor plan as plain shapes, puts the people there as mannequins and renders the shot's camera.
Blender's own Python: no app imports here. The spec is written by blockout.py."""
import json
import math
import sys

import bpy

COLORS = {"roof": (.55, .33, .26), "wall": (.86, .80, .62), "straw": (.86, .72, .35), "green": (.36, .55, .26),
          "brick": (.62, .34, .27), "wood": (.45, .30, .18), "water": (.30, .45, .60), "stone": (.55, .55, .52),
          "mat": (.78, .68, .45), "earth": (.52, .42, .30), "other": (.70, .66, .58)}
PEOPLE = [(.85, .15, .15), (.15, .35, .85), (.10, .65, .30), (.85, .55, .05), (.60, .20, .70), (.05, .65, .70),
          (.80, .30, .55), (.40, .40, .40)]


def mat(rgb):
    key = "c_%d_%d_%d" % tuple(int(c * 255) for c in rgb)
    m = bpy.data.materials.get(key) or bpy.data.materials.new(key)
    m.diffuse_color = (*rgb, 1.0)
    m.use_nodes = True   # the try-out with cards renders by texture: a plain shape keeps its colour there too
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    return m


def put(obj, rgb):
    obj.data.materials.clear()
    obj.data.materials.append(mat(rgb))
    obj.color = (*rgb, 1.0)
    return obj


def box(x, y, z, w, d, h, rgb, name):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z + h / 2))
    o = bpy.context.object
    o.scale = (max(w, .02), max(d, .02), max(h, .02))
    o.name = name
    return put(o, rgb)


def cyl(x, y, z, r, h, rgb, name, verts=24):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=max(r, .02), depth=max(h, .02), location=(x, y, z + h / 2))
    o = bpy.context.object
    o.name = name
    return put(o, rgb)


def ball(x, y, z, r, rgb, name, sy=1.0):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=r, location=(x, y, z))
    o = bpy.context.object
    o.scale = (1, 1, sy)
    o.name = name
    return put(o, rgb)


def blob(x, y, z, w, d, h, rgb, name):
    """An ellipsoid w x d x h centred at (x, y, z)."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=.5, location=(x, y, z))
    o = bpy.context.object
    o.scale = (max(w, .1), max(d, .1), max(h, .1))
    o.name = name
    return put(o, rgb)


def gable(x, y, z, w, d, h, rgb, name):
    """A two-slope roof over a w x d footprint, its ridge along the longer side, h high."""
    along_x = w >= d
    hw, hd = w / 2 + .3, d / 2 + .3
    if along_x:
        v = [(-hw, -hd, 0), (hw, -hd, 0), (hw, hd, 0), (-hw, hd, 0), (-hw, 0, h), (hw, 0, h)]
        f = [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5), (0, 3, 2, 1)]
    else:
        v = [(-hw, -hd, 0), (hw, -hd, 0), (hw, hd, 0), (-hw, hd, 0), (0, -hd, h), (0, hd, h)]
        f = [(1, 2, 5, 4), (3, 0, 4, 5), (0, 1, 4), (2, 3, 5), (0, 3, 2, 1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(v, [], f)
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z)
    bpy.context.collection.objects.link(o)
    return put(o, rgb)


def boat(x, y, z, w, d, h, rgb, name):
    """A long narrow hull pointed at both ends, wider at the gunwale than at the keel, sitting low in the water."""
    along_x = w >= d
    L, B = max(w, d) / 2, min(w, d) / 2
    top = [(-L, 0), (-L * .5, B), (L * .5, B), (L, 0), (L * .5, -B), (-L * .5, -B)]
    bot = [(u * .8, v * .45) for u, v in top]
    pts = [(u, v, h) for u, v in top] + [(u, v, -.1) for u, v in bot]
    if not along_x:
        pts = [(v, u, zz) for u, v, zz in pts]
    f = [tuple(range(6)), tuple(range(11, 5, -1))] + [(i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i) for i in range(6)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(pts, [], f)
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z)
    bpy.context.collection.objects.link(o)
    return put(o, rgb)


def landmark(m, n):
    x, y, z = m["x"], m["y"], m.get("z") or 0.0
    w, d, h = m["w"], m["d"], m["h"]
    rgb = COLORS.get(m["color"], COLORS["other"])
    name = f"L{n}"
    k = m["kind"]
    if k == "building":
        wall = max(1.6, h * .55)
        box(x, y, z, w, d, wall, COLORS["wall"] if m["color"] in ("other", "wall", "brick") else rgb, name)
        gable(x, y, z + wall, w, d, h - wall, COLORS["straw"] if m["color"] == "straw" else COLORS["roof"], name + "r")
    elif k == "haystack":
        r = min(w, d) / 2
        cyl(x, y, z, r, h * .72, COLORS["straw"], name)
        ball(x, y, z + h * .72, r, COLORS["straw"], name + "t", sy=(h * .28) / max(r, .1))
    elif k == "round":
        cyl(x, y, z, min(w, d) / 2, h, rgb, name)
    elif k == "boat":
        boat(x, y, z, w, d, max(.3, h), COLORS["wood"], name)
    elif k == "clump":   # leaves from the ground up: overlapping blobs over the footprint, no trunk
        r = max(.25, min(w, d) / 2.6)
        for n2, (fx, fy, fz) in enumerate([(0, 0, .55), (-.3, -.25, .3), (.3, -.2, .35), (-.25, .3, .4), (.28, .28, .3),
                                           (0, -.1, .8)]):
            ball(x + fx * w, y + fy * d, z + h * fz, r * (1.15 if fz > .5 else 1.0), COLORS["green"], f"{name}c{n2}",
                 sy=max(.6, min(1.6, h * .45 / r)))
    elif k == "trunk":   # a big tree's trunk: thick, round, a little wider at its foot
        r = min(w, d) / 2
        cyl(x, y, z, r, h, COLORS["wood"], name)
        cyl(x, y, z, r * 1.12, min(h, .3), COLORS["wood"], name + "f")   # (1.35 x 0.8 m was drawn as a round planter)
    elif k == "canopy":   # the leaves up in the air: a few overlapping masses over the footprint
        for n2, (fx, fy, fz, s) in enumerate([(0, 0, .5, 1.0), (-.25, -.2, .4, .7), (.27, .22, .45, .7), (.2, -.25, .55, .6),
                                              (-.22, .25, .55, .6)]):
            blob(x + fx * w, y + fy * d, z + h * fz, w * s, d * s, h * s, COLORS["green"], f"{name}c{n2}")
    elif k == "roof":   # a roof on posts: two slopes over its footprint
        gable(x, y, z, max(.5, w - .6), max(.5, d - .6), max(.6, h), rgb, name)
    elif k == "tree":
        cyl(x, y, z, .15, h * .55, COLORS["wood"], name)
        ball(x, y, z + h * .7, max(w, d) / 2, COLORS["green"], name + "c", sy=.8)
    else:
        box(x, y, z, w, d, h, rgb, name)


def card(p, n, cam):
    """The character's own picture (the one the drawing gets) on an upright card at their mark, turned to the camera;
    a portrait covers the head and shoulders, a seated picture is already cut at the seat."""
    img = bpy.data.images.load(p["card"])
    a = img.size[0] / max(1, img.size[1])
    base, top, tall = p.get("base", 0.0), p["top"], p["tall"]
    z = base + top - tall
    bpy.ops.mesh.primitive_plane_add(size=1, location=(p["x"], p["y"], z + tall / 2))
    o = bpy.context.object
    o.name = f"P{n}card"
    o.scale = (tall * a, tall, 1)
    ux, uy = cam["x"] - p["x"], cam["y"] - p["y"]
    o.rotation_euler = (math.pi / 2, 0, math.atan2(ux, -uy))   # the card's face (-y after the tilt) to the camera
    m = bpy.data.materials.new(f"card{n}")
    m.use_nodes = True
    nt = m.node_tree
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    b = nt.nodes["Principled BSDF"]
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    if hasattr(m, "blend_method"):
        m.blend_method = "CLIP"
    o.data.materials.append(m)


def person(p, n):
    x, y, gx, gy = p["x"], p["y"], p["gx"], p["gy"]
    rgb = PEOPLE[n % len(PEOPLE)]
    base = p.get("base", 0.0)
    pose = p.get("pose", "stand")
    if pose == "lie":
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=.18, depth=1.5, location=(x, y, base + .2))
        o = bpy.context.object
        o.rotation_euler = (math.pi / 2, 0, math.atan2(gy, gx) - math.pi / 2)
        put(o, rgb)
        ball(x + gx * .85, y + gy * .85, base + .22, .12, (.95, .85, .70), f"P{n}h")
        return
    top = {"stand": 1.6, "walk": 1.6, "sit": .9, "kneel": 1.15, "crouch": .95}.get(pose, 1.6)
    body = top - .3
    cyl(x, y, base, .2 if pose in ("stand", "walk") else .24, body, rgb, f"P{n}")
    ball(x, y, base + body + .14, .13, (.95, .85, .70), f"P{n}h")
    # the nose, a short cone: which way they face
    bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=.05, radius2=0, depth=.12,
                                    location=(x + gx * .16, y + gy * .16, base + body + .14))
    o = bpy.context.object
    o.rotation_euler = (-math.pi / 2, 0, math.atan2(gy, gx) - math.pi / 2)   # its tip (+z) turned to +y, then to the facing
    o.name = f"P{n}n"
    put(o, (.35, .2, .1))


def camera(c, width, height):
    cam = bpy.data.cameras.new("cam")
    cam.sensor_fit = "HORIZONTAL"
    cam.angle = math.radians(c["hfov"])
    cam.shift_y = c.get("shift", 0.0) * height / width
    cam.clip_start, cam.clip_end = .05, 400
    o = bpy.data.objects.new("cam", cam)
    bpy.context.collection.objects.link(o)
    o.location = (c["x"], c["y"], c["height"])
    yaw = math.atan2(c["dir"][1], c["dir"][0]) - math.pi / 2
    o.rotation_euler = (math.pi / 2 - c.get("pitch", 0.0), 0, yaw)
    bpy.context.scene.camera = o


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    for im in list(bpy.data.images):
        if im.users == 0:
            bpy.data.images.remove(im)
    for c in list(bpy.data.cameras):
        bpy.data.cameras.remove(c)


def job(j):
    clear()
    s = j["size"]
    box(s / 2, s / 2, -.02, s + 60 if not j["indoor"] else s, s + 60 if not j["indoor"] else s, .02,
        COLORS[j.get("ground", "earth")], "ground")
    for n, m in enumerate(j["landmarks"]):
        landmark(m, n)
    if j["indoor"]:
        top = max([m["h"] for m in j["landmarks"] if m["kind"] == "box"] or [2.8])
        box(s / 2, s / 2, top, s, s, .05, COLORS["wall"], "ceiling")
    bpy.context.scene.display.shading.color_type = "TEXTURE" if j.get("cards") else "OBJECT"
    for n, p in enumerate(j["people"]):
        card(p, n, j["camera"]) if p.get("card") else person(p, n)
    camera(j["camera"], j["width"], j["height"])
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = j["width"], j["height"], 100
    sc.render.filepath = j["out"]
    bpy.ops.render.render(write_still=True)
    if j.get("depth_out"):   # the same view's depth, as the depth ControlNets read it (rig_bpy.depth_nodes): a place
        # picture drawn on it keeps the 3D's layout (the cut-out way puts its people in that 3D)
        vl = bpy.context.view_layer
        vl.use_pass_z = True
        depth_nodes(sc, .5, max(20.0, s * 1.6))
        world = tuple(sc.world.color)
        sc.world.color = (0, 0, 0)
        sc.render.filepath = j["depth_out"]
        sc.render.image_settings.color_mode = "BW"
        bpy.ops.render.render(write_still=True)
        sc.render.image_settings.color_mode = "RGB"
        sc.use_nodes = False
        sc.world.color = world


def depth_nodes(sc, near, far):
    """1/z mapped near..far, near white (what the depth ControlNets learned from Depth Anything), as rig_bpy's."""
    sc.use_nodes = True
    nt = sc.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    inv = nt.nodes.new("CompositorNodeMath")
    inv.operation = "DIVIDE"
    inv.inputs[0].default_value = 1.0
    nt.links.new(rl.outputs["Depth"], inv.inputs[1])
    mr = nt.nodes.new("CompositorNodeMapRange")
    mr.inputs[1].default_value = 1.0 / far
    mr.inputs[2].default_value = 1.0 / near
    mr.inputs[3].default_value = 0.0
    mr.inputs[4].default_value = 1.0
    mr.use_clamp = True
    nt.links.new(inv.outputs[0], mr.inputs[0])
    comp = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(mr.outputs[0], comp.inputs["Image"])


def main():
    spec = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light, sh.color_type = "STUDIO", "OBJECT"
    sh.show_object_outline, sh.object_outline_color = True, (0.05, 0.05, 0.05)
    sh.show_cavity = True
    sh.show_shadows = True
    sc.display.light_direction = (-.4, -.5, .8)
    sc.world = sc.world or bpy.data.worlds.new("w")
    sc.world.color = (.62, .78, .92)
    sc.render.image_settings.file_format = "PNG"
    sc.render.film_transparent = False
    for j in spec["jobs"]:
        try:
            job(j)
            print("BLOCKOUT_OK", j["out"], flush=True)
        except Exception as e:  # noqa: BLE001 - one job's fault does not stop the others
            print("BLOCKOUT_FAIL", j["out"], repr(e)[:200], flush=True)


main()
