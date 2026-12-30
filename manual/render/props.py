# SPDX-License-Identifier: GPL-3.0-or-later
"""Props for the pictograms, built in Blender: an IBM PC/XT style
computer with a monitor, the same computer with its cover off, a laptop and a
micro-SD card. Imported by scene.py. The builder and the laptop come from
the manual of the P2000T SD-card cartridge.

All sizes in mm, Blender coordinates: +Z up, the front of each object faces -Y.

computer   x -250..250, y -205..205, z 0..140. The eight ISA slots are at the
           left rear, the power supply at the right rear.
laptop     x 0..300, y 0..205, base 13 thick, lid tilted back.
card       a micro-SD card: x -15..0 with the contact end at x 0, y -5.5..5.5,
           z -0.5..0.5 with the contacts on the +z face.
screw      underside of the head at z 0, shank down to z -6.35.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

DARK = 0.50
CARD_GREY = 0.20                   # body of the micro-SD card
HEAD = 0.90                        # zinc plated screws
W, D, H = 250.0, 205.0, 140.0      # half width, half depth and height of the case
BOARD_Z = 12.0                     # top of the motherboard
SLOT_X = [-205.0 + 20.3 * k for k in range(8)]
CARD_SLOT = 4                      # the slot the Slot-otter card goes in
REAR = 188.0                       # rear wall behind the slots, recessed
LEDGE = 120.0                      # the brackets are screwed onto this ledge
CARD_PLATE_X = 47.4                # card frame: outer face of the bracket ...
CARD_TAB_Y = 59.3                  # ... and the underside of its screw tab
BRACKET_MID = 4.2                  # middle of the bracket, from the slot line


def slot_matrix(lift=0.0):
    """Card frame -> PC frame: bracket to the rear, fingers down, components to
    the right as seen from the front (towards the power supply)."""
    m = Matrix(((0, 0, 1, SLOT_X[CARD_SLOT]),
                (1, 0, 0, REAR - CARD_PLATE_X),
                (0, 1, 0, LEDGE - CARD_TAB_Y + lift),
                (0, 0, 0, 1)))
    return m


class Builder:
    """Makes meshes in one collection, painted with scene.py's materials."""

    def __init__(self, material, coll, nolines, parent, font=None):
        self.font = font
        self.material, self.coll, self.nolines, self.parent = material, coll, nolines, parent
        self.objects = []

    def _link(self, name, mesh, grey, shade, lines, matrix, bevel):
        obj = bpy.data.objects.new(name, mesh)
        (self.coll if lines else self.nolines).objects.link(obj)
        obj.parent = self.parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_basis = matrix
        mesh.materials.append(self.material(grey, shade))
        if bevel:
            mod = obj.modifiers.new("bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method = bevel, 3, "ANGLE"
        self.objects.append(obj)
        return obj

    def boxes(self, name, boxes, grey, shade=True, lines=True, matrix=None, bevel=0.0):
        """One mesh of axis-aligned boxes ((x0, x1), (y0, y1), (z0, z1))."""
        bm = bmesh.new()
        for (x0, x1), (y0, y1), (z0, z1) in boxes:
            geom = bmesh.ops.create_cube(bm, size=1.0)["verts"]
            bmesh.ops.scale(bm, vec=(x1 - x0, y1 - y0, z1 - z0), verts=geom)
            bmesh.ops.translate(bm, vec=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), verts=geom)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        return self._link(name, mesh, grey, shade, lines, matrix or Matrix.Identity(4), bevel)

    def prism(self, name, profile, x0, x1, grey, shade=True, bevel=0.0, axis="x"):
        """Extrude a profile from x0 to x1: a (y, z) profile along X, or with
        axis 'y' an (x, z) profile along Y."""
        bm = bmesh.new()
        if axis == "x":
            ring0 = [bm.verts.new((x0, y, z)) for y, z in profile]
            ring1 = [bm.verts.new((x1, y, z)) for y, z in profile]
        else:
            ring0 = [bm.verts.new((x, x0, z)) for x, z in profile]
            ring1 = [bm.verts.new((x, x1, z)) for x, z in profile]
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)
        n = len(profile)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        return self._link(name, mesh, grey, shade, True, Matrix.Identity(4), bevel)

    def plate(self, name, ring0, z0, z1, grey, shade=True, lines=True, matrix=None, ring1=None):
        """A flat part: an (x, y) outline from z0 to z1, there with another
        outline of as many points if ring1 is given."""
        bm = bmesh.new()
        low = [bm.verts.new((x, y, z0)) for x, y in ring0]
        high = [bm.verts.new((x, y, z1)) for x, y in ring1 or ring0]
        bm.faces.new(list(reversed(low)))
        bm.faces.new(high)
        for i in range(len(low)):
            j = (i + 1) % len(low)
            bm.faces.new((low[i], low[j], high[j], high[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        return self._link(name, mesh, grey, shade, lines, matrix or Matrix.Identity(4), 0)

    def text(self, name, body, font, size, matrix, grey, extrude=0.2):
        curve = bpy.data.curves.new(name, "FONT")
        curve.body, curve.font, curve.size = body, font, size
        curve.align_x, curve.align_y = "CENTER", "CENTER"
        curve.extrude = extrude
        obj = bpy.data.objects.new(name, curve)
        self.nolines.objects.link(obj)
        obj.parent = self.parent
        obj.matrix_basis = matrix
        curve.materials.append(self.material(grey, False))
        self.objects.append(obj)
        return obj

    def subtract(self, obj, cutter_boxes):
        cutter = self.boxes(obj.name + "_cut", cutter_boxes, 1.0)
        self.objects.remove(cutter)
        cutter.hide_render = True
        cutter.display_type = "WIRE"
        mod = obj.modifiers.new("cut", "BOOLEAN")
        mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", cutter
        # the boolean first, then the bevel
        if "bevel" in obj.modifiers:
            obj.modifiers.move(len(obj.modifiers) - 1, 0)



def build_laptop(b):
    b.boxes("base", [((0, 300), (0, 205), (0, 13))], 1.0, bevel=3)
    b.boxes("keyplate", [((22, 278), (88, 190), (13, 13.5))], 0.82)
    keys = [((24.5 + c * 18, 24.5 + c * 18 + 15), (93 + r * 18.5, 93 + r * 18.5 + 14), (13.5, 15))
            for r in range(5) for c in range(14)]
    b.boxes("keys", keys, 1.0)
    b.boxes("touchpad", [((105, 195), (18, 76), (13, 13.4))], 0.9)
    # card reader slot in the right side wall
    b.boxes("reader", [((299.5, 300.2), (40, 56), (5.5, 7.5))], 0.4, shade=False)

    tilt = Matrix.Translation((0, 200, 13)) @ Matrix.Rotation(math.radians(-16), 4, "X")
    b.boxes("lid", [((0, 300), (0, 7), (0, 200))], 1.0, matrix=tilt, bevel=3)
    b.boxes("screen", [((12, 288), (-0.4, 0), (14, 188))], 0.35, shade=False, matrix=tilt)
    # a file window on the screen: a title bar, icons and names
    b.boxes("window", [((40, 260), (-0.7, -0.4), (40, 170))], 1.0, shade=False, matrix=tilt)
    b.boxes("titlebar", [((40, 260), (-0.9, -0.7), (158, 170))], 0.6, shade=False, matrix=tilt)
    rows = list(range(132, 44, -18))
    b.boxes("icons", [((52, 64), (-0.9, -0.7), (z, z + 10)) for z in rows], 0.55, shade=False,
            matrix=tilt)
    b.boxes("names", [((72, 72 + w), (-0.9, -0.7), (z + 3, z + 7))
                      for z, w in zip(rows, (120, 90, 140, 70, 110))], 0.75, shade=False,
            matrix=tilt)


# --------------------------------------------------------------------------
# micro-SD card
# --------------------------------------------------------------------------
def rounded(corners, steps=6):
    """Outline from (x, y, radius) corners, with the corners rounded off."""
    out, n = [], len(corners)
    for i, (x, y, r) in enumerate(corners):
        p = Vector((x, y))
        if not r:
            out.append((x, y))
            continue
        a = (Vector(corners[i - 1][:2]) - p).normalized()
        c = (Vector(corners[(i + 1) % n][:2]) - p).normalized()
        half = a.angle(c) / 2
        middle = p + (a + c).normalized() * (r / math.sin(half))
        start = p + a * (r / math.tan(half)) - middle
        end = p + c * (r / math.tan(half)) - middle
        turn = math.atan2(start.x * end.y - start.y * end.x, start.dot(end))
        for k in range(steps + 1):
            t = turn * k / steps
            out.append((middle.x + start.x * math.cos(t) - start.y * math.sin(t),
                        middle.y + start.x * math.sin(t) + start.y * math.cos(t)))
    return out


def build_card(b):
    """micro-SD card, contact end at x 0, contacts on the +z face, label on the
    -z face. Sizes from the case drawing in card makers' data sheets: 15 x 11
    mm, 9.7 mm wide at the contacts, 0.7 mm thick and 1.0 mm at the grip."""
    label = -0.2                                    # the label face
    body = rounded([(0, -5.5, 0.8), (0, 4.2, 0.8), (-5.1, 4.2, 0.3), (-6.4, 5.5, 0.3),
                    (-7.9, 5.5, 0.2), (-7.9, 4.8, 0.2), (-9.1, 4.8, 0.2), (-9.8, 5.5, 0.2),
                    (-15, 5.5, 0.8), (-15, -5.5, 0.8)])
    b.plate("card", body, label, 0.5, CARD_GREY)

    # the curved ridge you push with your finger
    def grip(top, back):
        arc = [(top - 0.75 * (y / 5.5) ** 2, y) for y in [-5.5 + 11 * k / 16 for k in range(17)]]
        return arc + rounded([(back, 5.5, 0.8), (back, -5.5, 0.8), (0, -5.5, 0), (0, 5.5, 0)])[:14]
    b.plate("card_grip", grip(-13.1, -15), label, -0.5, CARD_GREY, ring1=grip(-13.2, -15))

    # printed label: a light panel with the size, and an arrow to the contacts
    panel = rounded([(-1.0, -4.7, 0.5), (-1.0, 3.3, 0.5), (-5.4, 3.3, 0.3), (-6.7, 4.0, 0.3),
                     (-12.3, 4.0, 0.5), (-12.3, -4.7, 0.5)])
    b.plate("card_label", panel, label - 0.02, label, 0.97, shade=False)
    b.plate("card_arrow", [(-1.7, -0.7), (-3.3, 0.5), (-3.3, -1.9)], label - 0.04, label - 0.02,
            0.12, shade=False, lines=False)
    flip = Matrix.Rotation(math.pi, 4, "Y")         # readable with the contacts to the left
    for name, body_text, size, x, y in (("card_size", "8", 5.4, -6.0, -0.6), ("card_unit", "GB", 2.7, -9.6, -1.45)):
        b.text(name, body_text, b.font, size, Matrix.Translation((x, y, label - 0.04)) @ flip, 0.12,
               extrude=0.02)

    # eight contacts; the supply pins 4 and 6, counted from the shoulder, are longer
    for name, long in (("card_contacts", False), ("card_contacts_long", True)):
        b.boxes(name, [((-3.95, -0.7 if long else -1.0), (4.55 - n * 1.1 - 0.4 + 0.3, 4.55 - n * 1.1 + 0.4 + 0.3),
                        (0.5, 0.53)) for n in range(1, 9) if (n in (4, 6)) == long], 0.97, shade=False, lines=False)


# --------------------------------------------------------------------------
# the screw of an expansion slot
# --------------------------------------------------------------------------
def circle(radius, n=48, phase=0.0):
    return [(radius * math.cos(2 * math.pi * k / n + phase), radius * math.sin(2 * math.pi * k / n + phase))
            for k in range(n)]


def cross(half, arm):
    return [(half, -arm), (half, arm), (arm, arm), (arm, half), (-arm, half), (-arm, arm),
            (-half, arm), (-half, -arm), (-arm, -arm), (-arm, -half), (arm, -half), (arm, -arm)]


def screw_head(b, name, at=(0, 0, 0), spin=0.0, recess=False):
    """Head of a PC case screw: a 1/4 inch hexagon with a fixed washer and a
    Phillips recess, really cut out (close-ups) or painted on (small)."""
    m = Matrix.Translation(at) @ Matrix.Rotation(spin, 4, "Z")
    b.plate(name + "_washer", circle(4.1), 0, 0.8, HEAD, matrix=m)
    hexagon = b.plate(name + "_hex", circle(3.175 / math.cos(math.pi / 6), 6), 0.8, 3.1, HEAD, matrix=m)
    disc = b.plate(name + "_top", circle(2.85), 3.1, 3.13, HEAD, matrix=m)
    if recess:
        cutter = b.plate(name + "_cut", cross(1.95, 0.5), 2.6, 5, HEAD, matrix=m)
        b.objects.remove(cutter)
        cutter.hide_render = True
        for obj in (hexagon, disc):
            mod = obj.modifiers.new("cut", "BOOLEAN")
            mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", cutter
        b.plate(name + "_floor", cross(1.94, 0.49), 2.55, 2.65, 0.2, shade=False, lines=False, matrix=m)
    else:
        b.plate(name + "_cross", cross(1.95, 0.55), 3.13, 3.17, 0.1, shade=False, lines=False, matrix=m)


def build_screw(b, turns=8, recess=True):
    """The 6-32 UNC x 1/4 inch screw that holds an ISA bracket: underside of the
    head at z 0, thread down to z -6.35. Fewer turns draw a coarser thread."""
    screw_head(b, "screw", spin=math.radians(12), recess=recess)
    length, major, minor, n = 6.35, 1.75, 1.3, 32
    pitch = length / turns
    bm = bmesh.new()
    crest, root = [], []
    for i in range(n * turns + 1):
        t = i / n                                   # turns from the head
        a = 2 * math.pi * t
        r = minor + (major - minor) * min(1.0, max(0.02, (turns - t) / 0.8))
        crest.append(bm.verts.new((r * math.cos(a), r * math.sin(a), -pitch * t + 0.4 * pitch)))
        root.append(bm.verts.new((minor * math.cos(a), minor * math.sin(a), -pitch * (t + 0.5) + 0.4 * pitch)))
    for i in range(n * turns):
        bm.faces.new((crest[i], root[i], root[i + 1], crest[i + 1]))
        if i + n < len(crest) - 1:
            bm.faces.new((root[i], crest[i + n], crest[i + n + 1], root[i + 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("screw_thread")
    bm.to_mesh(mesh)
    bm.free()
    b._link("screw_thread", mesh, HEAD, True, True, Matrix.Identity(4), 0)
    b.plate("screw_core", circle(minor - 0.02), 0.2, -length + 0.3, HEAD)
    b.plate("screw_tip", circle(minor - 0.02), -length + 0.3, -length, HEAD, ring1=circle(minor - 0.35))


# --------------------------------------------------------------------------
# the computer
# --------------------------------------------------------------------------
def build_xt(b, font, mono):
    """A closed PC/XT style computer with a monitor and a keyboard."""
    front = -D
    b.boxes("case", [((-W, W), (front + 12, D), (4, H))], 1.0, bevel=2)
    b.boxes("feet", [((x, x + 30), (y, y + 30), (0, 4)) for x in (-230, 200) for y in (-170, 160)],
            DARK)
    b.boxes("bezel", [((-W, W), (front, front + 12), (4, H))], 1.0, bevel=2)
    b.boxes("vents", [((-232, -30), (front - 0.4, front), (z, z + 4)) for z in range(24, 118, 9)],
            0.55, shade=False)
    # two full-height 5.25 inch floppy drives
    b.boxes("drives", [((x, x + 122), (front - 2, front), (24, 116)) for x in (-18, 112)], DARK)
    b.boxes("drive_slots", [((x + 8, x + 114), (front - 2.6, front - 2), (78, 82)) for x in (-18, 112)],
            0.15, shade=False)
    b.boxes("drive_levers", [((x + 48, x + 74), (front - 8, front - 2), (66, 92)) for x in (-18, 112)],
            0.75, bevel=1)
    # monitor
    tilt = Matrix.Translation((0, -20, H))
    b.boxes("stand", [((-120, 120), (-110, 120), (0, 12))], 1.0, matrix=tilt)
    b.boxes("monitor", [((-190, 190), (-150, 40), (12, 290))], 1.0, matrix=tilt, bevel=4)
    b.boxes("tube", [((-150, 150), (40, 170), (40, 260))], 1.0, matrix=tilt, bevel=4)
    b.boxes("screen", [((-165, 125), (-151, -150), (45, 262))], 0.18, shade=False, matrix=tilt)
    b.boxes("knobs", [((145, 170), (-158, -150), (z, z + 25)) for z in (60, 110)], DARK,
            matrix=tilt, bevel=2)
    lines = ["C:\\>DIR S:", " ", " DUNE2    EXE", " GAMES   <DIR>", " README   TXT", " ", "C:\\>_"]
    for i, line in enumerate(lines):
        obj = b.text(f"screen{i}", line, mono, 27,
                     tilt @ Matrix.Translation((-150, -151.5, 240 - i * 28))
                     @ Matrix.Rotation(math.pi / 2, 4, "X"), 1.0)
        obj.data.align_x = "LEFT"
    # keyboard
    slope = Matrix.Translation((-215, front - 230, 8)) @ Matrix.Rotation(math.radians(6), 4, "X")
    b.boxes("keyboard", [((0, 430), (0, 165), (0, 22))], 1.0, matrix=slope, bevel=3)
    keys = [((14 + c * 19.6, 14 + c * 19.6 + 16.5), (14 + r * 27, 14 + r * 27 + 22), (22, 29))
            for r in range(1, 5) for c in range(21) if c not in (2, 16)]
    keys += [((110, 290), (14, 36), (22, 29)), ((14, 50), (14, 36), (22, 29)),
             ((346, 422), (14, 36), (22, 29))]
    b.boxes("keys", keys, 0.93, matrix=slope, bevel=1.2)


def build_open_case(b):
    """The same computer with its cover off: the ISA slots at the left rear."""
    b.boxes("floor", [((-W, W), (-D, D), (0, 3))], 1.0)
    b.boxes("front", [((-W, W), (-D - 12, -D), (0, H))], 1.0, bevel=2)
    b.boxes("sides", [((-W, -W + 3), (-D, D), (3, 40)), ((W - 3, W), (-D, D), (3, 40))], 1.0)
    # rear wall: full height beside the slots, recessed behind them
    x0, x1 = SLOT_X[0] + BRACKET_MID - 12, SLOT_X[-1] + BRACKET_MID + 12
    b.boxes("rear", [((-W, x0), (D - 3, D), (3, LEDGE)), ((x1, W), (D - 3, D), (3, LEDGE)),
                     ((x0 - 3, x0), (REAR, D - 3), (3, LEDGE)), ((x1, x1 + 3), (REAR, D - 3), (3, LEDGE))],
            1.0)
    edges = [x0] + [x + BRACKET_MID + s * 6.5 for x in SLOT_X for s in (-1, 1)] + [x1]
    posts = [((edges[i], edges[i + 1]), (REAR, REAR + 1.5), (3, LEDGE - 2))
             for i in range(0, len(edges), 2)]
    b.boxes("rear_slots", posts + [((x0, x1), (REAR, REAR + 1.5), (3, 11))], 1.0)
    b.boxes("ledge", [((x0, x1), (REAR, D), (LEDGE - 2, LEDGE - 0.1))], 1.0)
    b.boxes("holes", [((x + 13.6, x + 17.6), (REAR + 3.2, REAR + 7.2), (LEDGE - 0.1, LEDGE + 0.05))
                      for x in SLOT_X], 0.15, shade=False, lines=False)
    # motherboard with the ISA slots, some chips and the memory
    b.boxes("motherboard", [((-238, 60), (-120, REAR - 6), (BOARD_Z - 2, BOARD_Z))], 0.88)
    b.boxes("isa", [((x - 4.5, x + 4.5), (82, 167), (BOARD_Z, BOARD_Z + 14)) for x in SLOT_X], DARK)
    b.boxes("isa_slit", [((x - 1.1, x + 1.1), (85, 164), (BOARD_Z + 14, BOARD_Z + 14.2)) for x in SLOT_X],
            0.05, shade=False)
    chips = [((-225 + c * 22, -225 + c * 22 + 9), (-108 + r * 30, -108 + r * 30 + 21),
              (BOARD_Z, BOARD_Z + 4)) for r in range(4) for c in range(9)]
    chips += [((-15, 0), (-95, -45), (BOARD_Z, BOARD_Z + 5)), ((20, 35), (-95, -45), (BOARD_Z, BOARD_Z + 5)),
              ((-15, 0), (-25, 25), (BOARD_Z, BOARD_Z + 5)), ((20, 35), (-25, 25), (BOARD_Z, BOARD_Z + 5)),
              ((-15, 0), (50, 100), (BOARD_Z, BOARD_Z + 5))]
    b.boxes("chips", chips, DARK)
    # power supply and two drives
    b.boxes("psu", [((85, 240), (20, D - 4), (3, 122))], 1.0, bevel=1)
    b.boxes("psu_label", [((110, 215), (60, 150), (122, 122.2))], 0.85, shade=False)
    b.boxes("drives", [((x, x + 118), (-D, -15), (20, 105)) for x in (-10, 114)], 0.80)


def build_slot_covers(b):
    """Blank covers in the other slots: a plate and a screwed tab each."""
    xs = [x + BRACKET_MID for i, x in enumerate(SLOT_X) if i != CARD_SLOT]
    b.boxes("cover_plates", [((x - 9, x + 9), (REAR - 1.2, REAR), (8, LEDGE)) for x in xs], 0.93)
    b.boxes("cover_tabs", [((x - 7, x + 14.5), (REAR - 1.2, REAR + 11), (LEDGE, LEDGE + 1.2)) for x in xs],
            0.93)
    for i, x in enumerate(xs):
        screw_head(b, f"cover_screw{i}", (x + 11.4, REAR + 5.2, LEDGE + 1.2), spin=0.7 * i)
