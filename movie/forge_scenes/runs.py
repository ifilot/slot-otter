"""The model runs the scenes replay (built once per process)."""
from .sim import Op, Run

# OUT 330h, 51h: /IOW low at m = -6, released at m = 0.5; the card answers FFh.
# Scenes f06 (capture), f07 (handshake) and f08 (engine) follow this one run.
WRITE51 = Run([Op('out', -6.0, 0.5, 0, 0x51, 0xFF)], m_end=26, m_start=-14, init=dict(tx=0xFF, selected=1),
              osc=(-1e9, 1e9))

AFTER51 = dict(tx=0xFF, hold=0x51, load_tx=1, result=0xFF, w_toggle=1, w_meta=1, w_sync=1, w_seen=1, selected=1)

# OUT 330h, FFh (the card answers EBh), then the driver's reads of 330h, as in
# SDRW.C io(): two settle reads it throws away, then the real one. Reads have no
# side effect. The real read starts 2.9 us after /IOW rises (rule: >= 1.5 us).
SETTLE1, SETTLE2, READ = (21.0, 28.0), (37.0, 44.0), (53.0, 60.0)
REPLY = Run([Op('out', -6.0, 0.5, 0, 0xFF, 0xEB), Op('in', *SETTLE1, 0), Op('in', *SETTLE2, 0),
             Op('in', *READ, 0)], m_end=66, m_start=-8, init=AFTER51, osc=(-1e9, 1e9))

# Writes for other cards: /IOW clocks the capture flip-flops, nothing changes.
FOREIGN = Run([Op('out', -2.0, 0.5, None, 0xA7), Op('out', 5.0, 7.5, None, 0x3C)], m_end=14, m_start=-4,
              init=AFTER51, osc=(-1e9, 1e9))

# CPU traffic for the clock-domain scene (f05), in narration order: a write to the
# control port (13 /IOW cells clock, no request); a byte (transfer); OUT 331h, whose
# write request crosses at tick 61; IN 331h, whose read request crosses at tick 73;
# and OUT 330h, whose captured byte crosses into tx at its load (tick 89).
TRAFFIC = Run([Op('out', 6.0, 10.5, 3, 0x00), Op('out', 26.0, 30.5, 0, 0x40, 0xFF),
               Op('out', 56.0, 60.5, 1, 0xFF, 0x01), Op('in', 68.0, 72.5, 1, reply=0xA5),
               Op('out', 82.0, 86.5, 0, 0x51, 0xFF)],
              m_end=110, m_start=-4, init=AFTER51, osc=(-1e9, 1e9))

# A burst of reads, as when a sector streams in: OUT 330h FFh every 30 ticks.
_burst = []
for k, b in enumerate([0xEB, 0x3C, 0x90, 0x4D, 0x53, 0x44, 0x4F, 0x53]):
    m0 = 4 + 30 * k
    _burst.append(Op('out', m0, m0 + 4.4, 0, 0xFF, b))
BURST = Run(_burst, m_end=260, m_start=-4, init=AFTER51, osc=(-1e9, 1e9))

IDLE = Run([], m_end=400, m_start=-4, init=AFTER51, osc=(-1e9, 1e9))
