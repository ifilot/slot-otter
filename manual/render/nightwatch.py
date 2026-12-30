#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Capture the Nightwatch screens of the manual: img/scherm-nightwatch*.png.

    python3 render/nightwatch.py /path/to/NW.EXE

NW.EXE is the released program (https://github.com/ifilot/nightwatch/releases).
It runs in DOSBox on an off-screen X display, with example files on C: and S:.
No Slot-otter is involved: a small resident program answers the question
"which drive is OTTERSD?" for S:, so that Nightwatch shows the drive as it does
on a real computer. The transfer speed in the copy window is
DOSBox's and differs per run: keep a run that shows a believable one (about 40 KiB/s).

Needs dosbox, nasm, Xvfb, xdotool, ImageMagick (import) and Pillow.
"""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageOps

IMG = Path(__file__).resolve().parents[1] / "img"
DATE = 742780800            # 16 July 1993
# INT 2Fh handler: answers discovery (AX=D74Fh, BX=0, DX=0) with drive 18 (S:) and
# DX=1 (card present), and passes everything else on.
FAKE_ASM = """
org 100h
        jmp start
old     dd 0
isr:    cmp ax,0d74fh
        jne .chain
        or bx,bx
        jne .chain
        or dx,dx
        jne .chain
        mov ax,4f54h
        mov bx,524fh
        mov cx,18
        mov dx,1
        push bp
        mov bp,sp
        and word [bp+6],0fffeh
        pop bp
        mov bp,3
        iret
.chain: jmp far [cs:old]
start:  mov ax,352fh
        int 21h
        mov [old],bx
        mov [old+2],es
        mov dx,isr
        mov ax,252fh
        int 21h
        mov dx,(start-$$+100h+15)/16
        mov ax,3100h
        int 21h
"""
FILES = {
    "c": {"DOS/": 0, "GAMES/": 0, "NW/": 0, "OTTERSD/": 0, "WORK/": 0,
          "AUTOEXEC.BAT": 121, "COMMAND.COM": 54645, "CONFIG.SYS": 86},
    "s": {"BACKUP/": 0, "GAMES/": 0, "MUSIC/": 0, "TEXTS/": 0, "DEMO.EXE": 412000,
          "NOTES.TXT": 1893, "OTTER.PCX": 38912, "PLATES.ARJ": 97280, "README.TXT": 640,
          "SONG.MOD": 151000, "TOOLS.ZIP": 184320},
}
CONFIG = """[sdl]
output=surface
[render]
aspect=false
scaler=none
[dosbox]
machine=svga_s3
[cpu]
core=normal
cycles=fixed 6000
[mixer]
nosound=true
[autoexec]
mount c {d}/c
mount s {d}/s
mount t {d}/t
t:\\FAKE.COM
mount -u t
c:
cd \\NW
NW /vga S:\\ C:\\
"""


def capture(program, work):
    for drive, files in FILES.items():
        for name, size in files.items():
            path = work / drive / name
            if name.endswith("/"):
                path.mkdir(parents=True)
            else:
                path.write_bytes(bytes(size))
    (work / "c/NW/NW.EXE").write_bytes(program.read_bytes())
    for path in work.glob("[cs]/**/*"):
        os.utime(path, (DATE, DATE))
    (work / "t").mkdir()
    (work / "fake.asm").write_text(FAKE_ASM)
    subprocess.run(["nasm", "-f", "bin", work / "fake.asm", "-o", work / "t/FAKE.COM"], check=True)
    (work / "dosbox.conf").write_text(CONFIG.format(d=work))

    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    number = next(n for n in range(120, 200) if not Path(f"/tmp/.X{n}-lock").exists())
    server = subprocess.Popen(["Xvfb", f":{number}", "-screen", "0", "800x600x24", "-nolisten", "tcp"],
                              **quiet)
    time.sleep(1)
    env = dict(os.environ, DISPLAY=f":{number}", SDL_VIDEODRIVER="x11", SDL_AUDIODRIVER="dummy")
    dosbox = subprocess.Popen(["dosbox", "-conf", work / "dosbox.conf"], env=env, **quiet)
    try:
        time.sleep(6)
        found = subprocess.run(["xdotool", "search", "--name", "DOSBox"], env=env, check=True,
                               capture_output=True, text=True).stdout.split()
        window = found[-1]
        subprocess.run(["xdotool", "windowfocus", window], env=env, **quiet)

        def keys(*names):
            for name in names:
                subprocess.run(["xdotool", "key", "--delay", "60", name], env=env, check=True)
                time.sleep(0.25)

        def shot(name):
            path = work / f"{name}.png"
            subprocess.run(["import", "-window", window, path], env=env, check=True)
            return Image.open(path).convert("L")

        shots = {}
        keys("F9")
        time.sleep(0.6)
        shots["schijf"] = shot("schijf")
        keys("Escape", "Down", "Down", "Down", "Down", "Insert", "Insert", "Insert")
        time.sleep(0.4)
        shots["mappen"] = shot("mappen")
        keys("F5")
        time.sleep(0.4)
        keys(*["ctrl+F11"] * 16)        # slow the computer down, to catch the copying
        keys("Return")
        for i in range(60):
            time.sleep(0.05)
            shots[f"kopie{i}"] = shot(f"kopie{i}")
        return shots
    finally:
        for process in (dosbox, server):
            process.terminate()
            process.wait()


def save(name, picture, box=None):
    picture = picture.crop(box) if box else picture
    picture = picture.resize((picture.width * 2, picture.height * 2), Image.Resampling.NEAREST)
    picture = ImageOps.expand(picture, 3, 0)
    picture.save(IMG / f"scherm-nightwatch{name}.png", optimize=True)
    print(f"wrote img/scherm-nightwatch{name}.png")


def main():
    with tempfile.TemporaryDirectory() as folder:
        work = Path(os.environ.get("NW_WORK") or folder)
        shots = capture(Path(sys.argv[1]), work)
    save("", shots["mappen"])
    save("-schijf", shots["schijf"], (25, 161, 617, 322))
    # the picture in which the copying is about half way: judged by the overall bar
    def progress(picture):
        return sum(picture.getpixel((x, 253)) < 60 for x in range(120, 440))
    copies = [p for n, p in shots.items() if n.startswith("kopie")]
    print("progress:", [progress(p) for p in copies])
    save("-kopie", min(copies, key=lambda p: abs(progress(p) - 160)), (18, 139, 623, 341))


if __name__ == "__main__":
    main()
