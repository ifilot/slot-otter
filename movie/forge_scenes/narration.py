"""Narration of the Forge film: {scene: [(t, written, spoken)]}.

Each scene lists (pause, written) pairs. Line times are laid out from the
synthesised audio (build/forge/voiceover/lines/manifest.json): a line starts
`pause` seconds after the previous one ends. Each scene therefore holds its
narration at normal speed, without the voice-over stretching its clock. Scenes
key their animation to spoken words with `cue()`, so pictures land on the words
even when the narration changes. Without audio yet, durations are estimated.

The spoken form comes from `spoken()`. It spells out part numbers, ports and
units the way the Classic film does ("330h" -> "three-thirty hex", "/IOW" ->
"I-O-W").
"""
import json
import os
import re

from otter.config import BUILD

LEAD = 0.15        # otter.voiceover.LEAD: speech starts this long after a line's time
TAIL = 0.9         # otter.voiceover.TAIL

SPOKEN = [
    ('74HCT688', 'seventy-four H-C-T six eighty-eight'), ('74LVC125', 'seventy-four L-V-C one twenty-five'),
    ('ATF1504AS', 'A-T-F fifteen-oh-four A-S'), ('the 688', 'the six eighty-eight'),
    ('The 688', 'The six eighty-eight'), ("Classic's 165", "Classic's one sixty-five"),
    ('330h', 'three-thirty hex'), ('331h', 'three-thirty-one hex'), ('51h', 'fifty-one hex'), ('FFh', 'F-F hex'), ('EBh', 'E-B hex'),
    ('/IOW', 'I-O-W'), ('/IOR', 'I-O-R'), ('/PORTSEL', 'port-select'), ('A1 and A0', 'A-one and A-zero'),
    ('MOSI', 'Mosi'), ('MISO', 'Miso'), ('SCK', 'S-C-K'), ('CPLD', 'C-P-L-D'), ('SPI', 'S-P-I'),
    ('SD card', 'S-D card'), ('ISA', 'I-S-A'), ('FAT', 'fat'), ('CPU', 'C-P-U'),
    ('1.5 µs', 'one and a half microseconds'), ('1.2 µs', 'one point two microseconds'),
    ('62.5 ns', 'sixty-two and a half nanoseconds'), ('16 MHz', 'sixteen megahertz'), ('5 V', 'five volts'),
    ('AND', 'and'), ('ORs', 'ors'),
]
NUMBERS = {'142': 'a hundred and forty-two', '64': 'sixty-four', '52': 'fifty-two', '48': 'forty-eight',
           '44': 'forty-four', '40': 'forty', '35': 'thirty-five', '19': 'nineteen', '16': 'sixteen',
           '13': 'thirteen', '11': 'eleven', '2': 'two', '0': 'zero', '1': 'one'}


def spoken(s):
    for a, b in SPOKEN:
        s = s.replace(a, b)
    s = re.sub(r'\b\d+\b', lambda m: NUMBERS.get(m.group(0), m.group(0)), s)
    return re.sub(r'(^|[.!?]\s+)([a-z])', lambda m: m.group(1) + m.group(2).upper(), s)


_LINES = {
    'f01_board': [
        (0.8, 'This is Slot-otter Forge. To the PC it is the same card as Classic: the same four ports, and '
              'the same driver.'),
        (0.6, 'But where Classic needed fourteen logic chips, Forge needs three.'),
        (0.7, 'Two of them stay exactly as they were: the 74HCT688 that checks the address, and the 74LVC125 '
              'that protects the SD card from 5 V.'),
        (0.7, 'The other twelve now live inside this one square chip: an ATF1504AS, a CPLD, or complex '
              'programmable logic device.'),
        (0.6, "How can one chip do the work of twelve? Let's follow our byte inside, and see."),
    ],
    'f02_inside': [
        (1.6, 'Under the plastic sits a small silicon die, wired to the 44 pins.'),
        (0.8, 'It holds four logic blocks. Each is a grid of wires, with 16 macrocells along its edge: small '
              'cells that each work out one bit, and remember it.'),
        (0.8, 'Down the middle runs the global bus. Every pin and every macrocell output goes onto it, and '
              'each block picks its inputs from it.'),
        (0.8, 'Forge connects 19 signals to its pins: the ISA bus on this side, and the SD card over here.'),
        (0.8, 'One of them, pin 2, brings in the 16 MHz oscillator, whose clock reaches every macrocell.'),
    ],
    'f03_macrocell': [
        (1.0, "Let's zoom in on one block. Each macrocell owns five rows of this grid."),
        (1.0, 'The columns are the signals this block picked from the global bus, each twice: as it is, and '
              'inverted, so a row can ask for on or for off.'),
        (1.0, "Each dot is a programmed connection, a fuse as they are called, read straight from Forge's "
              "programming file. A row is true only when all its dotted signals are true: one wide AND gate, "
              "called a product term."),
        (1.2, 'The macrocell ORs its rows together, and stores the result in a flip-flop: a one-bit memory '
              'that looks at its input only when its clock rises.'),
        (1.0, "Macrocell 11 drives MOSI. Its rows say: keep the old bit, load a new one, or take the bit from "
              "its neighbour. It is one stage of Classic's 165."),
        (1.2, "And each flip-flop picks its clock. Green means the 16 MHz oscillator. Amber means the CPU's "
              "write signal, /IOW, passed through the logic and used as a clock."),
        (0.8, 'Forge uses both kinds, and that choice shapes the whole design.'),
    ],
    'f04_map': [
        (0.8, 'A program called a fitter decided which macrocell does what, and a programmer then wrote that '
              'into the chip. Coloured by job, this is Forge.'),
        (0.6, 'Cells that catch what the CPU writes. A few that hand its requests to the engine; more on those '
              'soon. And the engine that makes eight clock pulses.'),
        (0.6, 'The transmit and receive registers. The reply, ready for the CPU. And chip select for the SD '
              'card.'),
        (1.0, 'Block A is completely full. It holds the whole SPI engine: the busy flag, the clock, the bit '
              'counter, and all eight receive bits.'),
    ],
    'f05_clocks': [
        (0.8, "Those two clock colours hide the real problem: the CPU and Forge's engine do not share a "
              "clock."),
        (0.7, 'The CPU writes whenever its program says so. The engine ticks every 62.5 ns, from its own '
              'oscillator. Nothing lines the two up.'),
        (1.0, 'If a signal changes just as a flip-flop samples it, the flip-flop can hang between 0 and 1, and '
              'two flip-flops may read it differently.'),
        (1.0, "So Forge keeps two worlds apart. 13 flip-flops are clocked by the CPU's /IOW and /IOR. The "
              "other 35 follow the oscillator."),
        (1.0, 'Only two signals are carried across with care: one says a write happened, and one says a read '
              'of 331h happened, which also starts a byte.'),
        (0.6, 'The byte itself crosses too, but only once it has stopped changing.'),
        (0.8, 'Classic faced the same gap; there, two flip-flops watching /IOW did this job.'),
    ],
    'f06_write': [
        (0.8, 'Here comes our byte, the same as in Classic: the CPU writes 51h, the start of a read command, '
              'to port 330h.'),
        (0.7, 'The 688 recognises the address and pulls /PORTSEL low. A1 and A0 are both low, and 51h sits on '
              'the data lines.'),
        (0.8, "Then /IOW goes low. Classic's shift register simply followed the data lines for as long as /IOW "
              "stayed low."),
        (0.6, 'Forge waits for the CPU to let go, when address and data have had the most time to settle, and '
              'takes one snapshot.'),
        (0.5, 'There. On the rising edge, eight flip-flops copy the byte, a ninth notes that this was 330h, and '
              'a tenth flips over. That last one is the request.'),
        (1.2, 'One catch: /IOW clocks these flip-flops on every write the PC makes, to any card. When a write '
              'is not for Forge, they simply keep what they had.'),
    ],
    'f07_handshake': [
        (0.8, 'The request is not a pulse. It is a toggle: a flip-flop that changes state on every write.'),
        (0.8, 'Why? A request flag would have to be cleared again by the engine, across the clock gap, and that '
              'clear could be caught mid-change too. A toggle is never cleared: the engine only notices that it '
              'flipped.'),
        (0.8, "On the engine's side, two flip-flops copy it in a row, one tick apart. The first may catch it "
              "mid-change; by the second, it has had nearly a full tick to settle."),
        (0.8, 'A third keeps the settled value from one tick earlier. While the second and third differ, a '
              'request is pending; one tick later they agree again.'),
        (0.8, 'So each write to 330h starts exactly one byte, two to three ticks after the CPU lets go, if the '
              'engine is idle.'),
    ],
    'f08_engine': [
        (0.8, 'The pending request starts the engine. Busy goes high, and the byte is copied into the transmit '
              'register.'),
        (1.0, 'Now watch the clock cell. While busy, it flips on every tick: sixteen ticks, eight pulses. SCK '
              'is only an output; the oscillator does all the work, on the ticks where SCK rises or falls.'),
        (0.8, 'Each time SCK rises, the SD card reads MOSI, and a bit from MISO enters the receive register.'),
        (0.8, 'Each time it falls, every transmit bit moves one cell along, and a three-bit counter counts one '
              'more.'),
        (1.0, 'Follow the bits. The fitter scattered the transmit register over all four blocks, but every hop '
              'easily settles within one tick.'),
        (1.2, 'Eight pulses later, the counter says: last. Busy drops, and the clock stays low.'),
        (1.0, 'Slowed down, that took a minute. The eight pulses really took one microsecond; with the sync '
              'ticks, the whole byte takes about 1.2 µs.'),
    ],
    'f09_reply': [
        (0.8, "Every byte out also brings one in. To hear the card's answer, the driver sends FFh, all ones, "
              "and the card replies."),
        (0.8, 'Its reply fills the eight receive cells in block A. On the last clock it is copied into the '
              'result cells: the very cells that drive the data-bus pins.'),
        (1.0, 'Then the driver reads port 330h. /IOR goes low, and the result cells simply switch their pins '
              'on.'),
        (1.0, 'Nothing has to move. EBh, the first byte of a FAT boot sector, flows straight onto the ISA bus.'),
        (1.0, 'Reading 330h changes nothing inside: it never starts a transfer. So the driver can read it as '
              'often as it likes.'),
    ],
    'f10_rule': [
        (0.8, "But how does the driver know the reply is ready? It doesn't. Forge has no busy status the CPU "
              "can read, and it never makes the CPU wait."),
        (0.8, 'Instead there is a promise. Leave at least 1.5 µs after each request, before the next one, or '
              'before reading the reply.'),
        (0.8, 'A byte takes about 1.2 µs, so the rule leaves a margin. A new request that arrives while a byte '
              'is still running is simply dropped, and two requests too close together can cancel out.'),
        (0.8, 'The driver keeps the promise with settle reads: reads of 330h whose result it throws away. Two '
              'do it on an original PC; the data loop uses three, for faster machines.'),
    ],
    'f11_recap': [
        (0.8, "So that is Forge: catch the byte as the CPU lets go, carry the request into the oscillator's clock, "
              "shift eight bits out and eight in, and leave the reply waiting in the pins."),
        (0.8, '52 macrocells, 48 flip-flops, 142 product terms, and one chip where Classic needed twelve.'),
        (0.8, 'Still no processor and no firmware: just logic. Only now the wires are fuses, and the chips are '
              'equations.'),
    ],
}


def _manifest():
    path = os.path.join(BUILD, 'voiceover', 'lines', 'manifest.json')
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return {}


_MAN = _manifest()


def duration_of(scene, i):
    sp = spoken(_LINES[scene][i][1])
    m = _MAN.get(f'{scene}.{i}')
    if m and m.get('text') == sp:
        return m['duration']
    return len(sp) / 14.5                   # estimate until the line is synthesised


def _layout():
    out = {}
    for scene, lines in _LINES.items():
        t, rows = 0.0, []
        for i, (pause, w) in enumerate(lines):
            pause = max(pause, 0.45)
            t = pause if i == 0 else t + pause
            rows.append((round(t, 3), w, spoken(w)))
            t += LEAD + duration_of(scene, i)
        out[scene] = rows
    return out


NARRATION = _layout()


def subtitle(scene, i):
    return NARRATION[scene][i][1]


def line_start(scene, i):
    return NARRATION[scene][i][0]


def cue(scene, i, word=None, after=0.0):
    """Scene time at which `word` (written form) is spoken in line i; the line's
    start without a word. Assumes speech proceeds evenly through the line."""
    t, w, sp = NARRATION[scene][i]
    f = 0.0
    if word:
        target = spoken(word).lower()
        k = sp.lower().find(target)
        if k < 0:
            raise KeyError(f'{scene}.{i}: "{word}" not in "{sp}"')
        f = k / max(1, len(sp))
    return t + LEAD + f * duration_of(scene, i) + after


def line_end(scene, i):
    return line_start(scene, i) + LEAD + duration_of(scene, i)


def scene_length(scene, tail=1.4):
    return line_end(scene, len(_LINES[scene]) - 1) + max(tail, TAIL + 0.1)
