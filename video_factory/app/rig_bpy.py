"""The 3D rig of a scene (app/rig.py): the app's blockout place (blockout_bpy.py) with MPFB people on the Mixamo rig,
posed from the motion library, and the passes the drawing and the clip are made from: <out>_preview.png (the grey
look), <out>_depth.png (inverse depth, near = white), <out>_ids.png (each person a flat colour), <out>_joints.json
(COCO-18 points of each person in the picture) and, for a moving scene, <out>_dseq/NNN.png + <out>_seq.json (the
same, frame by frame). Run: blender -b --python rig_bpy.py -- spec.json"""
import importlib
import json
import math
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Quaternion, Vector

SRC = sys.argv[sys.argv.index("--") + 1]
spec = json.load(open(SRC, encoding="utf-8"))
code = open(spec["blockout_bpy"], encoding="utf-8").read().rsplit("\nmain()", 1)[0]
B = {}
exec(compile(code, "blockout_bpy", "exec"), B)   # the app's own place builder (landmark, box, camera, ...)

M = "bl_ext.user_default.mpfb."
HumanService = importlib.import_module(M + "services.humanservice").HumanService
TargetService = importlib.import_module(M + "services.targetservice").TargetService
HOP = importlib.import_module(M + "entities.objectproperties").HumanObjectProperties


def _mpfb_data():
    """MPFB's user data folder, where its asset packs (clothes, hair) are installed - not the add-on's own data."""
    try:
        d = importlib.import_module(M + "services.locationservice").LocationService.get_user_data()
        if d and os.path.isdir(os.path.join(d, "clothes")):
            return d
    except Exception:  # noqa: BLE001
        pass
    ext = os.path.dirname(os.path.dirname(importlib.import_module(M[:-1]).__file__))   # .../extensions/user_default
    return os.path.join(os.path.dirname(ext), ".user", "user_default", "mpfb", "data")


MPFB_DATA = _mpfb_data()


def asset(name, kind):
    """An MPFB clothes or hair asset by its folder name (rig.wear)."""
    return os.path.join(MPFB_DATA, "clothes" if kind == "Clothes" else "hair", name, name + ".mhclo")

ID_COLORS = [(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0), (1, 0, 1), (0, 1, 1), (1, .5, 0), (.5, 0, 1)]


def rot_x(pb, deg):
    """Turn a pose bone about the armature's side axis (X): negative swings a leg forward (to -y)."""
    rest = pb.bone.matrix_local.to_quaternion()
    q = Quaternion((1, 0, 0), math.radians(deg))
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (rest.inverted() @ q @ rest) @ pb.rotation_quaternion


def rot_z(pb, deg):
    rest = pb.bone.matrix_local.to_quaternion()
    q = Quaternion((0, 0, 1), math.radians(deg))
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = (rest.inverted() @ q @ rest) @ pb.rotation_quaternion


def lower_hips(rig, d):
    pb = rig.pose.bones["mixamorig:Hips"]
    bpy.context.view_layer.update()
    pb.matrix = Matrix.Translation((0, 0, -d)) @ pb.matrix


def pose(rig, kind, body, seat, hunch):
    P = rig.pose.bones
    g = lambda n: P["mixamorig:" + n]   # noqa: E731
    # arms down by the sides from the A pose
    for s, sign in (("Left", 1), ("Right", -1)):
        rest = g(s + "Arm").bone.matrix_local.to_quaternion()
        q = Quaternion((0, 1, 0), math.radians(38 * sign))
        g(s + "Arm").rotation_mode = "QUATERNION"
        g(s + "Arm").rotation_quaternion = rest.inverted() @ q @ rest
    if hunch:
        for n in ("Spine", "Spine1", "Spine2"):
            rot_x(g(n), hunch / 3)
        rot_x(g("Neck"), -hunch * .6)
    hip = body["hip"]   # standing hip height (m, before the object's scale)
    if kind == "sit" and seat >= .25:   # on a bench / bed edge: thighs level, shins down
        for s in ("Left", "Right"):
            rot_x(g(s + "UpLeg"), -88)
            rot_x(g(s + "Leg"), 88)
        lower_hips(rig, hip - seat / body["scale"] - .02)
    elif kind == "sit":   # on the ground or a mat: cross-legged
        for s, sign in (("Left", 1), ("Right", -1)):
            rot_x(g(s + "UpLeg"), -80)
            rot_z(g(s + "UpLeg"), 38 * sign)
            rot_x(g(s + "Leg"), 150)
            rot_z(g(s + "Leg"), -20 * sign)
        lower_hips(rig, hip - .10)
        for n in ("Spine", "Spine1"):
            rot_x(g(n), 6)
    elif kind == "kneel":
        for s in ("Left", "Right"):
            rot_x(g(s + "UpLeg"), -10)
            rot_x(g(s + "Leg"), 100)
        lower_hips(rig, hip * .42)
    elif kind == "crouch":
        for s, sign in (("Left", 1), ("Right", -1)):
            rot_x(g(s + "UpLeg"), -115)
            rot_z(g(s + "UpLeg"), 12 * sign)
            rot_x(g(s + "Leg"), 140)
        lower_hips(rig, hip * .62)
        for n in ("Spine", "Spine1", "Spine2"):
            rot_x(g(n), 12)
    elif kind == "walk":
        rot_x(g("LeftUpLeg"), -22)
        rot_x(g("LeftLeg"), 12)
        rot_x(g("RightUpLeg"), 16)
        rot_x(g("RightLeg"), 18)
        rot_x(g("LeftArm"), 14)
        rot_x(g("RightArm"), -14)
    bpy.context.view_layer.update()


def human(p, n):
    b = HumanService.create_human(feet_on_ground=True, scale=0.1)
    for k, v in p["body"].items():
        HOP.set_value(k, v, entity_reference=b)
    TargetService.reapply_macro_details(b)
    rig = HumanService.add_builtin_rig(b, "mixamo")
    bpy.context.view_layer.update()
    for name, kind in p.get("wear") or []:
        try:
            HumanService.add_mhclo_asset(asset(name, kind), b, asset_type=kind, subdiv_levels=0, material_type="NONE")
        except Exception as e:  # noqa: BLE001
            print("WEAR_FAIL", name, repr(e)[:200], flush=True)
    top = b.dimensions.z
    s = p["height"] / max(top, .1)
    hip = (rig.matrix_world @ rig.data.bones["mixamorig:Hips"].head_local).z
    rig.scale = (s, s, s)
    rig.location = (p["x"], p["y"], p.get("base_floor", 0.0))
    rig.rotation_euler = (0, 0, math.atan2(p["gy"], p["gx"]) + math.pi / 2)
    rig.name, b.name = f"P{n}rig", f"P{n}"
    if p.get("clip"):
        retarget(rig, p["clip"], p.get("at", .5))
        if (p.get("pose") or "") == "sit":   # the clip sits on its own chair: onto this seat (stool, bed, mat)
            bpy.context.view_layer.update()
            P = rig.pose.bones
            hz = ((rig.matrix_world @ P["mixamorig:LeftUpLeg"].head).z + (rig.matrix_world @ P["mixamorig:RightUpLeg"].head).z) / 2
            rig.location.z += p.get("base", 0.0) + .09 * p["height"] / 1.6 - hz
            bpy.context.view_layer.update()
    else:
        pose(rig, p.get("pose") or "stand", {"hip": hip, "scale": s}, p.get("base", 0.0), p.get("hunch", 0))
    B["put"](b, (.78, .72, .66))
    parts = [b] + [o for o in bpy.data.objects if o.type == "MESH" and o is not b and o.parent in (b, rig)]
    for o in parts[1:]:
        B["put"](o, (.35, .30, .28) if "hair" in o.name.lower() or "bun" in o.name.lower() else (.55, .50, .45))
    b["parts"] = [o.name for o in parts]
    return b, rig


SRC = {}


def retarget(rig, clip, at):
    """One moment (at: 0..1 of the clip) of a Mixamo clip put on the MPFB mixamo rig: each bone turned by the same world
    rotation away from its rest as the clip's bone (rests differ: A pose here, T pose there); the hips moved by the clip,
    scaled to this body's hip height."""
    if clip.endswith(".npz"):
        return retarget_smpl(rig, clip, at)
    if clip not in SRC:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=clip, automatic_bone_orientation=False, ignore_leaf_bones=True)
        new = [o for o in bpy.data.objects if o not in before]
        for o in new:
            o.hide_render = True
        SRC[clip] = next(o for o in new if o.type == "ARMATURE")
    src = SRC[clip]
    act = src.animation_data.action
    f0, f1 = act.frame_range
    bpy.context.scene.frame_set(int(round(f0 + (f1 - f0) * at)))
    bpy.context.view_layer.update()
    S, T = src.pose.bones, rig.pose.bones
    order = []
    def walk(b):
        order.append(b.name)
        for c in b.children:
            walk(c)
    walk(rig.data.bones["mixamorig:Hips"])
    sh = (src.matrix_world @ src.data.bones["mixamorig:Hips"].head_local).z
    th = (rig.matrix_world @ rig.data.bones["mixamorig:Hips"].head_local).z
    k = th / max(sh, 1e-4)
    U = src.matrix_world.to_3x3()              # the import's turn (and cm scale) of the clip's armature
    Un = U.normalized()
    rs = rig.matrix_world.to_scale()[0]
    lft = Un @ (src.data.bones["mixamorig:LeftUpLeg"].head_local - src.data.bones["mixamorig:RightUpLeg"].head_local)
    turn = Matrix.Rotation(math.pi, 3, "Z") if lft.x < 0 else Matrix.Identity(3)   # the clip faces +y: turned to -y
    print("RETARGET", clip, "left", tuple(round(x, 3) for x in lft), "turned", lft.x < 0, flush=True)
    Un = turn @ Un
    U = turn @ U
    for name in order:
        if name not in S:
            continue
        sb, tb = S[name], T[name]
        # rotations in an upright frame where both bodies face the same way (the rig object holds our facing)
        delta = (Un @ sb.matrix.to_3x3().normalized()) @ (Un @ sb.bone.matrix_local.to_3x3().normalized()).inverted()
        t_rest = tb.bone.matrix_local.to_3x3().normalized()
        # the rests differ (A pose here, T pose in the clip): our rest first turned so each bone points as the clip's
        # rest bone does, then the clip's turn from its rest applied
        s_dir = (Un @ sb.bone.matrix_local.to_3x3().normalized()).col[1]
        t_dir = t_rest.col[1]
        align = t_dir.rotation_difference(s_dir).to_matrix()
        want = delta @ align @ t_rest
        if name == "mixamorig:Hips":
            d = U @ (sb.head - sb.bone.head_local) * k / rs
            d.x = d.y = 0.0   # a still: the person stays on their mark, only up or down
            head = tb.bone.head_local + d
        else:
            head = tb.head
        tb.matrix = Matrix.Translation(head) @ want.to_4x4()
        bpy.context.view_layer.update()


SMPL_PARENT = [-1, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 9, 12, 13, 14, 16, 17, 18, 19]
# mixamo bone <- SMPL joint, and the way that bone points in SMPL's T pose (x = the body's left, y up, z forward)
SMPL_MAP = {"Hips": (0, (0, 1, 0)), "Spine": (3, (0, 1, 0)), "Spine1": (6, (0, 1, 0)), "Spine2": (9, (0, 1, 0)),
            "Neck": (12, (0, 1, 0)), "Head": (15, (0, 1, 0)),
            "LeftUpLeg": (1, (0, -1, 0)), "LeftLeg": (4, (0, -1, 0)), "LeftFoot": (7, (0, -.4, 1)), "LeftToeBase": (10, (0, 0, 1)),
            "RightUpLeg": (2, (0, -1, 0)), "RightLeg": (5, (0, -1, 0)), "RightFoot": (8, (0, -.4, 1)), "RightToeBase": (11, (0, 0, 1)),
            "LeftShoulder": (13, (1, 0, 0)), "LeftArm": (16, (1, 0, 0)), "LeftForeArm": (18, (1, 0, 0)), "LeftHand": (20, (1, 0, 0)),
            "RightShoulder": (14, (-1, 0, 0)), "RightArm": (17, (-1, 0, 0)), "RightForeArm": (19, (-1, 0, 0)), "RightHand": (21, (-1, 0, 0))}
SMPL_M = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))   # SMPL (y up, z forward) -> Blender (z up, facing -y)
SMPL_STAND = 1.17                                       # HY-Motion's root height when standing


def retarget_smpl(rig, path, at):
    """One moment of a HY-Motion result (SMPL-H axis-angle, y up) put on the MPFB mixamo rig. SMPL's rest frames are
    the world's, so a joint's world rotation is its turn from the T pose; bones are aimed as in retarget()."""
    if path not in SRC:
        import numpy as np
        SRC[path] = dict(np.load(path))
    d = SRC[path]
    n = len(d["poses"])
    f = min(n - 1, max(0, int(round(at * (n - 1)))))
    pose = d["poses"][f]
    G = []
    for j in range(22):
        v = Vector(pose[3 * j:3 * j + 3].tolist())
        R = Matrix.Rotation(v.length, 3, v.normalized()) if v.length > 1e-8 else Matrix.Identity(3)
        G.append(R if SMPL_PARENT[j] < 0 else G[SMPL_PARENT[j]] @ R)
    T = rig.pose.bones
    order = []
    def walk(b):
        order.append(b.name)
        for c in b.children:
            walk(c)
    walk(rig.data.bones["mixamorig:Hips"])
    th = (rig.matrix_world @ rig.data.bones["mixamorig:Hips"].head_local).z
    rs = rig.matrix_world.to_scale()[0]
    for name in order:
        key = name.replace("mixamorig:", "")
        if key not in SMPL_MAP:
            continue
        j, s_dir = SMPL_MAP[key]
        tb = T[name]
        delta = SMPL_M @ G[j] @ SMPL_M.transposed()
        t_rest = tb.bone.matrix_local.to_3x3().normalized()
        align = t_rest.col[1].rotation_difference((SMPL_M @ Vector(s_dir)).normalized()).to_matrix()
        want = delta @ align @ t_rest
        head = tb.head
        if key == "Hips":
            head = tb.bone.head_local + Vector((0, 0, (float(d["trans"][f][1]) / SMPL_STAND - 1.0) * th / rs))
        tb.matrix = Matrix.Translation(head) @ want.to_4x4()
        bpy.context.view_layer.update()


COCO = ["nose", "neck", "r_sho", "r_elb", "r_wri", "l_sho", "l_elb", "l_wri", "r_hip", "r_knee", "r_ank", "l_hip", "l_knee",
        "l_ank", "r_eye", "l_eye", "r_ear", "l_ear"]


def joints(rig):
    P = rig.pose.bones
    W = rig.matrix_world
    at = lambda n, tail=False: W @ (P["mixamorig:" + n].tail if tail else P["mixamorig:" + n].head)  # noqa: E731
    head = P["mixamorig:Head"]
    hm = W @ head.matrix   # head bone in world: its Y is up the head, its Z forward or back
    h0, h1 = W @ head.head, W @ head.tail
    up = (h1 - h0).normalized()
    side = (at("LeftArm") - at("RightArm")).normalized()   # to the person's left
    fwd = up.cross(side).normalized()
    if fwd.dot((rig.matrix_world.to_3x3() @ Vector((0, -1, 0)))) < 0:
        fwd = -fwd
    L = (h1 - h0).length
    c = h0 + up * L * .45
    pts = {"nose": c + fwd * L * .55 - up * L * .05, "neck": (at("LeftArm") + at("RightArm")) / 2,
           "r_sho": at("RightArm"), "r_elb": at("RightForeArm"), "r_wri": at("RightHand"),
           "l_sho": at("LeftArm"), "l_elb": at("LeftForeArm"), "l_wri": at("LeftHand"),
           "r_hip": at("RightUpLeg"), "r_knee": at("RightLeg"), "r_ank": at("RightFoot"),
           "l_hip": at("LeftUpLeg"), "l_knee": at("LeftLeg"), "l_ank": at("LeftFoot"),
           "r_eye": c + fwd * L * .45 - side * L * .2 + up * L * .1, "l_eye": c + fwd * L * .45 + side * L * .2 + up * L * .1,
           "r_ear": c - side * L * .45, "l_ear": c + side * L * .45}
    return pts, fwd, side


def project(sc, cam, pts, fwd, side):
    W, H = sc.render.resolution_x, sc.render.resolution_y
    cpos = cam.matrix_world.translation
    out = {}
    for k in COCO:
        v = world_to_camera_view(sc, cam, pts[k])
        vis = v.z > 0
        if k in ("r_ear", "l_ear", "r_eye", "l_eye", "nose"):
            look = (cpos - pts["neck"]).normalized()
            if k in ("nose", "r_eye", "l_eye") and fwd.dot(look) < -.15:
                vis = False   # the face turned away: no face points (OpenPose sees none)
            if k == "r_ear" and side.dot(look) > .55:
                vis = False
            if k == "l_ear" and side.dot(look) < -.55:
                vis = False
        out[k] = [v.x * W, (1 - v.y) * H, round(v.z, 3), bool(vis)]
    return out


def depth_nodes(sc, near, far, path):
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


def hold_stake(p, rig):
    """A bamboo stake through both hands (p["hold"]): along the line between the hands, upright when they are level."""
    if not p.get("hold"):
        return
    P, W = rig.pose.bones, rig.matrix_world
    r, l = W @ P["mixamorig:RightHand"].tail, W @ P["mixamorig:LeftHand"].tail
    mid = (r + l) / 2
    ax = (r - l)
    # two hands apart: the stake runs through both (laid level when they are level); hands together: it stands upright
    ax = ax.normalized() if ax.length > .22 or (abs(ax.z) > .08 and ax.length > .05) else Vector((0, 0, 1))
    if ax.z < 0:
        ax = -ax
    name = "stake_" + p["who"]
    o = bpy.data.objects.get(name)
    if o is None:
        bpy.ops.mesh.primitive_cylinder_add(radius=.03, depth=1.4)
        o = bpy.context.active_object
        o.name = name
        o.color = (.75, .65, .35, 1)
        o.data.materials.append(B["mat"]((.75, .65, .35)))
    o.location = mid - ax * .25   # more of the stake below the hands than above
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(ax)


def moment(p, k, n):
    """Where in their clip a person is at frame k of n: the clip's own times (rig.py: its real speed, held at its
    end), else from..to spread over the frames."""
    if p.get("times"):
        return p["times"][min(k, len(p["times"]) - 1)]
    return p.get("from", 0.0) + k / max(1, n - 1) * (p.get("to", 1.0) - p.get("from", 0.0))


HEAD = ("nose", "r_eye", "l_eye", "r_ear", "l_ear")


def need(pts, W, H, hands):
    """How much wider the frame must be (1 = as it is) so these projected points stay inside: the head always, the
    hands too in a shot wider than a face (out at the sides or the top; a hand dropping out at the bottom is fine).
    Points behind the camera are left out (their projection is meaningless)."""
    f = 1.0
    for k, (x, y, z, _vis) in pts.items():
        if z <= 0 or not (k in HEAD or hands and k in ("r_wri", "l_wri", "r_elb", "l_elb")):
            continue
        ox, oy = abs(x / W - .5), abs(y / H - .5)
        if k not in HEAD and y > H / 2:
            oy = 0.0
        f = max(f, ox / .46, oy / .44)
    return f


def widen(sc, cam, people, fix, j):
    """The whole action of the subject inside the frame: their head (and hands, wider than a close shot) projected at
    every frame of their move; the lens opened as far as it takes (at most 1.8x, 75 degrees), the camera where it is."""
    who = next(((p, r) for p, _b, r in people if p["who"] == fix["who"]), None)
    if not who:
        return
    p, r = who
    W, H = j["width"], j["height"]
    hands = not fix.get("close")
    n = int(j.get("frames") or 1)
    f = 1.0
    for k in range(n):
        if p.get("clip") and n > 1:
            retarget(r, p["clip"], moment(p, k, n))
        bpy.context.view_layer.update()
        f = max(f, need(project(sc, cam, *joints(r)), W, H, hands))
    if p.get("clip") and n > 1:
        retarget(r, p["clip"], p.get("at", p.get("from", 0.0)))
        bpy.context.view_layer.update()
    f = min(f, 1.8)
    if f > 1.01:
        a = min(math.radians(75), 2 * math.atan(math.tan(cam.data.angle / 2) * f))
        print("RIG_WIDEN", j["out"], round(f, 2), round(math.degrees(cam.data.angle), 1), "->", round(math.degrees(a), 1), flush=True)
        cam.data.angle = a


def run(j):
    B["clear"]()
    for k in [k for k, v in SRC.items() if not isinstance(v, dict)]:   # armatures of the last scene are removed below
        SRC.pop(k)
    for a in list(bpy.data.armatures):
        bpy.data.armatures.remove(a)
    s = j["size"]
    B["box"](s / 2, s / 2, -.02, s + 60 if not j["indoor"] else s, s + 60 if not j["indoor"] else s, .02, B["COLORS"][j.get("ground", "earth")], "ground")
    for n, m in enumerate(j["landmarks"]):
        B["landmark"](m, n)
    if j["indoor"]:
        top = max([m["h"] for m in j["landmarks"] if m["kind"] == "box"] or [2.8])
        B["box"](s / 2, s / 2, top, s, s, .05, B["COLORS"]["wall"], "ceiling")
    people = []
    for n, p in enumerate(j["people"]):
        if p.get("skip"):
            continue
        people.append((p, *human(p, n)))
        hold_stake(p, people[-1][2])
    fix = j["camera"].pop("fix", None)
    if fix:   # the framing measured on the real figure: its eyes (or hands) where the camera was meant to look
        bpy.context.view_layer.update()
        for p_, b_, r_ in people:
            if p_["who"] == fix["who"]:
                pts = joints(r_)[0]
                c = j["camera"]
                if fix.get("hands"):
                    aim = (pts["r_wri"].z + pts["l_wri"].z) / 2
                else:
                    dz = (pts["r_eye"].z + pts["l_eye"].z) / 2 - fix["eye"]
                    c["height"] += dz
                    aim = fix["aim"] + dz
                c["pitch"] = math.atan2(c["height"] - aim, fix["d"])
    B["camera"](j["camera"], j["width"], j["height"])
    sc = bpy.context.scene
    cam = sc.camera
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = j["width"], j["height"], 100
    if fix:
        widen(sc, cam, people, fix, j)
    out = j["out"]
    # 1. preview (the app's grey-box look)
    sc.use_nodes = False
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light, sh.color_type = "STUDIO", "OBJECT"
    sh.show_object_outline, sh.show_cavity, sh.show_shadows = True, True, True
    sc.world.color = (.62, .78, .92)
    sc.render.filepath = out + "_preview.png"
    bpy.ops.render.render(write_still=True)
    # 2. depth: 1/z mapped near..far, near white (what the depth ControlNets learned from Depth Anything)
    vl = bpy.context.view_layer
    vl.use_pass_z = True
    near = max(.3, min((cam.matrix_world.translation - Vector((p["x"], p["y"], 1.0))).length for p, _b, _r in people) * .6) if people else .5
    NEAR[0], SIZE[0] = near, j["size"]
    depth_nodes(sc, near, max(20.0, j["size"] * 1.6), out)
    sc.world.color = (0, 0, 0)
    sc.render.filepath = out + "_depth.png"
    sc.render.image_settings.color_mode = "BW"
    bpy.ops.render.render(write_still=True)
    sc.render.image_settings.color_mode = "RGB"
    sc.use_nodes = False
    # 3. ids: each person a flat colour, everything else black
    sh.light, sh.color_type = "FLAT", "OBJECT"
    sh.show_object_outline, sh.show_cavity, sh.show_shadows = False, False, False
    ids = {}
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.color = (0, 0, 0, 1)
    for k, (p, b, _r) in enumerate(people):
        for name in b["parts"]:
            bpy.data.objects[name].color = (*ID_COLORS[k % len(ID_COLORS)], 1)
        ids[p["who"]] = ID_COLORS[k % len(ID_COLORS)]
    sc.render.filepath = out + "_ids.png"
    view = sc.view_settings.view_transform
    sc.view_settings.view_transform = "Standard"   # the colours exactly as set (AgX shifted them: red came out 219,57,33)
    bpy.ops.render.render(write_still=True)
    sc.view_settings.view_transform = view
    # 4. joints
    J = {}
    for p, b, r in people:
        pts, fwd, side = joints(r)
        J[p["who"]] = project(sc, cam, pts, fwd, side)
    json.dump({"size": [j["width"], j["height"]], "people": J, "ids": ids, "near": near}, open(out + "_joints.json", "w", encoding="utf-8"))
    if j.get("frames"):
        n = int(j["frames"])
        seq = []
        sh.light, sh.color_type = "STUDIO", "OBJECT"
        vl.use_pass_z = True
        depth_nodes(sc, near, max(20.0, j["size"] * 1.6), out)
        sc.render.image_settings.color_mode = "BW"
        for f in range(n):
            for p, b, r in people:
                if p.get("clip"):
                    retarget(r, p["clip"], moment(p, f, n))
                bpy.context.view_layer.update()
                hold_stake(p, r)
            bpy.context.view_layer.update()
            seq.append({p["who"]: project(sc, cam, *joints(r)) for p, b, r in people})
            sc.render.filepath = out + f"_dseq/{f:03d}.png"
            bpy.ops.render.render(write_still=True)
        sc.use_nodes = False
        sc.render.image_settings.color_mode = "RGB"
        json.dump({"size": [j["width"], j["height"]], "frames": seq}, open(out + "_seq.json", "w", encoding="utf-8"))
    print("RIG_OK", out, flush=True)


NEAR, SIZE = [.5], [20.0]
sc = bpy.context.scene
sc.world = sc.world or bpy.data.worlds.new("w")
sc.render.image_settings.file_format = "PNG"
sc.display.light_direction = (-.4, -.5, .8)
for j in spec["jobs"]:
    try:
        run(j)
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print("RIG_FAIL", j["out"], repr(e)[:300], flush=True)
