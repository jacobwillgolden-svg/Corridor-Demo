"""The five coins: one shape, five metals and marks. Makes each coin's picture and its small model.

    python tools/coins/font.py                    (once: the letters' font, for Blender)
    blender -b --factory-startup --python-exit-code 1 -P tools/coins/coins.py -- [px] [samples] [coin ...]
    python tools/coins/sheet.py                   (all five on one picture)

Writes .local/coins/<coin>.png, <coin>-small.png and <coin>.glb. The small picture is a cut of its own for a line of
text: a bigger mark, a thin rim, no beads and no pattern, nearly face on. The marks are our own, drawn in the page's font, not any company's logo.

A coin is 1 in radius and faces +Z with +Y up, as three.js has it. Only its front half is made: the model shows the
same half again, turned round, for the back. No textures: the pattern in the field is in the mesh, so it glints as the
coin turns.
"""
import json
import math
import os
import struct
import sys
import time

import bpy
from mathutils import Euler, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, ".local", "coins")
FONT = os.path.join(OUT, "mark.ttf")

# mark, how tall it stands, the metal (rim, mark, beads, edge), the field behind the mark, the field's pattern
COINS = {
    "usd": ("$", 1.02, "#e4ebf2", "#1f8a4c", "rays"),
    "usdt": ("T", 0.94, "#8af0d6", "#07493e", "rings"),
    "usdc": ("U", 0.94, "#74b4ff", "#173f94", "twist"),
    "btc": ("\u20bf", 1.04, "#ffc06a", "#7d3f12", "rays"),
    "eth": ("\u039e", 0.90, "#dfe3ff", "#343c86", "facets"),
}
AROUND = 96  # segments round the face
REEDS = 80  # grooves on the edge
BEADS = 44
FIELD = 0.045  # the field's height over the coin's middle
HALF = 0.1  # half the edge's height

METAL, GROUND = 0, 1


def colour(text):
    """#rrggbb as linear light."""
    values = [int(text[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values]


class Shape:
    def __init__(self):
        self.verts, self.faces, self.metals, self.smooth = [], [], [], []

    def face(self, corners, metal, smooth=True):
        self.faces.append(corners)
        self.metals.append(metal)
        self.smooth.append(smooth)

    def rings(self, profile, metal, centre=False, lift=None):
        """Turns (radius, height) pairs, from the middle outward, about Z."""
        rows = []
        for row, (r, z) in enumerate(profile):
            rows.append(len(self.verts))
            for i in range(AROUND):
                a = 2 * math.pi * i / AROUND
                self.verts.append((r * math.cos(a), r * math.sin(a), z + (lift(i, row) if lift else 0)))
        for a, b in zip(rows, rows[1:]):
            for i in range(AROUND):
                j = (i + 1) % AROUND
                self.face((a + i, b + i, b + j, a + j), metal)
        if centre:
            self.verts.append((0, 0, profile[0][1]))
            for i in range(AROUND):
                self.face((len(self.verts) - 1, rows[0] + i, rows[0] + (i + 1) % AROUND), metal)


def field_lift(pattern):
    """The field's low relief. Four steps to a wave, so that its slopes and not only its tops catch the light."""
    wave = (0, 1, 0, -1)
    if pattern == "rays":
        return lambda i, row: 0.007 * wave[i % 4] * min(1, row / 3)
    if pattern == "twist":
        return lambda i, row: 0.007 * wave[(i + row) % 4] * min(1, row / 3)
    if pattern == "rings":
        return lambda i, row: 0.006 * wave[row % 4]
    # facets: eight flat sides, meeting in ridges
    side = AROUND // 8
    return lambda i, row: 0.03 * (abs((i % side) - side / 2) / (side / 2) - 0.5) * row / 8


def build(name, small=False):
    mark, tall, _, _, pattern = COINS[name]
    shape = Shape()
    if small:
        tall *= 1.24
    # The field, under the mark.
    steps = 12 if pattern == "rings" else 8
    reach = 0.84 if small else 0.70
    shape.rings([(0.04 + (reach - 0.04) * k / steps, FIELD) for k in range(steps + 1)], GROUND, True,
                None if small else field_lift(pattern))
    # The ledge the beads sit on, then the rim: up, over a soft crown, and down to the edge.
    ledge = [(0.84, FIELD - 0.012)] if small else [(0.70, FIELD - 0.012), (0.715, FIELD + 0.012), (0.815, FIELD + 0.012)]
    crown = [(0.86, 0.112), (0.88, 0.124)] if small else [(0.838, 0.112), (0.862, 0.124)]
    shape.rings([*ledge, *crown, (0.91, 0.130), (0.958, 0.126), (0.984, 0.115), (0.997, HALF), (0.965, HALF - 0.01)], METAL)
    for k in range(0 if small else BEADS):
        a = 2 * math.pi * k / BEADS
        x, y, size = 0.766 * math.cos(a), 0.766 * math.sin(a), 0.031
        first = len(shape.verts)
        for r, z in ((1, 0), (0.72, 0.62)):
            for i in range(6):
                b = a + 2 * math.pi * i / 6
                shape.verts.append((x + size * r * math.cos(b), y + size * r * math.sin(b), FIELD + 0.01 + size * z))
        shape.verts.append((x, y, FIELD + 0.01 + size * 0.92))
        for i in range(6):
            j = (i + 1) % 6
            shape.face((first + i, first + j, first + 6 + j, first + 6 + i), METAL)
            shape.face((first + 6 + i, first + 6 + j, first + 12), METAL)
    # The top half of the reeded edge: each groove a flat-sided notch.
    n = REEDS * 2
    first = len(shape.verts)
    for i in range(n):
        a = 2 * math.pi * i / n
        r = 0.994 if i % 2 else 0.962
        for z in (0, HALF):
            shape.verts.append((r * math.cos(a), r * math.sin(a), z))
    for i in range(n):
        j = (i + 1) % n
        shape.face((first + 2 * i, first + 2 * j, first + 2 * j + 1, first + 2 * i + 1), METAL, False)

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(shape.verts, [], shape.faces)
    mesh.polygons.foreach_set("material_index", shape.metals)
    mesh.polygons.foreach_set("use_smooth", shape.smooth)
    half = bpy.data.objects.new(name, mesh)

    # The mark: a letter with a chamfered shoulder, standing as high as the rim.
    curve = bpy.data.curves.new("mark", "FONT")
    curve.body = mark
    curve.font = bpy.data.fonts.load(FONT, check_existing=True)
    curve.align_x, curve.align_y = "CENTER", "CENTER"
    curve.resolution_u = 3
    curve.extrude, curve.bevel_depth, curve.bevel_resolution, curve.offset = 0.03, 0.022, 1, -0.012
    text = bpy.data.objects.new("mark", curve)
    bpy.context.scene.collection.objects.link(text)
    bpy.context.view_layer.update()
    letter = bpy.data.meshes.new_from_object(text.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(text)
    xs, ys, zs = zip(*(v.co for v in letter.vertices))
    k = tall / (max(ys) - min(ys))
    middle = Vector(((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, max(zs)))
    for v in letter.vertices:
        v.co = Vector(((v.co.x - middle.x) * k, (v.co.y - middle.y) * k, 0.128 + (v.co.z - middle.z)))
    # Its underside is inside the coin: nobody sees it.
    keep = [p for p in letter.polygons if max(letter.vertices[i].co.z for i in p.vertices) > FIELD + 0.012]
    top = bpy.data.meshes.new("mark")
    top.from_pydata([v.co for v in letter.vertices], [], [tuple(p.vertices) for p in keep])
    top.polygons.foreach_set("use_smooth", [True] * len(keep))
    face = bpy.data.objects.new("mark", top)

    for ob in (half, face):
        bpy.context.scene.collection.objects.link(ob)
        ob.data.set_sharp_from_angle(angle=math.radians(38))
    return half, face


def metals(name):
    _, _, metal, field, _ = COINS[name]
    made = []
    for key, tint, rough in (("metal", metal, 0.24), ("field", field, 0.4)):
        material = bpy.data.materials.new(f"{name}-{key}")
        material.use_nodes = True
        node = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        node.inputs["Base Color"].default_value = (*colour(tint), 1)
        node.inputs["Metallic"].default_value = 1
        node.inputs["Roughness"].default_value = rough
        made.append(material)
    return made


def write_model(name, parts):
    """The half coin as a small .glb: heights and widths in 16 bits, directions in 8, no textures."""
    groups = {METAL: ({}, []), GROUND: ({}, [])}
    for ob in parts:
        mesh = ob.data
        mesh.calc_loop_triangles()
        normals = mesh.corner_normals
        for tri in mesh.loop_triangles:
            seen, order = groups[mesh.polygons[tri.polygon_index].material_index]
            for loop, vertex in zip(tri.loops, tri.vertices):
                at = tuple(round(c * 32767 / 1.01) for c in mesh.vertices[vertex].co)
                way = tuple(round(c * 127) for c in normals[loop].vector)
                order.append(seen.setdefault((at, way), len(seen)))
    data, views, accessors, primitives = b"", [], [], []

    def view(raw, target, stride=None):
        nonlocal data
        views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), "target": target}
                     | ({"byteStride": stride} if stride else {}))
        data += raw + b"\0" * (-len(raw) % 4)
        return len(views) - 1

    for metal, (seen, order) in groups.items():
        ats = [at for at, _ in seen]
        count = len(accessors)
        accessors += [
            {"bufferView": view(b"".join(struct.pack("<4h", *at, 0) for at in ats), 34962, 8), "componentType": 5122,
             "normalized": True, "count": len(ats), "type": "VEC3",
             "min": [min(c) for c in zip(*ats)], "max": [max(c) for c in zip(*ats)]},
            {"bufferView": view(b"".join(struct.pack("<4b", *way, 0) for _, way in seen), 34962, 4),
             "componentType": 5120, "normalized": True, "count": len(ats), "type": "VEC3"},
            {"bufferView": view(struct.pack(f"<{len(order)}H", *order), 34963), "componentType": 5123,
             "count": len(order), "type": "SCALAR"},
        ]
        primitives.append({"attributes": {"POSITION": count, "NORMAL": count + 1}, "indices": count + 2, "material": metal})
    _, _, metal, field, _ = COINS[name]
    k = 1.01
    model = {
        "asset": {"version": "2.0"},
        "extensionsUsed": ["KHR_mesh_quantization"],
        "extensionsRequired": ["KHR_mesh_quantization"],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": name, "children": [1, 2]}, {"mesh": 0, "scale": [k, k, k]},
                  {"mesh": 0, "scale": [k, k, k], "rotation": [0, 1, 0, 0]}],
        "meshes": [{"primitives": primitives}],
        "materials": [{"name": key, "pbrMetallicRoughness": {
            "baseColorFactor": [round(c, 4) for c in colour(tint)] + [1], "metallicFactor": 1, "roughnessFactor": rough}}
            for key, tint, rough in (("metal", metal, 0.24), ("field", field, 0.4))],
        "buffers": [{"byteLength": len(data)}],
        "bufferViews": views,
        "accessors": accessors,
    }
    text = json.dumps(model, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    whole = struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data))
    whole += struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data
    with open(os.path.join(OUT, f"{name}.glb"), "wb") as file:
        file.write(whole)
    print(f"{name}.glb {len(whole) / 1000:.1f} kB, {sum(len(o) for _, o in groups.values()) // 3} triangles a side", flush=True)


def light(scene):
    """A dark room with soft boxes: metal is only as good as what it has to reflect."""
    world = bpy.data.worlds.new("room")
    scene.world = world
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    back = next(n for n in nodes if n.type == "BACKGROUND")
    where, split = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ")
    ramp = nodes.new("ShaderNodeValToRGB")
    links.new(where.outputs["Generated"], split.inputs[0])
    links.new(split.outputs["Y"], ramp.inputs[0])
    links.new(ramp.outputs["Color"], back.inputs[0])
    stops = ramp.color_ramp.elements
    stops[0].position, stops[0].color = 0.0, (0.10, 0.13, 0.18, 1)
    stops[1].position, stops[1].color = 0.75, (0.50, 0.55, 0.62, 1)
    for at, size, power, tint in (
        ((-3.2, 3.6, 4.6), (3.2, 2.2), 290, (1, 0.97, 0.92)),  # the key, upper left
        ((4.2, 0.6, 2.4), (0.8, 4.5), 130, (0.80, 0.90, 1)),  # a strip on the right, along the rim
        ((0.4, -4.4, 3.0), (4.0, 0.7), 70, (0.75, 0.88, 1)),  # a low one, for the bottom edge
    ):
        lamp = bpy.data.lights.new("box", "AREA")
        lamp.shape, lamp.size, lamp.size_y, lamp.energy, lamp.color = "RECTANGLE", *size, power, tint
        ob = bpy.data.objects.new("box", lamp)
        ob.location = at
        ob.rotation_euler = (-Vector(at)).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(ob)
    # From behind the camera, for the small pictures only: their letters have to be bright all the way down.
    lamp = bpy.data.lights.new("front", "AREA")
    lamp.shape, lamp.size, lamp.energy = "SQUARE", 7, 520
    front = bpy.data.objects.new("front", lamp)
    front.location = (0, -0.6, 7)
    scene.collection.objects.link(front)
    return front


def main():
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    px, samples = int(args[0]) if args else 640, int(args[1]) if len(args) > 1 else 64
    start = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"  # the graphics card is left to whoever is using it
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.threads_mode, scene.render.threads = "FIXED", 6
    scene.render.resolution_x = scene.render.resolution_y = px
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    front = light(scene)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.angle = math.radians(24)
    camera.location = (0, 0, 5.05)
    scene.collection.objects.link(camera)
    scene.camera = camera
    for name in args[2:] or COINS:
        made = metals(name)
        for small in (False, True):
            parts = build(name, small)
            if not small:
                write_model(name, parts)
            holder = bpy.data.objects.new("holder", None)
            scene.collection.objects.link(holder)
            for ob in parts:
                for material in made:
                    ob.data.materials.append(material)
                ob.parent = holder
            back = bpy.data.objects.new("back", parts[0].data)
            back.rotation_euler = (0, math.pi, 0)
            back.parent = holder
            scene.collection.objects.link(back)
            holder.rotation_euler = Euler([math.radians(a) for a in ((-5, -13, 0) if small else (-13, -28, 0))])
            front.hide_render = not small
            camera.location.z = 4.95 if small else 5.05
            scene.render.resolution_x = scene.render.resolution_y = 192 if small else px
            scene.render.filepath = os.path.join(OUT, f"{name}{'-small' if small else ''}.png")
            bpy.ops.render.render(write_still=True)
            for ob in (*parts, back, holder):
                bpy.data.objects.remove(ob)
        print(f"{name} {time.time() - start:.0f}s", flush=True)


main()
