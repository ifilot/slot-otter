"""Macrocell placement of the Forge CPLD, transcribed from the fitter report
pcb/cpld/logic/build/slototter.fit (ATF1504AS fitter 1.8.7.8, JTAG ON).

Per macrocell: (buried/feedback signal, pin signal, PLCC pin, pin role, clock)
  pin role: 'in', 'out', 'jtag', or None;  clock: 'osc' (global), 'iow'/'ior'
  (product-term clock), 'comb' (no flip-flop) or None.
"""

# Jobs, used for colour coding.
CAPTURE, SYNC, ENGINE, TX, RX, BUS, HELPER, CTRL_OUT = (
    'capture', 'sync', 'engine', 'tx', 'rx', 'bus', 'helper', 'ctrl')

CELLS = {
    1: ('rx5', 'miso', 12, 'in', 'osc'),
    2: ('rx3', None, None, None, 'osc'),
    3: ('busy', None, None, None, 'osc'),
    4: ('rx4', 'nsel', 9, 'in', 'osc'),
    5: ('rx6', None, None, None, 'osc'),
    6: ('bit0', None, None, None, 'osc'),
    7: ('rx2', None, None, None, 'osc'),
    8: ('rx0', 'TDI', 7, 'jtag', 'osc'),
    9: ('rx1', None, None, None, 'osc'),
    10: ('load_tx', None, None, None, 'iow'),
    11: ('tx7', 'mosi', 6, 'out', 'osc'),
    12: ('tx6', None, None, None, 'osc'),
    13: ('bit1', None, None, None, 'osc'),
    14: ('rx7', None, None, None, 'osc'),
    15: ('bit2', None, None, None, 'osc'),
    16: ('sck', 'sck', 4, 'out', 'osc'),
    17: ('result0', 'db0', 21, 'out', 'osc'),
    18: ('hold4', None, None, None, 'iow'),
    19: ('r_meta', 'nwr', 20, 'in', 'osc'),
    20: ('tx0', 'a1', 19, 'in', 'osc'),
    21: ('XXL_221', 'nrd', 18, 'in', 'comb'),
    22: ('tx2', None, None, None, 'osc'),
    23: ('tx1', None, None, None, 'osc'),
    24: ('hold3', 'a0', 17, 'in', 'iow'),
    25: (None, None, None, None, None),
    26: ('hold2', None, None, None, 'iow'),
    27: (None, None, None, None, None),
    28: ('hold0', None, None, None, 'iow'),
    29: ('hold7', None, None, None, 'iow'),
    30: ('(foldback)', None, None, None, None),
    31: ('hold1', None, None, None, 'iow'),
    32: ('r_toggle', 'TMS', 13, 'jtag', 'ior'),
    33: ('pull_high', 'miso_pull', 24, 'out', 'ior'),
    34: (None, None, None, None, None),
    35: ('result1', 'db1', 25, 'out', 'osc'),
    36: ('result2', 'db2', 26, 'out', 'osc'),
    37: ('result3', 'db3', 27, 'out', 'osc'),
    38: (None, None, None, None, None),
    39: (None, None, None, None, None),
    40: ('result4', 'db4', 28, 'out', 'osc'),
    41: ('result5', 'db5', 29, 'out', 'osc'),
    42: (None, None, None, None, None),
    43: (None, None, None, None, None),
    44: (None, None, None, None, None),
    45: ('r_seen', None, None, None, 'osc'),
    46: ('result6', 'db6', 31, 'out', 'osc'),
    47: ('hold5', None, None, None, 'iow'),
    48: ('tx5', 'TCK', 32, 'jtag', 'osc'),
    49: ('result7', 'db7', 33, 'out', 'osc'),
    50: ('r_sync', None, None, None, 'osc'),
    51: (None, None, None, None, None),
    52: (None, None, None, None, None),
    53: (None, None, None, None, None),
    54: ('w_meta', None, None, None, 'osc'),
    55: ('XXL_216', None, None, None, 'comb'),
    56: ('XXL_237', 'TDO', 38, 'jtag', 'comb'),
    57: ('w_seen', None, None, None, 'osc'),
    58: ('tx3', None, None, None, 'osc'),
    59: ('tx4', None, None, None, 'osc'),
    60: ('w_toggle', None, None, None, 'iow'),
    61: ('selected', None, None, None, 'iow'),
    62: ('ncs', 'ncs', 40, 'out', 'comb'),
    63: ('hold6', None, None, None, 'iow'),
    64: ('w_sync', None, None, None, 'osc'),
}


def job(sig):
    if sig is None or sig == '(foldback)':
        return None
    if sig.startswith('hold') or sig in ('load_tx', 'w_toggle', 'r_toggle'):
        return CAPTURE
    if sig in ('selected', 'pull_high', 'ncs'):
        return CTRL_OUT
    if sig.startswith(('w_', 'r_')):
        return SYNC
    if sig in ('busy', 'sck') or sig.startswith('bit'):
        return ENGINE
    if sig.startswith('tx'):
        return TX
    if sig.startswith('rx'):
        return RX
    if sig.startswith('result'):
        return BUS
    if sig.startswith('XXL'):
        return HELPER
    return None


def cell_of(sig):
    for mc, c in CELLS.items():
        if c[0] == sig:
            return mc
    raise KeyError(sig)


TX_CHAIN = ['tx0', 'tx1', 'tx2', 'tx3', 'tx4', 'tx5', 'tx6', 'tx7']
RX_CHAIN = ['rx0', 'rx1', 'rx2', 'rx3', 'rx4', 'rx5', 'rx6', 'rx7']
RESULT = [f'result{i}' for i in range(8)]

STATS = dict(cells=52, ffs=48, pts=142, foldbacks=14, pins=22,
             blocks={'A': (16, 27), 'B': (13, 31), 'C': (10, 31), 'D': (13, 30)})
