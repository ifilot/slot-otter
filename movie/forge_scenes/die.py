"""The Forge CPLD as programmed: an ATF1504AS drawn from its own fuse map.

Accurate (from pcb/cpld/logic/build, decoded by forge/jed_map.py):
- each logic block's AND array: 80 product-term rows (16 macrocells x 5) by
  96 columns (16 foldback inputs + 40 switch-matrix lines, true and
  complement), with a dot at every connected fuse in slototter.jed;
- which global-bus signal each of the 40 switch-matrix lines carries;
- what every product term does (sum term, clock, output enable, foldback),
  which signal each macrocell holds, which pin it drives, and its clock.
Live: a column lights when its literal is true, a row when its product term
is true (evaluated from the cycle model's state).

Schematic (not in a fuse map): where the blocks, bus and pads sit on the
silicon, and the routing between pads and macrocells.

Die units: the package body spans 0..1000. View(500, 500, 2500) shows all.
"""
from __future__ import annotations

import math
import os
import sys

import cairo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'forge'))

import fit_map as fm  # noqa: E402
import jed_map  # noqa: E402
from otter.config import C, hexrgb  # noqa: E402
from otter.draw import glow_dot, glow_stroke, lighten, mix, polyline, rounded_rect, set_color, text  # noqa: E402

GREY = hexrgb('#8aa0b8')
DIM = hexrgb('#5d7189')
GOLD = hexrgb('#d9b25c')
WHITE = (1, 1, 1, 1)
COL_LIT = hexrgb('#cfe3f0')
DISPLAY = {'XXL_216': '/pending', 'XXL_221': 'helper', 'XXL_237': 'helper', '(foldback)': 'helper'}


def display(sig):
    return DISPLAY.get(sig, sig)
JOB_COLOR = {fm.CAPTURE: C.addr, fm.SYNC: C.ctrl, fm.ENGINE: C.clock, fm.TX: C.spi,
             fm.RX: C.ok, fm.BUS: C.data, fm.HELPER: GREY, fm.CTRL_OUT: hexrgb('#f4e04d')}
JOB_NAME = {fm.CAPTURE: 'ISA capture', fm.SYNC: 'Synchronisers', fm.ENGINE: 'Engine',
            fm.TX: 'Transmit', fm.RX: 'Receive', fm.BUS: 'Result', fm.CTRL_OUT: 'Card control',
            fm.HELPER: 'Fitter helpers'}

# --- package --------------------------------------------------------------------
SIDES = {
    'top': [6, 5, 4, 3, 2, 1, 44, 43, 42, 41, 40],
    'left': [7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17],
    'bottom': [18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28],
    'right': [39, 38, 37, 36, 35, 34, 33, 32, 31, 30, 29],
}
VCC_PINS, GND_PINS = (3, 15, 23, 35), (10, 22, 30, 42)
JTAG = {7: 'TDI', 13: 'TMS', 32: 'TCK', 38: 'TDO'}
PIN_LABEL = {2: '16 MHz', 4: 'SCK', 6: 'MOSI', 9: '/PORTSEL', 12: 'MISO', 17: 'A0', 18: '/IOR',
             19: 'A1', 20: '/IOW', 21: 'DB0', 24: 'pull-up', 25: 'DB1', 26: 'DB2', 27: 'DB3',
             28: 'DB4', 29: 'DB5', 31: 'DB6', 33: 'DB7', 40: '/CS'}
PIN_COLOR = {2: C.clock, 4: C.clock, 6: C.spi, 12: C.ok, 40: hexrgb('#f4e04d'), 24: hexrgb('#f4e04d'), 9: C.addr,
             17: C.addr, 19: C.addr, 18: C.ctrl, 20: C.ctrl}
DB_PINS = [21, 25, 26, 27, 28, 29, 31, 33]
for _p in DB_PINS:
    PIN_COLOR[_p] = C.data
PIN_SIG = {12: 'miso', 9: 'nsel', 17: 'a0', 19: 'a1', 20: 'nwr', 18: 'nrd', 4: 'sck', 6: 'mosi',
           40: 'ncs', 24: 'pull_high'}
for _i, _p in enumerate(DB_PINS):
    PIN_SIG[_p] = f'db{_i}'
PIN_OF = {v: k for k, v in PIN_SIG.items()}
FIT_PINS = {1: 12, 3: 11, 4: 9, 5: 8, 8: 7, 11: 6, 14: 5, 16: 4, 17: 21, 19: 20, 20: 19, 21: 18,
            24: 17, 25: 16, 30: 14, 32: 13, 33: 24, 35: 25, 36: 26, 37: 27, 40: 28, 41: 29,
            46: 31, 48: 32, 49: 33, 51: 34, 52: 36, 53: 37, 56: 38, 57: 39, 62: 40, 64: 41}
MC_OF_PIN = {p: mc for mc, p in FIT_PINS.items()}

PITCH, P0 = 70, 150
DIE0, DIE1 = 110, 890
PAD = DIE0 + 12, DIE1 - 12

# --- block layout ----------------------------------------------------------------
BUS0, BUS1 = 480, 520
MC_W, LANE, COLP, ROWP = 66, 8, 2.6, 3.6
HEAD, STRIP = 16, 34
BLOCK_Y = {'A': 134, 'D': 134, 'B': 526, 'C': 526}
LEFT = {'A': True, 'B': True, 'C': False, 'D': False}
MC_X_LEFT = 140


def _pad_pos(u):
    return DIE0 + 50 + (u - P0) * (DIE1 - DIE0 - 100) / 700


class Block:
    def __init__(self, name):
        self.name = name
        self.left = LEFT[name]
        self.y0 = BLOCK_Y[name]
        self.ya = self.y0 + HEAD + STRIP + 6           # first product-term row
        self.y1 = self.ya + 80 * ROWP
        if self.left:
            self.mc_x0 = MC_X_LEFT
            self.ax0 = self.mc_x0 + MC_W + LANE
            self.lane_x = self.mc_x0 + MC_W + LANE / 2
        else:
            self.mc_x0 = 1000 - MC_X_LEFT - MC_W
            self.ax0 = self.mc_x0 - LANE - 96 * COLP
            self.lane_x = self.mc_x0 - LANE / 2
        self.ax1 = self.ax0 + 96 * COLP
        self.fb_lane_y = 488 if self.y0 < 500 else 512
        self.base = 'ABCD'.index(name) * 16

    def col_x(self, col96):
        """x of AND-array column (0..15 foldback, 16..95 switch-matrix true/complement).
        Right-hand blocks are mirrored so that their switch matrix also faces the bus."""
        i = col96 if self.left else 95 - col96
        return self.ax0 + (i + 0.5) * COLP

    def row_y(self, local_mc, pt):
        return self.ya + (local_mc * 5 + pt - 1 + 0.5) * ROWP

    def mc_rect(self, mc):
        i = mc - 1 - self.base
        return (self.mc_x0, self.ya + i * 5 * ROWP + 0.8, MC_W, 5 * ROWP - 1.6)

    def mux_x(self, mux):
        return (self.col_x(16 + 2 * mux) + self.col_x(17 + 2 * mux)) / 2

    def strip_y(self):
        return self.y0 + HEAD + STRIP / 2


BLOCKS = {n: Block(n) for n in 'ABCD'}


def block_of(mc):
    return BLOCKS['ABCD'[(mc - 1) // 16]]


# --- the decoded fuse map ----------------------------------------------------------
_D = jed_map.decode()
MUX = _D['mux']                                    # block -> {mux: (signal, ref_mc, kind)}
PTS = _D['pts']
PT_AT = {(p['mc'], p['pt']): p for p in PTS}
CELL_SIG = {mc: c[0] for mc, c in fm.CELLS.items()}
SIG_MC = {sig: mc for mc, sig in CELL_SIG.items() if sig}
SIG_MC['mosi'] = 11


class Geometry:
    def __init__(self):
        self.pins = {}
        for side, plist in SIDES.items():
            for i, p in enumerate(plist):
                u = P0 + PITCH * i
                pp = _pad_pos(u)
                if side == 'top':
                    g = dict(lead=(u, -40, u, 6), pad=(pp, PAD[0]), inner=(u, 40), out=(u, -48))
                elif side == 'bottom':
                    g = dict(lead=(u, 994, u, 1040), pad=(pp, PAD[1]), inner=(u, 960), out=(u, 1048))
                elif side == 'left':
                    g = dict(lead=(-40, u, 6, u), pad=(PAD[0], pp), inner=(40, u), out=(-48, u))
                else:
                    g = dict(lead=(994, u, 1040, u), pad=(PAD[1], pp), inner=(960, u), out=(1048, u))
                g['side'] = side
                self.pins[p] = g
        self.traces = {}
        lanes = {}
        for pin, mc in MC_OF_PIN.items():
            b = block_of(mc)
            k = lanes.setdefault(b.name, 0)
            lanes[b.name] += 1
            self.traces[pin] = self._trace(pin, mc, b, k)

    def _trace(self, pin, mc, b, k):
        g = self.pins[pin]
        px, py = g['pad']
        x, y, w, h = b.mc_rect(mc)
        cy = y + h / 2
        edge_x = x if b.left else x + w
        lane = (DIE0 + 4 + k * 2.2) if b.left else (DIE1 - 4 - k * 2.2)
        if g['side'] in ('left', 'right'):
            return [(px, py), (lane, py), (lane, cy), (edge_x, cy)]
        ch = (DIE0 + 4 + k * 1.0) if g['side'] == 'top' else (DIE1 - 4 - k * 1.0)
        return [(px, py), (px, ch), (lane, ch), (lane, cy), (edge_x, cy)]


GEO = Geometry()


# --- signal paths --------------------------------------------------------------------
def mux_for(block, src_mc, kind):
    for j, (sig, ref, k) in MUX[block.name].items():
        if ref == src_mc and k == kind:
            return j
    return None


def path(src, dst_sig):
    """Real route of a bit: source macrocell (or pin) -> global bus -> the
    destination block's switch-matrix line -> AND-array column -> the product
    term that uses it -> destination macrocell. src: signal name or 'pin:<sig>'."""
    pin_src = src.startswith('pin:')
    s = src[4:] if pin_src else src
    src_mc = MC_OF_PIN[PIN_OF[s]] if pin_src else SIG_MC[s]
    kind = 'p' if pin_src else 'fb'
    sb = block_of(src_mc)
    dst_mc = SIG_MC[dst_sig]
    db = block_of(dst_mc)
    pts = []
    if pin_src:
        pts += GEO.traces[PIN_OF[s]]
    x, y, w, h = sb.mc_rect(src_mc)
    pts += [(x + w / 2, y + h / 2), (sb.lane_x, y + h / 2), (sb.lane_x, sb.fb_lane_y), (500, sb.fb_lane_y)]
    j = mux_for(db, src_mc, kind)
    if j is None:
        return pts
    sy = db.strip_y()
    pts += [(500, sy), (db.mux_x(j), sy)]
    # the product term of the destination that uses this line
    pt = None
    for n in range(1, 6):
        p = PT_AT.get((dst_mc, n))
        if p and (2 * j in p['cols'] or 2 * j + 1 in p['cols']) and p['kind'] == 'sum':
            pt = p
            break
    if pt is None:
        for n in range(1, 6):
            p = PT_AT.get((dst_mc, n))
            if p and (2 * j in p['cols'] or 2 * j + 1 in p['cols']):
                pt = p
                break
    if pt is None:
        x, y, w, h = db.mc_rect(dst_mc)
        return pts + [(x + w / 2, y + h / 2)]
    col = 16 + (2 * j if 2 * j in pt['cols'] else 2 * j + 1)
    ry = db.row_y(dst_mc - 1 - db.base, pt['pt'])
    cx = db.col_x(col)
    x, y, w, h = db.mc_rect(dst_mc)
    edge = x + w if db.left else x
    return pts + [(cx, sy), (cx, ry), (edge, ry), (x + w / 2, y + h / 2)]


class Polyline:
    def __init__(self, pts):
        self.pts = [p for i, p in enumerate(pts) if i == 0 or math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]) > 0.3]
        self.seg = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(self.pts, self.pts[1:])]
        self.length = sum(self.seg)

    def at(self, d):
        d = max(0.0, min(self.length, d))
        for (a, b), s in zip(zip(self.pts, self.pts[1:]), self.seg):
            if d <= s or s == 0:
                u = d / s if s else 0
                return a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u
            d -= s
        return self.pts[-1]

    def sub(self, d0, d1, n=12):
        return [self.at(d0 + (d1 - d0) * k / n) for k in range(n + 1)]


_PATHS = {}


def route(src, dst):
    if (src, dst) not in _PATHS:
        _PATHS[(src, dst)] = Polyline(path(src, dst))
    return _PATHS[(src, dst)]


# --- logic evaluation ------------------------------------------------------------------
def line_values(st, pins):
    """Value of every switch-matrix line of every block, plus foldback outputs."""
    def fb_value(mc):
        sig = CELL_SIG[mc]
        if sig is None:
            return 0
        return st.get(sig, 0)

    def pin_value(mc):
        p = FIT_PINS.get(mc)
        s = PIN_SIG.get(p)
        if s in pins:
            return pins[s]
        if s == 'mosi':
            return st.get('tx7', 0)
        if s in st:
            return st[s]
        return 1
    lines = {}
    for b, mux in MUX.items():
        for j, (sig, ref, kind) in mux.items():
            lines[(b, j)] = pin_value(ref) if kind == 'p' else fb_value(ref)
    fold = {}
    for _ in range(3):                         # foldbacks may feed foldbacks
        for p in PTS:
            if p['kind'] != 'foldback':
                continue
            fold[p['mc']] = 1 - _pt_value(p, lines, fold)
    return lines, fold


def _pt_value(p, lines, fold):
    b = p['block']
    for c in p['cols']:
        v = lines.get((b, c // 2), 1)
        if c % 2:
            v = 1 - v
        if not v:
            return 0
    base = 'ABCD'.index(b) * 16
    for i in p['fold_cols']:
        if not fold.get(base + i + 1, 1):
            return 0
    return 1


# ------------------------------------------------------------------------------------
# Drawing
# ------------------------------------------------------------------------------------
class DieLook:
    def __init__(self, **kw):
        self.package = 0.0
        self.leads = 1.0
        self.die = 1.0
        self.pin_labels = 1.0
        self.cell_labels = 1.0
        self.mux_labels = 0.0          # signal names on the switch-matrix lines (for zoomed shots)
        self.color = 1.0
        self.values = 0.0
        self.focus = None              # set of jobs / signals / mc numbers / block names lit
        self.dim = 0.3
        self.fuses = 1.0               # programmed-fuse dots
        self.logic = 1.0               # live columns and product-term rows
        self.clock = 1.0
        self.bus_label = 1.0
        self.highlight = {}            # mc or signal -> (colour, alpha)
        self.jobs_shown = None
        self.block_glow = {}           # block name -> alpha
        self.pin_glow = {}             # pin -> alpha (scene-driven highlight)
        self.pin_label_only = None     # set of pins to label (None = all)
        self.minor_pins = False        # also label unused, JTAG and power pins
        self.__dict__.update(kw)


def draw_die(ctx, view, look: DieLook, run=None, m=None, rate=1.0):
    st = run.state(m) if run is not None else {}
    pins = run.pin_levels(m) if run is not None else {}
    lines, fold = line_values(st, pins) if run is not None else ({}, {})
    if run is not None:
        mp = m - 0.3
        prev = line_values(run.state(mp), run.pin_levels(mp))
    else:
        prev = ({}, {})
    ctx.save()
    view.apply(ctx)
    px = 1.0 / view.scale
    _leads(ctx, look, run, m, px)
    if look.die > 0:
        ctx.push_group()
        _cavity(ctx, px)
        _bus(ctx, look, px)
        for b in BLOCKS.values():
            _block(ctx, b, look, run, m, st, lines, fold, prev, px)
        _pad_traces(ctx, look, run, m, px)
        _clock(ctx, look, run, m, rate, px)
        if run is not None:
            _comets(ctx, run, m, px, look)
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(look.die)
    if look.package > 0:
        _package_top(ctx, look.package)
    ctx.restore()
    if look.pin_labels > 0:
        _pin_labels(ctx, view, look)
    _screen_labels(ctx, view, look)


def _screen_labels(ctx, view, look):
    """Readable names for highlighted cells when the die text itself is too small.
    Pills of one block are stacked so they never overlap, each with a leader to its cell."""
    if 9.5 * view.scale >= 15 or not look.highlight:
        return
    items = [(k, v) for k, v in look.highlight.items() if v[1] > 0.3]
    if len(items) > 12:
        return
    from otter.draw import font, text_width
    PILL_H, GAP, OFF = 30, 6, 48
    groups = {}
    for key, (col, a) in items:
        mc = key if isinstance(key, int) else SIG_MC.get(key)
        if mc is None:
            continue
        b = block_of(mc)
        x, y, w, h = b.mc_rect(mc)
        sx, sy = view.to_screen(x + w if b.left else x, y + h / 2)
        groups.setdefault(b.name, []).append([sy, sx, mc, col, a, b.left])
    for name, g in groups.items():
        b = BLOCKS[name]
        top = view.to_screen(0, b.y0)[1] + PILL_H / 2
        bottom = view.to_screen(0, b.y1)[1] - PILL_H / 2
        g.sort()
        want = [e[0] for e in g]
        ys = []
        for wv in want:                                   # push down to clear the previous pill
            ys.append(wv if not ys else max(wv, ys[-1] + PILL_H + GAP))
        shift = (sum(ys) - sum(want)) / len(ys)           # then centre the stack on its cells
        ys = [v - shift for v in ys]
        for i in range(1, len(ys)):
            ys[i] = max(ys[i], ys[i - 1] + PILL_H + GAP)
        if ys[-1] > bottom:                               # stay inside the block: never over the pins
            ys = [v - (ys[-1] - bottom) for v in ys]
        if ys[0] < top:
            ys = [v + (top - ys[0]) for v in ys]
        for (sy, sx, mc, col, a, left), ly in zip(g, ys):
            lab = display(CELL_SIG[mc])
            font(ctx, 22, mono=True, bold=True)
            tw = text_width(ctx, lab) + 18
            bx = sx + OFF if left else sx - OFF - tw
            ex = bx if left else bx + tw
            ctx.move_to(sx, sy)
            ctx.line_to(sx + (OFF * 0.45 if left else -OFF * 0.45), sy)
            ctx.line_to(ex, ly)
            set_color(ctx, col, 0.9 * a)
            ctx.set_line_width(2)
            ctx.stroke()
            ctx.arc(sx, sy, 3.5, 0, 2 * math.pi)
            ctx.fill()
            rounded_rect(ctx, bx, ly - PILL_H / 2, tw, PILL_H, PILL_H / 2)
            set_color(ctx, C.bg, 0.92 * a)
            ctx.fill_preserve()
            set_color(ctx, col, a)
            ctx.stroke()
            text(ctx, lab, bx + 9, ly + 1, 22, lighten(col, 0.3), a, mono=True, bold=True, valign='middle')


def _lit(look, mc):
    if look.focus is None:
        return True
    sig = CELL_SIG.get(mc)
    return (mc in look.focus or sig in look.focus or fm.job(sig) in look.focus
            or block_of(mc).name in look.focus)


def _leads(ctx, look, run, m, px):
    for p, g in GEO.pins.items():
        x0, y0, x1, y1 = g['lead']
        w = 34
        rect = (x0 - w / 2, min(y0, y1), w, abs(y1 - y0)) if g['side'] in ('top', 'bottom') else \
            (min(x0, x1), y0 - w / 2, abs(x1 - x0), w)
        act = run.pin_activity(p, m) if run is not None else 0.0
        act = max(act, look.pin_glow.get(p, 0.0))
        col = PIN_COLOR.get(p, GREY)
        rounded_rect(ctx, *rect, 5)
        set_color(ctx, mix(hexrgb('#7d8794'), col, 0.85 * act), look.leads)
        ctx.fill()
        if act > 0.02:
            glow_stroke(ctx, lambda c, r=rect: rounded_rect(c, *r, 5), col, 3 * px, alpha=look.leads * act,
                        glow=1.2, core=False)


def _cavity(ctx, px):
    rounded_rect(ctx, 0, 0, 1000, 1000, 46)
    set_color(ctx, hexrgb('#0a1018'), 0.96)
    ctx.fill_preserve()
    ctx.set_line_width(2.5 * px)
    set_color(ctx, hexrgb('#3a4a5e'))
    ctx.stroke()
    for p, g in GEO.pins.items():
        (ix, iy), (qx, qy) = g['inner'], g['pad']
        mx, my = (ix + qx) / 2, (iy + qy) / 2
        ctx.move_to(ix, iy)
        ctx.curve_to(mx, my - 6, mx, my - 6, qx, qy)
        set_color(ctx, GOLD, 0.55)
        ctx.set_line_width(max(1.3, 1.6 * px))
        ctx.stroke()
        ctx.arc(ix, iy, 6, 0, 2 * math.pi)
        set_color(ctx, GOLD, 0.6)
        ctx.fill()
    rounded_rect(ctx, DIE0, DIE0, DIE1 - DIE0, DIE1 - DIE0, 10)
    g = cairo.LinearGradient(DIE0, DIE0, DIE1, DIE1)
    g.add_color_stop_rgba(0, 0.10, 0.14, 0.20, 1)
    g.add_color_stop_rgba(1, 0.07, 0.10, 0.15, 1)
    ctx.set_source(g)
    ctx.fill()
    for p, g in GEO.pins.items():
        x, y = g['pad']
        col = C.power if p in VCC_PINS else GREY if p in GND_PINS else GOLD
        ctx.rectangle(x - 8, y - 8, 16, 16)
        set_color(ctx, col, 0.8)
        ctx.fill()


def _bus(ctx, look, px):
    ctx.rectangle(BUS0, DIE0 + 20, BUS1 - BUS0, DIE1 - DIE0 - 40)
    set_color(ctx, hexrgb('#11293a'), 0.95)
    ctx.fill()
    for k in range(10):
        xx = BUS0 + 3 + k * (BUS1 - BUS0 - 6) / 9
        ctx.move_to(xx, DIE0 + 20)
        ctx.line_to(xx, DIE1 - 20)
    set_color(ctx, hexrgb('#2c6a84'), 0.6)
    ctx.set_line_width(0.9)
    ctx.stroke()
    for b in BLOCKS.values():                  # bus -> switch matrix, macrocell feedback -> bus
        sy = b.strip_y()
        x0, x1 = (b.ax1, BUS0) if b.left else (BUS1, b.ax0)
        ctx.rectangle(x0, sy - 6, x1 - x0, 12)
        ctx.move_to(b.lane_x, b.y1)
        ctx.line_to(b.lane_x, b.fb_lane_y)
        ctx.line_to(500, b.fb_lane_y)
    set_color(ctx, hexrgb('#1d4458'), 0.9)
    ctx.set_line_width(3)
    ctx.stroke()
    if look.bus_label > 0:
        ctx.save()
        ctx.translate(500, 500)
        ctx.rotate(-math.pi / 2)
        text(ctx, 'GLOBAL BUS', 0, 0, 13, C.data, look.bus_label, mono=True, align='center', valign='middle')
        ctx.restore()


def _block(ctx, b, look, run, m, st, lines, fold, prev, px):
    ga = look.block_glow.get(b.name, 0.0)
    rounded_rect(ctx, min(b.mc_x0, b.ax0) - 8, b.y0 - 4, (b.ax1 - b.ax0) + MC_W + LANE + 16, b.y1 - b.y0 + 10, 8)
    set_color(ctx, hexrgb('#0e1825'), 0.96)
    ctx.fill_preserve()
    set_color(ctx, mix(hexrgb('#2c4058'), C.data, ga))
    ctx.set_line_width(1.5 + 2 * ga)
    ctx.stroke()
    lx = b.mc_x0 if b.left else b.mc_x0 + MC_W
    text(ctx, f'LOGIC BLOCK {b.name}', lx, b.y0 + 11, 14, C.dim_text, look.cell_labels, mono=True,
         align='left' if b.left else 'right')
    bfocus = look.focus is None or b.name in look.focus or any(_lit(look, mc) for mc in range(b.base + 1, b.base + 17))
    base_a = 1.0 if bfocus else max(look.dim, 0.35)
    # switch-matrix strip
    sy0 = b.y0 + HEAD
    ctx.rectangle(b.ax0, sy0, b.ax1 - b.ax0, STRIP)
    set_color(ctx, hexrgb('#122a3a'), 0.95)
    ctx.fill()
    fx0, fx1 = sorted((b.col_x(0) - COLP / 2, b.col_x(15) + COLP / 2))
    ctx.rectangle(fx0, sy0, fx1 - fx0, STRIP)
    set_color(ctx, hexrgb('#1a2333'), 0.95)
    ctx.fill()
    text(ctx, 'FOLDBACK', (fx0 + fx1) / 2, sy0 + STRIP / 2, 8, DIM, look.cell_labels, mono=True,
         align='center', valign='middle')
    for j in range(40):
        used = j in MUX[b.name]
        x = b.mux_x(j)
        ctx.rectangle(x - COLP + 0.4, sy0 + 2, 2 * COLP - 0.8, STRIP - 4)
        set_color(ctx, C.data if used else hexrgb('#1f3445'), (0.55 if used else 0.6) * base_a)
        ctx.fill()
        if used and look.mux_labels > 0:
            sig = MUX[b.name][j][0]
            ctx.save()
            ctx.translate(x, sy0 + STRIP - 3)
            ctx.rotate(-math.pi / 2)
            text(ctx, display(sig), 0, 0, 5.0, WHITE, look.mux_labels, mono=True, valign='middle')
            ctx.restore()
    # evaluate every product term of this block: now, and a moment ago
    rows = {}
    hot_cols = set()
    for i in range(16):
        mc = b.base + i + 1
        for n in range(1, 6):
            p = PT_AT.get((mc, n))
            if p is None:
                continue
            if run is None:
                rows[(mc, n)] = (0, 0)
                continue
            if p['kind'] == 'clock':
                v = 1 if run.strobe_edge(m, 'nrd' in ''.join(p['lits'])) else 0
                v0 = 0
            else:
                v = _pt_value(p, lines, fold)
                v0 = _pt_value(p, prev[0], prev[1]) if prev[0] else v
            rows[(mc, n)] = (v, v0)
            if v and _lit(look, mc) and look.logic > 0:
                hot_cols.update(16 + c for c in p['cols'])
                hot_cols.update(p['fold_cols'])
    # array background and column lines: lit only where they feed a true product term
    ctx.rectangle(b.ax0, b.ya, b.ax1 - b.ax0, b.y1 - b.ya)
    set_color(ctx, hexrgb('#0b1420'), 1)
    ctx.fill()
    for col in range(96):
        x = b.col_x(col)
        used = col < 16 or ((col - 16) // 2) in MUX[b.name]
        hot = col in hot_cols
        comp = col >= 16 and (col - 16) % 2 == 1
        ctx.move_to(x, b.ya)
        ctx.line_to(x, b.y1)
        if hot:
            set_color(ctx, COL_LIT, 0.75 * look.logic * base_a)
            ctx.set_line_width(1.0)
        else:
            set_color(ctx, hexrgb('#1d2c3c') if used else hexrgb('#121c28'), (0.5 if comp else 1.0) * base_a)
            ctx.set_line_width(0.35 if comp else 0.55)
        ctx.stroke()
    # product-term rows, fuses, macrocells
    for i in range(16):
        mc = b.base + i + 1
        lit = _lit(look, mc)
        a = 1.0 if lit else look.dim
        sig = CELL_SIG[mc]
        job = fm.job(sig)
        shown = look.jobs_shown is None or job in look.jobs_shown
        col = mix(GREY, JOB_COLOR.get(job, GREY), look.color if shown else 0.0) if job else DIM
        for n in range(1, 6):
            p = PT_AT.get((mc, n))
            y = b.row_y(i, n)
            if p is None:
                ctx.move_to(b.ax0, y)
                ctx.line_to(b.ax1, y)
                set_color(ctx, hexrgb('#141f2c'), a)
                ctx.set_line_width(0.5)
                ctx.stroke()
                continue
            v, v0 = rows[(mc, n)]
            fresh = v and not v0
            inten = (1.0 if (fresh or p['kind'] == 'clock') else 0.4) * v * look.logic
            kc = {'sum': col, 'clock': C.addr, 'oe': C.data, 'foldback': GREY}[p['kind']]
            ctx.move_to(b.ax0, y)
            ctx.line_to(b.ax1, y)
            set_color(ctx, mix(hexrgb('#22344a'), kc, 0.3 + 0.7 * inten), a)
            ctx.set_line_width(0.6 + 1.2 * inten)
            ctx.stroke()
            if inten > 0.6 and lit:
                glow_stroke(ctx, lambda c, y=y: (c.move_to(b.ax0, y), c.line_to(b.ax1, y)), kc, 1.0,
                            alpha=0.7 * inten, glow=0.8, core=False)
            if look.fuses > 0:
                for c96 in [16 + c for c in p['cols']] + list(p['fold_cols']):
                    x = b.col_x(c96)
                    ctx.arc(x, y, 1.05, 0, 2 * math.pi)
                    set_color(ctx, lighten(kc, 0.55) if v else mix(kc, WHITE, 0.2), a * look.fuses)
                    ctx.fill()
        _macrocell(ctx, b, mc, look, run, m, st, col, a, px)


_FOLD_MCS = {p['mc'] for p in PTS if p['kind'] == 'foldback'}


def _macrocell(ctx, b, mc, look, run, m, st, col, a, px):
    x, y, w, h = b.mc_rect(mc)
    sig = CELL_SIG[mc]
    clk = fm.CELLS[mc][4]
    v = st.get(sig, 0) if (run is not None and sig) else 0
    rounded_rect(ctx, x, y, w, h, 2.5)
    set_color(ctx, mix(col, C.bg, 0.45 if v else 0.82) if sig else hexrgb('#0c1520'), a)
    ctx.fill_preserve()
    set_color(ctx, col if sig else hexrgb('#22344a'), a)
    ctx.set_line_width(0.9)
    ctx.stroke()
    if run is not None and sig:
        fl = run.flash(sig, m)
        if fl > 0.01:
            rounded_rect(ctx, x - 1.5, y - 1.5, w + 3, h + 3, 3.5)
            set_color(ctx, lighten(col, 0.6), 0.6 * fl * a)
            ctx.fill()
    la = a * look.cell_labels
    if sig:
        lab = display(sig)
        text(ctx, lab, x + w / 2 + (3 if b.left else -3), y + h / 2 + 0.5, 9.5 if len(lab) <= 7 else 8.2,
             lighten(col, 0.35), la, mono=True, align='center', valign='middle')
    text(ctx, str(mc), x + (2 if b.left else w - 2), y + 5.2, 5.5, mix(col, C.bg, 0.2), la, mono=True,
         align='left' if b.left else 'right')
    # clock input marker: lime = 16 MHz, amber = /IOW or /IOR product term
    if clk in ('osc', 'iow', 'ior'):
        cc = C.clock if clk == 'osc' else C.addr
        ex = x + w if b.left else x                    # clock input: a triangle on the cell edge
        d = -1 if b.left else 1
        ctx.move_to(ex, y + h / 2 - 3.2)
        ctx.line_to(ex + d * 4.2, y + h / 2)
        ctx.line_to(ex, y + h / 2 + 3.2)
        ctx.close_path()
        set_color(ctx, cc, a)
        ctx.fill()
    if look.values > 0 and sig and run is not None and clk in ('osc', 'iow', 'ior'):
        text(ctx, str(v), x + (w - 6 if b.left else 6), y + 5.6, 6.5, WHITE if v else DIM, la * look.values,
             mono=True, bold=True, align='right' if b.left else 'left')
    hl = look.highlight.get(mc) or (look.highlight.get(sig) if sig else None)
    if hl:
        glow_stroke(ctx, lambda c: rounded_rect(c, x - 2.5, y - 2.5, w + 5, h + 5, 4), hl[0], 1.4, alpha=hl[1],
                    glow=1.0, core=False)


def _pad_traces(ctx, look, run, m, px):
    for pin, pts in GEO.traces.items():
        used = pin in PIN_LABEL
        col = PIN_COLOR.get(pin, GREY)
        act = run.pin_activity(pin, m) if run is not None else 0.0
        act = max(act, look.pin_glow.get(pin, 0.0))
        a = 0.6 if used else 0.2
        if look.focus is not None and used and not _lit(look, MC_OF_PIN[pin]) and pin not in look.focus:
            a *= look.dim
        polyline(ctx, pts)
        set_color(ctx, mix(hexrgb('#30465c'), col if used else GREY, 0.45 if used else 0.0), a)
        ctx.set_line_width(1.2)
        ctx.stroke()
        if act > 0.02:
            glow_stroke(ctx, lambda c, pts=pts: polyline(c, pts), col, 1.6, alpha=act, glow=0.8, core=False)


def _clock(ctx, look, run, m, rate, px):
    if look.clock <= 0:
        return
    b_ = 0.25
    if run is not None and m is not None and run.osc_running(m):
        b_ = 0.55 if rate > 5 else 0.25 + 0.75 * math.exp(-(m - math.floor(m)) / 0.18)
    pad = GEO.pins[2]['pad']
    pts = [pad, (pad[0], DIE0 + 8), (500, DIE0 + 8)]
    glow_stroke(ctx, lambda c: polyline(c, pts), C.clock, 1.6, alpha=look.clock * b_, glow=0.6, core=False)
    for b in BLOCKS.values():
        x = b.mc_x0 + (MC_W - 3.5 if b.left else 3.5)
        seg = [(500, DIE0 + 8), (x, DIE0 + 8), (x, b.y1)] if b.y0 < 500 else \
            [(500, DIE0 + 8), (500 + (-1 if b.left else 1) * 6, DIE0 + 8), (500 + (-1 if b.left else 1) * 6, b.ya - 6),
             (x, b.ya - 6), (x, b.y1)]
        glow_stroke(ctx, lambda c, s=seg: polyline(c, s), C.clock, 0.7, alpha=look.clock * b_ * 0.7, glow=0.4,
                    core=False)


def _comets(ctx, run, m, px, look=None):
    labelled = []
    for mv in run.moves_near(m):
        t0, t1 = mv['t0'], mv['t1']
        if not (t0 <= m <= t1 + 0.05):
            continue
        u = min(1.0, (m - t0) / max(1e-6, t1 - t0))
        u = u * u * (3 - 2 * u)
        pl = route(mv['src'], mv['dst'])
        d = pl.length * u
        fa = 1.0
        if look is not None and look.focus is not None:
            src = mv['src'][4:] if mv['src'].startswith('pin:') else mv['src']
            if not (src in look.focus or mv['dst'] in look.focus):
                fa = look.dim
        tail = pl.sub(max(0.0, d - max(28, 70 * px)), d)
        col = mv['color']
        glow_stroke(ctx, lambda c, tl=tail: polyline(c, tl), col, max(2.6, 4.0 * px) if mv['bit'] else max(1.6, 2.4 * px),
                    alpha=(0.95 if mv['bit'] else 0.5) * fa, glow=1.0, core=False)
        x, y = pl.at(d)
        glow_dot(ctx, x, y, max(4.2, 7 * px) if mv['bit'] else max(2.8, 4.5 * px), col,
                 (1.0 if mv['bit'] else 0.6) * fa)
        if all(abs(x - lx) > 16 * px or abs(y - ly) > 16 * px for lx, ly in labelled):
            labelled.append((x, y))
            text(ctx, str(mv['bit']), x + 10 * px + 4, y - 10 * px - 4, max(9, 22 * px), lighten(col, 0.5),
                 0.95 * fa, mono=True, bold=True)


def _package_top(ctx, alpha):
    rounded_rect(ctx, 0, 0, 1000, 1000, 46)
    g = cairo.LinearGradient(0, 0, 1000, 1000)
    g.add_color_stop_rgba(0, 0.17, 0.18, 0.20, alpha)
    g.add_color_stop_rgba(1, 0.09, 0.10, 0.11, alpha)
    ctx.set_source(g)
    ctx.fill()
    rounded_rect(ctx, 60, 60, 880, 880, 30)
    ctx.set_source_rgba(1, 1, 1, 0.04 * alpha)
    ctx.set_line_width(3)
    ctx.stroke()
    ctx.arc(500, 110, 22, 0, 2 * math.pi)
    ctx.set_source_rgba(0, 0, 0, 0.5 * alpha)
    ctx.fill()
    text(ctx, 'ATF1504AS', 500, 470, 92, hexrgb('#b8c0c8'), alpha * 0.85, mono=True, bold=True, align='center')
    text(ctx, '64 MACROCELLS  ·  PLCC44', 500, 560, 34, hexrgb('#8a939c'), alpha * 0.8, mono=True,
         align='center')


def _pin_labels(ctx, view, look):
    for p, g in GEO.pins.items():
        if look.pin_label_only is not None and p not in look.pin_label_only:
            continue
        if p not in PIN_LABEL and not look.minor_pins:
            continue
        sx, sy = view.to_screen(*g['out'])
        lab = PIN_LABEL.get(p) or JTAG.get(p) or ('VCC' if p in VCC_PINS else 'GND' if p in GND_PINS else '')
        used = p in PIN_LABEL
        col = PIN_COLOR.get(p, DIM) if used else hexrgb('#8798ad')
        a = look.pin_labels * (1.0 if used else 0.8)
        chosen = look.pin_label_only is not None and p in look.pin_label_only
        if look.focus is not None and used and p not in look.focus and not chosen:
            mc = MC_OF_PIN.get(p)
            if mc is None or not _lit(look, mc):
                a *= look.dim
        size = 20 if used else 15
        side = g['side']
        if side in ('bottom', 'top'):              # inside the package body, clear of frame edge and captions
            sx, sy = view.to_screen(g['lead'][0], 994 if side == 'bottom' else 104)
            ctx.save()
            ctx.translate(sx, sy)
            ctx.rotate(-math.pi / 2)
            s_ = f'{p} {lab}' if lab else str(p)
            sz = 17 if used else 14
            from otter.draw import font, text_width
            font(ctx, sz, mono=True, bold=used)
            tw = text_width(ctx, s_)
            if sy - tw < 2 or sy > 846:                   # clipped by the frame or under the captions
                ctx.restore()
                continue
            rounded_rect(ctx, -5, -sz * 0.72, tw + 10, sz * 1.44, sz * 0.45)   # backing: the bond wire runs here
            set_color(ctx, hexrgb('#070c14'), 0.92 * a / max(a, 1e-6) * min(1.0, a * 1.6))
            ctx.fill()
            text(ctx, s_, 0, 0, sz, col, a, mono=True, bold=used, align='left', valign='middle')
            ctx.restore()
            continue
        if side == 'left':
            text(ctx, f'{lab}  {p}' if lab else str(p), sx - 8, sy, size, col, a, mono=True, align='right',
                 valign='middle')
        elif side == 'right':
            text(ctx, f'{p}  {lab}' if lab else str(p), sx + 8, sy, size, col, a, mono=True, valign='middle')
        else:
            ctx.save()
            ctx.translate(sx, sy + (-8 if side == 'top' else 8))
            ctx.rotate(-math.pi / 2)
            s = f'{p}  {lab}' if lab else str(p)
            text(ctx, s, 0, 0, size, col, a, mono=True, align='left' if side == 'top' else 'right',
                 valign='middle')
            ctx.restore()


def mc_screen(view, mc):
    b = block_of(mc)
    x, y, w, h = b.mc_rect(mc)
    x0, y0 = view.to_screen(x, y)
    x1, y1 = view.to_screen(x + w, y + h)
    return x0, y0, x1 - x0, y1 - y0
