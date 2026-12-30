#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Write the DOS screens of the manual to img/scherm-*.png: black on white, with
a frame. The text comes from tools/render_driver_screenshots.py, which quotes the
messages of driver/INSTALL.C. These are illustrations, not captures.
"""
from pathlib import Path
import sys

from PIL import Image, ImageOps

MANUAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MANUAL.parent / "tools"))
import render_driver_screenshots as dos  # noqa: E402

FONT = Path("/usr/share/consolefonts/Lat15-VGA16.psf.gz")
dos.MEMORY = 40208      # resident size of OTTERSD 1.2.0 (CHANGELOG.md)
NAMES = {"load": "laden", "unmount": "afmelden", "mount": "aanmelden", "unload": "verwijderen"}

for name, _, lines in dos.examples():
    rows = sum(max(1, -(-len(line) // 80)) for line in lines)
    screen = dos.screen(lines, FONT).convert("L").crop((0, 0, 640, min(192, rows * 16)))
    screen = ImageOps.invert(screen.point(lambda v: 255 if v else 0))
    screen = screen.resize((screen.width * 2, screen.height * 2), Image.Resampling.NEAREST)
    screen = ImageOps.expand(ImageOps.expand(screen, 16, 255), 4, 0)
    path = MANUAL / "img" / f"scherm-{NAMES[name]}.png"
    screen.save(path, optimize=True)
    print(f"wrote {path.relative_to(MANUAL)}")
