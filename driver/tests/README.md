# Consolidated test infrastructure

Run `python3 driver/validate.py` to run host tests, coverage and mutations,
build OTTERSD.EXE and HWRT.EXE together, and package a candidate release.
Use `--full --dosbox PATH --boot-image DOS5 --boot-image DOS622` for actual DOS
read-only/CLI/EXEC/swap, write fault profiles, tester guards and final-image
stress/memory/reboot checks. All images are private copies. Physical testing
follows [the manual](../docs/MANUAL.md); the source tree is standalone from src.

`python3 driver/tests/feedback.py --dosbox PATH --boot-image DOS622 --driver
OTTERSD.EXE --tester HWRT.EXE` boots real DOS and captures the active text page
after loading, mounting, unmounting and unloading. It checks console percentage
completion, file/NUL redirection, version reporting, committed file contents
and an independent filesystem check. The host tests also cover failure-line
cleanup, silent ordinary callbacks, update throttling and counter wrap.

- `kit_fixture.py`: one shared FAT32 image builder used by host/native/release
  tests; preserves known patterns, backup BPB and FSInfo. `fixture.py` supplies
  the basic fragmented read fixture. No old utility builder is imported.
- `emulation/`: shared card model and DOSBox/86Box adapters. Required for
  protocol/fault coverage; these are test tools, not resident code.
- `reference/`: historical CRC diagnostics and FAT routines compiled as host
  libraries to preserve independent regression/fault checks. Also contains the
  old read transport exercised by the native SDPROBE. These files have no
  standalone installer/build/package workflow and no released executables.
- `test_*.py`, `*_mutations.py`: production/reflection safety and mutation gates.
- `hardware.py`: native harness for the one public HWRT tester, including guards
  and a private emulator swap-input wrapper absent from the real executable.
  After reboot mtools checks every path and byte of the HWRT source, copy
  and moved tree. On the packaged small image, a separate boot changes
  one byte in a disposable copy of DST/N01.DAT and requires /VERIFY to
  reject it without writing the card.
- `integration.py`, `rw_integration.py`: internal DOS API/CLI/transport probes
  against the CURRENT OTTERSD executable. CLIPROBE uses a large inherited DOS
  environment and checks exit status, vector restoration and allocation cleanup.

`python3 driver/tests/run.py --coverage /tmp/coverage --mutations` runs host
checks alone. Its optional `--build` builds the canonical driver/tester pair.
PORTBODY.H is shared with the far installer; exhaustive tests cover its actual
parser. Coverage floors and behavioral mutation counts remain enforced.

Independent mtools comparisons and fsck.fat -n check images after DOS operations.
BIOS-tick timings describe emulation only; electrical/card and physical 8088
qualification require hardware. DOS boot images and compilers are supplied
separately and are not included in the release archive.

### Reproducible reliability checks

The host suite replays 80 seeded operations per filesystem on the real DOS
callback code and a temporary host directory. Every 64 operations and at
the end, it checks the live listings, unmounts, compares all paths and
file contents via mtools, then remounts. The full qualification runs three
1,500-step seeds on each filesystem and two longer transfer tests. Replay
an individual run from the project root with

```sh
python3 driver/tests/test_random_workflows.py --seed 0x5EED --steps 1500
python3 driver/tests/stress_transfers.py --cycles 80 --pairs 160 --seed 731905
python3 driver/tests/stress_transfers.py --cycles 80 --pairs 160 --seed 618604 --noverify
```

Each transfer cycle injects a transient write rejection, then rotates through
clean remounts, read CRC failures, persistent write rejections and simulated
card removal. Overwrites use a preallocated fragmented file. After each
remount mtools verifies the contents. Each run also checks filesystem integrity.
These interruptions exercise in-place transfers. They do not establish atomic
allocation or power-loss safety on real media.

### Saved searches

The FAT16 and FAT32 callback suites share `search_workflows.py`. They check
each returned name, the final DOS status, interleaved file reads, copies of
the DOS search record, unfinished wildcard searches and directory changes.
The fixtures span 15–17, 31–33, 63–65 and 511–513 files. Fault cases include
a full destination, removal during a cached listing and a FAT read failure
while restoring a position. The FAT16 suite also fills the fixed root.
The tests resume 256 independent directory searches in a different order,
check a parent after 31, 32, 33, 64 and 256 abandoned lookups, and interleave
copies, moves and deletes without remounting. A sparse FAT32 fixture verifies
the first two hits past ordinal 65,535.

`xcopy.py` runs genuine DOS XCOPY between a private BIOS hard disk and
a modeled SD card. Full validation covers FAT32 with 1 or 8 sectors per
cluster and FAT16 with 32, using verified writes, `/NOVERIFY` and `/RO`.
The copy includes a 400 KiB file and a tree with 10 boundary-sized files,
54 nested files and an empty directory. `XCOPYT.C` compares saved searches
on the hard disk and SD and records BIOS ticks and driver counters.
A hard-disk-only control captures DOS 5's empty-directory exit status.
Independent mtools checks compare all tree paths and file contents on SD,
on the return trip and after rebooting read-only. Additional checks cover
metadata, write refusal, unchanged read-only media and filesystem integrity.
`test_xcopy.py` checks the verifier against omissions, extras and changed
bytes without a DOS installation.
Licensed XCOPY/EXPAND are supplied on the external DOS media.

### Search state across DOS programs

A sparse FAT32 image with 128-sector clusters exercises a position beyond
slot 65,535 and eight unmount/mount pairs. A second case displaces a large
directory search and removes an unrelated small directory before resuming.

A separate boot makes the second directory sector of `SRC/BATCH` unreadable.
XCOPY must return a failure with an empty destination, the driver must record
the read fault and the card must remain byte-identical. Host tests also inject
a read fault after the initial wildcard check.

The healthy copy run calls `XCOPYT WARM` to leave 32 distinct directory
searches unfinished and exits that process. A separate `XCOPYT CHECK` must
find all 54 files on both the BIOS drive and Slot-otter before DOS returns
error 18. MS-DOS 5 can translate a redirector error into this same end
marker, so checking just the final status misses silent partial copies.

The FAT16 and FAT32 host tests replay a cross-drive move with 16 nested
directories and 241 leaves. After 257 removals the parent must still return
`TAIL.DAT`. Separate tests restore 256 same-depth searches and check that
a displaced search beyond the removal history reports an explicit error.

To include a real file manager, supply an external Nightwatch executable.
The test queues Down, F5, Enter and F10 in the BIOS keyboard buffer and
compares all paths and bytes of three separate copies without remounting.
Each copy contains 54 files following two subdirectories in disk order,
with three more files inside the subtrees.

```sh
python3 driver/tests/xcopy.py --dosbox /path/to/model-dosbox \
  --boot-image /path/to/Disk01.img --expand-media /path/to/Disk03.img \
  --driver driver/build/OTTERSD.EXE --nightwatch /path/to/NW.EXE \
  --spc 32 --mode verified
```

Use `--spc 1` for FAT32 or `--spc 32` for FAT16. Repeat with `--mode readonly`
to test the copy from a write-protected mount. All changes to the disks
are confined to temporary images.


`fast_native.py` is a private emulation-only probe of FASTIO.ASM, using genuine
DOS, a licensed Turbo C/TASM toolchain and the OTTER_MODEL_TEST adapter. It
checks independent CRC vectors, ABI/segments/DF/IF and odd copy guards, then
writes/restores a reserved scratch sector of its private image with three-access
burst settling. CRC/transport now use the restored production C code.
--mutations proves broken odd-tail copying and reversed copy direction are
caught. These raw probes are not included in KIT or intended for mounted hardware.
`rw_integration.py --profile settle` checks the same delay in the resident DOS
API flow. Model ports 335/336 are test instrumentation, absent on the ISA card.
`performance.py --label LABEL` counts real command traffic at SPC1/8 with exact
contents and fsck; host elapsed seconds do not measure assembly or DOS throughput.
Native XCOPY additionally reads under the writable mount before unmount/reboot.

Initialization failure modes in hardware.py inject a missing CMD0 response or
rejected CMD10 or a corrupt CID packet CRC. validate.py runs all three with
write readback enabled and disabled;
installation, /STATUS, failed /MOUNT and offline HWRT /INFO must preserve the
same SD evidence and leave the entire card image unchanged. A count-based
settling model cannot reproduce every elapsed-time regression on ISA hardware.


FAT16 regressions are in test_fat16.py and test_fat16_redirector.py; the fixture
builder fat16_fixture.py produces fixed-root FAT16 without importing Navigator.
The host runner merges both formats' production-code coverage while keeping
library outputs separate, so repeated compilations cannot overwrite loaded
coverage notes. test_large_image.py independently checks the 500 MiB FAT16
geometry and all original read patterns. After full main-kit qualification,
large_kits.py builds/qualifies both 500 MiB kits under the supplied real DOS
kernels; see docs/FAT16_IMAGE.md for the reproducible command.

Public release safety is exercised by test_release.py: exact floppy allowlists,
empty FAT16/FAT32 images, mirrors, backups/FSInfo, geometry, ZIP integrity and
version/tag consistency. release_integration.py boots real DOS with the public
floppy binary and an empty public SD image, creates/copies a file, unloads,
then verifies persistence on a fresh read-only boot. Public image tests need
no authorization marker or hardware tester. These probes are developer-only.
