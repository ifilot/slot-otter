# Release history

## 1.3.0 - Unreleased

- Extend HWRT /TEST with 256 active searches, a recursive copy after
  abandoned searches and a move through 257 directory removals. /VERIFY
  and /SWAP check the saved trees. Start with a fresh hardware test image.
- Keep the full search generation beyond 65,536 directory slots. A saved
  search on FAT32 with 128-sector clusters could reappear after just eight
  unmount/mount pairs. Displaced large searches survive unrelated short
  directory removals.
- Preserve the first slot of a FAT16 root listing when the search generation
  rolls over. It previously looked like a completed exact-name lookup.
- Restore quoted whole switches in the DOS installer and reject incomplete
  or joined quoted switches. Parse the entire 127-byte EXEC command tail.
- Add repeatable FAT16/FAT32 comparisons against a host directory and
  interrupted-transfer tests to full qualification.
- Check directory readability before returning the first wildcard result.
  This prevents DOS 5 XCOPY from reporting a successful partial copy when
  a later directory sector is unreadable from the start.
- Preserve ancestor search positions during recursive moves and deletes.
  A deep subtree with more than 256 removals could cause the caller to
  skip files that followed it in the parent directory.
- Fix incomplete FAT16 and FAT32 copies (ifilot/nightwatch#7).
  Each DOS wildcard search record
  now holds the directory and position. Exact lookups and abandoned searches
  in other directories can no longer displace a listing.
- Resume saved positions across FAT links and check directory removal history
  before reusing a saved cluster. Reject stale records on remount.
- Add a DOS hard-disk control and a separate process that leaves 32 searches
  unfinished before a copy. Check complete XCOPY trees in both directions
  and after reboot. Optionally test repeated 57-file copies with Nightwatch.

## 1.2.0

- Speed up SD transfers: 512-byte payloads use an inline transfer loop with
  the port in a register and three settling reads per byte, and CRC16 uses
  split byte tables without shifts. SPI commands are unchanged. A first
  physical run on a 20 MHz 80286 wrote FAT16 at about 24 KiB/s and read at
  about 60 KiB/s.
- Reduce the resident allocation from 44,016 to 40,208 bytes: shared
  filesystem and redirector code paths, installer-only command-line and
  interrupt handling, a smaller command CRC table and callee-popped calls
  for internal helpers. Capacities and caches are unchanged.
- Add `/RECOVER` (installation with `/RW`, or `OTTERSD /MOUNT /RECOVER`) to
  accept a card switched off without `/UNMOUNT`. It requires a clear FAT
  I/O-error flag and a complete match of all FAT copies, then marks the volume
  clean. It does not check for lost clusters or interrupted files.
- Make build error detection independent of ripgrep.
- Increment OTTERSD/HWRT to 1.2.0.
- Slot-otter Classic hardware revision 3: fit a 74HCT595 (U7) and a 74HCT04
  (U12) instead of the 74HC parts. Both receive MISO from the 3.3 V-powered
  74LVC125, whose 3.3 V high level is below the 74HC input threshold at 5 V
  (it worked by margin); HCT inputs guarantee a high level from 2.0 V. The parts
  are pin-compatible, so copper and footprints are unchanged; the BOM, the
  value silkscreen, the "rev3" marking, the schematic PDF/SVG, the renders and
  the web model are updated.
- Give the Classic schematic and PCB consistent title blocks (title, rev3,
  date, project URL, licence and OSHWA UID) and a project drawing sheet,
  `pcb/release/slot-otter-classic.kicad_wks`, with the Slot-otter logo in the
  title block. `tools/make_drawing_sheet.py` regenerates it from KiCad's default
  sheet.
- Show the Slot-otter Forge bracket in anthracite grey (RAL 7016) in the
  Blender scene, the README renders and the interactive 3D viewer.
- Add `bracket/bracket-release-card.scad`, a parametric OpenSCAD model of the
  release-card bracket with an optional thumb socket around the SD window,
  and its STL export in print orientation.
- Add the Slot-otter Classic explainer movie (`movie/`): a narrated ten-minute
  walk-through that follows one byte from the ISA bus to the SD card and back,
  rendered frame by frame from the KiCad design and the Blender scene.
  `movie/render.py publish` builds the 4K YouTube cut, 1080p cuts with burned-in
  subtitles, SRT/VTT subtitles, YouTube chapters and a teaser.

## 1.1.5

- Report the specific writable-mount rejection and preserve its filesystem
  diagnostic for `/MOUNT` and `/STATUS`, including dirty/error flags and FSInfo.
- Revise the Slot-otter Forge layout: pour GND on both copper layers, stitch
  them with vias and route +5 V as traces. Regenerate the fabrication outputs.
- Add the OSHWA certification mark (UID NL000046) to the Forge silkscreen and
  the README, with the Open Source Licenses facts label.
- Ignore KiCad local history folders and increment OTTERSD/HWRT to 1.1.5.

## 1.1.3

- Fix DOS set-attributes requests on FAT16 and FAT32 directories when the
  caller omits the directory bit (issue #8). Preserve the entry type while
  updating read-only, hidden, system and archive flags.
- Add regression coverage for both formats and increment OTTERSD/HWRT to 1.1.3.

## 1.1.2

This release introduces CPLD revision 1.0 and versions the Slot-otter hardware
and DOS software together. OTTERSD and HWRT identify themselves as 1.1.2;
file-access behavior remains unchanged from 1.0.0, with optional foreground
feedback controls added to the private driver protocol.
Hardware revision numbers remain independent of the project release version.

- Show the driver version and operation messages during loading and controls,
  with throttled FAT-comparison progress on the console and plain redirected logs.
- Name the boards Slot-otter Classic and Slot-otter Forge; show both supported,
  functionally equivalent boards and DOS usage examples in the README.
- Add the ATF1504AS-based PCB, matching CPLD logic, programming instructions
  and functional simulation vectors.
- Publish the schematic, fabrication ZIP, bill of materials, assembly data,
  manufacturing reports and tools to regenerate the hardware outputs.
- Update the component libraries, board artwork and product images, with
  editable component models and Blender render sources.
- Document project licensing and preserve third-party tool terms.
- Expand the hardware and driver documentation; retain the discrete-logic
  and prototype board sources for existing cards.
- Keep the fabrication ZIP synchronized with the generated Gerbers and drills.

The CPLD programming image requires the matching revision 1.0 PCB. Consult
the [hardware documentation](pcb/cpld/README.md) and
[CPLD timing and bring-up guidance](pcb/cpld/logic/README.txt) before use.
Functional simulation does not replace timing validation on the target PC.

## 1.0.0

First stable OTTERSD release, with FAT16/FAT32 support, read-only and verified
read/write access, installation floppies and empty SD-card images.
