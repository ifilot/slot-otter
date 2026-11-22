"""F06 — OUT 330h, 51h: the byte is captured on the rising edge of /IOW.

The DB pins carry 51h; at the edge (on the word "There") the eight bits travel
from their pins through the global bus and block switch matrices into the hold
cells; load_tx and w_toggle are clocked too. Then writes for other cards:
clocked, but kept."""
from otter.anim import prog, window
from otter.camera import CamPath
from otter.config import C
from otter.draw import text
from otter import widgets as wg

from .common import DieLook, DieScene, TimeMap, timing_rows, title
from .die import draw_die
from .narration import cue, line_start, scene_length
from .runs import FOREIGN, WRITE51

N = 'f06_write'
T_SEL, T_IOW = cue(N, 1, 'pulls'), cue(N, 2, 'goes low')
T_SNAP, T_EDGE = cue(N, 3, 'takes one snapshot'), cue(N, 4, 'There')
T_TENTH = cue(N, 4, 'a tenth')
T_FOREIGN, T_ANY = line_start(N, 5), cue(N, 5, 'to any card')
DUR = scene_length(N, tail=1.8)
VIEW = (520, 640, 2500)
CAPTURE = {f'hold{i}' for i in range(8)} | {'load_tx', 'w_toggle'}
LABELS = {9, 17, 19, 20, 21, 25, 26, 27, 28, 29, 31, 33}


class Write(DieScene):
    name = N
    title = 'Catching the byte'
    duration = DUR
    run = WRITE51
    tmap = TimeMap((0, -13.0), (T_SEL, -7.3), (T_IOW, -6.0), (T_SNAP - 0.4, -1.0), (T_SNAP, -0.7),
                   (T_EDGE, 0.5), (T_FOREIGN, 0.8), (DUR, 0.95))
    fmap = TimeMap((T_FOREIGN, -3.5), (T_ANY, 0.55), (T_ANY + 3.2, 7.55), (DUR, 9.0))
    cam = CamPath((0, VIEW), (DUR, VIEW))

    def look(self, t):
        lk = DieLook(fuses=0.6, values=1.0)
        lk.pin_label_only = LABELS
        lk.focus = CAPTURE | {'A', 'B', 'C', 'D'} if t < T_SNAP - 0.5 else CAPTURE
        lk.dim = 0.45
        if t > T_SNAP - 0.5:
            a = prog(t, T_SNAP - 0.5, T_SNAP)
            lk.highlight = {s: (C.addr, a) for s in CAPTURE if s.startswith('hold')}
            tw = window(t, T_TENTH, T_FOREIGN, 0.3, 0.6)
            lk.highlight['w_toggle'] = (C.ctrl, tw)
            lk.highlight['load_tx'] = (C.addr, window(t, T_EDGE + 1.5, T_FOREIGN, 0.3, 0.6))
        return lk

    def draw(self, f, t):
        if t < T_FOREIGN:
            super().draw(f, t)
        else:
            draw_die(f.ctx, f.view, self.look(t), FOREIGN, self.fmap(t), 1.0)

    def overlay(self, f, t):
        ctx = f.ctx
        foreign = t >= T_FOREIGN
        run = FOREIGN if foreign else WRITE51
        m = self.fmap(t) if foreign else self.model(t)
        a = window(t, 0.4, self.duration, 0.6, 0.6)
        lines = ['MOV DX, 330h', 'MOV AL, 51h', 'OUT DX, AL'] if not foreign else \
            ['OUT 2F8h, AL', '; another card', 'OUT 3F8h, AL']
        act = 2 if not foreign else (0 if m < 3 else 2)
        wg.cpu_card(ctx, lines, 30, 40, a, active=act, w=360)
        rows = timing_rows(run, [('/PORTSEL', C.addr, 'pin:nsel'), ('/IOW', C.ctrl, 'iow'),
                                 ('w_toggle', C.ctrl, 'w_toggle')])
        t0, t1 = (-11.0, 3.0) if not foreign else (-3.5, 9.0)
        wg.timing(ctx, 40, 350, 200, rows, t0, t1, cursor=m, alpha=window(t, T_SEL - 0.5, self.duration, 0.6, 0.6),
                  row_h=50, label_w=120, title='bus cycle')
        st = run.state(m)
        hold = [st[f'hold{i}'] for i in range(7, -1, -1)]
        ra = window(t, T_EDGE + 0.2, self.duration, 0.4, 0.6)
        wg.register(ctx, 1500, 110, hold, C.addr, ra, cell=42, gap=6, title='hold7..hold0',
                    labels=[str(7 - i) for i in range(8)])
        text(ctx, f"load_tx = {st['load_tx']}", 1500, 290, 24, C.text, ra, mono=True)
        text(ctx, f"w_toggle = {st['w_toggle']}", 1500, 326, 24, C.ctrl, ra, mono=True)
        da = window(t, T_SEL, T_EDGE + 2.5, 0.5, 0.6)
        v, drv = run.db(m)
        if v is not None:
            wg.byte_card(ctx, 1640, 470, v, C.data, da, size=40, label='on the data lines')
        text(ctx, '/IOW ↑  captured', 1500, 400, 30, C.ctrl, window(t, T_EDGE, T_FOREIGN, 0.3, 0.6), bold=True)
        fa = prog(t, T_FOREIGN + 0.4, T_FOREIGN + 1.2)
        text(ctx, 'write for another card:', 1500, 400, 26, C.text, fa, bold=True)
        text(ctx, '/PORTSEL stays high,', 1500, 436, 22, C.dim_text, fa)
        text(ctx, 'hold keeps 51h', 1500, 466, 22, C.dim_text, fa)


SCENE = Write()
