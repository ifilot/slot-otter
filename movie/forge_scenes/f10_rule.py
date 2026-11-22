"""F10 — The 1.5 µs rule: no wait states, no busy status the CPU can read, a timing promise."""
from otter.anim import prog, window
from otter.config import C
from otter.draw import text, rounded_rect, set_color, panel
from otter.scene import Scene

from .narration import cue, line_end, line_start, scene_length

N = 'f10_rule'
T_SWEEP0, T_SWEEP1 = 0.8, line_end(N, 0)
T_PROMISE = cue(N, 1, 'at least 1.5 µs')
T_BYTE, T_EARLY, T_DROP = cue(N, 2, 'about 1.2 µs'), cue(N, 2, 'arrives while'), cue(N, 2, 'dropped')
T_SETTLE, T_PC = cue(N, 3, 'settle reads'), cue(N, 3, 'original PC')
DUR = scene_length(N, tail=1.6)
X0, US = 250, 420              # x of t = 0, pixels per microsecond
T_REL = 0.80                   # /IOW rises near the end of the OUT cycle (PC/XT)
T_SYNC = T_REL + 2.5 * 0.0625
T_END = T_SYNC + 1.0


def X(t):
    return X0 + t * US


class Rule(Scene):
    name = N
    title = 'The 1.5 µs rule'
    space = 'screen'
    duration = DUR

    def draw(self, f, t):
        ctx = f.ctx
        a = window(t, 0.2, self.duration, 0.6, 0.6)
        text(ctx, 'No busy status, no wait states', 60, 110, 44, C.text, a, bold=True)
        cur = 3.6 * prog(t, T_SWEEP0, T_SWEEP1, 'linear')
        for i in range(15):
            tt = i * 0.25
            major = i % 2 == 0
            ctx.move_to(X(tt), 250)
            ctx.line_to(X(tt), 250 + (14 if major else 7))
            set_color(ctx, C.dim_text, a)
            ctx.set_line_width(1.5)
            ctx.stroke()
            if major:
                text(ctx, f'{tt:.1f} µs', X(tt), 236, 22, C.dim_text, a, mono=True, align='center')
        text(ctx, 'CPU', X0 - 30, 362, 30, C.addr, a, bold=True, align='right')
        segs = [(0.0, 1.0, 'OUT 330h, FFh', C.addr), (1.0, 2.0, 'IN  settle', C.dim_text),
                (2.0, 3.0, 'IN  settle', C.dim_text), (3.0, 3.6, 'IN → reply', C.data)]
        hl = window(t, T_SETTLE, self.duration, 0.5, 0.6)
        for s0, s1, lab, col in segs:
            sa = a * prog(cur, s0, s0 + 0.15)
            h = hl if 'settle' in lab else 0.0
            rounded_rect(ctx, X(s0) + 3, 320, (s1 - s0) * US - 6, 64, 10)
            set_color(ctx, col, sa * (0.16 + 0.2 * h))
            ctx.fill_preserve()
            set_color(ctx, C.addr if h else col, sa)
            ctx.set_line_width(2 + 2 * h)
            ctx.stroke()
            text(ctx, lab, (X(s0) + X(s1)) / 2, 352, 25, C.text, sa, mono=True, align='center', valign='middle')
        text(ctx, 'CPLD', X0 - 30, 522, 30, C.clock, a, bold=True, align='right')
        sy = a * prog(cur, T_REL, T_REL + 0.05)
        rounded_rect(ctx, X(T_REL), 480, X(T_SYNC) - X(T_REL), 64, 8)
        set_color(ctx, C.ctrl, 0.25 * sy)
        ctx.fill_preserve()
        set_color(ctx, C.ctrl, sy)
        ctx.stroke()
        text(ctx, 'sync', (X(T_REL) + X(T_SYNC)) / 2, 466, 20, C.ctrl, sy, mono=True, align='center')
        fill = max(0.0, min(1.0, (cur - T_SYNC) / 1.0))
        if fill > 0:
            rounded_rect(ctx, X(T_SYNC), 480, (X(T_END) - X(T_SYNC)) * fill, 64, 10)
            set_color(ctx, C.clock, 0.22 * a)
            ctx.fill()
            for k in range(8):
                xx = X(T_SYNC) + (2 * k + 1) * 0.0625 * US
                if xx < X(T_SYNC) + (X(T_END) - X(T_SYNC)) * fill:
                    ctx.move_to(xx, 492)
                    ctx.line_to(xx, 532)
                    set_color(ctx, C.clock, a)
                    ctx.set_line_width(3)
                    ctx.stroke()
        rounded_rect(ctx, X(T_SYNC), 480, X(T_END) - X(T_SYNC), 64, 10)
        set_color(ctx, C.clock, a * prog(cur, T_SYNC, T_SYNC + 0.05))
        ctx.set_line_width(2)
        ctx.stroke()
        ma = a * prog(cur, T_REL, T_REL + 0.05)
        ctx.move_to(X(T_REL), 270)
        ctx.line_to(X(T_REL), 650)
        set_color(ctx, C.ctrl, ma)
        ctx.set_line_width(2.5)
        ctx.stroke()
        text(ctx, '/IOW ↑', X(T_REL), 684, 24, C.ctrl, ma, mono=True, align='center')
        ba = a * prog(t, T_BYTE, T_BYTE + 0.6)
        text(ctx, 'reply ready ≈ 1.2 µs after /IOW ↑', X(T_END) + 16, 520, 24, C.data, ba, mono=True)
        pa = a * prog(t, T_PROMISE, T_PROMISE + 0.6)
        ctx.move_to(X(T_REL), 620)
        ctx.line_to(X(T_REL) + 1.5 * US * prog(t, T_PROMISE, T_PROMISE + 1.4), 620)
        set_color(ctx, C.power, pa)
        ctx.set_line_width(5)
        ctx.stroke()
        text(ctx, '≥ 1.5 µs before the next request or the real read', X(T_REL) + 14, 610, 26, C.power,
             pa * prog(t, T_PROMISE + 0.8, T_PROMISE + 1.4), mono=True)
        ra = window(t, T_EARLY, T_SETTLE, 0.4, 0.6)
        xe = X(T_REL + 0.55)
        rounded_rect(ctx, xe - 165, 410, 330, 46, 10)
        set_color(ctx, C.bad, 0.2 * ra)
        ctx.fill_preserve()
        set_color(ctx, C.bad, ra)
        ctx.stroke()
        text(ctx, 'another OUT, while busy', xe, 433, 22, C.bad, ra, mono=True, align='center', valign='middle')
        text(ctx, '× dropped', xe + 180, 433, 26, C.bad, ra * prog(t, T_DROP, T_DROP + 0.4), bold=True,
             valign='middle')
        na = window(t, T_PC - 0.2, self.duration, 0.6, 0.6)
        panel(ctx, 60, 716, 1800, 104, na)
        text(ctx, 'PC/XT, 4.77 MHz: one I/O bus cycle ≈ 1.05 µs.', 92, 758, 28, C.text, na)
        text(ctx, 'Two settle reads already exceed 1.5 µs; faster machines still need a bench check.', 92, 796,
             24, C.dim_text, na)


SCENE = Rule()
