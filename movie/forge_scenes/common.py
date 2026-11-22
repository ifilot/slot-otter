"""Shared pieces of the Forge scenes: the die scene, model clocks, panels.

Camera views are in die units (package body 0..1000). They keep important
content above the caption band (design y > 840)."""
from __future__ import annotations

import bisect

from otter.anim import prog, window
from otter.camera import CamPath, View
from otter.config import C
from otter.draw import panel, text, rounded_rect, set_color, lighten
from otter.scene import Scene
from otter import widgets as wg

from .die import DieLook, draw_die
from .narration import cue, line_end, line_start, scene_length

FULL = (500, 640, 2500)        # package with pins; bottom leads clear the captions
DIE = (500, 600, 1900)         # the die, centred, side columns free for panels
BLOCK = {'A': (320, 364, 900), 'B': (320, 756, 900), 'C': (680, 756, 900), 'D': (680, 364, 900)}


class TimeMap:
    """Scene time -> model time (oscillator periods) through knots (t, m),
    monotone cubic (Fritsch-Carlson), so slow motion eases in and out."""

    def __init__(self, *knots):
        knots = sorted(knots)
        self.t = [k[0] for k in knots]
        self.m = [k[1] for k in knots]
        for a, b in zip(self.t, self.t[1:]):
            assert b > a, f'TimeMap knots must increase in time: {self.t}'
        n = len(knots)
        d = [(self.m[i + 1] - self.m[i]) / (self.t[i + 1] - self.t[i]) for i in range(n - 1)]
        s = [d[0]] + [0.0] * (n - 2) + [d[-1]]
        for i in range(1, n - 1):
            s[i] = 0.0 if d[i - 1] * d[i] <= 0 else 2 / (1 / d[i - 1] + 1 / d[i])
        self.s, self.d = s, d

    def __call__(self, t):
        if t <= self.t[0]:
            return self.m[0]
        if t >= self.t[-1]:
            return self.m[-1]
        i = bisect.bisect_right(self.t, t) - 1
        h = self.t[i + 1] - self.t[i]
        u = (t - self.t[i]) / h
        h00, h10 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u
        h01, h11 = -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
        return h00 * self.m[i] + h10 * h * self.s[i] + h01 * self.m[i + 1] + h11 * h * self.s[i + 1]

    def rate(self, t, dt=0.02):
        return (self(t + dt) - self(t)) / dt


class DieScene(Scene):
    space = 'die'
    run = None
    tmap = None
    vignette = 0.3
    cam = CamPath((0, FULL))

    def model(self, t):
        return self.tmap(t) if self.tmap is not None else None

    def look(self, t) -> DieLook:
        return DieLook()

    def draw(self, f, t):
        m = self.model(t)
        rate = self.tmap.rate(t) if self.tmap is not None else 1.0
        draw_die(f.ctx, f.view, self.look(t), self.run, m, rate)


def timing_rows(run, spec):
    """spec: [(label, colour, key)]; key: a state signal, or 'iow'/'ior'/'osc'/'pin:<name>'."""
    rows = []
    for label, col, key in spec:
        if key == 'osc':
            fn = (lambda m: 1 if (m % 1.0) < 0.5 else 0)
        elif key == 'iow':
            fn = (lambda m, r=run: r.iow(m))
        elif key == 'ior':
            fn = (lambda m, r=run: r.ior(m))
        elif key.startswith('pin:'):
            k = key[4:]
            fn = (lambda m, r=run, k=k: r.pin_levels(m)[k])
        else:
            fn = (lambda m, r=run, k=key: r.state(m).get(k, 0))
        rows.append((label, col, fn))
    return rows


def title(ctx, s, alpha, color=C.text, sub=None, x=60, y=96, size=34):
    """Scene caption in the top-left side column."""
    if alpha <= 0:
        return
    text(ctx, s, x, y, size, color, alpha, bold=True)
    if sub:
        text(ctx, sub, x, y + 36, 22, C.dim_text, alpha)


def stat(ctx, value, label, x, y, color, alpha, size=64):
    if alpha <= 0:
        return
    text(ctx, value, x, y, size, color, alpha, bold=True)
    text(ctx, label, x, y + 34, 22, C.dim_text, alpha)


__all__ = ['FULL', 'DIE', 'BLOCK', 'TimeMap', 'DieScene', 'DieLook', 'timing_rows', 'title', 'stat',
           'cue', 'line_start', 'line_end', 'scene_length', 'prog', 'window', 'View', 'CamPath', 'panel',
           'text', 'wg', 'rounded_rect', 'set_color', 'lighten', 'C']
