"""F05 — Two clocks: CPU strobes at random moments against the steady 16 MHz.
An inset shows metastability; then the two clock worlds, the two synchronised
request signals, and the captured byte crossing once it is still."""
import math

import fit_map as fm
from otter.anim import prog, window
from otter.camera import CamPath
from otter.config import C
from otter.draw import panel, text, set_color

from .common import DIE, DieLook, DieScene, TimeMap, title
from .narration import cue, line_start, scene_length
from .runs import TRAFFIC

N = 'f05_clocks'
T_WRITES, T_TICKS = cue(N, 1, 'writes whenever'), cue(N, 1, 'ticks every')
T_META = line_start(N, 2)
T_CPU13, T_OSC35 = cue(N, 3, '13 flip-flops'), cue(N, 3, 'The other 35')
T_WCROSS, T_RCROSS = cue(N, 4, 'a write happened'), cue(N, 4, 'a read of 331h')
T_BYTE = cue(N, 5, 'crosses too')
DUR = scene_length(N, tail=1.6)
CPU_CELLS = {mc for mc, c in fm.CELLS.items() if c[4] in ('iow', 'ior')}
OSC_CELLS = {mc for mc, c in fm.CELLS.items() if c[4] == 'osc'}
HOLD_TX = {f'hold{i}' for i in range(8)} | {f'tx{i}' for i in range(8)}


class Clocks(DieScene):
    name = N
    title = 'Two clocks'
    duration = DUR
    run = TRAFFIC
    tmap = TimeMap((0, 0.0), (T_WRITES, 10.6), (T_META, 24.0), (line_start(N, 3), 40.0),
                   (T_WCROSS - 0.3, 60.4), (T_WCROSS + 0.4, 61.0), (T_RCROSS - 0.3, 72.4), (T_RCROSS + 0.4, 73.0),
                   (T_BYTE - 0.3, 88.4), (T_BYTE + 0.4, 89.0), (DUR, 95.0))
    cam = CamPath((0, DIE), (DUR, DIE))

    def look(self, t):
        lk = DieLook(fuses=0.7)
        if T_META < t < line_start(N, 3):
            lk.dim, lk.focus = 0.4, set()
        elif T_CPU13 - 0.2 < t < T_OSC35:
            a = prog(t, T_CPU13 - 0.2, T_CPU13 + 0.6)
            lk.focus, lk.dim = CPU_CELLS, 1 - 0.75 * a
            lk.highlight = {mc: (C.addr, a) for mc in CPU_CELLS}
        elif T_OSC35 <= t < line_start(N, 4):
            b = prog(t, T_OSC35, T_OSC35 + 0.6)
            lk.focus, lk.dim = OSC_CELLS, 0.25
            lk.highlight = {mc: (C.clock, b) for mc in OSC_CELLS}
        elif line_start(N, 4) <= t < line_start(N, 5):
            c = prog(t, line_start(N, 4), line_start(N, 4) + 0.6)
            lk.focus = {'w_toggle', 'w_meta', 'r_toggle', 'r_meta'}
            lk.dim = 0.25
            lk.highlight = {'w_toggle': (C.ctrl, c), 'w_meta': (C.ctrl, c),
                            'r_toggle': (C.ctrl, c * prog(t, T_RCROSS - 0.6, T_RCROSS)),
                            'r_meta': (C.ctrl, c * prog(t, T_RCROSS - 0.6, T_RCROSS))}
        elif t >= line_start(N, 5):
            d = prog(t, line_start(N, 5), line_start(N, 5) + 0.6)
            lk.focus, lk.dim = HOLD_TX, 0.3
            lk.highlight = {'hold0': (C.addr, d), 'tx0': (C.spi, d)}
        return lk

    def overlay(self, f, t):
        ctx = f.ctx
        title(ctx, 'CPU: at any moment', window(t, T_WRITES - 0.3, T_META, 0.5, 0.5), C.addr)
        title(ctx, 'engine: every 62.5 ns', window(t, T_TICKS - 0.3, T_META, 0.5, 0.5), C.clock, y=140)
        self.metastable(ctx, t)
        title(ctx, '13 on the CPU’s strobes', window(t, T_CPU13 - 0.2, T_OSC35, 0.4, 0.4), C.addr)
        title(ctx, '35 on the 16 MHz clock', window(t, T_OSC35, line_start(N, 4), 0.4, 0.4), C.clock)
        w3 = window(t, line_start(N, 4), line_start(N, 5), 0.5, 0.5)
        title(ctx, 'synchronised:', w3, C.ctrl)
        text(ctx, 'write:     w_toggle → w_meta', 60, 150, 24, C.text, w3, mono=True)
        text(ctx, 'read 331h: r_toggle → r_meta', 60, 190, 24, C.text, w3, mono=True)
        w4 = window(t, line_start(N, 5), line_start(N, 6), 0.5, 0.5)
        title(ctx, 'Classic: two flip-flops on /IOW', window(t, line_start(N, 6), self.duration, 0.5, 0.6),
              C.dim_text, sub='the same gap, bridged by 74HC74s')
        title(ctx, 'hold → tx', w4, C.addr, sub='once the request has crossed')

    def metastable(self, ctx, t):
        a = window(t, T_META, line_start(N, 3), 0.6, 0.6)
        if a <= 0:
            return
        x, y, w, h = 520, 200, 880, 440
        panel(ctx, x, y, w, h, a)
        text(ctx, 'data changes right at the clock edge', x + 30, y + 50, 26, C.text, a, bold=True)
        gx, gw = x + 170, w - 210
        rows = [('clock', C.clock, y + 130), ('data', C.addr, y + 225), ('flip-flop', C.ctrl, y + 340)]
        for lab, col, yy in rows:
            text(ctx, lab, x + 30, yy, 24, col, a, mono=True)
        edge = gx + gw * 0.45
        set_color(ctx, C.clock, a)
        ctx.set_line_width(3.5)
        ctx.move_to(gx, rows[0][2])
        ctx.line_to(edge, rows[0][2])
        ctx.line_to(edge, rows[0][2] - 44)
        ctx.line_to(gx + gw, rows[0][2] - 44)
        ctx.stroke()
        d = edge - 6
        set_color(ctx, C.addr, a)
        ctx.move_to(gx, rows[1][2])
        ctx.line_to(d, rows[1][2])
        ctx.line_to(d, rows[1][2] - 44)
        ctx.line_to(gx + gw, rows[1][2] - 44)
        ctx.stroke()
        yy = rows[2][2]
        settle = edge + gw * 0.30
        set_color(ctx, C.ctrl, a)
        ctx.move_to(gx, yy)
        ctx.line_to(edge, yy)
        for k in range(61):
            xx = edge + (settle - edge) * k / 60
            ctx.line_to(xx, yy - 22 + math.sin(k * 0.9 + t * 3) * 4 * (1 - k / 60))
        end_hi = (int(t / 2.0) % 2) == 0
        ctx.line_to(settle + 10, yy - (44 if end_hi else 0))
        ctx.line_to(gx + gw, yy - (44 if end_hi else 0))
        ctx.stroke()
        text(ctx, 'neither 0 nor 1, for a moment', edge + 20, yy + 46, 22, C.ctrl,
             a * prog(t, T_META + 2.0, T_META + 2.8))


SCENE = Clocks()
