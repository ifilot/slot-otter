"""F04 — The fitted map: macrocells coloured by job as each is named; block A is full."""
import fit_map as fm
from otter.anim import prog, window
from otter.camera import CamPath
from otter.config import C
from otter.draw import text, rounded_rect, set_color

from .common import BLOCK, DIE, DieLook, DieScene, TimeMap, title
from .die import JOB_COLOR, JOB_NAME
from .narration import cue, line_end, scene_length
from .runs import IDLE

N = 'f04_map'
REVEAL = [(fm.CAPTURE, cue(N, 1, 'catch')), (fm.SYNC, cue(N, 1, 'hand its requests')),
          (fm.ENGINE, cue(N, 1, 'engine')), (fm.TX, cue(N, 2, 'transmit')), (fm.RX, cue(N, 2, 'receive')),
          (fm.BUS, cue(N, 2, 'The reply')), (fm.CTRL_OUT, cue(N, 2, 'chip select')),
          (fm.HELPER, line_end(N, 2) + 0.2)]
T_A = cue(N, 3)
DUR = scene_length(N, tail=1.6)


class Map(DieScene):
    name = N
    title = 'The fitted chip'
    duration = DUR
    run = IDLE
    tmap = TimeMap((0, 0.0), (DUR, DUR))
    cam = CamPath((0, DIE), (T_A - 0.3, DIE), (T_A + 2.0, BLOCK['A']), (DUR, BLOCK['A']))

    def look(self, t):
        lk = DieLook(logic=0.25, fuses=0.8, pin_labels=0.0)
        lk.jobs_shown = {j for j, tt in REVEAL if t >= tt}
        if t > T_A:
            lk.focus = {'A'}
            lk.dim = 1 - 0.7 * prog(t, T_A, T_A + 1.0)
        return lk

    def overlay(self, f, t):
        ctx = f.ctx
        y = 120
        fade = 1 - prog(t, T_A, T_A + 0.8)
        for j, tt in REVEAL:
            a = prog(t, tt, tt + 0.5) * fade
            if a > 0:
                col = JOB_COLOR[j]
                rounded_rect(ctx, 60, y - 22, 28, 28, 6)
                set_color(ctx, col, a)
                ctx.fill()
                n = sum(1 for c in fm.CELLS.values() if fm.job(c[0]) == j)
                text(ctx, JOB_NAME[j], 104, y, 26, C.text, a, bold=True)
                text(ctx, f'{n}', 330, y, 26, col, a, mono=True, align='right')
            y += 50
        text(ctx, '52 of 64 macrocells', 60, y + 20, 26, C.dim_text, prog(t, REVEAL[-1][1] + 0.4, REVEAL[-1][1] + 1.0) * fade)
        ba = window(t, T_A + 0.8, self.duration, 0.5, 0.6)
        from otter.draw import panel
        panel(ctx, 1330, 90, 540, 130, ba)
        title(ctx, 'Block A: 16 of 16', ba, sub='the SPI engine and all receive bits', x=1360, y=140)


SCENE = Map()
