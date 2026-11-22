"""F07 — The toggle handshake, tick by tick, on the synchroniser cells of block D.

w_meta and w_sync are two copies one tick apart; w_seen is w_sync delayed one
more tick (pld: w_seen.d = w_sync). pending = w_sync XOR w_seen lasts one tick."""
from otter.anim import prog, window
from otter.camera import CamPath
from otter.config import C
from otter.draw import text
from otter import widgets as wg

from .common import DieLook, DieScene, TimeMap, timing_rows, title
from .narration import cue, line_end, line_start, scene_length
from .runs import WRITE51

N = 'f07_handshake'
T_FLIP = cue(N, 0, 'changes state')
T_WHY = line_start(N, 1)
T_COPY1, T_COPY2 = cue(N, 2, 'two flip-flops'), cue(N, 2, 'by the second')
T_PEND = cue(N, 3, 'request is pending')
T_CATCH = cue(N, 3, 'agree again')
T_RESULT = line_start(N, 4)
DUR = scene_length(N, tail=1.6)
CHAIN = ['w_toggle', 'w_meta', 'w_sync', 'w_seen', 'XXL_216']
VIEW = (830, 365, 1100)


class Handshake(DieScene):
    name = N
    title = 'Crossing the bridge'
    duration = DUR
    run = WRITE51
    tmap = TimeMap((0, 0.25), (T_FLIP, 0.52), (line_end(N, 1), 0.6), (T_COPY1, 1.02), (T_COPY2 - 0.6, 1.3),
                   (T_COPY2, 2.02), (T_PEND, 2.5), (T_CATCH - 0.4, 2.75), (T_CATCH, 3.02), (line_end(N, 4), 3.4),
                   (DUR, 3.7))
    cam = CamPath((0, VIEW), (DUR, VIEW))

    def look(self, t):
        lk = DieLook(fuses=0.6, values=1.0, pin_labels=0.0)
        lk.focus = set(CHAIN)
        lk.dim = 0.3
        lk.highlight = {s: (C.ctrl, 0.8) for s in CHAIN[:4]}
        pend = self.run.state(self.model(t))['pending']
        lk.highlight['XXL_216'] = (C.ctrl, 1.0 if pend else 0.2)
        return lk

    def overlay(self, f, t):
        ctx = f.ctx
        m = self.model(t)
        a = window(t, 0.4, self.duration, 0.6, 0.6)
        rows = timing_rows(self.run, [('16 MHz', C.clock, 'osc'), ('w_toggle', C.addr, 'w_toggle'),
                                      ('w_meta', C.ctrl, 'w_meta'), ('w_sync', C.ctrl, 'w_sync'),
                                      ('w_seen', C.ctrl, 'w_seen'), ('pending', C.ctrl, 'pending'),
                                      ('busy', C.clock, 'busy')])
        wg.timing(ctx, 1360, 120, 340, rows, -0.5, 4.5, cursor=m, row_h=50, label_w=140, grid=1.0,
                  title='oscillator ticks after /IOW ↑', alpha=a)
        st = self.run.state(m)
        wa = window(t, T_WHY, line_start(N, 2), 0.6, 0.6)
        text(ctx, 'a toggle is never cleared:', 1360, 600, 28, C.ctrl, wa, bold=True)
        text(ctx, 'the engine only notices', 1360, 640, 24, C.dim_text, wa)
        text(ctx, 'that it flipped', 1360, 672, 24, C.dim_text, wa)
        pa = window(t, T_PEND - 0.8, self.duration, 0.5, 0.6)
        text(ctx, 'pending = w_sync XOR w_seen', 1360, 600, 26, C.ctrl, pa, mono=True)
        text(ctx, f"        = {st['w_sync']} XOR {st['w_seen']} = {st['pending']}", 1360, 640, 26, C.text, pa,
             mono=True)
        sa = window(t, T_CATCH, self.duration, 0.4, 0.6)
        text(ctx, 'busy rises: the engine starts', 1360, 700, 26, C.clock, sa, bold=True)

SCENE = Handshake()
