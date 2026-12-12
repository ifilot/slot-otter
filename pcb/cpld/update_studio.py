# SPDX-License-Identifier: GPL-3.0-or-later
"""Refresh the photographic studio in a saved Forge or Classic Blender scene.

blender --background card.blend --python-exit-code 1 --python pcb/cpld/update_studio.py
Replaces the lights, world, shadow catcher and hero camera, and refreshes
the surface finishes and the gold. The loaded scene is saved in place.
"""
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_blender import apply_studio


if __name__ == '__main__':
    if not bpy.data.filepath:
        raise RuntimeError('Open a saved card scene before running this helper')
    apply_studio(bpy.context.scene)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath, compress=True)
