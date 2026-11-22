"""F02 — Inside the chip: package, die, logic blocks, global bus, pins, clock."""
import math

from otter.anim import prog, window
from otter.camera import CamPath
from otter.config import C
from otter.draw import glow_dot

from .common import DIE, FULL, DieLook, DieScene, TimeMap, title
from .die import BUS0, BUS1, DIE0, DIE1, PIN_LABEL
from .narration import cue, scene_length
from .runs import IDLE

N = 'f02_inside'
T_OPEN = cue(N, 0, 'silicon die')
T_BLOCKS, T_MC = cue(N, 1, 'four logic blocks'), cue(N, 1, '16 macrocells')
T_BUS = cue(N, 2, 'global bus')
T_PINS, T_SD = cue(N, 3, 'ISA bus'), cue(N, 3, 'SD card')
T_CLOCK = cue(N, 4, 'pin 2')
DUR = scene_length(N, tail=1.8)
ISA_PINS = [9, 17, 18, 19, 20, 21, 25, 26, 27, 28, 29, 31, 33]
SD_PINS = [4, 6, 12, 40, 24]


class Inside(DieScene):
    name = N
    title = 'Inside the chip'
    duration = DUR
    run = IDLE
    tmap = TimeMap((0, 0.0), (DUR, DUR * 1.6))
    cam = CamPath((0, (500, 500, 1640)), (T_OPEN + 2.5, FULL), (T_BLOCKS - 0.3, FULL), (T_BLOCKS + 2.0, DIE),
                  (cue(N, 3) - 0.3, DIE), (cue(N, 3) + 1.8, FULL), (DUR, FULL))

    def look(self, t):
        lk = DieLook(minor_pins=True)
        lk.package = 1.0 - prog(t, T_OPEN - 0.6, T_OPEN + 2.0)
        lk.pin_labels = prog(t, T_PINS - 0.8, T_PINS + 0.2)
        lk.cell_labels = prog(t, T_MC - 0.5, T_MC + 0.8)
        lk.logic = 0.0
        for i, b in enumerate('ABCD'):
            lk.block_glow[b] = window(t, T_BLOCKS + 0.5 * i, T_MC + 0.6, 0.3, 0.8)
        lk.bus_label = prog(t, T_BUS, T_BUS + 0.8)
        ga = window(t, T_PINS - 0.2, T_CLOCK, 0.5, 0.6)
        for p in ISA_PINS:
            lk.pin_glow[p] = ga * (0.55 + 0.45 * math.sin(t * 3 + p) ** 2)
        sa = window(t, T_SD - 0.2, T_CLOCK, 0.5, 0.6)
        for p in SD_PINS:
            lk.pin_glow[p] = sa
        lk.clock = 0.2 + 1.2 * prog(t, T_CLOCK, T_CLOCK + 0.8)
        return lk

    def draw(self, f, t):
        super().draw(f, t)
        ba = window(t, T_BUS, cue(N, 3), 0.6, 0.6)
        if ba > 0:
            v = f.view
            for k in range(14):
                u = ((t - T_BUS) * 0.22 + k / 14) % 1.0
                lane = BUS0 + 4 + (k * 7 % 9) * (BUS1 - BUS0 - 8) / 8
                y = DIE0 + 30 + u * (DIE1 - DIE0 - 60) if k % 2 else DIE1 - 30 - u * (DIE1 - DIE0 - 60)
                sx, sy = v.to_screen(lane, y)
                glow_dot(f.ctx, sx, sy, 4.5, C.data, ba)

    def overlay(self, f, t):
        ctx = f.ctx
        title(ctx, '4 logic blocks', window(t, T_BLOCKS, T_BUS - 0.2, 0.5, 0.5), sub='16 macrocells each: 64')
        title(ctx, 'the global bus', window(t, T_BUS, cue(N, 3) - 0.2, 0.5, 0.5), C.data,
              sub='every block picks its inputs here')
        title(ctx, f'{len(PIN_LABEL)} signals on 44 pins', window(t, T_PINS - 0.3, T_CLOCK - 0.2, 0.5, 0.5),
              sub='ISA bus  ·  SD card')
        title(ctx, 'pin 2: the 16 MHz clock', window(t, T_CLOCK, self.duration, 0.5, 0.6), C.clock,
              sub='to every macrocell')


SCENE = Inside()
