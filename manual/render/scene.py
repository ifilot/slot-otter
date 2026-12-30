# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender side of the manual drawings: monochrome line art in the style of an
assembly manual (flat white and grey fills, black Freestyle outlines).

Run by render.py on a saved card scene, never directly:
    blender -b slot-otter-discrete.blend --python scene.py -- config.json

Frames, all in mm
-----------------
card frame   the frame of the saved Blender scenes, times 1000: the board lies
             flat, components face +Z, the ISA fingers point to -Y and the
             bracket with the micro-SD slot is at +X.
PC frame     the props of props.py: +Z up, the front of the computer faces -Y.
             CARD_TO_PC stands the card upright in a slot of the open case.
"""
import json
import math
import os
import sys
import time

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

START = time.time()
CFG = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import props  # noqa: E402

# --------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------
_materials = {}
_light_inputs = []   # the light direction of every shaded material: set per view


def material(grey, shade=True):
    """Flat emission material. With shade, faces turned away from a fixed
    light get one of two slightly darker tones (toon shading), which keeps the
    drawing flat but lets large white surfaces read as 3D."""
    key = (round(grey, 3), shade)
    if key in _materials:
        return _materials[key]
    mat = bpy.data.materials.new(f"grey_{grey:.2f}{'_s' if shade else ''}")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    links.new(emission.outputs[0], out.inputs["Surface"])
    if not shade:
        emission.inputs["Color"].default_value = (grey, grey, grey, 1)
        _materials[key] = mat
        return mat
    geometry = nodes.new("ShaderNodeNewGeometry")
    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    _light_inputs.append(dot.inputs[1])
    links.new(geometry.outputs["Normal"], dot.inputs[0])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    elements = ramp.color_ramp.elements
    levels = ((0.0, 0.84), (0.65, 0.93), (0.875, 1.0))
    elements[0].position, elements[1].position = levels[0][0], levels[1][0]
    elements.new(levels[2][0])
    for element, (_, value) in zip(elements, levels):
        v = value * grey
        element.color = (v, v, v, 1)
    remap = nodes.new("ShaderNodeMapRange")
    remap.inputs["From Min"].default_value = -1.0
    links.new(dot.outputs["Value"], remap.inputs["Value"])
    links.new(remap.outputs["Result"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], emission.inputs["Color"])
    _materials[key] = mat
    return mat


# --------------------------------------------------------------------------
# the card, from the saved scene
# --------------------------------------------------------------------------
COLLS, PARENTS, MEMBERS = {}, {}, {}
NOLINES = None


def new_group(name):
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    empty = bpy.data.objects.new(f"group_{name}", None)
    coll.objects.link(empty)
    COLLS[name], PARENTS[name], MEMBERS[name] = coll, empty, []


def add_mesh(name, bm, group, grey, shade=True, lines=True):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(material(grey, shade))
    obj = bpy.data.objects.new(name, mesh)
    (COLLS[group] if lines else NOLINES).objects.link(obj)
    obj.parent = PARENTS[group]
    MEMBERS[group].append(obj)
    return obj


def build_board(b):
    """The bare board from the KiCad outline, and the contacts of the ISA edge
    connector: not the exported mesh, whose hundreds of via holes and tracks
    would clutter a line drawing."""
    top, thick = 0.8, 1.6
    pts = CFG["outline"]
    bm = bmesh.new()
    upper = [bm.verts.new((x, y, top)) for x, y in pts]
    lower = [bm.verts.new((x, y, top - thick)) for x, y in pts]
    bm.faces.new(upper)
    bm.faces.new(list(reversed(lower)))
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((upper[i], lower[i], lower[j], upper[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    add_mesh("board", bm, "board", 1.0)
    b.boxes("fingers", [((x0, x1), (y0, y1), (top, top + 0.04)) for x0, x1, y0, y1 in CFG["fingers"]],
            0.82, shade=False)


def build_dip(b):
    """The address switch, set to 330h: 1, 2, 5 and 6 ON. ON is drawn at the
    usual side, away from pins 1-8 and the ISA fingers."""
    (x0, y0, z0), (x1, y1, z1) = CFG["dip_box"]
    b.boxes("dip", [((x0, x1), (y0, y1), (z0, z1))], 0.60)
    xs = [(x0 + x1) / 2 + (k - 3.5) * 2.54 for k in range(8)]
    mid = (y0 + y1) / 2
    b.boxes("dip_recess", [((x - 0.8, x + 0.8), (mid - 2.4, mid + 2.4), (z1, z1 + 0.05)) for x in xs],
            0.25, shade=False)
    b.boxes("dip_sliders", [((x - 0.65, x + 0.65), (mid + 0.1, mid + 2.2) if on else (mid - 2.2, mid - 0.1),
                             (z1, z1 + 1.0)) for x, on in zip(xs, CFG["dip_on"])], 1.0)


def build_card():
    """Join the thousands of single faces of the KiCad export per material and
    weld them, so that Freestyle sees solid parts instead of loose faces."""
    roles = CFG["roles"]
    sources = {}
    for obj in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        names = [s.material.name for s in obj.material_slots if s.material]
        name = names[0] if names else ""
        for prefix, role in CFG["object_roles"]:
            if prefix in obj.name:
                if role.get("kind") != "drop":
                    sources.setdefault((role["group"], prefix), (role, []))[1].append(obj)
                break
        else:
            role = roles.get(name.removeprefix("PCB material ").removesuffix(".001"))
            if role is None:
                print(f"NO ROLE {obj.name}: {name}", flush=True)
            elif role.get("kind") != "drop":
                sources.setdefault((role["group"], name), (role, []))[1].append(obj)

    scale = Matrix.Scale(1000.0, 4)
    built = []
    for (group, name), (role, objs) in sorted(sources.items(), key=lambda s: s[0]):
        verts, faces = [], []
        for obj in objs:
            matrix, first = scale @ obj.matrix_world, len(verts)
            verts += [matrix @ v.co for v in obj.data.vertices]
            faces += [[first + v for v in p.vertices] for p in obj.data.polygons]
        joined = bpy.data.meshes.new("joined")
        joined.from_pydata(verts, [], faces)
        bm = bmesh.new()
        bm.from_mesh(joined)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.002)
        if role.get("dip"):      # redrawn by build_dip
            lo, hi = (Vector(v) for v in CFG["dip_box"])
            bmesh.ops.delete(bm, context="FACES", geom=[
                f for f in bm.faces
                if lo.x - 0.1 < f.calc_center_median().x < hi.x + 0.1
                and lo.y - 0.1 < f.calc_center_median().y < hi.y + 0.1
                and f.calc_center_median().z > 0.6])
        bm.normal_update()
        built.append((f"{group}_{name}", bm, group, role))
    for name, bm, group, role in built:
        add_mesh(name, bm, group, role["grey"], role.get("shade", True), role.get("lines", True))


def build_scene():
    global NOLINES
    saved = list(bpy.context.scene.objects)
    NOLINES = bpy.data.collections.new("NoLines")   # drawn without outlines
    bpy.context.scene.collection.children.link(NOLINES)
    for group in ("board", "parts", "bracket", "screws", "sd", "laptop", "xt", "case", "covers", "schroef"):
        new_group(group)
    if CFG["with_card"]:
        build_card()
    bpy.data.batch_remove(saved)
    print(f"card built in {time.time() - START:.1f} s", flush=True)
    font = bpy.data.fonts.load(CFG["font"])
    mono = bpy.data.fonts.load(CFG["mono"])
    for group, build in (("board", build_board), ("parts", build_dip), ("sd", props.build_card), ("laptop", props.build_laptop),
                         ("xt", lambda b: props.build_xt(b, font, mono)),
                         ("case", props.build_open_case), ("covers", props.build_slot_covers),
                         ("schroef", lambda b: props.build_screw(b, *CFG["screw"]))):
        if group not in CFG["groups"]:
            continue
        builder = props.Builder(material, COLLS[group], NOLINES, PARENTS[group], font)
        build(builder)
        MEMBERS[group].extend(builder.objects)


# --------------------------------------------------------------------------
# render settings
# --------------------------------------------------------------------------
def setup_render():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    cycles = scene.cycles
    cycles.samples = CFG["samples"]
    cycles.use_denoising = False
    cycles.max_bounces = 0
    scene.render.film_transparent = True
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    scene.display_settings.display_device = "sRGB"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.resolution_percentage = 100
    world = bpy.data.worlds.new("white")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (1, 1, 1, 1)
    scene.world = world

    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
            prefs.refresh_devices()
            gpus = [d for d in prefs.devices if d.type == backend]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type == backend
                cycles.device = "GPU"
                print(f"Cycles on {backend}: {', '.join(d.name for d in gpus)}", flush=True)
                break
        except TypeError:
            continue
    else:
        cycles.device = "CPU"

    scene.render.use_freestyle = True
    scene.render.line_thickness_mode = "ABSOLUTE"
    layer = bpy.context.view_layer
    layer.use_freestyle = True
    fs = layer.freestyle_settings
    fs.mode = "EDITOR"
    fs.crease_angle = math.radians(CFG.get("crease_angle", 140))
    fs.use_culling = False
    fs.use_smoothness = False
    for lineset in list(fs.linesets):
        fs.linesets.remove(lineset)

    def lineset(name, kinds):
        ls = fs.linesets.new(name)
        ls.select_by_visibility = True
        ls.visibility = "VISIBLE"
        ls.select_by_edge_types = True
        for attr in ("select_silhouette", "select_border", "select_crease", "select_ridge_valley",
                     "select_suggestive_contour", "select_material_boundary", "select_contour",
                     "select_external_contour", "select_edge_mark"):
            setattr(ls, attr, attr in kinds)
        ls.select_by_collection = True
        ls.collection = NOLINES
        ls.collection_negation = "EXCLUSIVE"
        style = ls.linestyle
        style.color = (0, 0, 0)
        style.caps = "ROUND"
        style.thickness_position = "CENTER"
        style.use_chaining = True
        style.chaining = "PLAIN"
        return ls

    return (lineset("outline", {"select_silhouette", "select_border", "select_external_contour",
                                "select_contour"}),
            lineset("detail", {"select_crease", "select_material_boundary"}))


# --------------------------------------------------------------------------
# views
# --------------------------------------------------------------------------
CARD_GROUPS = ("board", "parts", "bracket", "screws")


def placement(spec):
    m = Matrix.Scale((spec or {}).get("scale", 1.0), 4)
    for axis, degrees in (spec or {}).get("rotate", []):
        m = Matrix.Rotation(math.radians(degrees), 4, axis) @ m
    return Matrix.Translation((spec or {}).get("at", (0, 0, 0))) @ m


def place_groups(view):
    """Pose every group; returns the matrix of the Slot-otter card."""
    card = view.get("card", {})
    root = props.slot_matrix(card.get("lift", 0.0)) if card.get("in_pc") else placement(card)
    explode = view.get("explode", {})
    for group in CARD_GROUPS:
        PARENTS[group].matrix_world = root @ Matrix.Translation(explode.get(group, (0, 0, 0)))
    for group in ("laptop", "xt", "case", "covers", "schroef"):
        PARENTS[group].matrix_world = placement(view.get("place", {}).get(group))
    sd = view.get("sd", {})
    if "gap" in sd:      # in front of the slot, contacts first and facing the board
        x, y, z = CFG["sd_slot"]
        PARENTS["sd"].matrix_world = (root @ Matrix.Translation((x + sd["gap"], y, z))
                                      @ Matrix.Rotation(math.pi, 4, "Y"))
    else:
        PARENTS["sd"].matrix_world = placement(sd)
    return root


def visible_points(objs):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    pts = []
    for obj in objs:
        ev = obj.evaluated_get(depsgraph)
        pts += [ev.matrix_world @ Vector(c) for c in ev.bound_box]
    return pts


def resolve_anchor(spec, root):
    if "card" in spec:
        return root @ Vector(spec["card"])
    if "sd" in spec:
        return PARENTS["sd"].matrix_world @ Vector(spec["sd"])
    return Vector(spec["world"])


def render_view(view, outline, detail):
    scene = bpy.context.scene
    root = place_groups(view)
    shown = set(view["groups"])
    objs = []
    for group, members in MEMBERS.items():
        for obj in members:
            obj.hide_render = group not in shown
            if group in shown:
                objs.append(obj)
    bpy.context.view_layer.update()

    z = Vector(view["direction"]).normalized()
    x = Vector(view.get("up", (0, 0, 1))).cross(z).normalized()
    y = z.cross(x)
    everything = visible_points(objs)
    if "fit" in view:      # a fixed box: crops what lies outside
        lo, hi = view["fit"]
        frame = root if view.get("fit_card") else Matrix.Identity(4)
        pts = [frame @ Vector((a, b, c)) for a in (lo[0], hi[0]) for b in (lo[1], hi[1])
               for c in (lo[2], hi[2])]
    else:
        pts = everything
    us, vs = [p.dot(x) for p in pts], [p.dot(y) for p in pts]
    ws = [p.dot(z) for p in everything]
    width, height = max(us) - min(us), max(vs) - min(vs)
    pad = view.get("margin", 0.02) * max(width, height)
    width, height = width + 2 * pad, height + 2 * pad
    res_x = int(round(view["print_mm"] * CFG["px_per_mm"]))
    res_y = int(round(res_x * height / width))
    centre = (x * ((max(us) + min(us)) / 2) + y * ((max(vs) + min(vs)) / 2) + z * (max(ws) + 200))

    cam_data = bpy.data.cameras.new(view["name"])
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.ortho_scale = width
    cam_data.clip_start = 1
    cam_data.clip_end = (max(ws) - min(ws)) + 400
    cam = bpy.data.objects.new(view["name"], cam_data)
    scene.collection.objects.link(cam)
    cam.matrix_world = Matrix.Translation(centre) @ Matrix((x, y, z)).transposed().to_4x4()
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = res_x, res_y

    light = (0.3 * x + 0.5 * y + 0.81 * z).normalized()
    for socket in _light_inputs:
        socket.default_value = light
    px = CFG["px_per_mm"]
    outline.linestyle.thickness = view.get("outline_mm", CFG["outline_mm"]) * px
    detail.linestyle.thickness = view.get("detail_mm", CFG["detail_mm"]) * px
    bpy.context.view_layer.update()

    anchors = {}
    for name, spec in view.get("anchors", {}).items():
        c = world_to_camera_view(scene, cam, resolve_anchor(spec, root))
        anchors[name] = [round(c.x, 5), round(c.y, 5)]
    path = f"{CFG['out_dir']}/{view['file']}"
    scene.render.filepath = path + ".png"
    print(f"Rendering {view['file']} at {res_x} x {res_y}", flush=True)
    bpy.ops.render.render(write_still=True)
    with open(path + ".json", "w", encoding="utf-8") as f:
        json.dump({"name": view["file"], "size": [res_x, res_y], "anchors": anchors}, f, indent=1)
    bpy.data.objects.remove(cam, do_unlink=True)
    print(f"done after {time.time() - START:.1f} s", flush=True)


def main():
    build_scene()
    outline, detail = setup_render()
    for view in CFG["views"]:
        render_view(view, outline, detail)


if __name__ == "__main__":
    main()
