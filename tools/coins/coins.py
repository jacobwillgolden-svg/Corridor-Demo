"""The five coins, in two shapes: each coin's pictures and its small 3D model.

    blender -b --factory-startup --python-exit-code 1 -P tools/coins/coins.py -- [px] [samples] [coin-shape ...]
    python tools/coins/sheet.py                   (all of them on one picture)

Writes .local/coins/<coin>-<shape>.png, <coin>-<shape>-small.png and <coin>-<shape>.glb. The small picture is for a line
of text: the mark is bigger and it is seen face on. The marks are the coins' own, from a public-domain set (marks.py).

A coin faces +Z with +Y up, as three.js has it. Only its front half is made: the model shows the same half again, turned
round, for the back. No textures: the colours are in the mesh.
"""
import json
import math
import os
import struct
import sys
import time

import bpy
from mathutils import Euler, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(os.path.dirname(HERE)), ".local", "coins")
with open(os.path.join(HERE, "marks.json"), encoding="utf-8") as file:
    MARKS = json.load(file)

# the face's colour at the upper left and the lower right, and how wide the mark is, of the set's 32
COINS = {
    "usd": ("#86dc48", "#6fc634", 0.069),
    "usdt": ("#6ac6c6", "#469a9c", 0.0575),
    "usdc": ("#3f74c6", "#5290e2", 0.053),
    "btc": ("#ffd22c", "#ffab33", 0.0585),
    "eth": ("#7f86c2", "#494e80", 0.0505),
}
KINDS = [f"{name}-{shape}" for shape in ("round", "hex") for name in COINS if (name, shape) != ("usd", "hex")]
HALF = 0.115  # half the coin's thickness
SOFT = 0.055  # how far the bevel comes in
LINE = 0.026  # the light line inside it
DISH = 0.016  # how far the face sinks to its middle, so that light slides over it as it turns
RAISED = 0.034  # the mark, over the face
SHINE = 0.6  # of what plastic reflects: more lays a pale veil over the colours
WHITE = (1, 1, 1)
DARK = (0, 0, 0.01)


def linear(text):
    """#rrggbb as linear light."""
    values = [int(text[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values)


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def outline(shape, inset):
    """The coin's edge, `inset` of the way in: points and the way out from each."""
    if shape == "round":
        turns = [2 * math.pi * k / 96 for k in range(96)]
        return [((0.93 - inset) * math.cos(a), (0.93 - inset) * math.sin(a)) for a in turns]
    points, bend = [], 0.2  # a hexagon standing on a corner, its corners rounded
    for corner in range(6):
        middle = math.radians(90 + 60 * corner)
        out = 1.03 - bend / math.cos(math.radians(30))
        for k in range(11):
            a = middle + math.radians(-30 + 6 * k)
            points.append((out * math.cos(middle) + (bend - inset) * math.cos(a), out * math.sin(middle) + (bend - inset) * math.sin(a)))
    return points


class Mesh:
    def __init__(self):
        self.verts, self.colours, self.faces, self.smooth = [], [], [], []

    def add(self, point, colour):
        self.verts.append(point)
        self.colours.append(colour)
        return len(self.verts) - 1

    def object(self, name, sharp):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts, [], self.faces)
        mesh.polygons.foreach_set("use_smooth", self.smooth)
        paint = mesh.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
        paint.data.foreach_set("color", [c for colour in self.colours for c in (*colour, 1)])
        mesh.set_sharp_from_angle(angle=math.radians(sharp))
        ob = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def body(name, shape):
    """The front half, without the mark: side, bevel, light line, dished face."""
    first, last, _ = COINS[name]
    first, last = linear(first), linear(last)

    def tint(x, y):
        return mix(first, last, min(1, max(0, 0.5 + (0.45 * x - 0.85 * y) / 1.9)))

    made, rows = Mesh(), []
    steps = 6
    # inset, height, how much white is in the colour (under 0: how much dark)
    profile = [(0, 0, -0.35), (0, HALF - SOFT, -0.25)]
    profile += [(SOFT * (1 - math.cos(a)), HALF - SOFT + SOFT * math.sin(a), -0.25 + 0.55 * k / steps)
                for k in range(1, steps + 1) for a in [math.pi / 2 * k / steps]]
    profile += [(SOFT + LINE * 0.35, HALF, 0.30), (SOFT + LINE, HALF, 0)]
    for inset, z, white in profile:
        rows.append([made.add((x, y, z), mix(tint(x, y), WHITE if white > 0 else DARK, abs(white))) for x, y in outline(shape, inset)])
    for a, b in zip(rows, rows[1:]):
        for i in range(len(a)):
            j = (i + 1) % len(a)
            made.faces.append((a[i], a[j], b[j], b[i]))
    lip = outline(shape, SOFT + LINE)
    last_row = rows[-1]
    for share in (0.8, 0.55, 0.28):
        row = [made.add((x * share, y * share, HALF - DISH * (1 - share**2)), tint(x * share, y * share)) for x, y in lip]
        for i in range(len(row)):
            j = (i + 1) % len(row)
            made.faces.append((last_row[i], last_row[j], row[j], row[i]))
        last_row = row
    centre = made.add((0, 0, HALF - DISH), tint(0, 0))
    for i in range(len(last_row)):
        made.faces.append((centre, last_row[i], last_row[(i + 1) % len(last_row)]))
    made.smooth = [True] * len(made.faces)
    return made.object(name, 50), tint


def diamond(scale, tint):
    """Ether's: slopes that meet in a ridge, each side with its own share of white, as its flat drawing has them."""
    made = Mesh()
    top, left, right, low, ridge = (16.498, 4), (9, 16.22), (23.995, 16.22), (16.498, 20.573), (16.498, 12.872)
    left2, right2, notch, foot = (9, 17.617), (24, 17.616), (16.498, 21.968), (16.498, 27.995)
    edge, high = HALF + RAISED * 0.55, HALF + RAISED * 2.1

    def side(corners, white):
        points = [((x - 16.498) * scale, (16 - y) * scale, z) for (x, y), z in corners]
        colour = mix(tint(0, 0), WHITE, white)
        made.faces.append([made.add(point, colour) for point in points])

    side([(top, edge), (left, edge), (ridge, high)], 1)
    side([(top, edge), (ridge, high), (right, edge)], 0.72)
    side([(left, edge), (low, edge), (ridge, high)], 0.62)
    side([(low, edge), (right, edge), (ridge, high)], 0.34)
    side([(left2, edge), (foot, edge), (notch, high * 0.93)], 1)
    side([(foot, edge), (right2, edge), (notch, high * 0.93)], 0.66)
    for line in ((top, left, low, right), (left2, foot, right2, notch)):
        for a, b in zip(line, (*line[1:], line[0])):
            tall = [high * 0.93 if p is notch else edge for p in (a, b)]
            side([(a, HALF - DISH - 0.004), (b, HALF - DISH - 0.004), (b, tall[1]), (a, tall[0])], 0.7)
    made.smooth = [False] * len(made.faces)
    return made.object("mark", 5)


def mark(name, scale, tint):
    if name == "eth":
        return diamond(scale, tint)
    curve = bpy.data.curves.new("mark", "CURVE")
    curve.dimensions, curve.fill_mode = "2D", "BOTH"
    middle = [(max(c) + min(c)) / 2 for c in zip(*(point for line in MARKS[name] for point in line))]
    for line in MARKS[name]:
        spline = curve.splines.new("POLY")
        spline.points.add(len(line) - 1)
        spline.use_cyclic_u = True
        for knot, (x, y) in zip(spline.points, line):
            knot.co = ((x - middle[0]) * scale, (middle[1] - y) * scale, 0, 1)
    curve.extrude, curve.bevel_depth, curve.bevel_resolution, curve.offset = RAISED - 0.010, 0.010, 0, -0.006
    holder = bpy.data.objects.new("mark", curve)
    bpy.context.scene.collection.objects.link(holder)
    bpy.context.view_layer.update()
    letter = bpy.data.meshes.new_from_object(holder.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(holder)
    made = Mesh()
    for v in letter.vertices:
        made.add((v.co.x, v.co.y, v.co.z + HALF), WHITE)
    # Nobody sees its underside: that is inside the coin.
    made.faces = [tuple(p.vertices) for p in letter.polygons if max(letter.vertices[i].co.z for i in p.vertices) > 0.001]
    made.smooth = [True] * len(made.faces)
    return made.object("mark", 40)


def build(kind, small=False):
    name, shape = kind.split("-")
    front, tint = body(name, shape)
    return front, mark(name, COINS[name][2] * (1.2 if small else 1), tint)


def write_model(kind, parts):
    """The half coin as a small .glb: heights, widths and colours in 16 bits, directions in 8."""
    seen, order = {}, []
    for ob in parts:
        mesh = ob.data
        mesh.calc_loop_triangles()
        normals, paint = mesh.corner_normals, mesh.color_attributes["Color"].data
        for tri in mesh.loop_triangles:
            for loop, vertex in zip(tri.loops, tri.vertices):
                at = tuple(round(c / 1.05 * 32767) for c in mesh.vertices[vertex].co)
                way = tuple(round(c * 127) for c in normals[loop].vector)
                tint = tuple(round(c * 65535) for c in paint[vertex].color[:3])
                order.append(seen.setdefault((at, way, tint), len(seen)))
    ats, count, data, views = [at for at, _, _ in seen], len(seen), b"", []
    for raw, target, stride in (
        (b"".join(struct.pack("<4h", *at, 0) for at in ats), 34962, 8),
        (b"".join(struct.pack("<4b", *way, 0) for _, way, _ in seen), 34962, 4),
        (b"".join(struct.pack("<4H", *tint, 65535) for _, _, tint in seen), 34962, 8),
        (struct.pack(f"<{len(order)}H", *order), 34963, None),
    ):
        views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), "target": target}
                     | ({"byteStride": stride} if stride else {}))
        data += raw + b"\0" * (-len(raw) % 4)
    k = 1.05
    model = {
        "asset": {"version": "2.0"},
        "extensionsUsed": ["KHR_mesh_quantization", "KHR_materials_specular"], "extensionsRequired": ["KHR_mesh_quantization"],
        "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"name": kind, "children": [1, 2]}, {"mesh": 0, "scale": [k, k, k]},
                  {"mesh": 0, "scale": [k, k, k], "rotation": [0, 1, 0, 0]}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "COLOR_0": 2}, "indices": 3, "material": 0}]}],
        "materials": [{"name": "coin", "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.35},
                       "extensions": {"KHR_materials_specular": {"specularFactor": SHINE}}}],
        "buffers": [{"byteLength": len(data)}], "bufferViews": views,
        "accessors": [
            {"bufferView": 0, "componentType": 5122, "normalized": True, "count": count, "type": "VEC3",
             "min": [min(c) for c in zip(*ats)], "max": [max(c) for c in zip(*ats)]},
            {"bufferView": 1, "componentType": 5120, "normalized": True, "count": count, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5123, "normalized": True, "count": count, "type": "VEC4"},
            {"bufferView": 3, "componentType": 5123, "count": len(order), "type": "SCALAR"},
        ],
    }
    text = json.dumps(model, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    whole = struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data))
    whole += struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data
    with open(os.path.join(OUT, f"{kind}.glb"), "wb") as file:
        file.write(whole)
    print(f"{kind}.glb {len(whole) / 1000:.1f} kB, {len(order) // 3} triangles a side", flush=True)


def light(scene):
    """Soft and even, a little stronger from the upper left."""
    world = bpy.data.worlds.new("room")
    scene.world = world
    world.use_nodes = True
    back = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    back.inputs[0].default_value = (0.92, 0.95, 1, 1)
    back.inputs[1].default_value = 0.57
    for at, size, power in (((-3.4, 4.2, 4.4), (3.4, 3.4), 235), ((4.6, -1.0, 1.6), (0.8, 4.0), 70)):
        lamp = bpy.data.lights.new("box", "AREA")
        lamp.shape, lamp.size, lamp.size_y, lamp.energy = "RECTANGLE", *size, power
        ob = bpy.data.objects.new("box", lamp)
        ob.location = at
        ob.rotation_euler = (-Vector(at)).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(ob)


def satin():
    material = bpy.data.materials.new("coin")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    node, paint = next(n for n in nodes if n.type == "BSDF_PRINCIPLED"), nodes.new("ShaderNodeVertexColor")
    paint.layer_name = "Color"
    material.node_tree.links.new(paint.outputs["Color"], node.inputs["Base Color"])
    node.inputs["Roughness"].default_value = 0.35
    node.inputs["Specular IOR Level"].default_value = SHINE / 2
    return material


def main():
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    px, samples = int(args[0]) if args else 600, int(args[1]) if len(args) > 1 else 48
    start = time.time()
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"  # the graphics card is left to whoever is using it
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.threads_mode, scene.render.threads = "FIXED", 6
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    light(scene)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.angle = math.radians(24)
    scene.collection.objects.link(camera)
    scene.camera = camera
    material = satin()
    for kind in args[2:] or KINDS:
        for small in (False, True):
            parts = build(kind, small)
            if not small:
                write_model(kind, parts)
            holder = bpy.data.objects.new("holder", None)
            scene.collection.objects.link(holder)
            back = bpy.data.objects.new("back", parts[0].data)
            back.rotation_euler = (0, math.pi, 0)
            scene.collection.objects.link(back)
            for ob in (*parts, back):
                ob.parent = holder
            for ob in parts:
                ob.data.materials.append(material)
            holder.rotation_euler = Euler([math.radians(a) for a in ((0, 0, 0) if small else (-10, -28, 0))])
            camera.location = (0, 0, (4.75 if "round" in kind else 5.1) if small else 5.0 if "round" in kind else 5.25)
            scene.render.resolution_x = scene.render.resolution_y = 192 if small else px
            scene.render.filepath = os.path.join(OUT, f"{kind}{'-small' if small else ''}.png")
            bpy.ops.render.render(write_still=True)
            for ob in (*parts, back, holder):
                bpy.data.objects.remove(ob)
        print(f"{kind} {time.time() - start:.0f}s", flush=True)


main()
