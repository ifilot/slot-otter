"""Explanatory stills for the Slot-otter Forge movie: how the CPLD works.

    cd movie && .venv/bin/python forge/stills.py            # all stills
    cd movie && .venv/bin/python forge/stills.py 04 09      # selected stills

Output: movie/build/forge-stills-v2/NN-name.png (1920x1080) and contact-sheet.jpg.
Facts come from pcb/cpld/logic (CUPL source, README, fitter report); every
waveform comes from the cycle model in cpld_model.py.
"""
from __future__ import annotations

import math
import os
import sys

import cairo
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
MOVIE = os.path.dirname(HERE)
REPO = os.path.dirname(MOVIE)
sys.path.insert(0, MOVIE)
sys.path.insert(0, HERE)

from otter.config import C, hexrgb  # noqa: E402
from otter.draw import (arrow, glow_dot, glow_stroke, mix, panel, polyline,  # noqa: E402
                        rounded_rect, set_color, text, text_width, font)
import cpld_model as cm  # noqa: E402
import fit_map as fm  # noqa: E402

W, H = 1920, 1080
OUT = os.path.join(MOVIE, 'build', 'forge-stills-v2')

AMBER, CYAN, PINK, LIME, PURPLE, CORAL, MINT = C.addr, C.data, C.ctrl, C.clock, C.spi, C.power, C.ok
GREY = hexrgb('#8aa0b8')
DIM = hexrgb('#5d7189')
LINE = hexrgb('#2b3d55')
TEXT, SOFT = C.text, C.dim_text
CELL_BG = hexrgb('#0f1a29')

JOB_COLOR = {fm.CAPTURE: AMBER, fm.SYNC: PINK, fm.ENGINE: LIME, fm.TX: PURPLE,
             fm.RX: MINT, fm.BUS: CYAN, fm.HELPER: GREY, fm.CTRL_OUT: CORAL}
JOB_LABEL = [(fm.CAPTURE, 'ISA capture', 'clocked by /IOW or /IOR'),
             (fm.SYNC, 'Synchronisers', 'request crossing to 16 MHz'),
             (fm.ENGINE, 'Engine', 'busy, SCK, bit counter'),
             (fm.TX, 'Transmit', 'tx0..tx7, MOSI'),
             (fm.RX, 'Receive', 'rx0..rx7, from MISO'),
             (fm.BUS, 'Result', 'held in the DB pins'),
             (fm.CTRL_OUT, 'Card control', '/CS and the MISO pull'),
             (fm.HELPER, 'Fitter helpers', 'shared combinational terms')]


# ---------------------------------------------------------------------------
# Frame
# ---------------------------------------------------------------------------
class Still:
    def __init__(self, topic, title):
        self.surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        self.ctx = ctx = cairo.Context(self.surf)
        set_color(ctx, C.bg)
        ctx.paint()
        g = cairo.RadialGradient(W * 0.5, H * 0.42, 60, W * 0.5, H * 0.42, W * 0.62)
        g.add_color_stop_rgba(0, 0.09, 0.16, 0.26, 0.85)
        g.add_color_stop_rgba(1, 0.04, 0.06, 0.10, 0)
        ctx.set_source(g)
        ctx.paint()
        text(ctx, topic, 72, 72, 20, CYAN, mono=True)
        text(ctx, title, 70, 146, 60, TEXT, bold=True)
        self.hline(72, 1848, 196)

    def hline(self, x0, x1, y, color=LINE, w=2):
        c = self.ctx
        set_color(c, color)
        c.set_line_width(w)
        c.move_to(x0, y)
        c.line_to(x1, y)
        c.stroke()

    def caption(self, s):
        self.hline(72, 1848, 968)
        text(self.ctx, s, W / 2, 1026, 30, TEXT, align='center')

    def save(self, name):
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, name)
        self.surf.write_to_png(path)
        print('wrote', os.path.relpath(path, REPO))


def box(ctx, x, y, w, h, fill=CELL_BG, edge=LINE, r=12, lw=2, alpha=1.0):
    rounded_rect(ctx, x, y, w, h, r)
    set_color(ctx, fill, alpha)
    ctx.fill_preserve()
    ctx.set_line_width(lw)
    set_color(ctx, edge, alpha)
    ctx.stroke()


def tint(c, u=0.82):
    """Dark fill tinted towards colour c."""
    return mix(c, C.bg, u)


def line(ctx, pts, color, w=2.5, alpha=1.0, dash=None):
    ctx.save()
    if dash:
        ctx.set_dash(dash)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    polyline(ctx, pts)
    set_color(ctx, color, alpha)
    ctx.set_line_width(w)
    ctx.stroke()
    ctx.restore()


def arrow_path(ctx, pts, color, w=3, head=12, alpha=1.0):
    if len(pts) > 2:
        line(ctx, pts[:-1], color, w, alpha)
    arrow(ctx, *pts[-2], *pts[-1], color, w, head, alpha)


def dot(ctx, x, y, color, r=5):
    ctx.arc(x, y, r, 0, 2 * math.pi)
    set_color(ctx, color)
    ctx.fill()


def pill(ctx, x, y, label, color, size=18, mono=True, pad=12, h=None, align='left'):
    font(ctx, size, mono=mono)
    w = text_width(ctx, label) + 2 * pad
    h = h or size + 16
    if align == 'center':
        x -= w / 2
    box(ctx, x, y - h / 2, w, h, tint(color, 0.78), color, h / 2, 1.5)
    text(ctx, label, x + pad, y, size, lighten(color), mono=mono, valign='middle')
    return w


def lighten(c, u=0.35):
    return mix(c, (1, 1, 1, 1), u)


def bullet_list(ctx, x, y, items, size=24, gap=40, color=TEXT, dotc=CYAN, maxw=None):
    for it in items:
        if isinstance(it, tuple):
            s, dc = it
        else:
            s, dc = it, dotc
        if dc is not None:
            dot(ctx, x + 6, y - size * 0.33, dc, 4.5)
        text(ctx, s.strip(), x + 24, y, size, color if dc is not None or s[:1] != ' ' else SOFT)
        y += gap
    return y


# ---------------------------------------------------------------------------
# Waveforms
# ---------------------------------------------------------------------------
class Wave:
    """Timing diagram: one column per oscillator tick."""

    def __init__(self, ctx, x0, y0, dx, label_x=None, row_h=58, amp=26):
        self.ctx, self.x0, self.y0, self.dx = ctx, x0, y0, dx
        self.label_x = label_x if label_x is not None else x0 - 24
        self.row_h, self.amp = row_h, amp
        self.row = 0

    def x(self, t):
        return self.x0 + t * self.dx

    def _label(self, name, color, sub=None):
        y = self.y0 + self.row * self.row_h
        text(self.ctx, name, self.label_x, y - (6 if sub else 0) - self.amp / 2 + 8,
             20, color, mono=True, align='right', valign='middle')
        if sub:
            text(self.ctx, sub, self.label_x, y - self.amp / 2 + 20, 14, SOFT,
                 align='right', valign='middle')
        return y

    def digital(self, name, vals, color, sub=None, t0=0, width=3):
        """vals[i] = level during [t0+i, t0+i+1)."""
        y = self._label(name, color, sub)
        lo, hi = y, y - self.amp
        pts = []
        for i, v in enumerate(vals):
            xa, xb = self.x(t0 + i), self.x(t0 + i + 1)
            yy = hi if v else lo
            if pts and pts[-1][1] != yy:
                pts.append((xa, yy))
            elif not pts:
                pts.append((xa, yy))
            pts.append((xb, yy))
        # soft fill under the high parts
        c = self.ctx
        for i, v in enumerate(vals):
            if v:
                c.rectangle(self.x(t0 + i), hi, self.dx, self.amp)
                set_color(c, color, 0.10)
                c.fill()
        glow_stroke(c, lambda cc: polyline(cc, pts), color, width, glow=0.35, core=False)
        self.row += 1
        return y

    def bus(self, name, vals, color, sub=None, t0=0, fmt=str, hide=None):
        """Value segments; consecutive equal values merge into one box."""
        y = self._label(name, color, sub)
        hi, lo = y - self.amp, y
        c = self.ctx
        segs = []
        for i, v in enumerate(vals):
            if segs and segs[-1][2] == v:
                segs[-1][1] = i + 1
            else:
                segs.append([i, i + 1, v])
        for a, b, v in segs:
            xa, xb = self.x(t0 + a) + 2, self.x(t0 + b) - 2
            idle = v is None or (hide is not None and v == hide)
            k = 6
            c.move_to(xa, (hi + lo) / 2)
            c.line_to(xa + k, hi)
            c.line_to(xb - k, hi)
            c.line_to(xb, (hi + lo) / 2)
            c.line_to(xb - k, lo)
            c.line_to(xa + k, lo)
            c.close_path()
            set_color(c, color, 0.05 if idle else 0.16)
            c.fill_preserve()
            if v is None:
                c.save()
                c.clip_preserve()
                for hx in range(int(xa) - 40, int(xb) + 40, 12):
                    c.move_to(hx, lo)
                    c.line_to(hx + (lo - hi), hi)
                set_color(c, color, 0.28)
                c.set_line_width(1.2)
                c.stroke()
                c.restore()
                c.move_to(xa, (hi + lo) / 2)
                c.line_to(xa + k, hi)
                c.line_to(xb - k, hi)
                c.line_to(xb, (hi + lo) / 2)
                c.line_to(xb - k, lo)
                c.line_to(xa + k, lo)
                c.close_path()
            set_color(c, color, 0.45 if idle else 1.0)
            c.set_line_width(2)
            c.stroke()
            if not idle:
                text(c, fmt(v), (xa + xb) / 2, (hi + lo) / 2, 17, lighten(color), mono=True,
                     align='center', valign='middle')
        self.row += 1
        return y

    def grid(self, t0, t1, top, bottom, every=1, color=LINE, alpha=0.55):
        c = self.ctx
        c.save()
        c.set_dash([3, 6])
        for t in range(t0, t1 + 1, every):
            c.move_to(self.x(t), top)
            c.line_to(self.x(t), bottom)
        set_color(c, color, alpha)
        c.set_line_width(1)
        c.stroke()
        c.restore()

    def mark(self, t, top, bottom, color, label=None, label_y=None, w=2, align='center', size=17):
        c = self.ctx
        c.move_to(self.x(t), top)
        c.line_to(self.x(t), bottom)
        set_color(c, color, 0.9)
        c.set_line_width(w)
        c.stroke()
        if label:
            text(c, label, self.x(t) + (8 if align == 'left' else 0), label_y or top - 10, size,
                 color, mono=True, align=align)


# ---------------------------------------------------------------------------
# The fitted chip
# ---------------------------------------------------------------------------
class Floorplan:
    """ATF1504AS drawn as four logic blocks with the real fitted cells."""

    def __init__(self, ctx, x, y, cw=136, ch=50, gx=8, gy=8, gap=64, header=40):
        self.ctx, self.x, self.y = ctx, x, y
        self.cw, self.ch, self.gx, self.gy, self.gap, self.header = cw, ch, gx, gy, gap, header
        self.bw = 4 * cw + 3 * gx + 32
        self.bh = header + 4 * ch + 3 * gy + 22
        self.w = 2 * self.bw + gap
        self.h = 2 * self.bh + gap

    def block_origin(self, b):
        col, row = b % 2, b // 2
        return (self.x + col * (self.bw + self.gap), self.y + row * (self.bh + self.gap))

    def cell_rect(self, mc):
        b = (mc - 1) // 16
        i = (mc - 1) % 16
        bx, by = self.block_origin(b)
        col, row = i % 4, i // 4
        x = bx + 16 + col * (self.cw + self.gx)
        y = by + self.header + row * (self.ch + self.gy)
        return x, y, self.cw, self.ch

    def center(self, mc):
        x, y, w, h = self.cell_rect(mc)
        return x + w / 2, y + h / 2

    def draw(self, focus=None, dim_alpha=0.28, show_pins=True, names=True, underlay=None,
             badges=None):
        """focus: set of jobs or signals to light; others dimmed (None = all lit)."""
        c = self.ctx
        # chip body and the global bus cross
        box(c, self.x - 36, self.y - 36, self.w + 72, self.h + 72, hexrgb('#070d17'),
            hexrgb('#293951'), 34, 2)
        mx = self.x + self.bw + self.gap / 2
        my = self.y + self.bh + self.gap / 2
        for (x0, y0, x1, y1) in ((mx, self.y - 10, mx, self.y + self.h + 10),
                                 (self.x - 10, my, self.x + self.w + 10, my)):
            c.move_to(x0, y0)
            c.line_to(x1, y1)
            set_color(c, hexrgb('#1d4458'))
            c.set_line_width(self.gap * 0.42)
            c.stroke()
        pill(c, mx, my, 'GLOBAL BUS', CYAN, 16, align='center')
        for b, name in enumerate('ABCD'):
            bx, by = self.block_origin(b)
            box(c, bx, by, self.bw, self.bh, hexrgb('#111e30'), hexrgb('#344a65'), 16, 2)
            used, fan = fm.STATS['blocks'][name]
            text(c, f'LOGIC BLOCK {name}', bx + 18, by + 26, 17, SOFT, mono=True)
            text(c, f'{used}/16 cells  ·  {fan}/40 inputs', bx + self.bw - 18, by + 26, 15, DIM,
                 mono=True, align='right')
        if underlay:
            underlay(c, self)
        for mc in range(1, 65):
            x, y, w, h = self.cell_rect(mc)
            rounded_rect(c, x, y, w, h, 7)          # opaque base: paths run under the cells
            set_color(c, hexrgb('#0b1420'))
            c.fill()
            self.draw_cell(mc, focus, dim_alpha, show_pins, names)
        for mc, label, col in (badges or []):
            x, y, w, h = self.cell_rect(mc)
            bx, by = x + 17, y + h - 16
            c.arc(bx, by, 11, 0, 2 * math.pi)
            set_color(c, col)
            c.fill()
            text(c, label, bx, by + 1, 14, C.bg, bold=True, align='center', valign='middle')

    def draw_cell(self, mc, focus, dim_alpha, show_pins, names):
        c = self.ctx
        sig, pin_sig, pin, role, clk = fm.CELLS[mc]
        x, y, w, h = self.cell_rect(mc)
        j = fm.job(sig)
        lit = focus is None or (j in focus) or (sig in focus)
        a = 1.0 if lit else dim_alpha
        if j is None:
            box(c, x, y, w, h, hexrgb('#0c1624'), hexrgb('#22344a'), 7, 1, a)
            text(c, f'MC{mc}', x + 8, y + 15, 12, DIM, mono=True, alpha=a)
            if sig == '(foldback)':
                text(c, 'foldback only', x + w / 2, y + h / 2 + 8, 13, DIM, mono=True,
                     align='center', alpha=a)
            return
        col = JOB_COLOR[j]
        box(c, x, y, w, h, tint(col, 0.80), col if lit else mix(col, C.bg, 0.5), 7,
            2 if lit else 1, a)
        text(c, f'MC{mc}', x + 8, y + 15, 12, mix(col, C.bg, 0.25), mono=True, alpha=a)
        if clk in ('iow', 'ior'):
            pill_txt = '/IOW' if clk == 'iow' else '/IOR'
            text(c, pill_txt, x + w - 7, y + 15, 12, AMBER, mono=True, align='right', alpha=a)
        elif clk == 'comb':
            text(c, 'comb', x + w - 7, y + 15, 12, GREY, mono=True, align='right', alpha=a)
        if names:
            label = sig
            text(c, label, x + w / 2, y + h - 13, 17, lighten(col, 0.25), mono=True,
                 align='center', alpha=a)
        if show_pins and pin:
            # pin marker on the cell's outer edge
            tag = {'in': f'↘{pin}', 'out': f'{pin}↗', 'jtag': f'J{pin}'}[role]
            colr = {'in': SOFT, 'out': col, 'jtag': DIM}[role]
            text(c, tag, x + w / 2, y + 15, 12, colr, mono=True, align='center', alpha=a)


# ---------------------------------------------------------------------------
# 01 The board
# ---------------------------------------------------------------------------
def board_plate(size=(700, 713)):
    src = Image.open(os.path.join(REPO, 'img', 'slot-otter-cpld-rev1-blender.png')).convert('RGBA')
    f = src.width / 720
    crop = src.crop(tuple(round(v * f) for v in (109, 37, 599, 536)))
    crop = crop.resize(size, Image.Resampling.LANCZOS)
    tmp = os.path.join(OUT, '.plate.png')
    os.makedirs(OUT, exist_ok=True)
    crop.save(tmp)
    return cairo.ImageSurface.create_from_png(tmp)


def s01_board():
    s = Still('SLOT-OTTER FORGE  /  THE BOARD', 'Fourteen logic chips become three')
    c = s.ctx
    pw, ph = 640, 652
    x0, y0 = 640, 232
    plate = board_plate((pw, ph))
    c.set_source_surface(plate, x0, y0)
    c.paint()

    def bp(px, py):        # 720-px reference -> screen
        return (x0 + (px - 109) * pw / 490, y0 + (py - 37) * ph / 499)

    # U1
    ax, ay = bp(403, 270)
    bx, by = bp(499, 366)
    glow_stroke(c, lambda cc: rounded_rect(cc, ax - 4, ay - 4, bx - ax + 8, by - ay + 8, 8),
                PINK, 3, glow=0.6, core=False)
    yy = (ay + by) / 2
    line(c, [(bx + 4, yy), (1330, yy), (1360, 610)], PINK, 2.5)
    dot(c, bx + 4, yy, PINK)
    panel(c, 1360, 470, 488, 420)
    text(c, 'U1  /  ATF1504AS CPLD', 1392, 512, 19, PINK, mono=True)
    text(c, 'Eleven chips in one', 1392, 556, 34, TEXT, bold=True)
    bullet_list(c, 1394, 608, [
        ('Port decoder and /CS latch', AMBER),
        ('Data-bus gate (74HCT245)', CYAN),
        ('Byte → bits (74HC165)', PURPLE),
        ('Bits → byte (74HCT595)', MINT),
        ('Start pulse, eight clocks', LIME),
        ('   (74HC74 ×2, 08, 04, 00, 163)', None),
    ], size=22, gap=38)
    text(c, '64 macrocells, 52 in use', 1392, 852, 19, SOFT, mono=True)

    def callout(px, py, tx_, ty, title, sub, col, side):
        ax_, ay_ = bp(px, py)
        dot(c, ax_, ay_, col)
        if side == 'left':
            line(c, [(ax_, ay_), (tx_ + 40, ty), (tx_ + 12, ty)], col, 2)
            text(c, title, tx_, ty - 4, 25, TEXT, bold=True, align='right')
            text(c, sub, tx_, ty + 26, 18, col, mono=True, align='right')
        else:
            line(c, [(ax_, ay_), (tx_ - 30, ty), (tx_ - 12, ty)], col, 2)
            text(c, title, tx_, ty - 4, 25, TEXT, bold=True)
            text(c, sub, tx_, ty + 26, 18, col, mono=True)

    callout(334, 299, 560, 470, 'Oscillator', 'X1  16 MHz', LIME, 'left')
    callout(198, 374, 560, 610, 'Address comparator', 'U4  74HCT688  (+AEN)', AMBER, 'left')
    callout(318, 362, 560, 740, 'Address switches', 'SW1  A9..A2', AMBER, 'left')
    callout(150, 440, 560, 860, 'ISA card edge', 'J2  8-bit bus', CYAN, 'left')
    callout(440, 156, 1360, 270, 'Level shifter', 'U3  74LVC125  5 V → 3.3 V', CORAL, 'right')
    callout(428, 200, 1360, 376, 'Regulator', 'U2  AMS1117-3.3', CORAL, 'right')
    s.caption('Only the address compare, the 3.3 V bridge and the clock stay outside the CPLD.')
    s.save('01-forge-board.png')


# ---------------------------------------------------------------------------
# 02 Where the chips went
# ---------------------------------------------------------------------------
def s02_where():
    s = Still('SLOT-OTTER FORGE  /  CLASSIC → FORGE', 'Where Classic’s chips went')
    c = s.ctx
    text(c, 'SLOT-OTTER CLASSIC', 92, 250, 19, SOFT, mono=True)
    text(c, 'INSIDE U1, THE CPLD', 1010, 250, 19, PINK, mono=True)
    rows = [
        (AMBER, 'Listeners', '74HCT688', 'stays outside as U4: compares A9..A2 and AEN', None, False),
        (AMBER, '', '74HCT32  ·  74HCT139', 'decode A1, A0, /IOR, /IOW', '4 product terms', True),
        (CORAL, '', '74HC00 /CS latch', '“selected” flip-flop + /CS output', '2 cells', True),
        (CYAN, 'Gate', '74HCT245', 'DB pins with a product-term output enable', '8 pins', True),
        (PURPLE, 'Translators', '74HC165', 'hold7..0 + load_tx, tx0..tx7 shift register', '17 cells', True),
        (MINT, '', '74HCT595', 'rx0..rx7 + result held in the DB pins', '16 cells', True),
        (LIME, 'Clock makers', '74HC74 ×2  ·  08  ·  04  ·  00', 'two toggle handshakes, 2-flop sync', '8 cells', True),
        (LIME, '', '74HC163 counter', 'busy, SCK and a 3-bit counter', '5 cells', True),
        (CORAL, 'Bridge', '74LVC125', 'stays outside as U3: 5 V → 3.3 V', None, False),
    ]
    y = 296
    for col, group, chips, what, cost, inside in rows:
        h = 64
        if group:
            text(c, group, 92, y + 40, 22, col, bold=True)
        box(c, 300, y, 520, h - 10, tint(col, 0.84), col if inside else mix(col, C.bg, 0.35), 10, 2)
        text(c, chips, 322, y + 34, 21, TEXT, mono=True)
        if inside:
            arrow_path(c, [(828, y + 27), (996, y + 27)], col, 3, 12)
            box(c, 1004, y, 610, h - 10, tint(col, 0.86), col, 10, 2)
            text(c, what, 1026, y + 34, 21, TEXT)
            text(c, cost, 1820, y + 34, 18, lighten(col), mono=True, align='right')
        else:
            text(c, what, 848, y + 34, 21, SOFT, italic=True)
        y += h
    s.hline(1004, 1848, y + 8)
    text(c, '+ MISO pull latch and 3 fitter helper cells', 1004, y + 44, 20, SOFT)
    text(c, '52 of 64 cells', 1820, y + 44, 20, PINK, mono=True, align='right')
    s.caption('Eleven of the fourteen chips become equations inside one programmable part.')
    s.save('02-where-the-chips-went.png')


# ---------------------------------------------------------------------------
# 03 The port map
# ---------------------------------------------------------------------------
def s03_ports():
    s = Still('SLOT-OTTER FORGE  /  FOUR PORTS, EIGHT ACTIONS', 'What the CPU can ask')
    c = s.ctx
    # left: decode chain
    panel(c, 72, 236, 560, 690)
    text(c, 'WHO DECIDES', 100, 276, 18, SOFT, mono=True)
    y = 330
    for lab, sub, col in [('A9..A2 + AEN', 'address lines', AMBER),
                          ('74HCT688  vs  SW1', 'outside the CPLD', AMBER),
                          ('/PORTSEL  →  pin 9', 'one wire into U1', AMBER)]:
        box(c, 100, y - 30, 504, 64, tint(col, 0.84), col, 10, 2)
        text(c, lab, 124, y + 2, 22, TEXT, mono=True)
        text(c, sub, 580, y + 2, 16, SOFT, align='right')
        if y < 500:
            arrow(c, 352, y + 36, 352, y + 64, col, 3, 11)
        y += 94
    text(c, 'Inside U1, A1, A0, /IOR and /IOW', 100, 624, 20, SOFT)
    text(c, 'pick one action. Product terms:', 100, 652, 20, SOFT)
    eqs = [('write_byte', '= !PORTSEL & !A1 & !A0'),
           ('write_clock', '= !PORTSEL & !A1'),
           ('read_clock', '= !PORTSEL & !A1 & A0'),
           ('control', '= !PORTSEL & A1')]
    yy = 700
    for n, e in eqs:
        text(c, n, 100, yy, 18, CYAN, mono=True)
        text(c, e, 248, yy, 18, TEXT, mono=True)
        yy += 40
    text(c, 'No logic gates: these are AND terms', 100, yy + 6, 17, DIM)
    text(c, 'in the macrocells’ AND array.', 100, yy + 30, 17, DIM)

    # right: table
    tx = 676
    cols = [(tx, 'PORT'), (tx + 130, 'OUT  (write)'), (tx + 600, 'IN  (read)')]
    for x, h in cols:
        text(c, h, x + 12, 270, 18, SOFT, mono=True)
    rows = [
        ('330h', ('Load the byte, then send 8 bits', PURPLE, True),
                 ('Fetch the last reply. No side effect', MINT, True)),
        ('331h', ('Clock 8 bits, data ignored (sends FFh)', PURPLE, False),
                 ('Fetch the reply, then clock 8 more', MINT, False)),
        ('332h', ('Release /CS (high)', CORAL, False),
                 ('MISO weak pull low', DIM, False)),
        ('333h', ('Assert /CS (low)', CORAL, False),
                 ('MISO weak pull high', DIM, False)),
    ]
    y = 296
    for port, w, r in rows:
        box(c, tx, y, 116, 132, hexrgb('#132034'), LINE, 12, 2)
        text(c, port, tx + 58, y + 74, 30, AMBER, mono=True, bold=True, align='center')
        for (lab, col, star), x0 in ((w, tx + 130), (r, tx + 600)):
            box(c, x0, y, 456, 132, tint(col, 0.80 if star else 0.88),
                col if star else mix(col, C.bg, 0.3), 12, 3 if star else 1.5)
            words = lab.split('. ')
            text(c, words[0], x0 + 22, y + 58, 22, TEXT if star else SOFT, bold=star)
            if len(words) > 1:
                text(c, words[1], x0 + 22, y + 92, 19, lighten(col), mono=False)
        y += 150
    text(c, 'Used for every SD byte', tx + 130, 916, 17, PURPLE, mono=True)
    text(c, 'Bus drives only on IN 330h / 331h, with /IOW high', tx + 600, 916, 17, MINT, mono=True)
    s.caption('Every action happens when the strobe is released, not while it is held low.')
    s.save('03-port-map.png')


# ---------------------------------------------------------------------------
# 04 The fitted chip
# ---------------------------------------------------------------------------
def legend(ctx, x, y, jobs=None, gap=56):
    for j, name, sub in JOB_LABEL:
        if jobs and j not in jobs:
            continue
        col = JOB_COLOR[j]
        box(ctx, x, y - 18, 30, 30, tint(col, 0.78), col, 6, 2)
        text(ctx, name, x + 46, y + 2, 22, TEXT, bold=True)
        text(ctx, sub, x + 46, y + 26, 16, SOFT)
        y += gap
    return y


def s04_floorplan():
    s = Still('SLOT-OTTER FORGE  /  INSIDE THE ATF1504AS', 'The fitted chip, cell by cell')
    c = s.ctx
    fp = Floorplan(c, 108, 268, cw=134, ch=50, gap=60)
    fp.draw()
    lx = fp.x + fp.w + 80
    text(c, '52 / 64 cells', lx, 278, 34, TEXT, bold=True)
    text(c, '48 flip-flops · 142 product terms', lx, 312, 18, SOFT)
    legend(c, lx, 368, gap=58)
    text(c, 'MC10 /IOW  =  clocked by a product term', lx, 846, 15, AMBER, mono=True)
    text(c, '↘9 input pin   6↗ output pin   J7 JTAG', lx, 872, 15, SOFT, mono=True)
    s.caption('Block A is full: it holds the whole SPI engine and the receive register.')
    s.save('04-fitted-floorplan.png')


# ---------------------------------------------------------------------------
# 05 Macrocell anatomy
# ---------------------------------------------------------------------------
def and_gate(ctx, x, y, w, h, col, fill=None, label=None):
    ctx.move_to(x, y)
    ctx.line_to(x + w - h / 2, y)
    ctx.arc(x + w - h / 2, y + h / 2, h / 2, -math.pi / 2, math.pi / 2)
    ctx.line_to(x, y + h)
    ctx.close_path()
    set_color(ctx, fill or tint(col, 0.8))
    ctx.fill_preserve()
    set_color(ctx, col)
    ctx.set_line_width(2)
    ctx.stroke()
    if label:
        text(ctx, label, x + w / 2 - 6, y + h / 2, 14, lighten(col), mono=True, align='center',
             valign='middle')


def or_gate(ctx, x, y, w, h, col, label='OR'):
    ctx.move_to(x, y)
    ctx.curve_to(x + w * 0.6, y, x + w * 0.9, y + h * 0.2, x + w, y + h / 2)
    ctx.curve_to(x + w * 0.9, y + h * 0.8, x + w * 0.6, y + h, x, y + h)
    ctx.curve_to(x + w * 0.25, y + h * 0.7, x + w * 0.25, y + h * 0.3, x, y)
    ctx.close_path()
    set_color(ctx, tint(col, 0.8))
    ctx.fill_preserve()
    set_color(ctx, col)
    ctx.set_line_width(2)
    ctx.stroke()
    text(ctx, label, x + w * 0.5, y + h / 2, 20, TEXT, bold=True, align='center', valign='middle')


def flipflop(ctx, x, y, w, h, col, clk_col=LIME, title='D flip-flop'):
    box(ctx, x, y, w, h, tint(col, 0.82), col, 12, 2.5)
    text(ctx, 'D', x + 14, y + h / 2, 20, col, mono=True, valign='middle')
    text(ctx, 'Q', x + w - 14, y + h / 2, 20, col, mono=True, align='right', valign='middle')
    text(ctx, title, x + w / 2, y + 30, 18, TEXT, bold=True, align='center')
    ctx.move_to(x + w / 2 - 12, y + h)
    ctx.line_to(x + w / 2, y + h - 14)
    ctx.line_to(x + w / 2 + 12, y + h)
    set_color(ctx, clk_col)
    ctx.set_line_width(2)
    ctx.stroke()


def buffer_tri(ctx, x, y, s, col):
    ctx.move_to(x, y - s / 2)
    ctx.line_to(x + s, y)
    ctx.line_to(x, y + s / 2)
    ctx.close_path()
    set_color(ctx, tint(col, 0.8))
    ctx.fill_preserve()
    set_color(ctx, col)
    ctx.set_line_width(2)
    ctx.stroke()


def s05_macrocell():
    s = Still('SLOT-OTTER FORGE  /  ONE MACROCELL', 'Anatomy of a macrocell')
    c = s.ctx
    # switch matrix
    box(c, 72, 260, 120, 560, hexrgb('#102536'), hexrgb('#3b6a80'), 14, 2)
    text(c, 'SWITCH', 132, 520, 16, CYAN, mono=True, align='center')
    text(c, 'MATRIX', 132, 542, 16, CYAN, mono=True, align='center')
    text(c, '40 of the', 132, 584, 14, SOFT, align='center')
    text(c, 'global bus', 132, 602, 14, SOFT, align='center')
    for i in range(12):
        yy = 290 + i * 42
        line(c, [(192, yy), (260, yy)], hexrgb('#2e5468'), 2)
    # AND array
    box(c, 258, 262, 208, 556, hexrgb('#0e1a2a'), LINE, 12, 1.5)
    text(c, 'AND ARRAY', 362, 292, 15, SOFT, mono=True, align='center')
    pts_y = [338, 418, 498, 578, 658]
    for i, yy in enumerate(pts_y):
        col = PURPLE if i < 3 else DIM
        and_gate(c, 300, yy - 26, 120, 52, col, label=f'PT{i + 1}')
    text(c, 'five product terms', 362, 726, 16, SOFT, align='center')
    text(c, '+ foldback / cascade', 362, 750, 16, SOFT, align='center')
    text(c, 'to borrow more', 362, 774, 16, SOFT, align='center')
    # OR, XOR
    for yy in pts_y:
        line(c, [(420, yy), (470, yy), (520, 498)], mix(PURPLE, C.bg, 0.25), 2)
    or_gate(c, 520, 452, 110, 92, PURPLE)
    arrow_path(c, [(630, 498), (684, 498)], PURPLE, 3, 11)
    box(c, 684, 470, 76, 56, tint(GREY, 0.8), GREY, 28, 2)
    text(c, 'XOR', 722, 498, 16, TEXT, mono=True, align='center', valign='middle')
    text(c, 'polarity', 722, 548, 14, SOFT, align='center')
    arrow_path(c, [(760, 498), (840, 498)], PURPLE, 3, 11)
    # flip-flop
    flipflop(c, 840, 432, 190, 132, CYAN)
    # clock select
    box(c, 846, 640, 178, 96, tint(LIME, 0.84), LIME, 12, 2)
    text(c, 'CLOCK SELECT', 935, 668, 15, LIME, mono=True, align='center')
    text(c, 'global  or  term', 935, 700, 18, TEXT, align='center')
    arrow_path(c, [(935, 640), (935, 572)], LIME, 3, 11)
    arrow_path(c, [(760, 760), (868, 760), (868, 736)], LIME, 3, 11)
    text(c, 'GCLK: 16 MHz, pin 2', 744, 766, 17, LIME, mono=True, align='right')
    arrow_path(c, [(760, 820), (1002, 820), (1002, 736)], AMBER, 3, 11)
    text(c, 'product term: /IOW', 744, 826, 17, AMBER, mono=True, align='right')
    # output path
    line(c, [(1030, 498), (1130, 498)], CYAN, 3)
    buffer_tri(c, 1130, 498, 56, CYAN)
    line(c, [(1186, 498), (1290, 498)], CYAN, 3)
    box(c, 1290, 466, 110, 64, tint(CYAN, 0.8), CYAN, 10, 2)
    text(c, 'PIN', 1345, 498, 20, TEXT, bold=True, align='center', valign='middle')
    arrow_path(c, [(1158, 400), (1158, 468)], CORAL, 2.5, 10)
    text(c, 'output enable (term)', 1158, 388, 16, CORAL, mono=True, align='center')
    # feedback paths
    dot(c, 1080, 498, CYAN, 5)
    line(c, [(1080, 498), (1080, 300), (210, 300)], mix(CYAN, C.bg, 0.2), 2.5, dash=[8, 6])
    text(c, 'register feedback → global bus', 640, 290, 16, CYAN, mono=True, align='center')
    dot(c, 1250, 498, SOFT, 5)
    line(c, [(1250, 498), (1250, 880), (210, 880)], SOFT, 2.5, dash=[8, 6])
    text(c, 'pin feedback → global bus  (pin used as input)', 700, 870, 16, SOFT, mono=True,
         align='center')
    line(c, [(132, 880), (210, 880)], SOFT, 2.5, dash=[8, 6])
    line(c, [(132, 820), (132, 880)], SOFT, 2.5, dash=[8, 6])
    # side notes
    panel(c, 1452, 236, 396, 690)
    text(c, 'HOW FORGE USES IT', 1480, 276, 17, SOFT, mono=True)
    notes = [
        ('Two clock choices', '35 flip-flops run on the 16 MHz', '13 are clocked by /IOW or /IOR', LIME),
        ('Buried registers', 'MC1’s pin reads MISO while its', 'flip-flop holds rx5 inside', CYAN),
        ('Borrowed terms', 'one AND term per cell can be', 'shared: 14 foldbacks in use', PURPLE),
        ('Output enable', 'DB pins drive only on a', 'selected read: the 245’s job', CORAL),
    ]
    y = 330
    for t, a, b, col in notes:
        text(c, t, 1480, y, 23, col, bold=True)
        text(c, a, 1480, y + 32, 18, TEXT)
        text(c, b, 1480, y + 56, 18, TEXT)
        y += 146
    s.caption('Each of the 64 cells is a small sum of products feeding one flip-flop.')
    s.save('05-macrocell-anatomy.png')


# ---------------------------------------------------------------------------
# 06 Two clock worlds
# ---------------------------------------------------------------------------
def s06_worlds():
    s = Still('SLOT-OTTER FORGE  /  CLOCK DOMAINS', 'Two clocks, one narrow bridge')
    c = s.ctx
    # ISA world
    box(c, 72, 236, 640, 690, tint(AMBER, 0.9), mix(AMBER, C.bg, 0.4), 22, 2)
    text(c, 'THE CPU’S WORLD', 104, 280, 19, AMBER, mono=True)
    text(c, 'Clocked by the bus strobes', 104, 322, 30, TEXT, bold=True)
    text(c, 'whenever the CPU writes or reads', 104, 356, 20, SOFT)
    groups = [
        ('on /IOW ↑', [('hold7..0', 'the byte', AMBER), ('load_tx', 'load or just clock?', AMBER),
                       ('w_toggle', 'flips: “write request”', PINK), ('selected', '/CS', CORAL)]),
        ('on /IOR ↑', [('r_toggle', 'flips: “read request”', PINK), ('pull_high', 'MISO pull', CORAL)]),
    ]
    y = 418
    for title, regs in groups:
        text(c, title, 104, y, 19, AMBER, mono=True)
        y += 18
        for name, what, col in regs:
            box(c, 104, y, 210, 46, tint(col, 0.8), col, 8, 2)
            text(c, name, 209, y + 23, 19, lighten(col), mono=True, align='center', valign='middle')
            text(c, what, 334, y + 23, 19, TEXT, valign='middle')
            y += 56
        y += 24
    # oscillator world
    box(c, 1208, 236, 640, 690, tint(LIME, 0.9), mix(LIME, C.bg, 0.45), 22, 2)
    text(c, 'THE CARD’S WORLD', 1240, 280, 19, LIME, mono=True)
    text(c, 'Clocked by the 16 MHz oscillator', 1240, 322, 30, TEXT, bold=True)
    text(c, 'every 62.5 ns, whatever the CPU does', 1240, 356, 20, SOFT)
    regs = [('w_meta · w_sync · w_seen', 'synchroniser', PINK),
            ('r_meta · r_sync · r_seen', 'synchroniser', PINK),
            ('busy · sck · bit2..0', 'engine', LIME),
            ('tx7..0', 'transmit register', PURPLE),
            ('rx7..0', 'receive register', MINT),
            ('result7..0', 'in the DB pins', CYAN)]
    y = 436
    for name, what, col in regs:
        box(c, 1240, y, 330, 46, tint(col, 0.8), col, 8, 2)
        text(c, name, 1405, y + 23, 18, lighten(col), mono=True, align='center', valign='middle')
        text(c, what, 1590, y + 23, 19, TEXT, valign='middle')
        y += 60
    text(c, 'SCK is an output only:', 1240, 836, 19, SOFT)
    text(c, 'no flip-flop is ever clocked by it.', 1240, 862, 19, SOFT)
    # bridge
    for i, (name, yy) in enumerate((('w_toggle', 520), ('r_toggle', 650))):
        glow_stroke(c, lambda cc, yy=yy: polyline(cc, [(712, yy), (1208, yy)]), PINK, 4, glow=0.6)
        for k, lab in enumerate(('meta', 'sync')):
            bx = 830 + k * 150
            box(c, bx, yy - 30, 110, 60, tint(PINK, 0.75), PINK, 10, 2)
            text(c, lab, bx + 55, yy, 18, TEXT, mono=True, align='center', valign='middle')
        text(c, name, 960, yy - 48, 18, PINK, mono=True, align='center')
    text(c, 'ONLY TWO WIRES CROSS', 960, 440, 18, PINK, mono=True, align='center')
    text(c, 'each through two flip-flops', 960, 736, 18, SOFT, align='center')
    line(c, [(712, 800), (1208, 800)], AMBER, 2.5, dash=[10, 8])
    text(c, 'hold7..0, load_tx: read only later,', 960, 840, 18, SOFT, align='center')
    text(c, 'once they have stopped changing', 960, 866, 18, SOFT, align='center')
    s.caption('The CPU and the card each keep their own clock; only two request wires cross between them.')
    s.save('06-two-clock-worlds.png')


# ---------------------------------------------------------------------------
# 07 Capture on release
# ---------------------------------------------------------------------------
def s07_capture():
    s = Still('SLOT-OTTER FORGE  /  OUT 330h, 51h', 'Catching the byte as the CPU lets go')
    c = s.ctx
    wv = Wave(c, 360, 300, 46, label_x=330, row_h=78, amp=34)
    n = 24
    lo_a, hi_a = 4, 20       # address valid
    iow = [1] * 7 + [0] * 11 + [1] * 6
    top, bottom = 250, 300 + 5 * 78 - 40
    wv.grid(0, n, top, bottom, every=2)
    wv.bus('A9..A0', [None] * lo_a + ['330h'] * (hi_a - lo_a) + [None] * (n - hi_a), AMBER,
           fmt=lambda v: v or '', hide=None)
    wv.digital('/PORTSEL', [1] * 5 + [0] * 15 + [1] * 4, AMBER, sub='from U4 688')
    wv.bus('DB7..0', [None] * 9 + ['51h'] * 11 + [None] * 4, CYAN, fmt=lambda v: v or '')
    wv.digital('/IOW', iow, PINK)
    wv.digital('w_toggle', [0] * 18 + [1] * 6, PINK, sub='flips on ↑')
    t_rel = 18
    wv.mark(t_rel, 236, bottom + 8, PINK, '/IOW ↑  everything is captured here', 244, align='left')
    # undefined segments drawn as hatched: emulate by dim boxes already
    # equations panel
    panel(c, 72, 690, 1100, 248)
    text(c, 'WHAT THE /IOW EDGE DOES, IN THE FITTED LOGIC', 100, 728, 17, SOFT, mono=True)
    eq = [('hold7.D', ' = DB7 & write_byte', '   take the new bit'),
          ('', '  # hold7 & !write_byte', '   or keep the old one'),
          ('w_toggle.D', ' = w_toggle XOR write_clock', '   flip: “please transfer”'),
          ('load_tx.D', ' = !A0  (when A1 = 0)', '   330h: load; 331h: clock only')]
    y = 776
    for n_, e, why in eq:
        text(c, n_, 100, y, 20, AMBER, mono=True)
        text(c, e, 248, y, 20, TEXT, mono=True)
        text(c, why, 720, y, 19, SOFT)
        y += 40
    panel(c, 1210, 690, 638, 248)
    text(c, 'WORTH NOTICING', 1238, 728, 17, PINK, mono=True)
    bullet_list(c, 1240, 776, [
        ('/IOW clocks these flip-flops on every', PINK),
        ('write the PC makes, to any port.', None),
        ('The AND terms decide: replace or keep.', AMBER),
        ('Classic loads the 165 while /IOW is low.', SOFT),
    ], size=20, gap=38)
    s.caption('The byte, the kind of request and the request itself are all latched on the rising edge of /IOW.')
    s.save('07-capture-on-release.png')


# ---------------------------------------------------------------------------
# 08 The toggle handshake
# ---------------------------------------------------------------------------
def s08_handshake():
    s = Still('SLOT-OTTER FORGE  /  CROSSING THE BRIDGE', 'A toggle, two flip-flops and a memory')
    c = s.ctx
    # chain
    xs = [100, 400, 640, 880]
    names = [('w_toggle', '/IOW ↑', AMBER), ('w_meta', '16 MHz', LIME), ('w_sync', '16 MHz', LIME),
             ('w_seen', '16 MHz', LIME)]
    yc = 320
    for x, (nm, clk, cc) in zip(xs, names):
        flipflop(c, x, yc - 60, 170, 110, PINK, cc, title=nm)
        text(c, clk, x + 85, yc + 76, 16, cc, mono=True, align='center')
    line(c, [(270, yc), (400, yc)], PINK, 3)
    line(c, [(570, yc), (640, yc)], PINK, 3)
    line(c, [(810, yc), (880, yc)], PINK, 3)
    # XOR
    dot(c, 836, yc, PINK)
    line(c, [(836, yc), (836, yc + 150), (1150, yc + 150)], PINK, 3)
    line(c, [(1050, yc), (1110, yc), (1110, yc + 110), (1150, yc + 110)], PINK, 3)
    box(c, 1150, yc + 86, 120, 90, tint(PINK, 0.75), PINK, 45, 2.5)
    text(c, 'XOR', 1210, yc + 131, 22, TEXT, bold=True, align='center', valign='middle')
    arrow_path(c, [(1270, yc + 131), (1360, yc + 131)], PINK, 3, 12)
    text(c, 'pending', 1372, yc + 124, 26, PINK, bold=True)
    text(c, '“a request has arrived', 1372, yc + 156, 18, SOFT)
    text(c, ' and is not yet served”', 1372, yc + 180, 18, SOFT)
    # why notes (top right)
    text(c, 'w_meta may be caught mid-change;', 1180, 278, 18, SOFT)
    text(c, 'w_sync gets a full period to settle.', 1180, 304, 18, SOFT)
    text(c, 'w_seen remembers what was already served.', 1180, 340, 18, SOFT)
    # waveform from the model
    rows, f, card = cm.trace_transfer(0x51, 0xFF, ticks=6)
    wv = Wave(c, 400 + 104, 620, 104, label_x=370, row_h=56, amp=28)
    n = 6
    top, bottom = 560, 620 + 6 * 56 - 30
    wv.grid(0, n, top, bottom)
    for t in range(n + 1):
        text(c, f'{t}', wv.x(t), top - 6, 15, DIM, mono=True, align='center')
    text(c, 'oscillator edges after /IOW ↑  (62.5 ns each)', wv.x(0), top - 30, 16, SOFT, mono=True)
    wv.mark(-0.45, top + 10, bottom, AMBER, '/IOW ↑', bottom + 26, size=16)

    def series(key):
        pre = dict(rows[0], w_toggle=0)          # half a tick before the release
        return [pre[key]] + [rows[t][key] for t in range(n)]
    wv.x0 -= wv.dx                                # series start one column early
    wv.digital('w_toggle', series('w_toggle'), AMBER)
    wv.digital('w_meta', series('w_meta'), LIME)
    wv.digital('w_sync', series('w_sync'), LIME)
    wv.digital('w_seen', series('w_seen'), LIME)
    wv.digital('pending', series('pending'), PINK)
    wv.digital('busy', series('busy'), LIME)
    wv.x0 += wv.dx
    wv.mark(3, top + 10, bottom, PURPLE, 'start + load', bottom + 26, size=16)
    # side text
    panel(c, 1290, 560, 558, 378)
    text(c, 'WHY A TOGGLE, NOT A PULSE?', 1318, 600, 17, PINK, mono=True)
    bullet_list(c, 1320, 648, [
        ('A pulse would need clearing from the', PINK),
        ('other clock domain: unsafe.', None),
        ('A toggle needs no reset. Every write', PINK),
        ('flips it; any change means “go”.', None),
        ('pending lasts exactly one 16 MHz tick,', LIME),
        ('so each write starts exactly one byte.', None),
    ], size=19, gap=36)
    text(c, 'Reads use the same trick: r_toggle', 1320, 892, 17, SOFT)
    text(c, '→ r_meta → r_sync → r_seen.', 1320, 916, 17, SOFT)
    s.caption('Two to three oscillator ticks after /IOW rises, the card knows it has work to do.')
    s.save('08-toggle-handshake.png')


# ---------------------------------------------------------------------------
# 09 The engine
# ---------------------------------------------------------------------------
def s09_engine():
    s = Still('SLOT-OTTER FORGE  /  ONE BYTE, SIXTEEN TICKS', 'The engine: exactly eight clocks')
    c = s.ctx
    rows, f, card = cm.trace_transfer(0x51, 0xFF, ticks=21)
    n = 21
    wv = Wave(c, 300, 300, 72, label_x=270, row_h=64, amp=30)
    top, bottom = 250, 300 + 8 * 64 - 30
    wv.grid(0, n, top, bottom)
    for t in range(0, n + 1):
        text(c, f'{t}', wv.x(t), top - 4, 14, DIM, mono=True, align='center')

    def series(key):
        return [rows[t][key] for t in range(n)]
    # 16 MHz clock: two half-ticks per column
    y = wv._label('16 MHz', LIME)
    pts = []
    for t in range(n):
        x0, xm, x1 = wv.x(t), wv.x(t) + wv.dx / 2, wv.x(t + 1)
        pts += [(x0, y - wv.amp), (xm, y - wv.amp), (xm, y), (x1, y)]
    glow_stroke(c, lambda cc: polyline(cc, pts), LIME, 2, glow=0.3, core=False)
    wv.row += 1
    wv.digital('pending', series('pending'), PINK)
    wv.digital('busy', series('busy'), LIME)
    wv.digital('SCK', series('sck'), LIME, width=3.5)
    wv.bus('bit2..0', [r['count'] if r['busy'] else None for r in rows[:n]], LIME,
           fmt=lambda v: '' if v is None else str(v), hide=None)
    mos = [r['mosi'] for r in rows[:n]]
    # MOSI bits labelled with bit numbers while busy
    y = wv._label('MOSI', PURPLE)
    lab = {}
    for t in range(3, 19):
        k = (t - 3) // 2
        lab[t] = 7 - k
    pts = []
    for t in range(n):
        yy = y - wv.amp if mos[t] else y
        pts += [(wv.x(t), yy), (wv.x(t + 1), yy)]
    glow_stroke(c, lambda cc: polyline(cc, pts), PURPLE, 3.5, glow=0.35, core=False)
    for k in range(8):
        t = 3 + 2 * k
        xm = wv.x(t + 1)
        text(c, f'b{7 - k}={(0x51 >> (7 - k)) & 1}', xm, y + 22, 15, lighten(PURPLE), mono=True,
             align='center')
    wv.row += 1
    wv.digital('MISO', [r['miso'] for r in rows[:n]], MINT, sub='card idle: FFh')
    wv.bus('result', [('previous reply' if r['t'] < 19 else 'FFh') for r in rows[:n]], CYAN)
    # event markers
    wv.mark(3, top + 6, bottom + 4, PURPLE)
    text(c, 'LOAD', wv.x(3) + 8, bottom + 2, 15, PURPLE, mono=True)
    for t in range(4, 19, 2):
        dot(c, wv.x(t), 300 + 3 * 64 - wv.amp, MINT, 5)
    for t in range(5, 20, 2):
        dot(c, wv.x(t), 300 + 3 * 64, PURPLE, 5)
    wv.mark(19, top + 6, bottom + 4, CYAN)
    text(c, 'LAST', wv.x(19) + 8, bottom + 2, 15, CYAN, mono=True)
    # bracket 16 ticks
    yb = bottom + 30
    line(c, [(wv.x(3), yb - 8), (wv.x(3), yb), (wv.x(19), yb), (wv.x(19), yb - 8)], LIME, 2)
    text(c, '16 ticks = 1.0 µs', (wv.x(3) + wv.x(19)) / 2, yb + 28, 20, LIME, mono=True,
         align='center')
    line(c, [(wv.x(0), yb - 8), (wv.x(0), yb), (wv.x(3), yb), (wv.x(3), yb - 8)], PINK, 2)
    text(c, 'sync', (wv.x(0) + wv.x(3)) / 2, yb + 28, 18, PINK, mono=True, align='center')
    # legend / equations
    lx = 72
    y0 = 905
    for col, s_ in ((MINT, '● SCK rises: the card reads MOSI, the CPLD reads MISO'),
                    (PURPLE, '● SCK falls: tx shifts left, a 1 fills in, count + 1')):
        text(c, s_, lx, y0, 19, col, mono=True)
        lx += 900
    text(c, 'sck.D = busy & !sck      busy.D = start # busy & !last      last = fall & count=7',
         W / 2, y0 + 36, 18, SOFT, mono=True, align='center')
    s.caption('SCK is just a flip-flop that toggles while busy: sixteen ticks give eight clean pulses.')
    s.save('09-engine-timing.png')


# ---------------------------------------------------------------------------
# 10 The MOSI macrocell
# ---------------------------------------------------------------------------
def s10_mosi():
    s = Still('SLOT-OTTER FORGE  /  MACROCELL 11, PIN 6', 'How a bit reaches MOSI')
    c = s.ctx
    box(c, 430, 240, 1110, 520, hexrgb('#101d2f'), hexrgb('#3d536c'), 22, 2)
    text(c, 'MC11  =  tx7  =  MOSI', 462, 280, 20, PURPLE, mono=True)
    text(c, 'fitted equation, three product terms', 1508, 280, 17, SOFT, align='right')
    s.hline(462, 1508, 300)
    rows = [
        (400, 'hold7', 'the CPU’s bit 7', 'LOAD', '!busy & pending & load_tx & hold7', DIM, AMBER),
        (510, 'tx6  (MC12)', 'the next bit', 'SHIFT', 'busy & sck & tx6', PURPLE, PURPLE),
        (620, 'MOSI itself', 'register feedback', 'HOLD', 'neither: keep MOSI', DIM, GREY),
    ]
    for yy, src, what, kind, eq, col, srcc in rows:
        active = col == PURPLE
        box(c, 72, yy - 40, 300, 80, tint(srcc, 0.82 if active else 0.88), srcc, 12, 2)
        text(c, src, 92, yy - 8, 20, lighten(srcc), mono=True)
        text(c, what, 92, yy + 22, 18, TEXT if active else SOFT)
        arrow_path(c, [(372, yy), (470, yy)], srcc if active else DIM, 4 if active else 2.5, 12)
        box(c, 470, yy - 34, 420, 68, tint(PURPLE if active else GREY, 0.8),
            PURPLE if active else mix(GREY, C.bg, 0.3), 12, 2)
        text(c, kind, 494, yy - 4, 20, lighten(PURPLE) if active else SOFT, mono=True, bold=True)
        text(c, eq, 494, yy + 22, 15, TEXT if active else SOFT, mono=True)
    for yy in (400, 510, 620):
        active = yy == 510
        line(c, [(890, yy), (936, yy), (980, 510)], PURPLE if active else DIM, 4 if active else 2.5)
    or_gate(c, 960, 460, 120, 100, PURPLE)
    arrow_path(c, [(1080, 510), (1150, 510)], PURPLE, 4, 12)
    flipflop(c, 1150, 444, 180, 132, CYAN)
    arrow_path(c, [(1240, 680), (1240, 584)], LIME, 3, 11)
    text(c, '16 MHz, every tick', 1240, 708, 18, LIME, mono=True, align='center')
    line(c, [(1330, 510), (1560, 510)], PURPLE, 4)
    buffer_tri(c, 1560, 510, 50, PURPLE)
    arrow_path(c, [(1610, 510), (1650, 510)], PURPLE, 4, 12)
    box(c, 1650, 462, 198, 96, tint(PURPLE, 0.78), PURPLE, 14, 2)
    text(c, 'MOSI', 1749, 500, 28, TEXT, bold=True, align='center')
    text(c, 'PLCC pin 6', 1749, 534, 17, lighten(PURPLE), mono=True, align='center')
    # feedback
    dot(c, 1400, 510, GREY, 5)
    line(c, [(1400, 510), (1400, 740), (40, 740), (40, 620), (72, 620)], GREY, 2.5, dash=[8, 6])
    text(c, 'Q → global bus', 1418, 600, 16, GREY, mono=True)
    # the bit strip
    text(c, 'OUT 330h, 51h', 72, 830, 26, TEXT, mono=True)
    text(c, 'on MOSI, MSB first', 72, 866, 19, SOFT)
    for i, bit in enumerate('01010001'):
        xx = 440 + 96 * i
        box(c, xx, 808, 80, 82, tint(PURPLE, 0.8), PURPLE, 12, 2)
        text(c, bit, xx + 40, 844, 30, TEXT, mono=True, align='center', valign='middle')
        text(c, f'b{7 - i}', xx + 40, 878, 14, lighten(PURPLE), mono=True, align='center')
    text(c, 'then 1s: tx0 fills', 1222, 838, 20, SOFT)
    text(c, 'with a 1 on each shift', 1222, 864, 20, SOFT)
    s.caption('On each falling SCK, MC11 takes tx6’s bit; in between, it holds its own.')
    s.save('10-mosi-macrocell.png')


# ---------------------------------------------------------------------------
# 11 + 12 Paths across the chip
# ---------------------------------------------------------------------------
def chain_underlay(sigs, color, w=4):
    def draw(ctx, fp):
        pts = [fp.center(fm.cell_of(sg)) for sg in sigs]
        for a, b in zip(pts, pts[1:]):
            glow_stroke(ctx, lambda cc, a=a, b=b: (cc.move_to(*a), cc.line_to(*b)),
                        color, w, glow=0.9)
    return draw


def s11_tx_path():
    s = Still('SLOT-OTTER FORGE  /  THE TRANSMIT REGISTER', 'A shift register spread over all four blocks')
    c = s.ctx
    fp = Floorplan(c, 108, 268, cw=134, ch=50, gap=60)
    fp.draw(focus={fm.TX, 'hold7', 'load_tx'}, names=True,
            underlay=chain_underlay(fm.TX_CHAIN, PURPLE),
            badges=[(fm.cell_of(sg), str(i + 1), PURPLE) for i, sg in enumerate(fm.TX_CHAIN)])
    lx = fp.x + fp.w + 80
    text(c, 'tx0 → tx7', lx, 290, 34, TEXT, bold=True)
    text(c, 'B · B · B · D · D · C · A · A', lx, 326, 19, PURPLE, mono=True)
    bullet_list(c, lx, 392, [
        ('The fitter put each stage', PURPLE),
        ('wherever a cell was free.', None),
        ('Every hop goes through the', CYAN),
        ('global bus, and every hop', None),
        ('has the same delay.', None),
        ('In a CPLD, distance on the', LIME),
        ('die does not matter.', None),
        ('tx7 lives in MC11, so the', PURPLE),
        ('flip-flop drives pin 6 directly.', None),
    ], size=21, gap=38)
    s.caption('Eight stages, scattered by the fitter, still act as one shift register clocked at 16 MHz.')
    s.save('11-tx-path.png')


def s12_rx_path():
    s = Still('SLOT-OTTER FORGE  /  THE RECEIVE SIDE', 'The reply waits in the pins themselves')
    c = s.ctx
    fp = Floorplan(c, 108, 268, cw=134, ch=50, gap=60)
    fp.draw(focus={fm.RX, fm.BUS}, names=True,
            underlay=chain_underlay(fm.RX_CHAIN, MINT, 3.5),
            badges=[(fm.cell_of(f'rx{i}'), str(i), MINT) for i in range(8)]
            + [(fm.cell_of(f'result{i}'), str(i), CYAN) for i in range(8)])
    lx = fp.x + fp.w + 80
    text(c, 'Two copies', lx, 290, 34, TEXT, bold=True)
    text(c, 'rx: shifting   result: finished', lx, 326, 18, SOFT, mono=True)
    bullet_list(c, lx, 390, [
        ('MISO enters at pin 12 (MC1)', MINT),
        ('and shifts through rx0..rx7,', None),
        ('all in block A.', None),
        ('On the 8th falling SCK the whole', CYAN),
        ('byte is copied into result,', None),
        ('which the fitter put in the', None),
        ('eight DB output cells.', None),
        ('IN 330h only opens the pins:', AMBER),
        ('!PORTSEL & !IOR & IOW & !A1', None),
    ], size=21, gap=38)
    s.caption('The finished byte is already sitting in the data-bus pins, waiting for the CPU’s IN.')
    s.save('12-rx-path.png')


# ---------------------------------------------------------------------------
# 13 The timing contract
# ---------------------------------------------------------------------------
def s13_contract():
    s = Still('SLOT-OTTER FORGE  /  NO WAIT STATES, NO BUSY FLAG', 'The 1.5 µs rule')
    c = s.ctx
    x0, us = 220, 420           # px per microsecond
    def X(t):
        return x0 + t * us
    top = 280
    # ruler
    for i in range(0, 15):
        t = i * 0.25
        xx = X(t)
        major = i % 2 == 0
        line(c, [(xx, top), (xx, top + (16 if major else 8))], SOFT, 1.5)
        if major:
            text(c, f'{t:.1f} µs', xx, top - 10, 16, SOFT, mono=True, align='center')
    # CPU lane
    y = 360
    text(c, 'CPU', x0 - 30, y + 32, 22, AMBER, bold=True, align='right')
    seg = [(0.0, 1.0, 'OUT 330h, FFh', AMBER), (1.0, 2.0, 'IN  settle', SOFT),
           (2.0, 3.0, 'IN  settle', SOFT), (3.0, 3.5, 'IN → reply', CYAN)]
    for a, b, lab, col in seg:
        box(c, X(a) + 3, y, (b - a) * us - 6, 62, tint(col, 0.82), col, 10, 2)
        text(c, lab, (X(a) + X(b)) / 2, y + 32, 19, TEXT, mono=True, align='center', valign='middle')
    text(c, 'PC/XT, 4.77 MHz: one I/O bus cycle ≈ 1.05 µs', X(1.0) + 6, y + 92, 16, SOFT, mono=True)
    # CPLD lane
    y = 520
    text(c, 'CPLD', x0 - 30, y + 32, 22, LIME, bold=True, align='right')
    t_rel = 0.80          # /IOW rises near the end of the OUT cycle
    t_sync = t_rel + 2.5 * 0.0625
    t_end = t_sync + 1.0
    box(c, X(t_rel), y, X(t_sync) - X(t_rel), 62, tint(PINK, 0.75), PINK, 8, 2)
    box(c, X(t_sync), y, X(t_end) - X(t_sync), 62, tint(LIME, 0.82), LIME, 10, 2)
    text(c, '8 SCK pulses  ·  1.0 µs', (X(t_sync) + X(t_end)) / 2, y + 32, 20, TEXT, mono=True,
         align='center', valign='middle')
    text(c, 'sync', (X(t_rel) + X(t_sync)) / 2, y - 14, 16, PINK, mono=True, align='center')
    for k in range(8):
        xx = X(t_sync) + (k * 2 + 1) * 0.0625 * us
        line(c, [(xx, y + 74), (xx, y + 92)], LIME, 2)
    # markers
    line(c, [(X(t_rel), 300), (X(t_rel), 720)], PINK, 2.5)
    text(c, '/IOW ↑', X(t_rel), 750, 18, PINK, mono=True, align='center')
    line(c, [(X(t_end), 500), (X(t_end), 640)], CYAN, 2.5)
    text(c, 'result ready', X(t_end) + 10, 630, 18, CYAN, mono=True)
    line(c, [(X(3.0), 440), (X(3.0), 660)], CYAN, 2, dash=[6, 6])
    yb = 680
    line(c, [(X(t_rel), yb), (X(t_rel + 1.5), yb)], CORAL, 3)
    arrow(c, X(t_rel + 1.4), yb, X(t_rel + 1.5), yb, CORAL, 3, 12)
    text(c, '≥ 1.5 µs before the next request or the real read', X(t_rel) + 14, yb + 34, 18,
         CORAL, mono=True)
    # notes
    panel(c, 72, 800, 1776, 140)
    cols = [('No wait states', 'The CPLD never stretches a bus cycle;', 'the CPU is never held up.', PINK),
            ('No busy flag', 'A request that arrives mid-byte', 'is silently dropped.', CORAL),
            ('Bus time is the timer', 'Settle INs spend real bus cycles; fast', 'machines still need a bench check.', AMBER)]
    for i, (t, a, b, col) in enumerate(cols):
        xx = 104 + i * 590
        text(c, t, xx, 840, 23, col, bold=True)
        text(c, a, xx, 874, 18, TEXT)
        text(c, b, xx, 900, 18, TEXT)
    s.caption('The CPU and the card never wait for each other: a timing promise replaces a busy flag.')
    s.save('13-timing-contract.png')


# ---------------------------------------------------------------------------
# 14 Recap
# ---------------------------------------------------------------------------
def s14_recap():
    s = Still('SLOT-OTTER FORGE  /  RECAP', 'One write, from bus to card and back')
    c = s.ctx
    steps = [
        ('1', 'Capture', '/IOW ↑ latches the byte', 'and flips w_toggle', AMBER, 't = 0'),
        ('2', 'Synchronise', 'two flip-flops bring the', 'request into 16 MHz', PINK, '+125–188 ns'),
        ('3', 'Load', 'hold7..0 → tx7..0', 'busy goes high', PURPLE, '1 tick'),
        ('4', 'Exchange', '8 rising + 8 falling SCK', 'MOSI out, MISO in', LIME, '+1.0 µs'),
        ('5', 'Publish', 'rx → result, in the', 'DB pin cells', MINT, '8th fall'),
        ('6', 'Read', 'IN 330h opens the pins:', 'the byte is on the bus', CYAN, '≥ 1.5 µs'),
    ]
    x = 72
    wbox = 276
    for i, (n, t, a, b, col, tm) in enumerate(steps):
        y = 300
        box(c, x, y, wbox, 300, tint(col, 0.84), col, 18, 2.5)
        glow_dot(c, x + 42, y + 46, 6, col)
        text(c, n, x + 42, y + 47, 22, C.bg, bold=True, align='center', valign='middle')
        text(c, t, x + 74, y + 54, 28, TEXT, bold=True)
        text(c, a, x + 24, y + 130, 19, TEXT)
        text(c, b, x + 24, y + 158, 19, TEXT)
        text(c, tm, x + 24, y + 262, 20, lighten(col), mono=True)
        if i < len(steps) - 1:
            arrow(c, x + wbox + 2, y + 150, x + wbox + 22, y + 150, SOFT, 3, 10)
        x += wbox + 24
    # bottom stats
    stats = [('52 / 64', 'macrocells'), ('48', 'flip-flops'), ('142', 'product terms'),
             ('2', 'clock domains'), ('1', 'chip instead of 11')]
    x = 120
    for v, l in stats:
        text(c, v, x, 760, 54, TEXT, bold=True)
        text(c, l, x, 800, 20, SOFT)
        x += 350
    text(c, '31,879 simulation vectors · all 256 values sent and received', W / 2, 890, 19, DIM,
         mono=True, align='center')
    s.caption('Same ports, same driver as Classic, with logic described in equations, not wires.')
    s.save('14-recap.png')


# ---------------------------------------------------------------------------
ALL = [('01', s01_board), ('02', s02_where), ('03', s03_ports), ('04', s04_floorplan),
       ('05', s05_macrocell), ('06', s06_worlds), ('07', s07_capture), ('08', s08_handshake),
       ('09', s09_engine), ('10', s10_mosi), ('11', s11_tx_path), ('12', s12_rx_path),
       ('13', s13_contract), ('14', s14_recap)]


def contact_sheet():
    files = sorted(f for f in os.listdir(OUT) if f[:2].isdigit() and f.endswith('.png'))
    cols, tw = 2, 960
    th = tw * 9 // 16
    rows = (len(files) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * tw + (cols + 1) * 16, rows * th + (rows + 1) * 16), '#05080e')
    for i, f in enumerate(files):
        im = Image.open(os.path.join(OUT, f)).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(im, (16 + (i % cols) * (tw + 16), 16 + (i // cols) * (th + 16)))
    sheet.save(os.path.join(OUT, 'contact-sheet.jpg'), quality=88)


if __name__ == '__main__':
    want = set(sys.argv[1:])
    for key, fn in ALL:
        if not want or key in want:
            fn()
    contact_sheet()
