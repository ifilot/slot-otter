"""F08 — The engine: one byte, sixteen oscillator ticks, in slow motion."""
import fit_map as fm
from otter.anim import prog, window
from otter.camera import CamPath
from otter.config import C
from otter.draw import text, panel
from otter import widgets as wg

from .common import BLOCK, DIE, DieLook, DieScene, TimeMap, timing_rows
from .narration import cue, line_end, line_start, scene_length
from .runs import WRITE51

N = 'f08_engine'
T_LOAD = cue(N, 0, 'copied')
T_CLK, T_FLIPS = line_start(N, 1), cue(N, 1, 'flips')
T_RISE, T_FALL = cue(N, 2, 'rises'), cue(N, 2 + 1, 'falls')
T_PATH, T_LAST, T_REAL = cue(N, 4), cue(N, 5, 'last'), line_start(N, 6)
DUR = scene_length(N, tail=1.6)
TX = [f'tx{i}' for i in range(8)]


class Engine(DieScene):
    name = N
    title = 'Exactly eight clocks'
    duration = DUR
    run = WRITE51
    tmap = TimeMap((0, 2.1), (T_LOAD, 3.02), (line_end(N, 0), 3.3), (T_FLIPS, 4.02), (line_end(N, 1), 5.6),
                   (T_RISE, 6.02), (T_FALL, 7.02), (line_end(N, 3), 7.4), (T_PATH + 0.5, 7.7),
                   (line_end(N, 4), 14.0), (T_LAST, 19.02), (line_end(N, 5), 19.6), (DUR, 21.0))
    cam = CamPath((0, DIE), (T_CLK - 0.3, DIE), (T_CLK + 1.8, BLOCK['A']), (line_start(N, 3) - 0.3, BLOCK['A']),
                  (line_start(N, 3) + 1.8, DIE), (DUR, DIE))

    def look(self, t):
        lk = DieLook(fuses=0.6, values=1.0, pin_label_only={4, 6, 12, 40})
        if T_CLK < t < line_start(N, 3):
            lk.highlight = {'sck': (C.clock, prog(t, T_CLK + 1.0, T_CLK + 1.6))}
            if t > line_start(N, 2):
                lk.highlight['rx0'] = (C.ok, prog(t, line_start(N, 2), line_start(N, 2) + 0.6))
        if T_PATH < t < T_LAST:
            a = prog(t, T_PATH, T_PATH + 0.8)
            lk.focus = set(TX) | {'hold7'}
            lk.dim = 1 - 0.65 * a
            lk.highlight = {s: (C.spi, a) for s in TX}
        if t > T_LAST:
            lk.highlight = {'busy': (C.clock, window(t, T_LAST, T_REAL, 0.4, 0.6)),
                            'sck': (C.clock, window(t, T_LAST, T_REAL, 0.4, 0.6))}
        return lk

    def overlay(self, f, t):
        ctx = f.ctx
        m = self.model(t)
        st = self.run.state(m)
        a = window(t, 0.3, self.duration, 0.6, 0.6)
        tx = [st[f'tx{i}'] for i in range(7, -1, -1)]
        rx = [st[f'rx{i}'] for i in range(7, -1, -1)]
        panel(ctx, 1370, 40, 530, 760, a)
        wg.register(ctx, 1400, 100, tx, C.spi, a, cell=48, gap=7, title='transmit  tx7..tx0   (tx7 = MOSI)')
        wg.register(ctx, 1400, 250, rx, C.ok, a, cell=48, gap=7, title='receive  rx7..rx0')
        cnt = st['bit0'] + 2 * st['bit1'] + 4 * st['bit2']
        text(ctx, f'bit counter  {cnt}', 1400, 400, 30, C.clock, a * (0.65 + 0.35 * st['busy']), mono=True, bold=True)
        rows = timing_rows(self.run, [('busy', C.clock, 'busy'), ('SCK', C.clock, 'sck'), ('MOSI', C.spi, 'tx7'),
                                      ('MISO', C.ok, 'miso')])
        wg.timing(ctx, 1400, 480, 340, rows, 1.5, 21.0, cursor=m, row_h=50, label_w=100, grid=1.0, alpha=a,
                  title='sixteen ticks')
        # left column: what MOSI is sending, and what is happening
        panel(ctx, 30, 60, 500, 360, a)
        sa = a
        sent = 0 if m < 3 else (8 if m >= 19 else min(8, int((m - 3) // 2) + 1))
        text(ctx, '51h on MOSI', 60, 110, 28, C.spi, sa, bold=True)
        for i, b in enumerate(wg.bits_of(0x51)):
            on = i < sent
            wg.bit_cell(ctx, 84 + i * 56, 170, 48, b, C.spi if on else C.dim_text, sa * (1.0 if on else 0.45))
        ca = window(t, T_RISE - 0.3, T_PATH, 0.4, 0.6)
        text(ctx, 'SCK ↑  card reads MOSI,', 60, 260, 24, C.ok, ca)
        text(ctx, '        rx takes MISO', 60, 292, 24, C.ok, ca)
        cb = window(t, T_FALL - 0.3, T_PATH, 0.4, 0.6)
        text(ctx, 'SCK ↓  tx shifts, count + 1', 60, 340, 24, C.spi, cb)
        pa = window(t, T_PATH + 0.5, T_LAST, 0.5, 0.6)
        text(ctx, 'tx0…tx7 live in blocks:', 60, 260, 26, C.spi, pa, bold=True)
        hops = ' · '.join('ABCD'[(fm_cell(s) - 1) // 16] for s in TX)
        text(ctx, hops, 60, 300, 24, C.text, pa, mono=True)
        text(ctx, 'each hop settles within one tick', 60, 340, 22, C.dim_text, pa)
        la = window(t, T_LAST, T_REAL, 0.4, 0.6)
        text(ctx, 'last: busy drops', 60, 260, 28, C.clock, la, bold=True)
        ra = prog(t, T_REAL + 0.4, T_REAL + 1.2)
        text(ctx, '= 1 µs', 60, 330, 72, C.clock, ra, bold=True)


def fm_cell(sig):
    for mc, c in fm.CELLS.items():
        if c[0] == sig:
            return mc
    return 11


SCENE = Engine()
