# Handleidingen: Slot-otter Classic en Slot-otter Forge

Dutch user manuals for the two supported Slot-otter boards with the OTTERSD
driver, written in LaTeX. They use the same A4 two-column layout, pictograms and
monochrome line drawings as the manual of the
[P2000T SD-card cartridge](https://github.com/ifilot/p2000t-sdcard).

## Building the PDFs

You need TeX Live with LuaLaTeX and `latexmk`. The Noto Sans fonts ship with
TeX Live.

```sh
make            # or: latexmk
```

This writes `build/handleiding-classic.pdf` and `build/handleiding-forge.pdf`.
The `build/` folder is not tracked by git.

## Layout

| Path | Contents |
| --- | --- |
| `handleiding-classic.tex`, `handleiding-forge.tex` | Main documents: select the board (`\ifforge`, `\bord`, `\uitvoering`) |
| `hoofdstukken/hoofddocument.tex` | Shared part; `\versie` is the manual version, `\stuurversie` the OTTERSD version it describes |
| `hoofdstukken/` | One file per chapter, shared by both manuals; `\ifforge` marks what holds for one board only |
| `stijl/handleiding.sty` | House style: page layout, headings, warning boxes, pictograms, DIP switch, quick-start panels, callouts |
| `img/renders/` | Blender line drawings and their callout anchors (`*-anchors.tex`), generated |
| `img/scherm-*.png` | DOS screens, generated; `scherm-nightwatch*.png` are captures from DOSBox |
| `render/` | Scripts that produce `img/` |

Both manuals are meant to be 8 A4 pages. `\letter` in
`hoofdstukken/hoofddocument.tex` sets the size of the running text (8.5 pt); the
cover and the quick start keep their own sizes. After adding text, check the page
count.

## Regenerating the drawings

```sh
make tekeningen                                     # all drawings, about 2 minutes
python3 render/render.py classic --view dip vast    # some views of one board
```

`render/render.py` needs Blender 4.5 or later and Pillow; set `BLENDER` to choose
the executable. It reads the saved card scenes
`pcb/release/render/slot-otter-discrete.blend` and
`pcb/cpld/render/slot-otter-cpld-rev1.blend` without changing them, and
`render/scene.py` turns them into line art with Freestyle. The board outline, the
ISA fingers and the DIP switch are drawn from the KiCad files. The props
are built in `render/props.py`. The micro-SD card follows the case dimensions in
card makers' data sheets, and the bracket screw is a 6-32 UNC x 1/4 inch PC case
screw. The laptop and the computer, a stylised PC/XT, are not scale models.

Each view gives a greyscale PNG at 20 px/mm of its printed width and a file with
TikZ coordinates of the parts. The callout text is set in LaTeX, so a re-render
does not move a label away from its part.

The DIP switch is drawn with ON away from the ISA fingers. The manual tells the
reader to follow the ON marking on the switch itself.

## Updating for a new driver version

Change `\stuurversie` and check the quoted messages (`\scherm{...}`) in
`hoofdstukken/09-problemen.tex` against `driver/INSTALL.C`, the options in
`hoofdstukken/07-gebruik.tex`, and the memory size in `render/schermen.py` and
`hoofdstukken/10-technisch.tex`. Then run `make schermen`. The screens are
illustrations made by `tools/render_driver_screenshots.py`, not captures.

For a new version of [Nightwatch](https://github.com/ifilot/nightwatch), change
`\nwversie`, check `hoofdstukken/08-nightwatch.tex` and capture its screens again:

```sh
python3 render/nightwatch.py /path/to/NW.EXE
```

This runs the released program in DOSBox (see the top of the script for what it
needs). S: is an example folder there, not a Slot-otter.

Documentation is licensed under CC-BY-SA-4.0 and the scripts under
GPL-3.0-or-later; see the [licensing statement](../LICENSE.md).
