"""Small modelling toolkit + material palette for the SJTU Minhang campus diorama."""
import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler

# --------------------------------------------------------------------------
# Palette: identifier -> (sRGB hex, roughness, metallic, coat weight)
# --------------------------------------------------------------------------
PALETTE = {
    # plinth and typography
    'Walnut': ('#3B2925', 0.42, 0.0, 0.10),
    'WalnutFoot': ('#241917', 0.50, 0.0, 0.04),
    'Vellum': ('#F1E8D7', 0.84, 0.0, 0.0),
    'Brass': ('#C7A15C', 0.30, 0.70, 0.08),
    'Ink': ('#211B18', 0.72, 0.0, 0.0),
    'InkMuted': ('#5D5249', 0.82, 0.0, 0.0),
    'Crimson': ('#9B2E28', 0.58, 0.0, 0.0),
    'CreamLetter': ('#F5EDDF', 0.80, 0.0, 0.0),
    # terrain, water, roads, sports
    'TerrainBase': ('#E3D7C0', 0.92, 0.0, 0.0),
    'TerrainEdge': ('#D0BFA5', 0.88, 0.0, 0.0),
    'GrassLight': ('#B8D0A2', 0.93, 0.0, 0.0),
    'Grass': ('#9BC497', 0.93, 0.0, 0.0),
    'WoodGreen': ('#6D9E84', 0.93, 0.0, 0.0),
    'FarmLand': ('#CDD19C', 0.93, 0.0, 0.0),
    'SandBank': ('#E7DCC4', 0.90, 0.0, 0.0),
    'RoadArterial': ('#F8F4EA', 0.86, 0.0, 0.0),
    'RoadLocal': ('#F2EADD', 0.86, 0.0, 0.0),
    'RoadLane': ('#EBE0CC', 0.88, 0.0, 0.0),
    'RoadPath': ('#D9C5A3', 0.88, 0.0, 0.0),
    'Track': ('#D18A70', 0.86, 0.0, 0.0),
    'Soccer': ('#88B48E', 0.88, 0.0, 0.0),
    'Tennis': ('#7EA9B2', 0.84, 0.0, 0.0),
    'Basketball': ('#D49B74', 0.86, 0.0, 0.0),
    'Baseball': ('#B5C08B', 0.88, 0.0, 0.0),
    'PitchSand': ('#E4C796', 0.88, 0.0, 0.0),
    'PitchOther': ('#9DB8A1', 0.88, 0.0, 0.0),
    'FieldLine': ('#FFF8EA', 0.78, 0.0, 0.0),
    # generic buildings, facade + roof variants
    'Terracotta': ('#C5745D', 0.82, 0.0, 0.0),
    'TerracottaLight': ('#D68C75', 0.84, 0.0, 0.0),
    'Ivory': ('#EADCC5', 0.86, 0.0, 0.0),
    'WarmWhite': ('#F3EADC', 0.86, 0.0, 0.0),
    'SlateBlue': ('#86A2A3', 0.80, 0.0, 0.0),
    'Honey': ('#E1B66D', 0.84, 0.0, 0.0),
    'HoneyLight': ('#EAC88D', 0.86, 0.0, 0.0),
    'Stone': ('#C7B9A6', 0.88, 0.0, 0.0),
    'RoofSlate': ('#586A68', 0.62, 0.0, 0.0),
    'RoofClay': ('#AD6550', 0.78, 0.0, 0.0),
    'RoofRust': ('#8E4F40', 0.80, 0.0, 0.0),
    'RoofTaupe': ('#8D8577', 0.82, 0.0, 0.0),
    'RoofDark': ('#445355', 0.70, 0.0, 0.0),
    'RoofCream': ('#E4D8C4', 0.86, 0.0, 0.0),
    'WindowGlass': ('#35555B', 0.18, 0.15, 0.40),
    'WindowTrim': ('#EEDFC8', 0.70, 0.0, 0.0),
    # landmark materials
    'EastRed': ('#AF4334', 0.78, 0.0, 0.0),
    'EastRedDeep': ('#812A24', 0.76, 0.0, 0.0),
    'TileJade': ('#3D5655', 0.44, 0.0, 0.10),
    'TileJadeHi': ('#5B7978', 0.50, 0.0, 0.10),
    'RidgeGold': ('#CBA65F', 0.32, 0.45, 0.10),
    'StoneLight': ('#E9DBC1', 0.86, 0.0, 0.0),
    'StoneLion': ('#D9C7A7', 0.86, 0.0, 0.0),
    'GoldLeaf': ('#D6AF58', 0.30, 0.68, 0.08),
    'WhiteSculpture': ('#F0EDE4', 0.42, 0.0, 0.16),
    'SculptureShadow': ('#C7C9C2', 0.55, 0.0, 0.08),
    'GlassTeal': ('#3B6671', 0.17, 0.20, 0.42),
    'GlassTealLight': ('#6E9BA2', 0.20, 0.12, 0.30),
    'DomeWhite': ('#EEEBE2', 0.55, 0.0, 0.08),
    'DomeSeam': ('#B7C3BF', 0.62, 0.0, 0.0),
    'LibraryBrick': ('#BC614B', 0.82, 0.0, 0.0),
    'LibraryIvory': ('#F1E6D4', 0.84, 0.0, 0.0),
    'LibraryRoof': ('#9D8771', 0.80, 0.0, 0.0),
    'ArchStone': ('#D5C2A5', 0.86, 0.0, 0.0),
    'ArchStoneLight': ('#ECE0CC', 0.85, 0.0, 0.0),
    'ArchShadow': ('#314144', 0.78, 0.0, 0.0),
    # trees
    'TreeSage': ('#8DB48A', 0.90, 0.0, 0.0),
    'TreeDeep': ('#5B8974', 0.90, 0.0, 0.0),
    'TreeLight': ('#A7C693', 0.90, 0.0, 0.0),
    'TreeGold': ('#D9AB58', 0.88, 0.0, 0.0),
    'TreeCherry': ('#E8A2AC', 0.88, 0.0, 0.0),
    'TreeTrunk': ('#7A5540', 0.88, 0.0, 0.0),
    'StudioFloor': ('#CDD2D0', 0.93, 0.0, 0.0),
}


def _srgb_to_linear(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgba(h, a=1.0):
    h = h.lstrip('#')
    return (_srgb_to_linear(int(h[0:2], 16)), _srgb_to_linear(int(h[2:4], 16)),
            _srgb_to_linear(int(h[4:6], 16)), a)


def _set_input(node, name, value):
    if name in node.inputs:
        try:
            node.inputs[name].default_value = value
            return True
        except Exception:
            pass
    return False


def _make_simple_material(name, hexcol, rough, metal, coat):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    col = hex_rgba(hexcol)
    if bsdf:
        _set_input(bsdf, 'Base Color', col)
        _set_input(bsdf, 'Roughness', rough)
        _set_input(bsdf, 'Metallic', metal)
        _set_input(bsdf, 'Coat Weight', coat)
        _set_input(bsdf, 'Coat Roughness', 0.15)
        _set_input(bsdf, 'Specular IOR Level', 0.5)
    m.diffuse_color = col
    m.roughness = rough
    m.metallic = metal
    return m


def _make_water_material():
    m = _make_simple_material('Water', '#72C2CA', 0.22, 0.0, 0.35)
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    tc = nt.nodes.new('ShaderNodeTexCoord')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.noise_dimensions = '3D'
    noise.inputs['Scale'].default_value = 1.2
    noise.inputs['Detail'].default_value = 3.0
    noise.inputs['Roughness'].default_value = 0.55
    noise.inputs['Distortion'].default_value = 0.35
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    e = ramp.color_ramp.elements
    e[0].position = 0.32
    e[0].color = hex_rgba('#4FA6B7')
    e[1].position = 0.70
    e[1].color = hex_rgba('#8FD2D0')
    mid = ramp.color_ramp.elements.new(0.52)
    mid.color = hex_rgba('#69BCC6')
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.10
    bump.inputs['Distance'].default_value = 0.035
    nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return m


def _make_wood_material():
    m = _make_simple_material('Walnut', '#3B2925', 0.42, 0.0, 0.10)
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    tc = nt.nodes.new('ShaderNodeTexCoord')
    mapping = nt.nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1.8, 8.0, 2.4)
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 1.4
    noise.inputs['Detail'].default_value = 4.0
    noise.inputs['Roughness'].default_value = 0.62
    noise.inputs['Distortion'].default_value = 0.55
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    e = ramp.color_ramp.elements
    e[0].position = 0.28
    e[0].color = hex_rgba('#2B1E1B')
    e[1].position = 0.72
    e[1].color = hex_rgba('#4A3028')
    nt.links.new(tc.outputs['Object'], mapping.inputs['Vector'])
    nt.links.new(mapping.outputs['Vector'], noise.inputs['Vector'])
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    return m


def build_materials():
    M = {}
    for key, (hexcol, rough, metal, coat) in PALETTE.items():
        if key == 'Walnut':
            continue
        if key == 'Water':
            continue
        M[key] = _make_simple_material(key, hexcol, rough, metal, coat)
    M['Walnut'] = _make_wood_material()
    # water is referenced by the flat layer mapping, so name it exactly 'Water'
    M['Water'] = _make_water_material()
    # Add subtle viewport colors to the named materials
    for key, mat in M.items():
        if key in PALETTE:
            mat.diffuse_color = hex_rgba(PALETTE[key][0])
    return M


# --------------------------------------------------------------------------
# Collection / primitive helpers
# --------------------------------------------------------------------------
def new_col(name, parent):
    c = bpy.data.collections.new(name)
    parent.children.link(c)
    return c


def link_obj(obj, coll, parent=None):
    coll.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def mesh_obj(name, verts, faces, mats, coll, parent=None, mat_ids=None, smooth=False):
    me = bpy.data.meshes.new(name + '_mesh')
    me.from_pydata(verts, [], faces)
    me.update(calc_edges=True)
    for m in mats:
        me.materials.append(m)
    if mat_ids is not None:
        for p, mi in zip(me.polygons, mat_ids):
            p.material_index = mi
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    link_obj(ob, coll, parent)
    return ob


def add_box(name, center, size, mat, coll, parent=None, bevel=0.0):
    """Axis-aligned box; center/size in the parent's local coordinates."""
    cx, cy, cz = center
    sx, sy, sz = size
    x0, x1 = cx - sx / 2, cx + sx / 2
    y0, y1 = cy - sy / 2, cy + sy / 2
    z0, z1 = cz - sz / 2, cz + sz / 2
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = mesh_obj(name, v, f, [mat], coll, parent)
    if bevel > 0:
        md = ob.modifiers.new('soft_edges', 'BEVEL')
        md.width = bevel
        md.segments = 1
    return ob


def add_prism(name, ring, z0, z1, mat_body, mat_top, coll, parent=None, bevel=0.0, bottom=False):
    """Extrude a CCW polygon (xy) between local z0 and z1."""
    pts = [(float(x), float(y)) for x, y in ring]
    # ensure CCW
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
               for i in range(len(pts)))
    if area < 0:
        pts.reverse()
    n = len(pts)
    verts = [(x, y, z0) for x, y in pts] + [(x, y, z1) for x, y in pts]
    faces = []
    mids = []
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
        mids.append(0)
    faces.append(tuple(range(n, 2 * n)))
    mids.append(1 if mat_top is not None else 0)
    if bottom:
        faces.append(tuple(range(n - 1, -1, -1)))
        mids.append(0)
    mats = [mat_body] + ([mat_top] if mat_top is not None else [])
    ob = mesh_obj(name, verts, faces, mats, coll, parent, mat_ids=mids)
    if bevel > 0:
        md = ob.modifiers.new('soft_edges', 'BEVEL')
        md.width = bevel
        md.segments = 1
    return ob


def add_cylinder(name, loc, radius, depth, mat, coll, parent=None, vertices=20,
                 rot=(0, 0, 0), radius_top=None, smooth=True, caps=True):
    """Z-axis cylinder, optional truncated cone if radius_top is given."""
    bm = bmesh.new()
    if radius_top is None:
        bmesh.ops.create_cone(bm, cap_ends=caps, cap_tris=False, segments=vertices,
                              radius1=radius, radius2=radius, depth=depth)
    else:
        bmesh.ops.create_cone(bm, cap_ends=caps, cap_tris=False, segments=vertices,
                              radius1=radius, radius2=radius_top, depth=depth)
    me = bpy.data.meshes.new(name + '_mesh')
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            if len(p.vertices) == 4:
                p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    ob.rotation_euler = rot
    link_obj(ob, coll, parent)
    return ob


def add_ico(name, loc, radius, mat, coll, parent=None, subdiv=2, smooth=True, scale=(1, 1, 1)):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    me = bpy.data.meshes.new(name + '_mesh')
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    ob.scale = scale
    link_obj(ob, coll, parent)
    return ob


def add_uv_sphere(name, loc, radii, mat, coll, parent=None, u=20, v=12, rot=(0, 0, 0), smooth=True):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    me = bpy.data.meshes.new(name + '_mesh')
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    ob.scale = radii
    ob.rotation_euler = rot
    link_obj(ob, coll, parent)
    return ob


def add_tube_from_points(name, points, radii, sides, mat, coll, parent=None, smooth=True):
    """Sweep a circular cross-section along a polyline (world/local points)."""
    pts = [Vector(p) for p in points]
    if isinstance(radii, (int, float)):
        radii = [radii] * len(pts)
    verts = []
    # parallel transport frame
    tang = (pts[1] - pts[0]).normalized()
    ref = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((0, 1, 0))
    n = tang.cross(ref).normalized()
    b = tang.cross(n).normalized()
    prev_t = tang
    for k, p in enumerate(pts):
        if k == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif k == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = (pts[k + 1] - pts[k - 1]).normalized()
        # transport normal by projecting previous normal into new plane
        n = (n - tang * n.dot(tang))
        if n.length < 1e-6:
            n = tang.cross(Vector((0, 0, 1)))
        n.normalize()
        b = tang.cross(n).normalized()
        r = radii[k]
        # elliptical chord: flatter in depth to get ribbon-like arches? keep round here
        for s in range(sides):
            a = 2 * math.pi * s / sides
            verts.append(tuple(p + n * (math.cos(a) * r) + b * (math.sin(a) * r)))
    faces = []
    for k in range(len(pts) - 1):
        for s in range(sides):
            a = k * sides + s
            c = k * sides + (s + 1) % sides
            faces.append((a, c, c + sides, a + sides))
    # end caps
    faces.append(tuple(range(sides - 1, -1, -1)))
    faces.append(tuple((len(pts) - 1) * sides + s for s in range(sides)))
    return mesh_obj(name, verts, faces, [mat], coll, parent, smooth=smooth)


def add_curve_poly(name, splines, radius, mat, coll, parent=None, cyclic=False, resolution=2, caps=True):
    """Create a bevelled poly curve object; splines is a list of list-of-points."""
    cu = bpy.data.curves.new(name + '_curve', 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = radius
    cu.bevel_resolution = resolution
    cu.resolution_u = 2
    cu.use_fill_caps = caps
    for pts in splines:
        sp = cu.splines.new('POLY')
        sp.points.add(len(pts) - 1)
        for i, p in enumerate(pts):
            sp.points[i].co = (p[0], p[1], p[2], 1.0)
        sp.use_cyclic_u = cyclic
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    link_obj(ob, coll, parent)
    return ob


def add_empty(name, loc, coll, rot=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = 'PLAIN_AXES'
    e.empty_display_size = 0.2
    e.location = loc
    e.rotation_euler = rot
    coll.objects.link(e)
    return e


def rounded_rect(w, d, r, segs=8, cx=0.0, cy=0.0):
    """Rounded rectangle polygon (CCW)."""
    pts = []
    for q, (ox, oy, a0) in enumerate([(w / 2 - r, d / 2 - r, 0), (-w / 2 + r, d / 2 - r, 90),
                                       (-w / 2 + r, -d / 2 + r, 180), (w / 2 - r, -d / 2 + r, 270)]):
        for i in range(segs + 1):
            a = math.radians(a0 + 90 * i / segs)
            pts.append((cx + ox + r * math.cos(a), cy + oy + r * math.sin(a)))
    return pts


def add_text(name, body, loc, size, mat, coll, font=None, extrude=0.006, bevel=0.0,
             align_x='LEFT', align_y='BOTTOM_BASELINE', rotation=(0, 0, 0), parent=None,
             spacing=1.0, line_spacing=1.0):
    cu = bpy.data.curves.new(name + '_font', 'FONT')
    cu.body = body
    if font is not None:
        cu.font = font
    cu.size = size
    cu.extrude = extrude
    cu.bevel_depth = bevel
    cu.bevel_resolution = 1
    cu.align_x = align_x
    cu.align_y = align_y
    cu.space_character = spacing
    cu.space_line = line_spacing
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    ob.location = loc
    ob.rotation_euler = rotation
    link_obj(ob, coll, parent)
    return ob


def point_object_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
