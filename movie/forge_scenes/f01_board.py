"""F01 — The Forge board. Bus traffic flows into U1 and out to the SD card along
the real copper of pcb/cpld/cpld.kicad_pcb; then the camera dives into U1.
Events are keyed to the spoken words (narration.cue)."""
from otter.anim import prog, window
from otter.camera import CamPath
from otter.config import C
from otter.draw import text
from otter.scene import Scene

from .narration import cue, line_end, scene_length

N = 'f01_board'
BOARD = (128.0, 80.0, 150.0)
U1 = (158.35, 86.55)
PERIOD = 3.4
T_THREE = cue(N, 1)
T_688, T_125 = cue(N, 2, '74HCT688'), cue(N, 2, '74LVC125')
T_U1, T_DIVE = cue(N, 3), cue(N, 4, 'follow our byte')
DUR = scene_length(N, tail=1.6)

ADDR = [f'A{i}' for i in range(2, 10)] + ['AEN']
DATA = [f'DB{i}' for i in range(8)]
FLOWS = ([(n, C.addr, None, 0.0) for n in ADDR] + [('~{PORTSEL}', C.addr, ('U4', '19'), 0.55)]
         + [(n, C.data, None, 0.25) for n in DATA] + [('~{WR}', C.ctrl, None, 0.45)]
         + [('CLK', C.clock, ('U1', '4'), 1.35), ('MOSI', C.spi, ('U1', '6'), 1.35),
            ('Net-(R4-Pad2)', C.clock, ('R4', '2'), 1.6), ('Net-(R2-Pad2)', C.spi, ('R2', '2'), 1.6),
            ('SCK_LLS', C.clock, ('U3', '6'), 1.8), ('DI_LLS', C.spi, ('U3', '3'), 1.8),
            ('D0_LLS', C.ok, ('J1', '7'), 2.05), ('Net-(R5-Pad2)', C.ok, ('R5', '2'), 2.25),
            ('MISO', C.ok, ('U3', '11'), 2.4)])


def _source(stage, net, src):
    if src:
        return [src]
    return [(p.ref, p.name) for p in stage.board.net_pads(net) if p.ref == 'J2'][:1]


class Board(Scene):
    name = N
    title = 'Slot-otter Forge'
    space = 'board'
    duration = DUR
    cam = CamPath((0, BOARD), (T_DIVE - 0.5, BOARD), (T_DIVE + 3.0, (U1[0], U1[1], 66.0)),
                  (DUR, (U1[0], U1[1], 34.0)))

    def draw(self, f, t):
        f.board(xray=1.0)
        traffic = window(t, 0.6, T_DIVE + 1.0, 0.8, 1.2)
        if traffic > 0:
            ph = (t - 0.6) % PERIOD
            for net, col, src, start in FLOWS:
                u = ph - start
                if 0 <= u <= 1.3:
                    a = traffic * (1.0 - prog(u, 0.9, 1.3))
                    f.net(net, col, a, front=u * 70.0, source=_source(f.s, net, src))
        f.outline('U4', C.addr, window(t, T_688, T_U1 + 0.5, 0.5, 0.6), label='74HCT688  ·  address', label_size=22)
        f.outline('U3', C.power, window(t, T_125, T_U1 + 0.5, 0.5, 0.6), label='74LVC125  ·  to 3.3 V',
                  label_size=22, label_side='left')
        ua = prog(t, T_U1, T_U1 + 0.8)
        f.outline('U1', C.ctrl, ua * (1 - prog(t, DUR - 3.0, DUR - 1.5)), label='ATF1504AS  ·  CPLD',
                  label_size=24)
        f.spotlight(['U1'], 0.6 * ua)

    def overlay(self, f, t):
        ctx = f.ctx
        a = window(t, 0.4, T_THREE - 0.2, 0.8, 0.6)
        text(ctx, 'Slot-otter Forge', 60, 110, 56, C.text, a, bold=True)
        text(ctx, 'the CPLD board  ·  same ports, same driver as Classic', 62, 154, 24, C.dim_text, a)
        b = window(t, T_THREE, T_DIVE, 0.6, 0.6)
        text(ctx, 'Classic', 60, 100, 24, C.dim_text, b)
        text(ctx, '14 logic chips', 60, 144, 42, C.dim_text, b, bold=True)
        text(ctx, 'Forge', 420, 100, 24, C.ctrl, b)
        text(ctx, '3', 420, 144, 42, C.text, b, bold=True)
        c = window(t, T_U1 + 0.6, T_DIVE, 0.6, 0.6)
        text(ctx, '12 of the 14 now inside U1', 60, 196, 26, C.ctrl, c, bold=True)
        f.fade_black(1.0 - prog(t, 0.0, 0.8))


SCENE = Board()
