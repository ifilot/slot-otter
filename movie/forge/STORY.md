# Slot-otter Forge — how the CPLD works (story draft 1)

> **Superseded for wording:** the animated film's script is `movie/forge_scenes/narration.py`.
> Revision 2 was made after technical, story, visual and timing reviews. Narration
> is laid out from the synthesised audio, and each animated event is keyed to the
> word that describes it. The acts below still describe the film's structure, but
> some facts in this draft were corrected in revision 2:
> - the CPLD replaces twelve chips, not eleven;
> - w_seen is a one-tick-delayed copy of w_sync;
> - /CS is asserted during the transfers;
> - the driver's two settle reads are shown.

**Premise.** The Classic film followed one byte through fourteen logic chips. Forge
does the same job with three, and eleven of the fourteen become equations inside one
ATF1504AS CPLD. This film opens that chip: what is inside it, how the fitter laid the
design out, and how the logic copes with two clocks that never agree. We follow the
same byte, `OUT 330h, 51h`, and the same reply, `EBh`.

**Audience.** The same as the Classic film: retro-computing hobbyists who know bits,
bytes and I/O ports, and ideally have seen the Classic film. They are not digital
designers. Words like *flip-flop* and *clock edge* are explained the first time they
appear.

**Sources.** Every fact comes from `pcb/cpld/logic/` (the CUPL source `slototter.pld`,
`README.txt`, and the fitter report `build/slototter.fit`). Each waveform comes from
`forge/cpld_model.py`, a cycle model transcribed from the CUPL equations. Its self-test
checks that the card receives 51h and that the CPLD receives EBh. `forge/fit_map.py`
holds the fitted macrocell placement, and its totals match the fitter report (52
cells, 48 flip-flops, blocks 16/13/10/13).

**Stills.** `forge/stills.py` renders them to `build/forge-stills-v2/`. Each scene
below names its still.

---

## Act 1 — Fewer chips, same job

### 1. Fourteen become three  · *01-forge-board*
[Forge photo plate. The callouts appear one by one: 688, oscillator, card edge, LVC125,
regulator. Then U1 is outlined in pink and its panel opens.]

> This is Slot-otter Forge. To the PC it is the same card as Classic: the same four
> ports, and the same driver.

> But where Classic needed fourteen logic chips, Forge needs three.

> Two of them stay exactly as they were: the 74HCT688 that checks the address, and the
> 74LVC125 that protects the SD card from 5 volts.

> Everything else now happens inside this one square chip: an ATF1504AS, a CPLD, or
> complex programmable logic device.

### 2. Where the chips went  · *02-where-the-chips-went*
[Classic's job table from its scene 15, on the left. Rows slide right one by one into
"inside U1" boxes, each with the number of cells it costs.]

> Classic's decoder becomes four lines of logic. The chip-select latch becomes one
> flip-flop.

> The 245 bus gate disappears. The CPLD's own pins can drive the bus, and they switch
> on only when the CPU reads from the card.

> The two shift registers, the start-pulse flip-flops and the counter all become
> registers inside the chip.

> Eleven chips become equations. To see how equations turn into hardware, we have to
> look inside.

---

## Act 2 — What the CPU can ask

### 3. Four ports, eight actions  · *03-port-map*
[Left: A9..A2 and AEN go into the 688, which sends one wire, /PORTSEL, into U1. Right:
a port table. OUT 330h and IN 330h glow.]

> The address check still happens outside the CPLD. The 688 compares A9 to A2, and AEN,
> with the DIP switch, and sends a single wire into the chip: /PORTSEL.

> Inside, A1, A0 and the read and write strobes pick one of eight actions.

> Writing to 330h loads a byte and sends it. Reading 330h fetches the last reply, and
> does nothing else.

> The other ports clock a byte without loading one, control chip select, and set a
> weak pull on MISO.

> Classic's decoder was a 74HCT32 and a 74HCT139. In Forge, each action is a single
> AND term, such as "PORTSEL low, and A1 low, and A0 low".

*(Fact: IN 331h reads the reply and then clocks another byte. The logic supports it,
but OTTERSD 1.2 does not use it. It sends `OUT 330h, FFh` followed by settle reads.
Mention it only if the film goes into speed.)*

---

## Act 3 — Inside the chip

### 4. Anatomy of a macrocell  · *05-macrocell-anatomy*
[Build-up from left to right: the switch matrix, five AND gates, OR, XOR, the
flip-flop. Then clock select appears with two inputs, 16 MHz in lime and /IOW in amber.
Last come the output enable and the two feedback paths.]

> The chip is built from 64 identical cells, called macrocells.

> Each cell picks up to forty signals from a shared bus, combines them in five AND
> terms, ORs the results together, and stores the answer in a flip-flop.

> A flip-flop is a one-bit memory. It looks at its input only at the instant its clock
> rises, and holds that value until the next rise.

> Here is the detail the whole design depends on: each flip-flop can choose its own
> clock. It can follow the chip-wide 16 MHz oscillator, or it can follow a signal from
> the logic itself, such as the CPU's /IOW strobe.

> Forge uses both. 35 of its flip-flops run on the oscillator, and 13 are clocked
> directly by the CPU's strobes.

### 5. The fitted chip  · *04-fitted-floorplan*
[The whole floorplan, all four blocks, colour-coded by job. The legend fills in. Then
the camera pushes into block A.]

> A program called a fitter decided where each piece of the design lives. This is its
> result: 52 of the 64 cells, coloured by job.

> Block A is completely full. It holds the whole SPI engine: the busy flag, SCK, the
> bit counter, and all eight receive bits.

> Some cells do two jobs at once. MC1's pin reads MISO, while its flip-flop holds a
> receive bit. Even the four JTAG pins have working logic behind them.

---

## Act 4 — Two clocks

### 6. Two clocks, one narrow bridge  · *06-two-clock-worlds*
[Two worlds, amber on the left and lime on the right. The registers sort themselves
into the two sides. Two pink wires cross the gap, each through two flip-flops.]

> Now the real problem. The CPU and the card do not share a clock.

> The CPU writes whenever its program says so. The card's engine ticks every 62.5
> nanoseconds from its own oscillator. Nothing lines the two up.

> If a signal changes right at the moment a flip-flop samples it, that flip-flop can
> hesitate, briefly stuck between 0 and 1.

> So Forge splits its registers into two worlds. Registers on the CPU side are clocked
> by /IOW and /IOR. Registers on the card side are clocked by the oscillator.

> Only two wires cross between them: one that says "a write happened", and one that
> says "a read happened".

> And no flip-flop is ever clocked by SCK. SCK is just an output, made like any other
> data.

### 7. Catching the byte as the CPU lets go  · *07-capture-on-release*
[Bus timing of OUT 330h, 51h: address, /PORTSEL, DB = 51h, /IOW low, then the rising
edge. The pink marker "everything is captured here" drops in.]

> Our byte arrives. The address appears, the 688 pulls /PORTSEL low, 51h sits on the
> data lines, and /IOW goes low.

> Classic loaded its shift register while /IOW was low. Forge waits for the instant
> /IOW goes high again: the moment the CPU lets go.

> On that edge, eight flip-flops take a copy of the byte, a ninth notes that this was
> 330h and not 331h, and a tenth flips over. That last one is the request.

> Here is a surprise. /IOW clocks these flip-flops on every write the PC makes, to any
> port on any card. Their AND terms decide each time: take the new value, or keep the
> old one.

### 8. A toggle, two flip-flops and a memory  · *08-toggle-handshake*
[The chain w_toggle → w_meta → w_sync → w_seen, with XOR → pending. Below it, the
model's waveform: the toggle flips at /IOW ↑, the change ripples one tick at a time,
pending is high for one tick, and busy rises.]

> The request is not a pulse. It is a toggle, a flip-flop that changes state on every
> write.

> On the card's side, the change passes through two flip-flops. The first may catch it
> mid-change. The second gives it a full tick to settle.

> A third flip-flop remembers the last value the engine served. While the second and
> third disagree, a request is pending.

> One tick later they agree again. So each write starts exactly one byte, two to three
> oscillator ticks after the CPU lets go.

> Why a toggle? A pulse would have to be cleared again from the other clock world,
> which is unsafe. A toggle never needs clearing.

---

## Act 5 — The engine

### 9. Exactly eight clocks  · *09-engine-timing*
[The model's full timing diagram, ticks 0..21. Slow sweep: LOAD at tick 3, mint dots on
each rising SCK, purple dots on each falling SCK, LAST at tick 19. Then the brackets
"sync" and "16 ticks = 1.0 µs".]

> The pending request starts the engine. Busy goes high, and the byte is copied into
> the transmit register, bit 7 first on MOSI.

> SCK is a flip-flop that simply flips on every tick while the engine is busy.
> Sixteen ticks give eight pulses at 8 MHz.

> Each time SCK rises, the SD card reads MOSI, and the CPLD reads MISO.

> Each time it falls, the transmit register shifts the next bit into place, and a
> three-bit counter counts one more.

> On the eighth fall, the counter says "last". Busy drops, SCK stays low, and the
> finished reply is published. One microsecond, exactly.

### 10. How a bit reaches MOSI  · *10-mosi-macrocell*
[MC11's three product terms: LOAD, SHIFT and HOLD. SHIFT glows. Below, the bit strip of
51h.]

> Let's zoom in on one cell: MC11, whose flip-flop drives the MOSI pin.

> It has three choices. Load bit 7 of the CPU's byte. Shift in the bit from its
> neighbour. Or keep what it has.

> On every tick of the oscillator it takes one of the three, so MOSI changes only when
> SCK falls.

> Behind the last bit come ones, just like Classic's 165 with its serial input tied
> high. That is why a clock-only request sends FFh.

### 11. A shift register spread over all four blocks  · *11-tx-path*
[The floorplan, dimmed. The eight transmit stages light up, numbered 1..8 and joined by
a purple path: B, B, B, D, D, C, A, A.]

> On paper it is one eight-bit shift register. On the chip, the fitter scattered its
> stages wherever a cell was free, across all four blocks.

> In a CPLD that does not matter. Every signal passes through the same global bus with
> the same delay, so distance on the chip costs nothing.

### 12. The reply waits in the pins themselves  · *12-rx-path*
[Receive cells 0..7 light up in block A. Then the result cells light up in the DB pins
of blocks B, C and D.]

> The reply takes the mirror path. MISO enters at pin 12, and the bits shift through
> eight cells in block A.

> On the eighth falling clock, all eight are copied at once into a second register,
> and the fitter put that register in the cells that drive the data bus.

> So when the CPU reads 330h, nothing needs to move. The reply is already sitting in
> the pins. The read only switches the pins on.

*(Later, with FFh going out: the same scene shows EBh arriving, as in the Classic film,
scenes 12–13.)*

---

## Act 6 — The promise

### 13. The 1.5 µs rule  · *13-timing-contract*
[A time ruler. CPU lane: OUT, IN settle, IN settle, IN → reply. CPLD lane: sync, then
eight pulses. The coral arrow "≥ 1.5 µs".]

> There is one thing Forge does not have: a busy flag. The CPU is never made to wait,
> and nothing tells it when a byte is done.

> Instead there is a promise. Leave at least 1.5 microseconds after each request,
> before the next request or before reading the reply.

> A byte takes about 1.2 microseconds, so the rule leaves a margin. A request that
> arrives too early is simply ignored.

> The driver keeps the promise with settle reads, which are real bus cycles. On an
> original PC, each one takes about a microsecond.

*(Keep this honest: the logic README states that the settle reads have not been
measured on every ISA machine. Do not claim the margin holds on fast PCs.)*

---

## Act 7 — Recap

### 14. One write, from bus to card and back  · *14-recap*
[Six steps in a row, then the stat line.]

> Capture on the CPU's release. Synchronise into the card's clock. Load, exchange
> eight bits, publish the reply in the pins, and read it back.

> 52 cells, 48 flip-flops, two clock worlds, and one chip where Classic needed eleven.

> Same ports, same driver: logic described in equations, not wires.

---

## Changes from the first drafts

- **Board still.** The draft said "Inside the CPLD: port decoding, registers, clock
  pulses". The new still names the eleven Classic chips the CPLD replaces, and
  separates what stays outside (688, LVC125, oscillator, regulator).
- **Cutaway.** The draft used placeholder numbers and lit only MC11/12/16. The new
  floorplan shows all 64 cells as fitted, with each cell's signal, pin, and clock
  source (16 MHz, /IOW, /IOR or combinational). It is coloured by job, and block A is
  shown as 16/16 full.
- **Macrocell 11.** The draft's three paths were right. The new still uses the fitted
  equation. The LOAD term includes `!busy & pending & load_tx`, and SHIFT is
  `busy & sck & tx6`, which is a falling-SCK step.
- **New topics.** These were missing from the drafts entirely: the two clock domains,
  capturing on the strobe's release, the toggle handshake, the engine timing (taken
  from the model), the transmit register scattered over the chip, the result held in
  the DB pins, and the 1.5 µs rule.
