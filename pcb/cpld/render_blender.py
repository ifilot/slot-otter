# SPDX-License-Identifier: GPL-3.0-or-later
"""Render KiCad's populated VRML export in Blender 4 with studio lighting.

Run with Blender, not regular Python. Geometry and markings come from KiCad.
The bracket is aligned to the PCB mounting holes without changing its mesh.
Lighting, camera, background and surface shading are set up here.
"""
import argparse
import math
import os
import re
from pathlib import Path
import sys
import bpy
import bmesh
import json
from mathutils import Matrix, Vector


def look_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def bounds(objects):
    points = [o.matrix_world @ Vector(p) for o in objects for p in o.bound_box]
    return (Vector(tuple(min(p[i] for p in points) for i in range(3))),
            Vector(tuple(max(p[i] for p in points) for i in range(3))))


def style_plcc_socket():
    """Give the large socket molding a warm brown finish of its own."""
    material = None
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH':
            continue
        low, high = bounds([obj])
        for slot in obj.material_slots:
            if (slot.material and slot.material.name == 'PCB material (0.055, 0.055, 0.06)'
                    and max(high.x - low.x, high.y - low.y) > .018):
                if material is None:
                    material = slot.material.copy()
                    material.name = 'Brown PLCC44 socket molding'
                    color = (.055, .032, .021, 1)
                    material.diffuse_color = color
                    shader = material.node_tree.nodes.get('Principled BSDF')
                    shader.inputs['Base Color'].default_value = color
                    shader.inputs['Roughness'].default_value = .53
                slot.material = material


def add_socket_camera(scene, assembly):
    """Frame the assembly from outside the bracket, with the socket visible."""
    data = bpy.data.cameras.new('SD socket rear camera')
    camera = bpy.data.objects.new('SD socket rear camera', data)
    scene.collection.objects.link(camera)
    back = Vector((.24, .10, .14)).normalized()
    right = Vector((0, 0, 1)).cross(back).normalized()
    up = back.cross(right).normalized()
    camera.rotation_euler = Matrix((right, up, back)).transposed().to_euler()
    points = [o.matrix_world @ Vector(p) for o in assembly for p in o.bound_box]
    xs, ys = [p.dot(right) for p in points], [p.dot(up) for p in points]
    target = right * ((min(xs)+max(xs))*.5) + up * ((min(ys)+max(ys))*.5)
    camera.location = target + back * .3
    data.type = 'ORTHO'
    aspect = scene.render.resolution_x / scene.render.resolution_y
    data.ortho_scale = max(max(xs)-min(xs), (max(ys)-min(ys))*aspect) * 1.15
    return camera


def add_mounting_screws(bracket, holes):
    """M3 x 14 screws from below, with full threads and rounded Nyloc nuts."""
    material = bpy.data.materials.new('Brushed stainless mounting hardware')
    material.use_nodes = True
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (.57, .60, .64, 1)
    shader.inputs['Metallic'].default_value = .95
    shader.inputs['Roughness'].default_value = .42
    nylon = bpy.data.materials.new('Nylon locking inserts')
    nylon.use_nodes = True
    nylon_shader = nylon.node_tree.nodes.get('Principled BSDF')
    nylon_shader.inputs['Base Color'].default_value = (.75, .72, .60, 1)
    nylon_shader.inputs['Roughness'].default_value = .75
    hardware = []

    def mesh_object(name, vertices, faces, origin, smooth=False):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        welded = bmesh.new()
        welded.from_mesh(mesh)
        bmesh.ops.remove_doubles(welded, verts=list(welded.verts), dist=1e-9)
        bmesh.ops.recalc_face_normals(welded, faces=list(welded.faces))
        welded.to_mesh(mesh)
        welded.free()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = origin
        mesh.materials.append(material)
        for face in mesh.polygons:
            face.use_smooth = smooth and abs(face.normal.z) < .999
        hardware.append(obj)
        return obj

    def revolved(name, profile, origin):
        vertices, faces = [], []
        sides = 96
        for radius, height in profile:
            for i in range(sides):
                angle = math.tau * i / sides
                vertices.append((radius * math.cos(angle), radius * math.sin(angle), height))
        for ring in range(len(profile)):
            next_ring = (ring + 1) % len(profile)
            for i in range(sides):
                j = (i + 1) % sides
                faces.append((ring*sides+i, ring*sides+j, next_ring*sides+j, next_ring*sides+i))
        return mesh_object(name, vertices, faces, origin, smooth=True)

    def threaded_shank(name, origin, bottom, top):
        # A closed helical surface, rather than a thread drawn in a texture.
        pitch, root, crest = .0005, .00123, .0015
        sides = 48
        rows = math.ceil((top-bottom)/pitch*12)
        vertices, faces = [], []
        for row in range(rows+1):
            z = bottom + (top-bottom)*row/rows
            # Small lead-in and tip chamfers keep the ends from looking cut off.
            fade = min(1, (z-bottom)/.0002, (top-z)/.00035)
            for col in range(sides):
                angle = math.tau*col/sides
                phase = ((z-bottom)/pitch-col/sides) % 1
                tooth = max(0, min(1, (phase-.1)/.35, (.9-phase)/.35))
                radius = root + (crest-root)*tooth*fade
                vertices.append((radius*math.cos(angle), radius*math.sin(angle), z))
        for row in range(rows):
            for col in range(sides):
                next_col = (col+1) % sides
                faces.append((row*sides+col, row*sides+next_col,
                              (row+1)*sides+next_col, (row+1)*sides+col))
        faces.extend([tuple(reversed(range(sides))), tuple(rows*sides+i for i in range(sides))])
        obj = mesh_object(name, vertices, faces, origin, smooth=True)
        obj['thread_pitch_mm'] = .5
        obj['nominal_diameter_mm'] = 3
        return obj

    def hex_nut(name, origin):
        # Nyloc proportions: 5.5 mm across flats, 2.4 mm hex base, 4 mm total.
        sides, apothem, height, bore = 96, .00275, .0024, .00155
        vertices, faces = [], []
        for z, inset in ((0, .00018), (.0002, 0), (height-.0002, 0), (height, .00018)):
            for i in range(sides):
                angle = math.tau*i/sides
                face_angle = (angle+math.pi/6) % (math.pi/3)-math.pi/6
                radius = (apothem-inset)/math.cos(face_angle)
                vertices.append((radius*math.cos(angle), radius*math.sin(angle), z))
        for z in (0, height):
            for i in range(sides):
                angle = math.tau*i/sides
                vertices.append((bore*math.cos(angle), bore*math.sin(angle), z))
        for ring in range(3):
            for i in range(sides):
                j = (i+1) % sides
                faces.append((ring*sides+i, ring*sides+j, (ring+1)*sides+j, (ring+1)*sides+i))
        for i in range(sides):
            j = (i+1) % sides
            faces.extend(((i, 4*sides+i, 4*sides+j, j),
                          (3*sides+i, 3*sides+j, 5*sides+j, 5*sides+i),
                          (4*sides+i, 5*sides+i, 5*sides+j, 4*sides+j)))
        obj = mesh_object(name, vertices, faces, origin)
        obj['across_flats_mm'], obj['height_mm'] = 5.5, 2.4
        obj['overall_height_mm'] = 4
        return obj

    inverse = bracket.matrix_world.inverted()

    def surface(x, y, radius, angle, upward=False):
        origin = Vector((x+radius*math.cos(angle), y+radius*math.sin(angle), -.03 if upward else .03))
        direction = (inverse.to_3x3() @ Vector((0, 0, 1 if upward else -1))).normalized()
        hit, point, normal, index = bracket.ray_cast(inverse @ origin, direction)
        return (bracket.matrix_world @ point).z if hit else None

    for number, (x, y) in enumerate(holes, 1):
        # The lowest upper hit is the ear, excluding the taller bracket wall.
        upper = [surface(x, y, .0036, i*math.tau/16) for i in range(16)]
        upper = [z for z in upper if z is not None]
        if not upper:
            raise RuntimeError('Cannot locate bracket ear for mounting nut')
        nut_bottom = min(upper)+.00001
        # Fit the upward-facing 90-degree head cone beneath the existing
        # underside seat. PCB and bracket meshes remain untouched.
        head_radius, head_rim, head_height = .003, .0002, .0017
        limits = []
        for radius in (.0017, .0019, .0021, .0023, .0025, .0027, .0029):
            for i in range(16):
                lower = surface(x, y, radius, i*math.tau/16, upward=True)
                if lower is not None:
                    limits.append(lower-head_rim-(head_radius-radius))
        if not limits:
            raise RuntimeError('Cannot locate underside screw seat')
        head_bottom = min(limits)-.00001
        head = revolved(f'H{number} M3 countersunk flat-head Phillips screw',
                        [(0, 0), (head_radius, 0), (head_radius, head_rim),
                         (.0015, head_height), (0, head_height)], (x, y, head_bottom))
        head['head_side'] = 'PCB bottom / solder side'
        head['overall_length_mm'] = 14
        # The drive opens on the bottom face, away from the PCB.
        for angle in (math.radians(15+number*17), math.radians(105+number*17)):
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, head_bottom+.00025))
            cutter = bpy.context.object
            cutter.dimensions = (.0035, .00065, .0012)
            cutter.rotation_euler.z = angle
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            modifier = head.modifiers.new('Underside Phillips drive recess', 'BOOLEAN')
            modifier.operation, modifier.object = 'DIFFERENCE', cutter
            bpy.context.view_layer.objects.active = head
            bpy.ops.object.modifier_apply(modifier=modifier.name)
            bpy.data.objects.remove(cutter, do_unlink=True)
        bevel = head.modifiers.new('Soft machined edges', 'BEVEL')
        bevel.width, bevel.segments = .000035, 2
        shank = threaded_shank(f'H{number} M3 threaded screw shank', (x, y, 0),
                               head_bottom+head_height-.0001, head_bottom+.014)
        nut = hex_nut(f'H{number} M3 top hex nut', (x, y, nut_bottom))
        nut['nut_side'] = 'PCB top / component side'
        # Rounded metal collar surrounding a distinct, recessed nylon ring.
        revolved(f'H{number} M3 rounded Nyloc collar',
                 [(.00155, .0022), (.00265, .0022), (.00265, .0025),
                  (.00263, .0028), (.00255, .00315), (.0024, .0035),
                  (.0022, .00378), (.00195, .00395), (.00172, .004),
                  (.00172, .00365), (.00155, .00365)], (x, y, nut_bottom))
        insert = revolved(f'H{number} M3 nylon locking insert',
                          [(.00148, .0033), (.00174, .0033), (.00174, .0038),
                           (.0017, .00394), (.00148, .00394)], (x, y, nut_bottom))
        insert.data.materials[0] = nylon
        if head_bottom+.014 < nut_bottom+.004+.0005:
            raise RuntimeError('Screw must pass through the entire mounting stack and nut')
        print('M3 mounting stack (mm):', number, 'head', head_bottom*1000,
              'nut', nut_bottom*1000, 'threaded tip', (head_bottom+.014)*1000)
    return hardware


def add_bracket(meshes, pcb, stl):
    """Align the older bracket's original mounting slots with H1/H2.

    STL millimetres: hole centres (Y=-7.22, Z=36.2/-28.3), PCB slot
    X=-7.15..-5.45 (centre -6.30). No bracket geometry is deformed.
    """
    text = pcb.read_text()
    holes = []
    for block in re.split(r'\n\t\(footprint ', text)[1:]:
        if re.search(r'\(property "Reference" "H[12]"', block):
            x, y = re.search(r'\(at ([\d.-]+) ([\d.-]+)', block).groups()
            holes.append((float(x), float(y)))
    if len(holes) != 2:
        raise RuntimeError('Expected H1 and H2 bracket mounting holes')
    edges = [block for block in re.findall(r'\n\t\(gr_(?:line|arc)\n.*?\n\t\)', text, re.S)
             if '(layer "Edge.Cuts")' in block]
    edge_points = [tuple(map(float, p)) for block in edges
                   for p in re.findall(r'\((?:start|end|mid) ([\d.-]+) ([\d.-]+)\)', block)]
    board_left = min(p[0] for p in edge_points)
    board_top = min(p[1] for p in edge_points)
    # Front/back solder-mask meshes share the PCB outline's X/Y frame.
    bodies = [o for o in meshes if any(slot.material and
              all(abs(c - expected) < 0.001 for c, expected in
                  zip(slot.material.diffuse_color[:3], (0.07843137, 0.2, 0.14117647)))
              for slot in o.material_slots)]
    if not bodies:
        raise RuntimeError('Cannot locate the KiCad board body for bracket alignment')
    body_low, body_high = bounds(bodies)
    print('Board mask bounds:', body_low[:], body_high[:])
    x_offset = body_low.x - board_left * 0.001
    y_offset = body_high.y + board_top * 0.001
    target = Vector((sum(h[0] for h in holes) * 0.0005 + x_offset,
                     -sum(h[1] for h in holes) * 0.0005 + y_offset, 0))
    bpy.ops.preferences.addon_enable(module='io_mesh_stl')
    bpy.ops.import_mesh.stl(filepath=str(stl.resolve()))
    bracket = bpy.context.object
    bracket.name = 'Release card bracket'
    # Local X -> board Z, Y -> board X, Z -> board Y; STL mm -> metres.
    bracket.matrix_world = Matrix(((0, .001, 0, target.x + .00722),
                                   (0, 0, .001, target.y - .00395),
                                   (.001, 0, 0, .00630), (0, 0, 0, 1)))
    material = bpy.data.materials.new('Anthracite printed bracket')
    material.use_nodes = True
    shader = material.node_tree.nodes.get('Principled BSDF')
    anthracite = (.022, .031, .033, 1)       # RAL 7016 anthracite grey (#293133), linear
    material.diffuse_color = anthracite
    shader.inputs['Base Color'].default_value = anthracite
    shader.inputs['Roughness'].default_value = .6
    bracket.data.materials.clear()
    bracket.data.materials.append(material)
    # Report alignment error rather than silently scaling the mesh to fit.
    spacing = abs(holes[0][1] - holes[1][1])
    print('Bracket/PCB mounting pitch difference (mm):', abs(spacing - 64.5))
    bpy.context.view_layer.update()
    screw_centres = [(x*.001+x_offset,-y*.001+y_offset) for x,y in holes]
    return bracket, add_mounting_screws(bracket, screw_centres)


def copper_material(mat, directory, layer, low, high, center):
    """Shade the complete native copper plot through the existing mask mesh.

    The packed texture includes filled zones, clearances, thermal spokes,
    pads, vias and routing. Pad openings remain defined by the VRML mask.
    """
    frame = json.loads((directory / 'frame.json').read_text())
    width, height = high.x-low.x, high.y-low.y
    if abs(width-frame['width_mm']*.001) > .000001 or abs(height-frame['height_mm']*.001) > .000001:
        raise RuntimeError('Copper texture frame does not match the VRML board dimensions')
    image = bpy.data.images.load(str((directory / (layer.replace('.','_')+'.png')).resolve()), check_existing=False)
    image.name = 'Complete covered copper '+layer
    image.colorspace_settings.name = 'Non-Color'
    image.pack()
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    geometry = nodes.new('ShaderNodeNewGeometry')
    offset = nodes.new('ShaderNodeVectorMath'); offset.operation = 'SUBTRACT'
    offset.inputs[1].default_value = (low.x-center.x,low.y-center.y,0)
    scale = nodes.new('ShaderNodeVectorMath'); scale.operation = 'DIVIDE'
    scale.inputs[1].default_value = (width,height,1)
    texture = nodes.new('ShaderNodeTexImage'); texture.image = image
    texture.extension = 'CLIP'
    mix = nodes.new('ShaderNodeMixRGB')
    mix.inputs[1].default_value = (.012,.045,.018,1)
    mix.inputs[2].default_value = (.025,.105,.046,1)
    shader = nodes.get('Principled BSDF')
    links.new(geometry.outputs['Position'],offset.inputs[0])
    links.new(offset.outputs[0],scale.inputs[0])
    links.new(scale.outputs[0],texture.inputs['Vector'])
    links.new(texture.outputs['Color'],mix.inputs[0])
    links.new(mix.outputs[0],shader.inputs['Base Color'])
    # A slight height/roughness change shows mask conforming to copper.
    # Keep it as shading: the board and its copper geometry remain untouched.
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = .25
    bump.inputs['Distance'].default_value = .000025
    links.new(texture.outputs['Color'],bump.inputs['Height'])
    bevel = next(n for n in nodes if n.type == 'BEVEL')
    links.new(bevel.outputs['Normal'],bump.inputs['Normal'])
    links.new(bump.outputs['Normal'],shader.inputs['Normal'])
    roughness = nodes.new('ShaderNodeMapRange')
    roughness.inputs['To Min'].default_value = .44
    roughness.inputs['To Max'].default_value = .32
    links.new(texture.outputs['Color'],roughness.inputs['Value'])
    links.new(roughness.outputs['Result'],shader.inputs['Roughness'])
    print('Packed complete copper plot:',layer,image.size[:])


# Gold pads and edge fingers. AgX pales gold, so the base color is more
# saturated than measured gold. The pads light themselves from a studio of
# their own, looked up along the reflected ray: a dim room and a softbox
# overhead, as (azimuth from, to, elevation from, to, soft edge, brightness)
# in degrees. A narrow strip where the hero camera's view mirrors off the
# board puts a glint across part of the edge fingers in that view. The
# scene's lights leave the gold out, so no near-white highlight washes a row
# of fingers out.
HERO_AZIMUTH, HERO_ELEVATION = math.radians(-32), math.radians(38)
HERO_GLINT = math.degrees(math.atan2(math.cos(HERO_AZIMUTH), -math.sin(HERO_AZIMUTH)))
GOLD = (.95, .60, .16)
GOLD_GLOW = (.85, .50, .10)
GOLD_ROOM = .25
GOLD_SOFTBOXES = [(-360, 360, 62, 120, 10, 1.25),
                  (HERO_GLINT - 7, HERO_GLINT - 1, 20, 70, 2.5, 2.4)]
GOLD_COLLECTION = 'ENIG gold pads'
LEGACY_GOLD = (.83, .59, .22)


def is_gold(mat):
    if mat is None or not mat.use_nodes:
        return False
    if mat.get('finish') == 'ENIG gold':
        return True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    return (shader is not None and shader.inputs['Metallic'].default_value >= 1 and
            all(abs(c-g) < .005 for c, g in zip(shader.inputs['Base Color'].default_value, LEGACY_GOLD)))


def plain_gold(mat):
    """Back to plain metallic gold, for other lighting (the web model, the
    installed views): no pad studio, no deposit pattern, the original color."""
    shader = mat.node_tree.nodes.get('Principled BSDF')
    for link in list(mat.node_tree.links):
        if link.to_node == shader and link.to_socket.name in {
                'Base Color', 'Roughness', 'Emission Color', 'Emission Strength'}:
            mat.node_tree.links.remove(link)
    shader.inputs['Base Color'].default_value = (*LEGACY_GOLD, 1)
    shader.inputs['Roughness'].default_value = .24
    shader.inputs['Emission Strength'].default_value = 0


def gold_material(mat):
    """Rebuild a gold material: studio glow and a faint deposited pattern."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    for node in list(nodes):
        if node.type not in {'BSDF_PRINCIPLED', 'OUTPUT_MATERIAL', 'BEVEL'}:
            nodes.remove(node)
    shader = nodes.get('Principled BSDF')
    bevel = next((n for n in nodes if n.type == 'BEVEL'), None)

    def math(op, a, b=None):
        n = nodes.new('ShaderNodeMath')
        n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            elif v is not None:
                links.new(v, n.inputs[i])
        return n.outputs[0]

    def window(value, soft):
        n = nodes.new('ShaderNodeMapRange')
        n.interpolation_type = 'SMOOTHSTEP'
        links.new(value, n.inputs['Value'])
        n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = -soft/2, soft/2
        return n.outputs['Result']

    def noise(scale, detail):
        n = nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        links.new(position, n.inputs['Vector'])
        return n.outputs['Fac']

    def spread(value, low, high):
        # Noise sits around 0.5; .3-.7 covers nearly all of it.
        n = nodes.new('ShaderNodeMapRange')
        links.new(value, n.inputs['Value'])
        n.inputs['From Min'].default_value, n.inputs['From Max'].default_value = .3, .7
        n.inputs['To Min'].default_value, n.inputs['To Max'].default_value = low, high
        return n.outputs['Result']

    # World position, in metres, so neighbouring fingers differ.
    position = nodes.new('ShaderNodeNewGeometry').outputs['Position']
    # Plated gold is not a mirror: a soft mottle of a few millimetres in
    # tone and gloss, a finer speckle, and a grain that roughens the surface.
    deposit = math('ADD', math('MULTIPLY', noise(450, 3), .7), math('MULTIPLY', noise(3200, 2), .3))
    tone = nodes.new('ShaderNodeMix')
    tone.data_type = 'RGBA'
    links.new(spread(deposit, 0, 1), tone.inputs['Factor'])
    tone.inputs['A'].default_value = (*(c*.93 for c in GOLD), 1)
    tone.inputs['B'].default_value = (*(min(1, c*1.05) for c in GOLD), 1)
    links.new(tone.outputs['Result'], shader.inputs['Base Color'])
    shader.inputs['Base Color'].default_value = (*GOLD, 1)
    shader.inputs['Metallic'].default_value = 1
    links.new(spread(deposit, .28, .18), shader.inputs['Roughness'])
    shader.inputs['Roughness'].default_value = .22
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = .06
    bump.inputs['Distance'].default_value = .00001
    links.new(noise(14000, 2), bump.inputs['Height'])
    if bevel:
        links.new(bevel.outputs['Normal'], bump.inputs['Normal'])
    links.new(bump.outputs['Normal'], shader.inputs['Normal'])

    xyz = nodes.new('ShaderNodeSeparateXYZ')
    links.new(nodes.new('ShaderNodeTexCoord').outputs['Reflection'], xyz.inputs[0])
    elevation = math('DEGREES', math('ARCSINE', xyz.outputs['Z']))
    azimuth = math('DEGREES', math('ARCTAN2', xyz.outputs['Y'], xyz.outputs['X']))
    studio = GOLD_ROOM
    for a0, a1, e0, e1, soft, power in GOLD_SOFTBOXES:
        box = power
        for value in (math('SUBTRACT', azimuth, a0), math('SUBTRACT', a1, azimuth),
                      math('SUBTRACT', elevation, e0), math('SUBTRACT', e1, elevation)):
            box = math('MULTIPLY', box, window(value, soft))
        studio = math('ADD', studio, box)
    links.new(math('MULTIPLY', math('MULTIPLY', studio, .35), spread(deposit, .9, 1.1)),
              shader.inputs['Emission Strength'])
    shader.inputs['Emission Color'].default_value = (*GOLD_GLOW, 1)
    mat['finish'] = 'ENIG gold'


def apply_gold_finish(scene):
    """Give every gold material the gold finish and keep the scene's lights
    off the objects that use it. Safe to run again on a finished scene."""
    gold = [m for m in bpy.data.materials if is_gold(m)]
    for mat in gold:
        gold_material(mat)
    pads = bpy.data.collections.get(GOLD_COLLECTION) or bpy.data.collections.new(GOLD_COLLECTION)
    for obj in list(pads.objects):
        pads.objects.unlink(obj)
    for obj in scene.objects:
        if obj.type == 'MESH' and any(s.material in gold for s in obj.material_slots):
            pads.objects.link(obj)
    for light in (o for o in scene.objects if o.type == 'LIGHT'):
        linking = light.light_linking
        if linking.receiver_collection not in (None, pads):
            raise RuntimeError(f'{light.name} already has light linking')
        linking.receiver_collection = pads
        for item in pads.collection_objects:
            item.light_linking.link_state = 'EXCLUDE'
    print('Gold finish:', len(gold), 'materials,', len(pads.objects), 'objects')


# The photographic studio: a key, fill and rim light that cast real shadows,
# Blender's bundled studio HDRI (dim as light, brighter in glossy
# reflections), a softbox seen only in the metal parts, a shadow on the
# ground and a perspective hero camera. Area lights as (name, position,
# watts, size, color).
STUDIO_LIGHTS = [
    ('Key softbox', (-.36, -.26, .58), 8, .35, (1, 1, 1)),
    ('Fill', (.48, -.13, .32), 1.6, .55, (.92, .95, 1)),
    ('Rim', (.45, .42, .15), 2.4, .2, (1, .97, .92)),
]
REFLECTION_SOFTBOX = 'Metal reflection softbox'
METAL_COLLECTION = 'Metal parts'
SHADOW_CATCHER = 'Studio shadow catcher'
HERO_CAMERA = 'Hero camera'
DIP_RED = (.30, .010, .007)  # the switch body; brighter reads as salmon


def studio_world(scene):
    scene.world.use_nodes = True
    tree = scene.world.node_tree
    tree.nodes.clear()
    output = tree.nodes.new('ShaderNodeOutputWorld')
    hdri = tree.nodes.new('ShaderNodeTexEnvironment')
    path = Path(bpy.utils.system_resource('DATAFILES')) / 'studiolights' / 'world' / 'studio.exr'
    hdri.image = bpy.data.images.load(str(path), check_existing=True)
    tree.links.new(tree.nodes.new('ShaderNodeTexCoord').outputs['Generated'], hdri.inputs['Vector'])
    dim, bright = tree.nodes.new('ShaderNodeBackground'), tree.nodes.new('ShaderNodeBackground')
    dim.name, bright.name = 'Background', 'Glossy background'
    dim.inputs['Strength'].default_value, bright.inputs['Strength'].default_value = .25, 1.2
    for node in (dim, bright):
        tree.links.new(hdri.outputs['Color'], node.inputs['Color'])
    glossy = tree.nodes.new('ShaderNodeMixShader')
    tree.links.new(tree.nodes.new('ShaderNodeLightPath').outputs['Is Glossy Ray'], glossy.inputs[0])
    tree.links.new(dim.outputs[0], glossy.inputs[1])
    tree.links.new(bright.outputs[0], glossy.inputs[2])
    tree.links.new(glossy.outputs[0], output.inputs['Surface'])


def studio_light(scene, name, location, energy, size, color):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy, data.size, data.color = energy, size, color
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = location
    look_at(obj, (0, 0, 0))
    return obj


def studio_materials():
    """Surface finishes that read under directional light: a glossier mask,
    matte moulded packages, tinned leads with a faint texture. Returns the
    metal materials that see the reflection softbox."""
    metal = set()
    for mat in bpy.data.materials:
        shader = mat.node_tree.nodes.get('Principled BSDF') if mat.use_nodes else None
        if shader is None or is_gold(mat):
            continue
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        for node in [n for n in nodes if n.label == 'studio']:
            nodes.remove(node)
        bevel = next((n for n in nodes if n.type == 'BEVEL'), None)
        if bevel and not shader.inputs['Normal'].is_linked:
            links.new(bevel.outputs['Normal'], shader.inputs['Normal'])

        def texture(scale, strength, distance=.00002):
            noise = nodes.new('ShaderNodeTexNoise')
            noise.inputs['Scale'].default_value, noise.inputs['Detail'].default_value = scale, 6
            position = nodes.new('ShaderNodeNewGeometry')
            links.new(position.outputs['Position'], noise.inputs['Vector'])
            bump = nodes.new('ShaderNodeBump')
            bump.inputs['Strength'].default_value, bump.inputs['Distance'].default_value = strength, distance
            links.new(noise.outputs['Fac'], bump.inputs['Height'])
            if shader.inputs['Normal'].is_linked:
                links.new(shader.inputs['Normal'].links[0].from_socket, bump.inputs['Normal'])
            links.new(bump.outputs['Normal'], shader.inputs['Normal'])
            for node in (noise, position, bump):
                node.label = 'studio'

        name = mat.name.lower()
        rgb = shader.inputs['Base Color'].default_value[:3]
        metallic = shader.inputs['Metallic'].default_value
        if name.startswith('pcb material (0.0784, 0.2, 0.1412)'):  # solder mask
            shader.inputs['Coat Weight'].default_value = .6
            shader.inputs['Coat Roughness'].default_value = .12
        elif name.startswith('pcb material (0.137, 0.402, 0.727)'):  # DIP switch
            shader.inputs['Base Color'].default_value = (*DIP_RED, 1)
        elif 'bracket' in name:
            texture(1500, .08, .00005)
        elif 'mounting hardware' in name:
            metal.add(mat)
        elif metallic > .85:  # tinned leads, shields, terminals
            shader.inputs['Metallic'].default_value = 1
            shader.inputs['Roughness'].default_value = .2
            texture(4000, .05)
            metal.add(mat)
        elif max(rgb) < .05:  # moulded epoxy packages
            shader.inputs['Roughness'].default_value = .5
            texture(9000, .25)
        elif name == 'pcb material (0.0, 0.0, 0.0)':  # FR4 at the board edge
            texture(6000, .3)
    return metal


def hero_camera(scene, meshes):
    """A 100 mm lens from the front left, fitted to the assembly."""
    from bpy_extras.object_utils import world_to_camera_view
    old = bpy.data.objects.get(HERO_CAMERA)
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    data = bpy.data.cameras.new(HERO_CAMERA)
    camera = bpy.data.objects.new(HERO_CAMERA, data)
    scene.collection.objects.link(camera)
    data.lens, data.clip_start = 100, .001
    data.dof.use_dof, data.dof.aperture_fstop = True, 16
    direction = (Vector((math.sin(HERO_AZIMUTH), -math.cos(HERO_AZIMUTH), 0)) * math.cos(HERO_ELEVATION)
                 + Vector((0, 0, math.sin(HERO_ELEVATION))))
    camera.rotation_euler = (-direction).to_track_quat('-Z', 'Y').to_euler()
    target = Vector((0, 0, .0016))  # the component side of the board
    points = [o.matrix_world @ Vector(p) for o in meshes for p in o.bound_box]
    active, scene.camera = scene.camera, camera
    margin = .05

    def frame():
        bpy.context.view_layer.update()
        view = [world_to_camera_view(scene, camera, p) for p in points]
        return min(v.x for v in view), max(v.x for v in view), min(v.y for v in view), max(v.y for v in view)

    for _ in range(2):
        near, far = .05, 5.0
        for _ in range(24):
            distance = (near + far) / 2
            camera.location = target + direction * distance
            x0, x1, y0, y1 = frame()
            fits = x0 >= margin and x1 <= 1 - margin and y0 >= margin and y1 <= 1 - margin
            near, far = (near, distance) if fits else (distance, far)
        camera.location = target + direction * far
        x0, x1, y0, y1 = frame()
        data.shift_x += (x0 + x1) / 2 - .5
        data.shift_y += ((y0 + y1) / 2 - .5) * scene.render.resolution_y / scene.render.resolution_x
    data.dof.focus_distance = far
    scene.camera = active
    return camera


def apply_studio(scene):
    """Light the saved card like a product photograph. Replaces every light,
    the world, the shadow catcher and the hero camera, and refreshes the
    surface finishes and the gold. Safe to run again on a finished scene."""
    for obj in [o for o in scene.objects if o.type == 'LIGHT' or o.is_shadow_catcher]:
        bpy.data.objects.remove(obj, do_unlink=True)
    meshes = [o for o in scene.objects if o.type == 'MESH']
    studio_world(scene)
    for light in STUDIO_LIGHTS:
        studio_light(scene, *light)
    metal = studio_materials()
    apply_gold_finish(scene)
    # Added after the gold, which keeps the other lights off the pads.
    parts = bpy.data.collections.get(METAL_COLLECTION) or bpy.data.collections.new(METAL_COLLECTION)
    for obj in list(parts.objects):
        parts.objects.unlink(obj)
    for obj in meshes:
        if any(s.material in metal for s in obj.material_slots):
            parts.objects.link(obj)
    softbox = studio_light(scene, REFLECTION_SOFTBOX, (0, -.05, .45), 1.8, .6, (1, 1, 1))
    for flag in ('visible_camera', 'visible_diffuse', 'visible_transmission', 'visible_volume_scatter'):
        setattr(softbox, flag, False)
    softbox.light_linking.receiver_collection = parts
    low, _ = bounds(meshes)
    mesh = bpy.data.meshes.new(SHADOW_CATCHER)
    mesh.from_pydata([(-1.5, -1.5, 0), (1.5, -1.5, 0), (1.5, 1.5, 0), (-1.5, 1.5, 0)], [], [(0, 1, 2, 3)])
    ground = bpy.data.objects.new(SHADOW_CATCHER, mesh)
    scene.collection.objects.link(ground)
    ground.location.z = low.z - .0002  # under the screw heads
    ground.is_shadow_catcher = True
    hero_camera(scene, meshes)
    print('Studio:', len(parts.objects), 'metal parts; ground at', round(ground.location.z * 1000, 2), 'mm')


def card_meshes(scene):
    """The card's meshes, without the studio's shadow catcher."""
    return [o for o in scene.objects if o.type == 'MESH' and not o.is_shadow_catcher]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--scene', type=Path)
    parser.add_argument('--copper', required=True, type=Path, help='Directory generated by render_copper.py')
    parser.add_argument('--pcb', type=Path, default=Path(__file__).with_name('cpld.kicad_pcb'))
    parser.add_argument('--bracket', type=Path, default=Path(__file__).resolve().parents[2] / 'bracket/bracket-release-card.stl')
    parser.add_argument('--no-bracket', action='store_true')
    parser.add_argument('--width', type=int, default=1800)
    parser.add_argument('--samples', type=int, default=96)
    parser.add_argument('--prepare-only', action='store_true', help='Save the scene without rendering')
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from set_dip_switches import set_default_address
    if args.prepare_only and not args.scene:
        parser.error('--prepare-only requires --scene')
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    bpy.ops.preferences.addon_enable(module='io_scene_x3d')
    bpy.ops.import_scene.x3d(filepath=str(args.input.resolve()))
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    # Blender's X3D importer maps the export to X/Z with Y upward. Restore
    # PCB X/Y orientation so lettering reads upright, with the ISA edge below.
    orient = Matrix.Rotation(math.pi, 4, 'Z') @ Matrix.Rotation(math.pi / 2, 4, 'X')
    transforms = {o: orient @ o.matrix_world.copy() for o in meshes}
    # Detach importer transform hierarchies while preserving world geometry.
    for o in meshes:
        o.parent = None
        o.matrix_world = transforms[o]
    bpy.context.view_layer.update()
    mask_meshes = [o for o in meshes if any(slot.material and
                   abs(slot.material.diffuse_color[1]-.2)<.0001 and
                   abs(slot.material.diffuse_color[0]-.07843137)<.0001
                   for slot in o.material_slots)]
    mask_low, mask_high = bounds(mask_meshes)
    bracket, hardware = (None, []) if args.no_bracket else add_bracket(meshes, args.pcb, args.bracket)
    assembly = meshes + ([bracket] if bracket else []) + hardware
    low, high = bounds(assembly)
    center = (low + high) / 2
    center.z = 0
    for o in assembly:
        o.location -= center
    bpy.context.view_layer.update()

    # Merge equivalent VRML materials and replace their preview shaders with
    # physically based shaders, with finishes guided by the assembled-board photo.
    materials = {}
    for obj in meshes:
        for slot in obj.material_slots:
            old = slot.material
            # Linked VRML mesh instances share material slots. Do not process
            # a replacement shader again: its viewport color defaults to gray.
            if old is None or old in materials.values():
                continue
            rgb = tuple(round(v, 4) for v in old.diffuse_color[:3])
            is_mask = abs(rgb[0]-.0784)<.0001 and abs(rgb[1]-.2)<.0001
            layer = 'F.Cu' if bounds([obj])[1].z > 0 else 'B.Cu'
            key = (rgb, layer if is_mask else None)
            if key not in materials:
                mat = bpy.data.materials.new('PCB material ' + str(rgb))
                mat.use_nodes = True
                shader = mat.node_tree.nodes.get('Principled BSDF')
                metal = 0.0
                roughness = 0.45
                color = rgb
                if rgb[0] > 0.65 and rgb[1] > 0.45 and rgb[2] < 0.35:
                    color, metal, roughness = (0.83, 0.59, 0.22), 1.0, 0.24
                elif max(rgb) - min(rgb) < 0.1 and 0.4 < min(rgb) < 0.9:
                    metal, roughness = 0.9, 0.27
                elif rgb[0] > 0.8 and rgb[1] > 0.75 and rgb[2] > 0.7:
                    # Warm silver terminals and white ceramic/ink are distinct
                    # in the KiCad material palette; only the former are metal.
                    if min(rgb) < 0.9:
                        metal, roughness = 0.9, 0.27
                    else:
                        roughness = 0.65
                elif rgb[1] > rgb[0] * 1.7 and rgb[1] > rgb[2] and rgb[1] < 0.3:
                    shader.inputs['Coat Weight'].default_value = 0.3
                    shader.inputs['Coat Roughness'].default_value = 0.24
                    roughness = 0.32
                elif max(rgb) < 0.3:
                    roughness = 0.48
                # Reference-photo finishes: yellow/brown FR4, red switch,
                # tan ceramics, black molded packages, silver metalwork.
                if rgb == (0.0, 0.0, 0.0):
                    color, metal, roughness = (.38,.25,.065),0,.62
                elif rgb == (.137,.402,.727):
                    color, metal, roughness = (.52,.018,.012),0,.4
                elif rgb == (.895,.891,.813):
                    color, metal, roughness = (.87,.85,.76),0,.5
                elif rgb in ((.379,.27,.215),(.859,.738,.496)):
                    color, metal, roughness = (.46,.31,.14),0,.6
                elif rgb == (.691,.664,.598):
                    color, metal, roughness = (.28,.25,.18),0,.65
                elif rgb in ((.148,.145,.145),(.12,.12,.13),(.055,.055,.06),(.082,.086,.094)):
                    color, metal, roughness = (.012,.013,.014),0,.53
                elif rgb == (.251,.251,.251):
                    color, metal, roughness = (.035,.036,.038),0,.48
                shader.inputs['Base Color'].default_value = (*color, 1)
                shader.inputs['Metallic'].default_value = metal
                shader.inputs['Roughness'].default_value = roughness
                # Shader bevel softens tiny package edges without editing CAD.
                bevel = mat.node_tree.nodes.new('ShaderNodeBevel')
                bevel.inputs['Radius'].default_value = 0.000025
                bevel.samples = 3
                mat.node_tree.links.new(bevel.outputs['Normal'], shader.inputs['Normal'])
                if is_mask:
                    copper_material(mat, args.copper, layer, mask_low, mask_high, center)
                materials[key] = mat
            slot.material = materials[key]

    style_plcc_socket()
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.max_bounces = 8
    scene.render.resolution_x = args.width
    scene.render.resolution_y = round(args.width * 0.8)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.film_transparent = True
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'

    data = bpy.data.cameras.new('Upright product camera')
    camera = bpy.data.objects.new('Upright product camera', data)
    scene.collection.objects.link(camera)
    camera.location = (0, 0, 0.25)
    look_at(camera, (0, 0, 0))
    data.type = 'ORTHO'
    data.ortho_scale = max(high.x - low.x, (high.y - low.y) * 1.25) * 1.18
    data.lens = 70
    scene.camera = camera
    add_socket_camera(scene, assembly)
    # All units are metres, as requested from KiCad's exporter.
    scene.unit_settings.system = 'METRIC'
    scene.render.filepath = str(args.output.resolve())
    set_default_address()
    apply_studio(scene)
    if args.prepare_only:
        scene.render.filepath = '//' + os.path.relpath(args.output.resolve(), args.scene.parent.resolve())
        bpy.ops.wm.save_as_mainfile(filepath=str(args.scene.resolve()), compress=True)
        return
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as error:
        if 'OpenImageDenoiser' not in str(error):
            raise
        # Some distribution builds omit the optional denoiser.
        scene.cycles.use_denoising = False
        bpy.ops.render.render(write_still=True)
    if args.scene:
        scene.render.filepath = '//' + os.path.relpath(args.output.resolve(), args.scene.parent.resolve())
        bpy.ops.wm.save_as_mainfile(filepath=str(args.scene.resolve()), compress=True)


if __name__ == '__main__':
    main()
