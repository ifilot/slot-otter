"""F03 — One macrocell, on the real programmed array of block A.

Columns from the switch matrix, product-term rows, programmed fuses (dots
decoded from slototter.jed), and macrocell 11's three terms evaluating live
while FFh shifts out: LOAD fires on "load", SHIFT on "take the bit", HOLD on
"keep". Then the two kinds of clock."""
import fit_map as fm
from otter.anim import prog, window
from otter.camera import CamPath
from otter.config import C
from otter.draw import text, panel

from .common import BLOCK, DIE, DieLook, DieScene, TimeMap, title
from .die import BLOCKS, PT_AT, SIG_MC, mux_for, _pt_value, line_values
from .narration import cue, line_end, scene_length
from .runs import REPLY

N = 'f03_macrocell'
T_COLS, T_DOTS, T_AND = cue(N, 1), cue(N, 2), cue(N, 2, 'one wide AND')
T_OR, T_FF = cue(N, 3), cue(N, 3, 'flip-flop')
T_MC, T_HOLD, T_LOAD, T_SHIFT = cue(N, 4), cue(N, 4, 'keep the old'), cue(N, 4, 'load a new'), \
    cue(N, 4, 'take the bit')
T_165 = cue(N, 4, "one stage")
T_CLK, T_GREEN, T_AMBER = cue(N, 5), cue(N, 5, 'Green'), cue(N, 5, 'Amber')
T_BOTH = cue(N, 6)
DUR = scene_length(N, tail=2.0)
A, B = BLOCKS['A'], BLOCKS['B']
HOLD0 = SIG_MC['hold0']
OSC_B = [mc for mc in range(17, 33) if fm.CELLS[mc][4] == 'osc']
IOW_B = [mc for mc in range(17, 33) if fm.CELLS[mc][4] in ('iow', 'ior')]
TERMS = {1: ('HOLD', 'keep MOSI'), 2: ('LOAD', '!busy & w_pending & load_tx & hold7'),
         3: ('SHIFT', 'busy & SCK & tx6   (SCK falls)')}
MC11_VIEW = (300, 372, 340)


class Macrocell(DieScene):
    name = N
    title = 'One macrocell'
    duration = DUR
    run = REPLY
    tmap = TimeMap((0, 0.4), (T_HOLD, 1.2), (T_LOAD - 0.3, 2.2), (T_LOAD + 0.3, 2.6), (T_SHIFT - 0.3, 4.1),
                   (T_SHIFT + 0.3, 4.5), (line_end(N, 4), 5.6), (DUR, 9.0))
    cam = CamPath((0, BLOCK['A']), (T_COLS - 0.3, BLOCK['A']), (T_COLS + 1.6, (330, 230, 440)),
                  (T_DOTS + 0.2, (330, 230, 440)), (T_DOTS + 2.0, (318, 214, 230)),
                  (T_OR - 0.3, (318, 214, 230)), (T_OR + 2.2, MC11_VIEW), (T_CLK - 0.3, MC11_VIEW),
                  (T_CLK + 2.0, BLOCK['B']), (T_BOTH - 0.2, BLOCK['B']), (T_BOTH + 2.2, DIE), (DUR, DIE))

    def look(self, t):
        lk = DieLook(values=prog(t, T_OR, T_OR + 1.0) * (1 - prog(t, T_BOTH, T_BOTH + 1)))
        lk.mux_labels = window(t, T_COLS + 0.8, T_DOTS + 1.0, 0.8, 0.6)
        lk.pin_labels = prog(t, T_BOTH + 1.5, T_BOTH + 2.5)
        if T_OR < t < T_CLK:
            lk.focus = {11, 12}
            lk.dim = 1 - 0.6 * prog(t, T_OR, T_OR + 1.0)
            lk.highlight = {11: (C.spi, window(t, T_OR + 0.5, T_CLK, 0.6, 0.6))}
        if T_GREEN < t < T_BOTH + 0.5:
            g = prog(t, T_GREEN, T_GREEN + 0.6)
            a = prog(t, T_AMBER, T_AMBER + 0.6)
            lk.highlight = {mc: (C.clock, g) for mc in OSC_B}
            lk.highlight.update({mc: (C.addr, a) for mc in IOW_B})
        if t >= T_BOTH:
            ca = prog(t, T_BOTH + 1.6, T_BOTH + 2.6)
            lk.highlight = {mc: ((C.clock if c[4] == 'osc' else C.addr), ca)
                            for mc, c in fm.CELLS.items() if c[4] in ('osc', 'iow', 'ior')}
            lk.cell_labels = 1 - 0.5 * ca
        return lk

    def _row_on(self, t, mc, n):
        m = self.model(t)
        lines, fold = line_values(self.run.state(m), self.run.pin_levels(m))
        return bool(_pt_value(PT_AT[(mc, n)], lines, fold))

    def overlay(self, f, t):
        v = f.view
        ctx = f.ctx

        def callout(wx, wy, dx, dy, label, col, a, size=26, mono=False):
            if a <= 0:
                return
            sx, sy = v.to_screen(wx, wy)
            ctx.move_to(sx, sy)
            ctx.line_to(sx + dx, sy + dy)
            ctx.set_source_rgba(*col[:3], 0.85 * a)
            ctx.set_line_width(2.5)
            ctx.stroke()
            ctx.arc(sx, sy, 5, 0, 6.3)
            ctx.fill()
            f.pill(label, sx + dx, sy + dy, size=size, color=col, alpha=a, align='center', mono=mono)

        a0 = window(t, 0.6, T_COLS, 0.6, 0.6)
        x, y, w, h = A.mc_rect(1)
        callout(x + w / 2, y, 30, -70, 'macrocells', C.text, a0)
        callout(A.ax0 + 150, A.row_y(0, 3), 120, -90, 'five rows each', C.text, a0)
        a1 = window(t, T_COLS + 0.8, T_DOTS, 0.6, 0.6)
        j = mux_for(A, SIG_MC['busy'], 'fb')
        callout(A.mux_x(j), A.y0 + 16, 220, -60, '40 lines from the global bus', C.data, a1)
        callout(A.col_x(16 + 2 * j), A.ya + 40, -160, 80, 'busy', C.clock, a1, mono=True)
        callout(A.col_x(17 + 2 * j), A.ya + 70, 160, 80, 'NOT busy', C.clock, a1, mono=True)
        a2 = window(t, T_DOTS + 1.6, T_OR, 0.6, 0.6)
        p = PT_AT[(1, 1)]
        callout(A.col_x(16 + p['cols'][0]), A.row_y(0, 1), 160, -80, 'programmed fuse', C.text, a2)
        a2b = window(t, T_AND, T_OR, 0.5, 0.6)
        callout(A.ax0 + 200, A.row_y(1, 2), 120, 110, 'one row = one AND gate', C.ok, a2b)
        # macrocell 11 and its three product terms
        a3 = window(t, T_FF, T_CLK, 0.6, 0.6)
        panel(ctx, 1150, 64, 730, 300, a3)
        text(ctx, 'MACROCELL 11 (tx7)  →  MOSI', 1180, 106, 24, C.spi, a3, mono=True, bold=True)
        for n, (kind, eq) in TERMS.items():
            on = self._row_on(t, 11, n) and t > T_MC
            col = C.spi if on else C.dim_text
            text(ctx, ('●' if on else '○') + f'  {kind:<5} {eq}', 1180, 112 + 52 * n, 22, col, a3, mono=True,
                 bold=on)
        x, y, w, h = A.mc_rect(11)
        callout(x + w, y + h / 2, 260, 150, 'OR of the rows → flip-flop → pin 6', C.spi,
                window(t, T_FF, T_MC + 1.0, 0.6, 0.6))
        text(ctx, "= one stage of Classic's 165", 1180, 336, 24, C.text, a3 * prog(t, T_165, T_165 + 0.6), bold=True)
        # clocks
        a4 = window(t, T_AMBER + 0.4, T_BOTH, 0.5, 0.6)
        clock_pt = next(n for n in range(1, 6) if PT_AT.get((HOLD0, n)) and PT_AT[(HOLD0, n)]['kind'] == 'clock')
        callout(B.ax0 + 160, B.row_y(HOLD0 - 1 - B.base, clock_pt), 120, -110, 'clock term: /IOW', C.addr, a4,
                mono=True)
        title(ctx, 'green: 16 MHz clock', window(t, T_GREEN, T_BOTH, 0.5, 0.6), C.clock)
        title(ctx, 'amber: clocked by a product term', window(t, T_AMBER, T_BOTH, 0.5, 0.6), C.addr, y=140)
        title(ctx, 'both kinds, in one chip', prog(t, T_BOTH + 1.6, T_BOTH + 2.6), C.text)


SCENE = Macrocell()
