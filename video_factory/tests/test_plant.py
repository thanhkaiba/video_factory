"""No one stands inside a drawn thing (app/plant.py; Tập 5 demo scene 11, "Người xuyên bàn": Cường's legs over the drawn
counter's front, its top cutting across his middle)."""
import math

from app import plant

CAM = {"x": 0.0, "y": 0.0, "to_x": 10.0, "to_y": 0.0}   # looking along +x
SIZE = (1216, 832)
FACE = 5.0   # the drawn counter's front: x = 5, from y = -1 to 1, 1 m high


def drawn_plate(face=FACE, gw=152, gh=104):
    """What a plate of the floor and one counter (front face at x=face) draws along every ray, as plant reads it."""
    th = math.tan(math.radians(62) / 2)
    tv = th * SIZE[1] / SIZE[0]
    rows = []
    for v in range(gh):
        row = []
        for u in range(gw):
            rx, rz = (2 * (u + .5) / gw - 1) * th, (1 - 2 * (v + .5) / gh) * tv
            n = math.sqrt(rx * rx + 1 + rz * rz)
            t = 300.0
            if rz < 0:
                t = min(t, 1.5 / -rz * n)   # the floor
            tf = face * n   # the counter's face (x = face along this ray)
            y, z = -rx * face, 1.5 + rz * face   # (y: r points to -y here)
            if abs(y) <= 1 and 0 <= z <= 1:
                t = min(t, tf)
            row.append(t)
        rows.append(row)
    return plant.PlateView(CAM, SIZE, 62.0, rows)


COUNTER = [{"what": "counter", "x": 5.3, "y": 0, "w": .6, "d": 2, "h": 1, "z": 0}]


def test_someone_inside_the_drawn_counter_is_moved_out_to_the_plans_side():
    view = drawn_plate()
    me = {"who": "Cường", "x": FACE + .1, "y": 0.0, "pose": "stand"}   # the plan: in front of its counter (at 5.3)
    plan = [{"what": "counter", "x": 5.6, "y": 0, "w": .6, "d": 2, "h": 1, "z": 0}]
    assert view.inside(me["x"], me["y"])
    to = plant.place(view, me, [me], CAM, plan)
    assert to and not view.inside(*to)
    assert to[0] < FACE   # in front of the drawn counter, as the plan has him
    assert math.dist(to, (me["x"], me["y"])) <= plant.REACH


def test_someone_the_plan_puts_behind_the_counter_goes_behind_it():
    view = drawn_plate()
    me = {"who": "Bà Tư", "x": FACE + .1, "y": 0.0, "pose": "stand"}
    to = plant.place(view, me, [me], CAM, [{"what": "counter", "x": 4.6, "y": 0, "w": .4, "d": 2, "h": 1, "z": 0}])   # (the plan: its counter in front of her)
    assert to and to[0] > FACE + .1 and view.legs(*to)[0] == "hides"


def test_who_stands_clear_of_things_is_left_where_they_are():
    view = drawn_plate()
    for x, y in ((3.0, 0.0), (FACE + 1.2, 0.0), (FACE, 2.5)):   # before it, well behind it, beside it
        me = {"who": "x", "x": x, "y": y, "pose": "stand"}
        assert plant.place(view, me, [me], CAM, COUNTER) is None, (x, y)


def test_the_others_keep_their_room_and_the_seated_stay():
    view = drawn_plate()
    me = {"who": "a", "x": FACE + .1, "y": 0.0, "pose": "stand"}
    other = {"who": "b", "x": FACE - .5, "y": 0.0, "pose": "stand"}
    to = plant.place(view, me, [me, other], CAM, [])
    assert to and math.dist(to, (other["x"], other["y"])) >= plant.SPACE
    assert plant.place(view, {**me, "pose": "sit"}, [me], CAM, []) is None


def test_behind_in_plan():
    assert plant.behind_in_plan(CAM, 6.5, 0, COUNTER)
    assert not plant.behind_in_plan(CAM, 4.5, 0, COUNTER)
    assert not plant.behind_in_plan(CAM, 6.5, 3, COUNTER)
    assert not plant.behind_in_plan(CAM, 6.5, 0, [{"what": "road", "x": 5, "y": 0, "w": 10, "d": 10, "h": .02, "z": 0}])


def test_the_blender_scripts_ship_in_the_exe():
    # they are run as files by Blender, never imported: without --add-data the packaged app had none of them
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    bat = (root / "build.bat").read_text(encoding="utf-8")
    for f in [*sorted((root / "app").glob("*_bpy.py")), root / "app" / "plant.py"]:
        assert bat.count(f'--add-data "app/{f.name};app"') == 2, f.name   # (both PyInstaller lines)
