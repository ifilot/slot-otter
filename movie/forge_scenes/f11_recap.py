"""F11 — Recap: a burst of reply bytes streaming through the die, the numbers, the end card."""
from otter.anim import prog, window
from otter.camera import CamPath
from otter.config import C
from otter.draw import text

from .common import DIE, DieLook, DieScene, TimeMap, stat
from .narration import cue, line_start, scene_length
from .runs import BURST

N = 'f11_recap'
T_NUM = line_start(N, 1)
STATS = [('52', 'macrocells', C.text, cue(N, 1, '52')), ('48', 'flip-flops', C.clock, cue(N, 1, '48')),
         ('142', 'product terms', C.data, cue(N, 1, '142')), ('1', 'chip where Classic needed 12', C.ctrl,
                                                                cue(N, 1, 'one chip'))]
T_END = line_start(N, 2)
DUR = scene_length(N, tail=3.0)
END_VIEW = (170, 600, 2750)


class Recap(DieScene):
    name = N
    title = 'Recap'
    duration = DUR
    run = BURST
    tmap = TimeMap((0, 2.0), (T_NUM, 60.0), (T_END, 120.0), (DUR, 230.0))
    cam = CamPath((0, DIE), (T_NUM - 0.3, DIE), (T_NUM + 2.6, END_VIEW), (DUR, END_VIEW))

    def look(self, t):
        lk = DieLook(fuses=0.7)
        lk.pin_labels = 1 - prog(t, T_NUM, T_NUM + 1.0)
        lk.cell_labels = 1 - 0.6 * prog(t, T_NUM, T_NUM + 1.0)
        return lk

    def overlay(self, f, t):
        ctx = f.ctx
        fade = 1 - prog(t, T_END, T_END + 0.6)
        for i, (v, lab, col, tt) in enumerate(STATS):
            stat(ctx, v, lab, 80, 170 + i * 150, col, prog(t, tt - 0.2, tt + 0.4) * fade)
        ea = prog(t, T_END + 0.3, T_END + 1.2)
        text(ctx, 'Slot-otter Forge', 80, 300, 60, C.text, ea, bold=True)
        text(ctx, 'no processor, no firmware:', 82, 350, 28, C.dim_text, ea)
        text(ctx, 'the wires are fuses, the chips are equations', 82, 386, 28, C.dim_text, ea)
        text(ctx, 'github.com/ifilot/slot-otter', 82, 460, 28, C.data, ea, mono=True)
        text(ctx, 'hardware CERN-OHL-S-2.0  ·  logic and software GPL-3.0-or-later', 82, 500, 20, C.dim_text, ea)
        f.fade_black(prog(t, self.duration - 1.5, self.duration))


SCENE = Recap()
