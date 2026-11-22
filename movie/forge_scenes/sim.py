"""The CPLD over model time m (oscillator periods; oscillator edges at integer m).

A Run replays CPU operations through the cycle model (forge/cpld_model.py)
and records, for the die animation:
- the full register state after every event (state(m)),
- every bit that moves between cells at a clock edge (moves, drawn as comets
  travelling during the period before the edge that captures them),
- pin activity (bus strobes, data lines, SCK, MOSI, MISO, the oscillator).
"""
from __future__ import annotations

import bisect
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'forge'))

import cpld_model as cm  # noqa: E402
from otter.config import C  # noqa: E402
from .die import DB_PINS  # noqa: E402


def signals(f: cm.Forge, miso):
    s = {}
    for i in range(8):
        s[f'hold{i}'] = (f.hold >> i) & 1
        s[f'tx{i}'] = (f.tx >> i) & 1
        s[f'rx{i}'] = (f.rx >> i) & 1
        s[f'result{i}'] = (f.result >> i) & 1
    for i in range(3):
        s[f'bit{i}'] = (f.count >> i) & 1
    for k in ('load_tx', 'w_toggle', 'r_toggle', 'selected', 'pull_high', 'w_meta', 'w_sync', 'w_seen',
              'r_meta', 'r_sync', 'r_seen', 'busy', 'sck'):
        s[k] = int(getattr(f, k))
    s['ncs'] = 1 - f.selected
    w_pend = f.w_sync ^ f.w_seen
    r_pend = f.r_sync ^ f.r_seen
    s['XXL_216'] = 1 - w_pend
    s['XXL_221'] = int((f.busy and not f.sck) or (not f.busy and not f.load_tx) or (not f.busy and not w_pend))
    s['XXL_237'] = int(not f.busy and not w_pend and not r_pend)
    s['pending'] = w_pend               # write request pending (the f07 panel's w_sync XOR w_seen)
    s['r_pending'] = r_pend
    s['miso'] = miso
    return s


class Op:
    def __init__(self, kind, m_fall, m_rise, offset=0, data=0xFF, reply=0xFF):
        self.kind, self.fall, self.rise = kind, m_fall, m_rise
        self.offset, self.data, self.reply = offset, data, reply

    def window(self):
        return self.fall - 1.2, self.rise + 0.6


class Run:
    def __init__(self, ops, m_end, m_start=-12.0, init=None, osc=(None, None), comet_span=0.8):
        """ops: list of Op. init: Forge register values at m_start."""
        self.ops = sorted(ops, key=lambda o: o.rise)
        self.m_start, self.m_end = m_start, m_end
        self.osc_from, self.osc_to = osc
        f = cm.Forge(**(init or {}))
        card = cm.SDCard(0xFF)
        card.bit = -1                     # idle: MISO high
        self.snaps = [(m_start, signals(f, card.miso), set())]
        self.moves = []
        pending = list(self.ops)
        k = math.floor(m_start) + 1
        while k <= m_end:
            while pending and pending[0].rise <= k:
                op = pending.pop(0)
                pre = signals(f, card.miso)
                if op.kind == 'out' and op.offset is None:      # another card's port: clocked, kept
                    post = signals(f, card.miso)
                    self.snaps.append((op.rise, post, {f'hold{i}' for i in range(8)} |
                                       {'load_tx', 'w_toggle', 'selected'}))
                    continue
                if op.kind == 'out':
                    f.iow_release(op.offset, op.data)
                    card = cm.SDCard(op.reply)
                    dsts = {'w_toggle', 'load_tx', 'selected'}
                    if op.offset == 0:
                        for i in range(8):
                            self._move(op.rise, f'pin:db{i}', f'hold{i}', (op.data >> i) & 1,
                                       C.data, span=1.2)
                            dsts.add(f'hold{i}')
                else:
                    f.ior_release(op.offset)
                    if op.offset in (2, 3):
                        card = card
                    dsts = {'r_toggle', 'pull_high'}
                    if op.offset == 1:
                        card = cm.SDCard(op.reply)
                post = signals(f, card.miso)
                self.snaps.append((op.rise, post, dsts | _changed(pre, post)))
            pre = signals(f, card.miso)
            sck0 = f.sck
            miso = card.miso
            ev = f.tick(miso)
            card.edge(sck0, f.sck, f.mosi)
            post = signals(f, card.miso)
            dsts = set()
            sp = comet_span
            if ev['load']:
                for i in range(8):
                    self._move(k, f'hold{i}', f'tx{i}', pre[f'hold{i}'], C.spi, sp)
                    dsts.add(f'tx{i}')
            if ev['fall']:
                for i in range(1, 8):
                    self._move(k, f'tx{i - 1}', f'tx{i}', pre[f'tx{i - 1}'],
                               C.spi, sp)
                    dsts.add(f'tx{i}')
                dsts.add('tx0')
                dsts |= {'bit0', 'bit1', 'bit2'}
            if ev['rise']:
                self._move(k, 'pin:miso', 'rx0', miso, C.ok, sp)
                for i in range(1, 8):
                    self._move(k, f'rx{i - 1}', f'rx{i}', pre[f'rx{i - 1}'],
                               C.ok, sp)
                dsts |= {f'rx{i}' for i in range(8)}
            if ev['last']:
                for i in range(8):
                    self._move(k, f'rx{i}', f'result{i}', pre[f'rx{i}'],
                               C.data, sp)
                    dsts.add(f'result{i}')
            for a, b in (('w_toggle', 'w_meta'), ('w_meta', 'w_sync'), ('w_sync', 'w_seen'),
                         ('r_toggle', 'r_meta'), ('r_meta', 'r_sync'), ('r_sync', 'r_seen')):
                if pre[a] != pre[b]:
                    self._move(k, a, b, pre[a], C.ctrl, sp)
                    dsts.add(b)
            if ev['start']:
                dsts.add('busy')
            ch = _changed(pre, post) | dsts
            if ch:
                self.snaps.append((float(k), post, ch))
            self.events_at = getattr(self, 'events_at', {})
            self.events_at[k] = ev
            k += 1
        self.snap_m = [s[0] for s in self.snaps]
        self.moves.sort(key=lambda mv: mv['t0'])
        self.move_t0 = [mv['t0'] for mv in self.moves]
        self.final = f

    def _move(self, m_edge, src, dst, bit, color, span=0.8):
        self.moves.append(dict(t0=m_edge - span, t1=m_edge - 0.05, src=src, dst=dst, bit=int(bit),
                               color=color))

    # --- queries -----------------------------------------------------------------
    def _idx(self, m):
        return max(0, bisect.bisect_right(self.snap_m, m) - 1)

    def state(self, m):
        return self.snaps[self._idx(m)][1]

    def flash(self, sig, m, tau=0.35):
        i = self._idx(m)
        mm, _, ch = self.snaps[i]
        if sig in ch and m >= mm:
            return math.exp(-(m - mm) / tau)
        return 0.0

    def moves_near(self, m):
        j = bisect.bisect_right(self.move_t0, m)
        return [mv for mv in self.moves[max(0, j - 64):j] if mv['t1'] + 0.05 >= m]

    def osc_running(self, m):
        a = self.osc_from if self.osc_from is not None else -1e9
        b = self.osc_to if self.osc_to is not None else 1e9
        return a <= m <= b

    def strobe_edge(self, m, read=False, window=0.35):
        """True just after a rising /IOR (read) or /IOW edge: when product-term clocks fire."""
        kind = 'in' if read else 'out'
        return any(op.kind == kind and op.rise <= m < op.rise + window for op in self.ops)

    def op_index(self, m, kind):
        """How many operations of `kind` have started (/IOW or /IOR fallen) by m."""
        return sum(1 for op in self.ops if op.kind == kind and op.fall <= m)

    def op_at(self, m):
        for op in self.ops:
            a, b = op.window()
            if a <= m <= b:
                return op
        return None

    def iow(self, m):
        return 0 if any(op.kind == 'out' and op.fall <= m < op.rise for op in self.ops) else 1

    def ior(self, m):
        return 0 if any(op.kind == 'in' and op.fall <= m < op.rise for op in self.ops) else 1

    def db(self, m):
        """(value, driver) on the data bus, or (None, None)."""
        for op in self.ops:
            if op.kind == 'out' and op.fall - 0.6 <= m <= op.rise + 0.4:
                return op.data, 'cpu'
            if op.kind == 'in' and op.offset in (0, 1) and op.fall + 0.25 <= m < op.rise:
                return self.state(m)['result0'] * 0 + self._result(m), 'cpld'
        return None, None

    def _result(self, m):
        s = self.state(m)
        return sum(s[f'result{i}'] << i for i in range(8))

    def pin_levels(self, m):
        """Electrical level of the CPLD's input pins at m (for the AND-array evaluation)."""
        op = self.op_at(m)
        sel = op is not None and op.offset is not None
        lv = dict(nwr=self.iow(m), nrd=self.ior(m), nsel=0 if sel else 1,
                  a0=(op.offset & 1) if sel else 0, a1=((op.offset >> 1) & 1) if sel else 0)
        v, _ = self.db(m)
        for i in range(8):
            lv[f'db{i}'] = 1 if v is None else (v >> i) & 1
        return lv

    def pin_activity(self, pin, m):
        """0..1 glow for a pin's lead and pad trace."""
        if m is None:
            return 0.0
        s = self.state(m)
        if pin == 2:
            if not self.osc_running(m):
                return 0.0
            ph = m - math.floor(m)
            return 0.35 + 0.65 * math.exp(-ph / 0.15)
        if pin == 4:
            return float(s['sck'])
        if pin == 6:
            return 0.25 + 0.75 * s['tx7'] if s['busy'] or True else 0.0
        if pin == 12:
            return 0.25 + 0.75 * s['miso'] if s['busy'] else 0.15
        if pin == 40:
            return float(s['selected'])
        if pin == 24:
            return 0.0
        op = self.op_at(m)
        if pin == 20:
            return float(1 - self.iow(m))
        if pin == 18:
            return float(1 - self.ior(m))
        if pin in (9, 17, 19):
            if op is None:
                return 0.0
            if pin == 9:
                return 0.0 if op.offset is None else 1.0
            if op.offset is None:
                return 0.0
            if pin == 17:
                return float(op.offset & 1)
            return float((op.offset >> 1) & 1)
        if pin in DB_PINS:
            v, drv = self.db(m)
            if v is None:
                return 0.0
            return float((v >> DB_PINS.index(pin)) & 1)
        return 0.0


def _changed(a, b):
    return {k for k in a if a[k] != b.get(k)}


def write_then_ticks(data=0x51, reply=0xFF, m_fall=-6.0, m_rise=0.5, m_end=24, init=None, extra=()):
    ops = [Op('out', m_fall, m_rise, 0, data, reply)] + list(extra)
    return Run(ops, m_end, init=init or dict(tx=0xFF), osc=(-1e9, 1e9))
