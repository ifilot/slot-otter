"""Cycle-accurate model of the Forge CPLD (pcb/cpld/logic/slototter.pld).

Every register equation below is a direct transcription of the CUPL source.
ISA-domain registers update on the rising edge of /IOW or /IOR (product-term
clocks); everything else updates on the 16 MHz oscillator (global clock).
The stills use this model so their waveforms are what the logic really does.
"""
from __future__ import annotations

from dataclasses import dataclass, field

OSC_NS = 62.5          # 16 MHz oscillator period


@dataclass
class Forge:
    # ISA strobe domain
    hold: int = 0
    load_tx: int = 0
    w_toggle: int = 0
    r_toggle: int = 0
    selected: int = 0
    pull_high: int = 0
    # oscillator domain
    w_meta: int = 0
    w_sync: int = 0
    w_seen: int = 0
    r_meta: int = 0
    r_sync: int = 0
    r_seen: int = 0
    busy: int = 0
    sck: int = 0
    count: int = 0
    tx: int = 0
    rx: int = 0
    result: int = 0

    # --- outputs -----------------------------------------------------------
    @property
    def mosi(self):
        return (self.tx >> 7) & 1

    @property
    def ncs(self):
        return 1 - self.selected

    @property
    def w_pending(self):
        return self.w_sync ^ self.w_seen

    @property
    def r_pending(self):
        return self.r_sync ^ self.r_seen

    # --- ISA strobes (applied at the rising, trailing edge) -----------------
    def iow_release(self, offset, data):
        a1, a0 = (offset >> 1) & 1, offset & 1
        write_byte = (not a1) and (not a0)
        write_clock = not a1
        control = bool(a1)
        if write_byte:
            self.hold = data & 0xFF
        if write_clock:
            self.load_tx = int(not a0)
            self.w_toggle ^= 1
        if control:
            self.selected = a0

    def ior_release(self, offset):
        a1, a0 = (offset >> 1) & 1, offset & 1
        if (not a1) and a0:
            self.r_toggle ^= 1
        if a1:
            self.pull_high = a0

    def bus_read(self, offset):
        """Value the CPU sees on an IN (DB only driven for offsets 0/1)."""
        return self.result if offset in (0, 1) else None

    # --- one rising edge of the 16 MHz oscillator ---------------------------
    def tick(self, miso):
        s = self
        start = (not s.busy) and (s.w_pending or s.r_pending)
        load = start and s.w_pending and s.load_tx
        fall = s.busy and s.sck
        last = fall and s.count == 7
        rise = s.busy and not s.sck

        n = {}
        n['w_meta'], n['w_sync'], n['w_seen'] = s.w_toggle, s.w_meta, s.w_sync
        n['r_meta'], n['r_sync'], n['r_seen'] = s.r_toggle, s.r_meta, s.r_sync
        n['busy'] = int(start or (s.busy and not last))
        n['sck'] = int(s.busy and not s.sck)
        if start:
            n['count'] = 0
        elif fall:
            n['count'] = (s.count + 1) & 7
        else:
            n['count'] = s.count
        if load:
            n['tx'] = s.hold
        elif fall:
            n['tx'] = ((s.tx << 1) | 1) & 0xFF        # serial fill is one
        else:
            n['tx'] = s.tx
        n['rx'] = (((s.rx << 1) | miso) & 0xFF) if rise else s.rx
        n['result'] = s.rx if last else s.result
        events = dict(start=bool(start), load=bool(load), fall=bool(fall),
                      rise=bool(rise), last=bool(last))
        for k, v in n.items():
            setattr(s, k, v)
        return events


class SDCard:
    """SPI mode 0 slave: samples MOSI on rising SCK, shifts MISO on falling."""

    def __init__(self, reply):
        self.out = reply
        self.bit = 7
        self.got = 0

    @property
    def miso(self):
        return (self.out >> self.bit) & 1 if self.bit >= 0 else 1

    def edge(self, sck_before, sck_after, mosi):
        if not sck_before and sck_after:
            self.got = ((self.got << 1) | mosi) & 0xFF
        elif sck_before and not sck_after:
            self.bit -= 1


def trace_transfer(tx_byte, reply, ticks=22, offset=0):
    """OUT base+offset, tx_byte; /IOW released between oscillator edges 0 and 1.

    Returns a list of per-tick snapshots (index 0 = state at /IOW release).
    """
    f = Forge(hold=0, tx=0xFF, rx=0, result=0)
    card = SDCard(reply)
    f.iow_release(offset, tx_byte)
    rows = [dict(t=0, **_snap(f), miso=card.miso, ev={})]
    for t in range(1, ticks + 1):
        sck0 = f.sck
        ev = f.tick(card.miso)
        card.edge(sck0, f.sck, f.mosi)
        rows.append(dict(t=t, **_snap(f), miso=card.miso, ev=ev))
    return rows, f, card


def _snap(f):
    return dict(w_toggle=f.w_toggle, w_meta=f.w_meta, w_sync=f.w_sync,
                w_seen=f.w_seen, pending=f.w_pending, busy=f.busy, sck=f.sck,
                count=f.count, tx=f.tx, mosi=f.mosi, rx=f.rx, result=f.result)


if __name__ == '__main__':
    rows, f, card = trace_transfer(0x51, 0xFF)
    for r in rows:
        ev = ','.join(k for k, v in r['ev'].items() if v)
        print(f"t={r['t']:2d} tog={r['w_toggle']} meta={r['w_meta']} sync={r['w_sync']} "
              f"seen={r['w_seen']} pend={r['pending']} busy={r['busy']} sck={r['sck']} "
              f"cnt={r['count']} tx={r['tx']:08b} mosi={r['mosi']} rx={r['rx']:02X} "
              f"res={r['result']:02X}  {ev}")
    assert card.got == 0x51, hex(card.got)
    rows, f, card = trace_transfer(0xFF, 0xEB)
    assert f.result == 0xEB, hex(f.result)
    assert f.mosi == 1 and not f.busy
    print('card received 51h; CPLD received EBh; MOSI idles high after the fill')
