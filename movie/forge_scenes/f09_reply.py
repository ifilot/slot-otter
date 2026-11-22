"""F09 — The reply: EBh comes in on MISO, lands in the result cells (the DB
pins), and the driver's reads of 330h (two settle reads, then the real one,
as in SDRW.C io()) only switch those pins on."""
from otter.anim import prog, window, smooth, clamp
from otter.camera import CamPath
from otter.config import C
from otter.draw import text
from otter import widgets as wg

from .common import BLOCK, DIE, DieLook, DieScene, TimeMap, timing_rows
from .die import GEO, DB_PINS
from .narration import cue, line_end, line_start, scene_length
from .runs import REPLY, READ, SETTLE1, SETTLE2

N = 'f09_reply'
T_FILL, T_COPY = line_start(N, 1), cue(N, 1, 'copied')
T_READ, T_PINS = cue(N, 2, 'reads'), cue(N, 2, 'switch their pins')
T_EB, T_FLOW = cue(N, 3, 'EBh'), cue(N, 3, 'flows')
T_NOSIDE = cue(N, 4, 'never starts')
DUR = scene_length(N, tail=1.6)
VIEWR = (520, 640, 2500)
RESULT = {f'result{i}' for i in range(8)}
RX = {f'rx{i}' for i in range(8)}


class Reply(DieScene):
    name = N
    title = 'The reply'
    duration = DUR
    run = REPLY
    tmap = TimeMap((0, 0.8), (line_end(N, 0), 3.4), (T_COPY, 19.02), (line_end(N, 1), 20.4),
                   (T_READ, SETTLE1[0] + 0.05), (T_PINS, 23.5), (line_end(N, 2), 26.0),
                   (T_EB - 0.3, READ[0] - 0.4), (T_EB, READ[0] + 0.3), (line_end(N, 3), READ[0] + 4.0),
                   (T_NOSIDE, READ[1] + 0.3), (DUR, READ[1] + 2.0))
    cam = CamPath((0, DIE), (T_FILL - 0.3, DIE), (T_FILL + 1.8, BLOCK['A']), (T_COPY - 0.6, BLOCK['A']),
                  (T_COPY + 1.2, DIE), (line_start(N, 2) - 0.2, DIE), (line_start(N, 2) + 1.8, VIEWR),
                  (DUR, VIEWR))

    def look(self, t):
        lk = DieLook(fuses=0.6, values=1.0)
        lk.pin_label_only = set(DB_PINS) | {12, 18}
        if T_FILL < t < T_COPY:
            lk.focus, lk.dim = RX | {'pin:miso'}, 0.4
        elif t >= T_COPY:
            a = prog(t, T_COPY, T_COPY + 0.8)
            lk.focus, lk.dim = RESULT | RX, 1 - 0.6 * a
            lk.highlight = {s: (C.data, a) for s in RESULT}
        return lk

    def overlay(self, f, t):
        ctx = f.ctx
        m = self.model(t)
        st = self.run.state(m)
        a = window(t, 0.3, self.duration, 0.6, 0.6)
        reads = self.run.op_index(m, 'in')
        lines = ['OUT DX, AL', 'IN  AL, DX   ; settle', 'IN  AL, DX   ; settle', 'IN  AL, DX']
        extra = ('AL = EBh', C.data) if t > T_FLOW + 2.2 else None
        wg.cpu_card(ctx, lines, 30, 40, a, active=reads, w=420, extra=extra)
        rx = [st[f'rx{i}'] for i in range(7, -1, -1)]
        res = [st[f'result{i}'] for i in range(7, -1, -1)]
        from otter.draw import panel
        panel(ctx, 1475, 40, 430, 760, a)
        wg.register(ctx, 1500, 100, rx, C.ok, a, cell=40, gap=6, title='receive  rx7..rx0')
        wg.register(ctx, 1500, 270, res, C.data, a, cell=40, gap=6, title='result: the DB pin cells')
        rv = sum(st[f'rx{i}'] << i for i in range(8))
        rs = sum(st[f'result{i}'] << i for i in range(8))
        text(ctx, f'= {rv:02X}h', 1500, 178, 26, C.ok, a, mono=True, bold=True)
        text(ctx, f'= {rs:02X}h', 1500, 348, 26, C.data, a, mono=True, bold=True)
        rows = timing_rows(self.run, [('SCK', C.clock, 'sck'), ('MISO', C.ok, 'miso'), ('/IOR', C.ctrl, 'ior')])
        wg.timing(ctx, 1500, 455, 250, rows, 1.0, READ[1] + 2, cursor=m, row_h=48, label_w=90, alpha=a,
                  title='transfer, then three reads')
        oa = window(t, T_PINS - 0.3, self.duration, 0.5, 0.6)
        text(ctx, 'output enable:', 1500, 690, 24, C.data, oa, bold=True)
        text(ctx, '/PORTSEL, /IOR low', 1500, 724, 22, C.text, oa, mono=True)
        text(ctx, '/IOW high, A1 low', 1500, 754, 22, C.text, oa, mono=True)
        fa = window(t, T_FLOW, T_FLOW + 2.4, 0.3, 0.3)
        if fa > 0:
            u = smooth(clamp((t - T_FLOW) / 2.2))
            sx, sy = f.view.to_screen(GEO.pins[DB_PINS[1]]['lead'][0], 1010)
            x = sx + (330 - sx) * u
            y = sy + (300 - sy) * u
            wg.byte_card(ctx, x, y, 0xEB, C.data, fa, size=38)
        na = window(t, T_NOSIDE - 0.3, self.duration, 0.5, 0.6)
        text(ctx, 'IN 330h: no side effect', 40, 380, 28, C.text, na, bold=True)
        text(ctx, 'no transfer starts, nothing moves', 40, 416, 22, C.dim_text, na)


SCENE = Reply()
