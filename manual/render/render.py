#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Render the monochrome line drawings of the manuals in Blender.

    python3 render.py [classic|forge|algemeen] [--view NAME ...] [--samples N]

Needs Blender 4.5 or later, Pillow and the Noto Sans fonts of TeX Live. The
cards come from the saved scenes pcb/release/render/slot-otter-discrete.blend
and pcb/cpld/render/slot-otter-cpld-rev1.blend, which are only read. Set BLENDER
to override the Blender executable (by default the newest Windows installation,
else `blender`).

Writes, next to the manual sources, for each view:
    img/renders/<board>-<view>.png          greyscale line drawing on white
    img/renders/<board>-<view>-anchors.tex  TikZ coordinates of the callouts, in
                                            units of the image width and height
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
MANUAL = HERE.parent
REPO = MANUAL.parent
WORK = MANUAL / "build" / "render"
OUTPUT = MANUAL / "img" / "renders"

# KiCad point at the origin of the saved scenes, in mm (both boards)
PCB_ORIGIN = (135.5663, 79.1574)
BOARDS = {
    "classic": {"scene": REPO / "pcb/release/render/slot-otter-discrete.blend",
                "pcb": REPO / "pcb/release/isa-sdcard.kicad_pcb"},
    "forge": {"scene": REPO / "pcb/cpld/render/slot-otter-cpld-rev1.blend",
              "pcb": REPO / "pcb/cpld/cpld.kicad_pcb"},
}

# --------------------------------------------------------------------------
# Greys, by material of the saved scenes. 1.0 is white. Black parts are a mid
# grey, so that they stand out but their outlines stay visible.
# --------------------------------------------------------------------------
DARK, METAL = 0.50, 0.93


def part(grey, **extra):
    return {"group": "parts", "grey": grey, **extra}


DROP = {"kind": "drop"}
ROLES = {
    "(0.824, 0.82, 0.781)": part(METAL),            # IC leads
    "(0.148, 0.145, 0.145)": part(DARK),            # IC bodies
    "(0.251, 0.251, 0.251)": part(0.62),            # micro-SD socket: plastic
    "(0.7529, 0.7529, 0.7529)": part(METAL),        # micro-SD socket: shell
    "(0.7529, 0.7529, 0.0)": part(METAL),           # micro-SD socket: contacts
    "(1.0, 1.0, 1.0)": part(METAL),
    "(1.0, 1.0, 0.0)": part(METAL),
    "(0.895, 0.891, 0.813)": part(1.0, dip=True),   # capacitor ends, DIP sliders
    "(0.379, 0.27, 0.215)": part(0.80),             # capacitor bodies
    "(0.859, 0.738, 0.496)": part(0.85),            # oscillator pins, LED
    "(0.137, 0.402, 0.727)": part(0.60, dip=True),  # DIP switch housing
    "(0.082, 0.086, 0.094)": part(DARK),            # resistor bodies
    "(0.4196, 0.4196, 0.4196)": part(0.80),         # oscillator can
    "(0.65, 0.67, 0.7)": part(METAL),               # resistor array ends
    "(0.055, 0.055, 0.06)": part(DARK),             # resistor array bodies
    "(0.691, 0.664, 0.598)": part(0.85, lines=False, shade=False),    # pin-1 dots
    "(0.34, 0.68, 0.445)": part(0.30),              # LED cathode marks
    "Brown PLCC44 socket molding": part(0.80),
    "(0.12, 0.12, 0.13)": part(DARK),               # ATF1504AS
    "(0.75, 0.75, 0.75)": part(0.85, lines=False, shade=False),
    "(0.0, 0.0, 0.0)": DROP,                        # board and copper: scene.py
    "(0.75, 0.61, 0.23)": DROP,                     # draws them from the KiCad data
    "(0.9608, 0.9608, 0.9608)": {"group": "board", "grey": 0.45, "shade": False, "lines": False},
    "(0.5, 0.5, 0.5)": DROP,                        # solder paste
    "(0.0784, 0.2, 0.1412)": DROP,                  # solder mask
    "": DROP,                                       # shadow catcher
}
OBJECT_ROLES = [
    ("Release card bracket", {"group": "bracket", "grey": 1.0}),
    ("threaded screw shank", DROP),     # hidden by the nuts, and very dense
    ("H1 M3", {"group": "screws", "grey": METAL}),
    ("H2 M3", {"group": "screws", "grey": METAL}),
]

# --------------------------------------------------------------------------
# Views. Card frame: components +Z, ISA fingers -Y, bracket +X.
# PC frame: front -Y, up +Z. print_mm is the printed width.
# --------------------------------------------------------------------------
CARD = ["board", "parts", "bracket", "screws"]
FACE = (0.0, 0.0, 1.0)
HERO = (-0.62, -1.0, 0.95)
SD_SLOT = (47.6, 20.9, 1.75)            # opening of the micro-SD socket
PICTO = {"outline_mm": 0.2, "detail_mm": 0.09, "margin": 0.03}
OPEN_CASE = (0.62, -1.0, 1.15)
BEHIND = (0.75, 1.0, 0.75)
SCREW_HOLE = (-108.2, 193.2, 122.0)     # top of the card's screw tab, in the computer
SCREW_LIFT = 40.0


def kicad(x, y, z=3.0):
    return {"card": (x - PCB_ORIGIN[0], PCB_ORIGIN[1] - y, z)}


def views(board, at):
    """The views of one board; at maps references to positions on the PCB."""
    sw_x, sw_y = at["SW1"]
    # middles of the parts whose KiCad origin is pin 1 or an edge
    middle = {"SW1": (sw_x + 8.85, sw_y - 3.8), "X1": (at["X1"][0] + 7.6, at["X1"][1] - 3.8),
              "J1": (at["J1"][0] - 5.5, at["J1"][1])}
    refs = {ref: kicad(*middle.get(ref, xy), 6.0 if ref in ("SW1", "X1", "U1") else 3.0)
            for ref, xy in at.items() if re.match(r"(U|D|SW|X|J1$)", ref)}
    refs["J2"] = {"card": (-18.0, -38.0, 0.8)}
    refs["bracket"] = {"card": (46.0, -5.0, 6.0)}
    refs["sd"] = {"card": SD_SLOT}
    refs["tab"] = {"card": (53.0, 61.3, 8.0)}
    refs["screw"] = {"card": (40.2, 35.5, 7.0)}
    sw = (sw_x - PCB_ORIGIN[0] + 8.85, PCB_ORIGIN[1] - sw_y + 3.8)
    return [
        {"name": "omslag", "groups": CARD, "direction": HERO, "print_mm": 165,
         "outline_mm": 0.35, "detail_mm": 0.14},
        {"name": "kaart-3d", "groups": CARD, "direction": HERO, "print_mm": 85, "anchors": refs},
        {"name": "componentzijde", "groups": CARD, "direction": FACE, "up": (0, 1, 0),
         "print_mm": 100, "anchors": refs},
        {"name": "dip", "groups": ["board", "parts"], "direction": FACE, "up": (0, 1, 0),
         "fit": [(sw[0] - 15.5, sw[1] - 10.5, 0), (sw[0] + 15.5, sw[1] + 7.5, 1)], "margin": 0,
         "print_mm": 60, "outline_mm": 0.3, "detail_mm": 0.15, "anchors": refs},
        {"name": "beugel", "groups": CARD, "direction": (1, 0, 0), "up": (0, 1, 0),
         "print_mm": 26, "anchors": refs},
        {"name": "insteken", "groups": CARD + ["case", "covers"], "card": {"in_pc": True, "lift": 105},
         "direction": OPEN_CASE, "print_mm": 85, **PICTO, "margin": 0,
         "fit": [(-222, 45, 12), (-15, 205, 226)],
         "anchors": {"onder": {"card": (-18.0, -43.0, 0)}, "sleuf": {"world": (-123.8, 124, 27)},
                     "schroef": {"card": (52.5, 61.3, 15.6)}, "bracket": refs["bracket"]}},
        {"name": "vast", "groups": CARD + ["case", "covers", "schroef"], "card": {"in_pc": True},
         "place": {"schroef": {"scale": 1.6, "at": [*SCREW_HOLE[:2], SCREW_HOLE[2] + SCREW_LIFT]}},
         "direction": (0.7, 0.75, 1.1), "print_mm": 60, **PICTO, "margin": 0,
         "fit": [(-176, 100, 50), (-62, 206, 162)],
         "anchors": {"gat": {"world": SCREW_HOLE}, "sd": refs["sd"],
                     "schroef": {"world": (*SCREW_HOLE[:2], SCREW_HOLE[2] + SCREW_LIFT + 2.5)},
                     "punt": {"world": (*SCREW_HOLE[:2], SCREW_HOLE[2] + SCREW_LIFT - 10.2)}}},
        {"name": "sd-insteken", "groups": CARD + ["case", "covers", "sd", "schroef"],
         "place": {"schroef": {"at": SCREW_HOLE}},
         "card": {"in_pc": True}, "sd": {"gap": 22}, "direction": (0.55, 1.0, 0.45),
         "print_mm": 60, **PICTO, "margin": 0, "fit": [(-152, 200, 56), (-86, 206, 124)],
         "anchors": {"kaart": {"sd": (-7.5, 0, 0)}, "sd": refs["sd"]}},
        {"name": "sd-los", "groups": CARD + ["sd"], "sd": {"gap": 22}, "direction": (0.55, -0.75, 1.0),
         "print_mm": 60, **PICTO, "margin": 0, "fit_card": True,
         "fit": [(14, -4, 0), (87, 46, 8)],
         "anchors": {"kaart": {"sd": (-9, 0, 0)}, "punt": {"sd": (0.5, 0, 0)}, "sd": refs["sd"]}},
    ]


SHARED = [
    {"name": "pc", "groups": ["laptop", "sd"], "sd": {"scale": 5.5, "rotate": [["Y", 180], ["Z", 20]], "at": [335, 55, 2.8]},
     "direction": (0.22, -1.0, 0.7), "print_mm": 50, **PICTO,
     "anchors": {"kaart": {"sd": (-7.5, 0, 0)}}},
    {"name": "xt", "groups": ["xt"], "direction": (-0.5, -1.0, 0.55), "print_mm": 60, **PICTO,
     "anchors": {"scherm": {"world": (-20, -171, 293)}}},
    {"name": "schroef", "groups": ["schroef"], "direction": (0.25, -1.0, 0.8), "print_mm": 24, **PICTO,
     "outline_mm": 0.4, "detail_mm": 0.2},
]


def program():
    if "BLENDER" in os.environ:
        return os.environ["BLENDER"]
    windows = sorted(Path("/mnt/c/Program Files").glob("Blender Foundation/Blender*/blender.exe"))
    return str(windows[-1]) if windows else shutil.which("blender") or "blender"


def native(blender, path):
    if str(blender).lower().endswith(".exe"):
        return subprocess.check_output(["wslpath", "-w", str(path)], text=True).strip()
    return str(path)


# --------------------------------------------------------------------------
# a minimal reader for the S-expressions of a .kicad_pcb
# --------------------------------------------------------------------------
TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')


def parse_sexpr(text):
    stack, current = [], []
    for token in TOKEN.findall(text):
        if token == "(":
            stack.append(current)
            current = []
        elif token == ")":
            done, current = current, stack.pop()
            current.append(done)
        else:
            current.append(token[1:-1] if token.startswith('"') else token)
    return current[0]


def child(node, name):
    return next((c for c in node if isinstance(c, list) and c and c[0] == name), None)


def point(node, name):
    """A KiCad point in the card frame."""
    x, y = map(float, child(node, name)[1:3])
    return x - PCB_ORIGIN[0], PCB_ORIGIN[1] - y


def outline(pcb):
    """The Edge.Cuts lines and arcs as one closed loop, in the card frame."""
    pieces = []
    for item in pcb:
        if not (isinstance(item, list) and item[0] in ("gr_line", "gr_arc")
                and child(item, "layer")[1] == "Edge.Cuts"):
            continue
        a, b = point(item, "start"), point(item, "end")
        path = [a, b]
        if item[0] == "gr_arc":
            m = point(item, "mid")
            d = 2 * (a[0] * (m[1] - b[1]) + m[0] * (b[1] - a[1]) + b[0] * (a[1] - m[1]))
            sq = [p[0] ** 2 + p[1] ** 2 for p in (a, m, b)]
            cx = (sq[0] * (m[1] - b[1]) + sq[1] * (b[1] - a[1]) + sq[2] * (a[1] - m[1])) / d
            cy = (sq[0] * (b[0] - m[0]) + sq[1] * (a[0] - b[0]) + sq[2] * (m[0] - a[0])) / d
            t0 = math.atan2(a[1] - cy, a[0] - cx)
            sweep = math.remainder(math.atan2(b[1] - cy, b[0] - cx) - t0, 2 * math.pi)
            radius = math.hypot(a[0] - cx, a[1] - cy)
            path = ([a] + [(cx + radius * math.cos(t0 + sweep * k / 8),
                            cy + radius * math.sin(t0 + sweep * k / 8)) for k in range(1, 8)] + [b])
        pieces.append(path)
    loop = pieces.pop(0)
    while pieces:
        for piece in pieces:
            ends = [math.dist(loop[-1], piece[0]), math.dist(loop[-1], piece[-1])]
            if min(ends) < 0.01:
                loop += (piece if ends[0] < ends[1] else piece[::-1])[1:]
                pieces.remove(piece)
                break
        else:
            raise SystemExit("Edge.Cuts is not one closed outline")
    if math.dist(loop[0], loop[-1]) > 0.01:
        raise SystemExit("Edge.Cuts is not closed")
    return loop[:-1]


def fingers(pcb):
    """Rectangles (x0, x1, y0, y1) of the edge connector on the component side."""
    fp = next(f for f in pcb if isinstance(f, list) and f[0] == "footprint"
              and ["property", "Reference", "J2"] in [p[:3] for p in f if isinstance(p, list)])
    fx, fy = point(fp, "at")
    found = []
    for pad in fp:
        if isinstance(pad, list) and pad[0] == "pad" and "F.Cu" in child(pad, "layers"):
            x, y = map(float, child(pad, "at")[1:3])
            w, h = map(float, child(pad, "size")[1:3])
            found.append((fx + x - w / 2, fx + x + w / 2, fy - y - h / 2, fy - y + h / 2))
    return found


def positions(pcb):
    """{reference: (x, y)} of the footprints, KiCad coordinates in mm."""
    found = {}
    for fp in pcb:
        if not (isinstance(fp, list) and fp and fp[0] == "footprint"):
            continue
        at = next(c for c in fp if isinstance(c, list) and c[0] == "at")
        for prop in fp:
            if isinstance(prop, list) and prop[:2] == ["property", "Reference"]:
                found[prop[2]] = (float(at[1]), float(at[2]))
    return found


def font_copy(name):
    """A TeX Live font, copied where Windows Blender can read it."""
    source = Path(subprocess.check_output(["kpsewhich", name], text=True).strip())
    target = WORK / source.name
    shutil.copyfile(source, target)
    return target


def anchors_tex(meta):
    lines = [f"% Generated by render/render.py from {meta['name']}.png: do not edit.",
             "% Coordinates in units of the image width (x) and height (y), origin bottom left."]
    lines += [f"\\coordinate ({name}) at ({x:.4f},{y:.4f});"
              for name, (x, y) in sorted(meta["anchors"].items())]
    return "\n".join(lines) + "\n"


def render(blender, name, selected, args):
    board = BOARDS["classic" if name == "algemeen" else name]
    pcb = parse_sexpr(board["pcb"].read_text(encoding="utf-8"))
    at = positions(pcb)
    chosen = SHARED if name == "algemeen" else views(name, at)
    if selected:
        chosen = [v for v in chosen if v["name"] in selected]
    if not chosen:
        return
    for view in chosen:
        view["file"] = f"{name}-{view['name']}"
    sw = (at["SW1"][0] - PCB_ORIGIN[0], PCB_ORIGIN[1] - at["SW1"][1])
    config = {
        "roles": ROLES, "object_roles": OBJECT_ROLES,
        "outline": outline(pcb), "fingers": fingers(pcb),
        "dip_box": [(sw[0] - 2.40, sw[1] - 1.14, 0.8), (sw[0] + 20.10, sw[1] + 8.76, 6.65)],
        "dip_on": [0x330 >> (9 - k) & 1 for k in range(8)],
        # thread turns and a real recess: fine in the close-up, coarse beside the card
        "screw": [8, True] if name == "algemeen" else [4, False],
        "sd_slot": SD_SLOT, "views": chosen,
        "groups": sorted({g for v in chosen for g in v["groups"]}),
        "with_card": any("board" in v["groups"] for v in chosen), "samples": args.samples, "px_per_mm": args.px_per_mm,
        "outline_mm": 0.25, "detail_mm": 0.12, "out_dir": native(blender, WORK),
        "font": native(blender, font_copy("NotoSans-ExtraBold.ttf")),
        "mono": native(blender, font_copy("NotoSansMono-Bold.ttf")),
    }
    path = WORK / f"{name}.json"
    path.write_text(json.dumps(config, indent=1), encoding="utf-8")
    subprocess.run([blender, "-b", native(blender, board["scene"]), "--python-exit-code", "1",
                    "--python", native(blender, HERE / "scene.py"), "--", native(blender, path)],
                   check=True)
    for view in chosen:
        file = view["file"]
        with Image.open(WORK / f"{file}.png") as rgba:
            white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            white.alpha_composite(rgba.convert("RGBA"))
            white.convert("L").save(OUTPUT / f"{file}.png", optimize=True,
                                    dpi=(args.px_per_mm * 25.4,) * 2)
        meta = json.loads((WORK / f"{file}.json").read_text())
        if meta["anchors"]:
            (OUTPUT / f"{file}-anchors.tex").write_text(anchors_tex(meta), encoding="utf-8")
        print(f"wrote img/renders/{file}.png", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("boards", nargs="*", choices=[[], "classic", "forge", "algemeen"],
                        help="which drawings (default: all)")
    parser.add_argument("--view", nargs="+", default=[], help="only these views")
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--px-per-mm", type=float, default=20.0)
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    blender = program()
    for name in args.boards or ["algemeen", "classic", "forge"]:
        render(blender, name, set(args.view), args)


if __name__ == "__main__":
    main()
