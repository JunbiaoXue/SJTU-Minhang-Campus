"""Hand-modelled landmark buildings for the SJTU Minhang campus diorama."""
import bpy
import math
import random
from mathutils import Vector, Euler
import diorama_lib as L

PI = math.pi


# --------------------------------------------------------------------------
# shared local-geometry helpers
# --------------------------------------------------------------------------
def _mesh_xz_prism(name, poly_xz, y0, y1, mat, coll, parent=None):
    """Extrude an x-z polygon along y. poly_xz should be CCW when seen from -Y."""
    n = len(poly_xz)
    area = sum(poly_xz[i][0] * poly_xz[(i + 1) % n][1] - poly_xz[(i + 1) % n][0] * poly_xz[i][1] for i in range(n))
    pts = list(poly_xz)
    if area < 0:
        pts.reverse()
    verts = [(x, y0, z) for x, z in pts] + [(x, y1, z) for x, z in pts]
    faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, i + n, j + n, j))
    return L.mesh_obj(name, verts, faces, [mat], coll, parent)


def _arch_poly(half_w, spring_z, bottom_z, segs=18):
    pts = [(-half_w, bottom_z), (half_w, bottom_z)]
    for i in range(segs + 1):
        a = PI * i / segs
        pts.append((half_w * math.cos(a), spring_z + half_w * math.sin(a)))
    return pts


def _chamfer_rect(w, d, c):
    # CCW chamfered rectangle, local origin
    a, b = w / 2, d / 2
    return [(-a + c, -b), (a - c, -b), (a, -b + c), (a, b - c), (a - c, b), (-a + c, b), (-a, b - c), (-a, -b + c)]


def _add_small_arch_window(name, xc, zc, w, h, y_front, coll, parent, M, horizontal_mullions=1, vertical_mullions=2):
    """A framed teal window panel facing +Y, centered at xc/zc."""
    L.add_box(name + '_石框', (xc, y_front, zc), (w + 0.05, 0.022, h + 0.05), M['StoneLight'], coll, parent, bevel=0.005)
    L.add_box(name + '_玻璃', (xc, y_front + 0.012, zc), (w, 0.016, h), M['WindowGlass'], coll, parent)
    bw = 0.009
    for i in range(1, vertical_mullions + 1):
        xx = xc - w / 2 + w * i / (vertical_mullions + 1)
        L.add_box(name + '_竖棂', (xx, y_front + 0.021, zc), (bw, 0.012, h), M['WindowTrim'], coll, parent)
    for i in range(1, horizontal_mullions + 1):
        zz = zc - h / 2 + h * i / (horizontal_mullions + 1)
        L.add_box(name + '_横棂', (xc, y_front + 0.021, zz), (w, 0.012, bw), M['WindowTrim'], coll, parent)


# --------------------------------------------------------------------------
# Chinese curved tile roof (used for the East Gate)
# --------------------------------------------------------------------------
def roof_surface_z(x, y, W, D, eave, ridge, rf, lift):
    a = W / 2.0
    b = D / 2.0
    rl = rf * a
    ax = abs(x)
    if ax <= rl:
        ux = 0.0
    else:
        ux = min(1.0, (ax - rl) / max(1e-6, a - rl))
    uy = min(1.0, abs(y) / b)
    core = (math.cos(ux * PI / 2.0) ** 1.28) if ux > 0 else 1.0
    slope = math.cos(uy * PI / 2.0) ** 1.12
    z = eave + ridge * min(core, slope) + lift * (ux ** 4) * (uy ** 4)
    return z


def chinese_roof(name, parent, coll, M, cx, cy, W, D, eave, ridge, rf=0.62,
                 lift=0.055, nx=26, ny=20, ribs=True, finials=True, trim=True):
    """Curved hip roof with a horizontal ridge along local X and upturned corners."""
    verts = []
    for i in range(nx + 1):
        x = cx - W / 2 + W * i / nx
        for j in range(ny + 1):
            y = cy - D / 2 + D * j / ny
            z = roof_surface_z(x - cx, y - cy, W, D, eave, ridge, rf, lift)
            verts.append((x, y, z))
    faces = []
    for i in range(nx):
        for j in range(ny):
            a = i * (ny + 1) + j
            b = (i + 1) * (ny + 1) + j
            c = (i + 1) * (ny + 1) + j + 1
            d = i * (ny + 1) + j + 1
            faces.append((a, b, c, d))
    ob = L.mesh_obj(name + '_瓦面', verts, faces, [M['TileJade']], coll, parent, smooth=True)
    md = ob.modifiers.new('瓦面厚度', 'SOLIDIFY')
    md.thickness = 0.016
    md.offset = -1.0
    # gold eave roll / fascia
    if trim:
        pts = []
        n = 24
        for i in range(n):
            x = cx - W / 2 + W * i / n
            y = cy - D / 2
            pts.append((x, y, roof_surface_z(x - cx, y - cy, W, D, eave, ridge, rf, lift) + 0.002))
        for j in range(n):
            x = cx + W / 2
            y = cy - D / 2 + D * j / n
            pts.append((x, y, roof_surface_z(x - cx, y - cy, W, D, eave, ridge, rf, lift) + 0.002))
        for i in range(n):
            x = cx + W / 2 - W * i / n
            y = cy + D / 2
            pts.append((x, y, roof_surface_z(x - cx, y - cy, W, D, eave, ridge, rf, lift) + 0.002))
        for j in range(n):
            x = cx - W / 2
            y = cy + D / 2 - D * j / n
            pts.append((x, y, roof_surface_z(x - cx, y - cy, W, D, eave, ridge, rf, lift) + 0.002))
        L.add_curve_poly(name + '_檐口金线', [pts], 0.007, M['RidgeGold'], coll, parent, cyclic=True, resolution=1)
    # ridge beam and hips
    rl = rf * W
    z_top = eave + ridge
    L.add_cylinder(name + '_正脊', (cx, cy, z_top + 0.006), 0.014, rl + 0.03, M['RidgeGold'], coll, parent,
                   vertices=10, rot=(0, PI / 2, 0), smooth=True)
    # four hip ridges
    hip_splines = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            pts = []
            for k in range(10):
                t = k / 9.0
                x = cx + sx * (rf * W / 2 + (W / 2 - rf * W / 2) * t)
                y = cy + sy * (D / 2) * t
                pts.append((x, y, roof_surface_z(x - cx, y - cy, W, D, eave, ridge, rf, lift) + 0.004))
            hip_splines.append(pts)
    L.add_curve_poly(name + '_戗脊', hip_splines, 0.007, M['RidgeGold'], coll, parent, resolution=1)
    # tile ribs
    if ribs:
        splines = []
        nr = 8
        for k in range(nr):
            xr = cx + (-0.88 + 1.76 * k / (nr - 1)) * (rl / 2)
            for sy in (-1, 1):
                pts = []
                for j in range(11):
                    y = cy + sy * (D / 2) * (0.025 + 0.95 * j / 10.0)
                    pts.append((xr, y, roof_surface_z(xr - cx, y - cy, W, D, eave, ridge, rf, lift) + 0.0025))
                splines.append(pts)
        L.add_curve_poly(name + '_瓦垄', splines, 0.003, M['TileJadeHi'], coll, parent, resolution=0)
    # curled ridge-end ornaments
    if finials:
        fins = []
        for sx in (-1, 1):
            x0 = cx + sx * (rl / 2 + 0.004)
            fins.append([(x0, cy, z_top + 0.012),
                         (x0 + sx * 0.018, cy, z_top + 0.032),
                         (x0 + sx * 0.028, cy, z_top + 0.054),
                         (x0 + sx * 0.016, cy, z_top + 0.070),
                         (x0 + sx * 0.004, cy, z_top + 0.056)])
        L.add_curve_poly(name + '_吻兽', fins, 0.013, M['RidgeGold'], coll, parent, resolution=2)
    return z_top


def _lion(parent, coll, M, x, y, z0=0.0, flip=1.0):
    """A small friendly stylised stone guardian lion on a stepped pedestal."""
    mat = M['StoneLion']
    shade = M['StoneLight']
    # pedestal
    L.add_box('石狮须弥座', (x, y, z0 + 0.036), (0.125, 0.125, 0.072), shade, coll, parent, bevel=0.008)
    L.add_box('石狮座顶', (x, y, z0 + 0.079), (0.105, 0.105, 0.014), mat, coll, parent, bevel=0.004)
    z = z0 + 0.084
    # haunch and chest
    L.add_uv_sphere('石狮_身', (x, y - 0.008, z + 0.060), (0.047, 0.052, 0.061), mat, coll, parent, u=16, v=10)
    L.add_uv_sphere('石狮_胸', (x, y + 0.022, z + 0.092), (0.042, 0.034, 0.048), mat, coll, parent, u=16, v=10)
    # head and mane
    L.add_uv_sphere('石狮_头', (x, y + 0.040, z + 0.137), (0.039, 0.036, 0.038), mat, coll, parent, u=16, v=10)
    L.add_uv_sphere('石狮_鬃', (x, y + 0.022, z + 0.136), (0.044, 0.032, 0.044), mat, coll, parent, u=14, v=8)
    # ears
    for dx in (-0.026, 0.026):
        L.add_uv_sphere('石狮_耳', (x + dx, y + 0.047, z + 0.169), (0.012, 0.010, 0.015), mat, coll, parent, u=10, v=6)
    # muzzle
    L.add_uv_sphere('石狮_吻', (x, y + 0.066, z + 0.127), (0.021, 0.020, 0.016), mat, coll, parent, u=12, v=8)
    L.add_uv_sphere('石狮_鼻', (x, y + 0.081, z + 0.134), (0.010, 0.009, 0.008), shade, coll, parent, u=10, v=6)
    # front paws
    for dx in (-0.025, 0.025):
        L.add_box('石狮_前爪', (x + dx, y + 0.058, z + 0.018), (0.023, 0.048, 0.028), mat, coll, parent, bevel=0.008)
    # tail curl
    L.add_uv_sphere('石狮_尾', (x + 0.026 * flip, y - 0.047, z + 0.076), (0.017, 0.026, 0.034), mat, coll, parent, u=10, v=8)


# --------------------------------------------------------------------------
# 01 — 东大门 · 紫气东来 (Palace Gate)
# --------------------------------------------------------------------------
def build_east_gate(M, coll, fonts):
    # gate local X = along the east boundary (world -Y), local Y = outward to world +X
    root = L.add_empty('地标_01_东大门_紫气东来', (11.055, 0.61, 0.19), coll, rot=(0, 0, -PI / 2))
    root['landmark'] = '东大门（紫气东来 / 宣怀门），按上海交大华山路老校门风格再创作'

    # white stone platform and steps (front = local +Y = world east)
    # the broad paved forecourt also masks the small canal underneath the gate
    L.add_box('东大门_前庭石坪', (0, 0.180, 0.011), (1.64, 0.82, 0.022), M['StoneLight'], coll, root, bevel=0.018)
    L.add_box('东大门_月台', (0, 0.035, 0.023), (1.34, 0.54, 0.046), M['StoneLight'], coll, root, bevel=0.008)
    for i, (w, yy, hh) in enumerate([(1.04, 0.302, 0.036), (0.90, 0.346, 0.026), (0.76, 0.39, 0.016)]):
        L.add_box(f'东大门_踏跺_{i + 1}', (0, yy, hh / 2), (w, 0.086, hh), M['StoneLight'], coll, root, bevel=0.004)

    # wall blocks
    # main gatehouse
    L.add_box('东大门_主殿红墙', (0, 0.0, 0.2025), (0.72, 0.28, 0.325), M['EastRed'], coll, root)
    L.add_box('东大门_石勒脚', (0, 0.0, 0.061), (0.75, 0.305, 0.048), M['StoneLight'], coll, root)
    L.add_box('东大门_枋梁', (0, 0.0, 0.35), (0.745, 0.30, 0.032), M['WindowTrim'], coll, root)
    L.add_box('东大门_上檐红身', (0, 0.0, 0.489), (0.53, 0.22, 0.125), M['EastRed'], coll, root)
    L.add_box('东大门_上檐腰带', (0, 0.0, 0.441), (0.55, 0.235, 0.022), M['WindowTrim'], coll, root)
    # corner pilasters (cream) on the front wall
    for sx in (-1, 1):
        L.add_box('东大门_角柱', (sx * 0.347, 0.132, 0.206), (0.036, 0.035, 0.27), M['StoneLight'], coll, root, bevel=0.004)
        # side wings
        L.add_box('东大门_配殿红墙', (sx * 0.49, 0.0, 0.14), (0.26, 0.20, 0.20), M['EastRed'], coll, root)
        L.add_box('东大门_配殿石脚', (sx * 0.49, 0.0, 0.054), (0.275, 0.215, 0.038), M['StoneLight'], coll, root)
        L.add_box('东大门_配殿枋梁', (sx * 0.49, 0.0, 0.241), (0.272, 0.21, 0.022), M['WindowTrim'], coll, root)
        # small wing window
        L.add_box('东大门_配殿窗_框', (sx * 0.49, 0.103, 0.15), (0.125, 0.018, 0.095), M['WindowTrim'], coll, root)
        L.add_box('东大门_配殿窗_芯', (sx * 0.49, 0.114, 0.15), (0.10, 0.014, 0.07), M['WindowGlass'], coll, root)
        L.add_box('东大门_配殿窗_棂', (sx * 0.49, 0.123, 0.15), (0.010, 0.01, 0.07), M['WindowTrim'], coll, root)

    # grand central doorway (arch made from a rectangle + a round-headed top)
    # cream stone surround, then dark portal with warm brass studs
    L.add_box('东大门_券门石框_方', (0, 0.143, 0.132), (0.21, 0.022, 0.155), M['StoneLight'], coll, root, bevel=0.005)
    L.add_cylinder('东大门_券门石框_圆', (0, 0.144, 0.21), 0.105, 0.022, M['StoneLight'], coll, root, vertices=40, rot=(PI / 2, 0, 0))
    L.add_box('东大门_券门暗影_方', (0, 0.158, 0.132), (0.15, 0.012, 0.155), M['EastRedDeep'], coll, root)
    L.add_cylinder('东大门_券门暗影_圆', (0, 0.159, 0.21), 0.075, 0.012, M['EastRedDeep'], coll, root, vertices=32, rot=(PI / 2, 0, 0))
    # door seam and brass studs
    L.add_box('东大门_门缝', (0, 0.166, 0.14), (0.010, 0.006, 0.16), M['Ink'], coll, root)
    for sx in (-1, 1):
        for iz, zz in enumerate((0.085, 0.135, 0.185)):
            L.add_ico('东大门_门钉', (sx * 0.035, 0.166, zz), 0.010, M['GoldLeaf'], coll, root, subdiv=1)
    # lattice windows on the main wall
    for sx in (-1, 1):
        _add_small_arch_window('东大门_直棂窗', sx * 0.247, 0.235, 0.125, 0.165, 0.16, coll, root, M)

    # carved name plaque above the portal
    L.add_box('东大门_匾额金边', (0, 0.151, 0.331), (0.295, 0.025, 0.062), M['RidgeGold'], coll, root, bevel=0.004)
    L.add_box('东大门_匾额底', (0, 0.165, 0.331), (0.275, 0.014, 0.046), M['EastRedDeep'], coll, root)
    plaque = L.add_text('东大门_匾额_交通大学', '交通大学', (0, 0.174, 0.330), 0.050, M['GoldLeaf'], coll,
                        font=fonts['zh_medium'], extrude=0.003, align_x='CENTER', align_y='CENTER',
                        rotation=(PI / 2, 0, PI), parent=root)

    # three roofs: lower main, upper main, two lower wings
    chinese_roof('东大门_下檐', root, coll, M, 0, 0, 0.98, 0.46, 0.340, 0.135, rf=0.62, lift=0.060,
                 nx=30, ny=22, ribs=True, finials=False)
    chinese_roof('东大门_上檐', root, coll, M, 0, 0, 0.80, 0.36, 0.532, 0.160, rf=0.62, lift=0.046,
                 nx=26, ny=20, ribs=True, finials=True)
    for sx in (-1, 1):
        chinese_roof('东大门_配殿檐', root, coll, M, sx * 0.49, 0, 0.35, 0.31, 0.251, 0.082, rf=0.60,
                     lift=0.032, nx=18, ny=14, ribs=False, finials=False, trim=False)

    # stone guardian lions on the front apron
    for sx, flip in ((-1, -1), (1, 1)):
        _lion(root, coll, M, sx * 0.42, 0.255, z0=0.046, flip=flip)
    return root


# --------------------------------------------------------------------------
# 02 — 新图书馆 · Book-Information Centre
# --------------------------------------------------------------------------
def build_new_library(M, coll, fonts, data, center=(0.34, 1.53)):
    root = L.add_empty('地标_02_新图书馆', (center[0], center[1], 0.19), coll)
    root['landmark'] = '新图书馆（图书信息楼）——以真实建筑底图为基座的白翼 + 玻璃塔再创作'
    # Actual OSM footprints as low podium
    k = 0
    for key, v in data.get('custom_footprints', {}).items():
        if v.get('name') != '新图书馆':
            continue
        for rings in v['rings']:
            ext = [(x - center[0], y - center[1]) for x, y in rings[0]]
            L.add_prism(f'新图书馆_基座_{k + 1}', ext, 0.0, 0.215, M['LibraryIvory'], M['LibraryRoof'], coll, root, bevel=0.010)
            k += 1

    def box(name, cx, cy, z0, z1, sx, sy, mat, top=None, bevel=0.012):
        if top is None:
            return L.add_box(name, (cx, cy, (z0 + z1) / 2), (sx, sy, z1 - z0), mat, coll, root, bevel=bevel)
        ring = [(cx - sx / 2, cy - sy / 2), (cx + sx / 2, cy - sy / 2),
                (cx + sx / 2, cy + sy / 2), (cx - sx / 2, cy + sy / 2)]
        return L.add_prism(name, ring, z0, z1, mat, top, coll, root, bevel=bevel)

    # --- north long brick gallery with ivory string-courses -----------------
    box('新图书馆_北画廊砖楼', 0.08, 0.30, 0.215, 0.66, 1.60, 0.30, M['LibraryBrick'])
    for zz in (0.37, 0.51):
        box('新图书馆_北画廊腰线', 0.08, 0.30, zz, zz + 0.032, 1.63, 0.32, M['LibraryIvory'], bevel=0.006)
    box('新图书馆_北画廊屋檐', 0.08, 0.30, 0.658, 0.698, 1.68, 0.34, M['LibraryIvory'], top=M['LibraryRoof'])
    # ribbon window on south face of north gallery
    box('新图书馆_北画廊带窗', 0.08, 0.145, 0.535, 0.600, 1.44, 0.018, M['WindowGlass'], bevel=0.003)
    for i in range(10):
        xx = 0.08 - 0.72 + 1.44 * (i + 0.5) / 10
        box('新图书馆_北画廊竖梃', xx, 0.132, 0.535, 0.600, 0.013, 0.016, M['WindowTrim'], bevel=0.002)
    # thin horizontal dark blue teal glass ribbon on the top

    # --- stepped ivory "book terraces" crowning the north gallery ----------
    terrs = [(-0.46, 0.30, 0.78, 0.38, 0.220, 0.24),   # cx, cy, width, depth, z0, rise
             (-0.07, 0.30, 0.36, 0.35, 0.78, 0.30),
             (0.31, 0.30, 0.32, 0.32, 0.78, 0.40),
             (0.66, 0.30, 0.28, 0.29, 0.78, 0.32),
             (0.90, 0.30, 0.16, 0.26, 0.78, 0.24)]
    for i, (cx, cy, w, d, z0, rise) in enumerate(terrs):
        box(f'新图书馆_书山退台_{i + 1}', cx, cy, z0, z0 + rise, w, d, M['LibraryIvory'], top=M['LibraryRoof'], bevel=0.010)
        # very thin terracotta fins on the south face
        if i > 0:
            for j in range(max(2, int(w / 0.10))):
                xx = cx - w / 2 + 0.05 + (w - 0.10) * j / max(1, max(2, int(w / 0.10)) - 1)
                box('新图书馆_书山红竖鳍', xx, cy - d / 2 - 0.002, z0 + 0.045, z0 + rise - 0.04, 0.018, 0.022, M['LibraryBrick'], bevel=0.002)

    # --- west brick wing ----------------------------------------------------
    box('新图书馆_西翼砖楼', -0.70, -0.02, 0.215, 0.52, 0.30, 0.72, M['LibraryBrick'])
    for zz in (0.36, 0.48):
        box('新图书馆_西翼腰线', -0.70, -0.02, zz, zz + 0.029, 0.32, 0.74, M['LibraryIvory'], bevel=0.006)
    box('新图书馆_西翼屋顶', -0.70, -0.02, 0.518, 0.55, 0.335, 0.765, M['LibraryIvory'], top=M['LibraryRoof'])
    box('新图书馆_西翼带窗', -0.70, -0.391, 0.405, 0.465, 0.22, 0.018, M['WindowGlass'], bevel=0.003)

    # --- south east low ivory wing -----------------------------------------
    box('新图书馆_东南翼', 0.56, -0.31, 0.215, 0.46, 0.68, 0.34, M['LibraryIvory'], top=M['LibraryRoof'])
    box('新图书馆_东南翼二层', 0.61, -0.31, 0.46, 0.575, 0.52, 0.28, M['LibraryIvory'], top=M['LibraryRoof'])
    box('新图书馆_东南翼红竖鳍', 0.88, -0.49, 0.235, 0.45, 0.035, 0.03, M['LibraryBrick'], bevel=0.004)
    box('新图书馆_东南翼带窗', 0.61, -0.454, 0.37, 0.425, 0.39, 0.018, M['WindowGlass'], bevel=0.003)
    # entry canopy / steps
    box('新图书馆_南入口雨篷', 0.15, -0.53, 0.295, 0.335, 0.72, 0.18, M['LibraryIvory'], top=M['LibraryRoof'], bevel=0.008)
    box('新图书馆_南入口玻璃', 0.15, -0.50, 0.215, 0.30, 0.46, 0.028, M['WindowGlass'], bevel=0.003)
    box('新图书馆_台阶一', 0.15, -0.645, 0.195, 0.22, 0.84, 0.17, M['StoneLight'], bevel=0.005)
    box('新图书馆_台阶二', 0.15, -0.70, 0.19, 0.205, 1.02, 0.16, M['StoneLight'], bevel=0.004)

    # --- glazed atrium tower (slightly chamfered octagon) ---------------
    tcx, tcy = -0.23, -0.25
    tw, td, tc = 0.39, 0.37, 0.065
    zbase, ztop = 0.215, 1.75
    oct = _chamfer_rect(tw, td, tc)
    ring = [(tcx + x, tcy + y) for x, y in oct]
    L.add_prism('新图书馆_玻璃中庭塔', ring, zbase, ztop, M['GlassTeal'], M['WindowTrim'], coll, root, bevel=0.006)
    # ivory floor plates every 0.155
    zz = 0.36
    kk = 0
    while zz < ztop - 0.05:
        oct2 = _chamfer_rect(tw + 0.012, td + 0.012, tc)
        R2 = [(tcx + x, tcy + y) for x, y in oct2]
        L.add_prism(f'新图书馆_层间白带_{kk}', R2, zz, zz + 0.019, M['LibraryIvory'], None, coll, root)
        zz += 0.155
        kk += 1
    # slim vertical mullions on the front and both outer faces
    for xx in (-0.095, -0.01, 0.075):
        box('新图书馆_塔竖梃', tcx + xx, tcy - td / 2 - 0.005, zbase + 0.03, ztop - 0.025, 0.012, 0.018, M['WindowTrim'], bevel=0.002)
    for yy in (-.07, .03):
        box('新图书馆_塔侧竖梃', tcx - tw / 2 - 0.003, tcy + yy, zbase + 0.03, ztop - 0.025, 0.018, 0.012, M['WindowTrim'], bevel=0.002)
    # roof crown: white cap + small lantern
    L.add_prism('新图书馆_塔顶飞檐', [(tcx + x, tcy + y) for x, y in _chamfer_rect(tw + 0.105, td + 0.105, tc + 0.02)],
                ztop - 0.03, ztop + 0.045, M['LibraryIvory'], M['LibraryRoof'], coll, root, bevel=0.008)
    L.add_prism('新图书馆_塔顶灯阁', [(tcx + x, tcy + y) for x, y in _chamfer_rect(tw * 0.61, td * 0.61, tc * 0.55)],
                ztop + 0.045, ztop + 0.18, M['GlassTealLight'], M['LibraryIvory'], coll, root, bevel=0.005)
    L.add_prism('新图书馆_塔顶盖', [(tcx + x, tcy + y) for x, y in _chamfer_rect(tw * 0.69, td * 0.69, tc * 0.6)],
                ztop + 0.18, ztop + 0.215, M['LibraryIvory'], M['LibraryRoof'], coll, root, bevel=0.005)
    root['marker'] = [center[0] + tcx, center[1] + tcy, 0.19 + ztop + 0.23]
    return root


# --------------------------------------------------------------------------
# 03 — 包玉刚图书馆 (stepped red-brick library on Siyuan Lake)
# --------------------------------------------------------------------------
def build_bao_library(M, coll, fonts, center=(-7.72, -0.55)):
    root = L.add_empty('地标_03_包玉刚图书馆', (center[0], center[1], 0.19), coll)
    root['landmark'] = '包玉刚图书馆——思源湖北岸的退台式红砖图书馆'
    # stacked, stepped sunlit terraces
    tiers = [(-0.01, 0.01, 0.92, 0.42, 0.00, 0.20),
             (-0.01, 0.01, 0.84, 0.36, 0.20, 0.085),
             (-0.02, 0.01, 0.68, 0.29, 0.285, 0.085),
             (-0.04, 0.01, 0.50, 0.235, 0.37, 0.09),
             (-0.06, 0.01, 0.30, 0.17, 0.46, 0.085),
             (-0.07, 0.01, 0.17, 0.11, 0.545, 0.035)]
    for i, (cx, cy, w, d, z0, h) in enumerate(tiers):
        L.add_prism(f'包图_退台_{i + 1}', [(cx - w / 2, cy - d / 2), (cx + w / 2, cy - d / 2), (cx + w / 2, cy + d / 2), (cx - w / 2, cy + d / 2)],
                    z0, z0 + h, M['LibraryBrick'], M['LibraryIvory'] if i == 0 else None, coll, root, bevel=0.010 if i < 4 else 0.005)
        # wrap-around ivory terrace lip at each level
        if i < 5:
            L.add_box(f'包图_露台象牙线_{i + 1}', (cx, cy, z0 + h - 0.013), (w + 0.022, d + 0.022, 0.024), M['LibraryIvory'], coll, root, bevel=0.005)
    # lower ribbon windows (south/front face, world -Y)
    for i, (cx, cy, w, d, z0, h) in enumerate(tiers[:4]):
        if i == 0:
            zw = z0 + 0.085
            ww = w * 0.78
        else:
            zw = z0 + h * 0.52
            ww = w * 0.68
        L.add_box(f'包图_南向带窗_{i + 1}', (cx, cy - d / 2 - 0.006, zw), (ww, 0.014, 0.045), M['WindowGlass'], coll, root)
        # mullions
        for k in range(int(ww / 0.09)):
            xx = cx - ww / 2 + 0.035 + k * 0.09
            if xx < cx + ww / 2 - 0.02:
                L.add_box('包图_窗棂', (xx, cy - d / 2 - 0.013, zw), (0.010, 0.008, 0.045), M['WindowTrim'], coll, root)
    # glazed vertical stair bay facing the lake
    L.add_box('包图_玻璃楼梯间', (-0.03, -0.228, 0.10), (0.18, 0.035, 0.20), M['GlassTeal'], coll, root, bevel=0.006)
    L.add_box('包图_入口雨棚', (-0.03, -0.255, 0.215), (0.27, 0.10, 0.024), M['LibraryIvory'], coll, root, bevel=0.006)
    for xx in (-0.14, 0.08):
        L.add_box('包图_入口立柱', (xx, -0.25, 0.10), (0.022, 0.022, 0.22), M['LibraryIvory'], coll, root)
    L.add_box('包图_台阶一', (-0.03, -0.285, 0.195), (0.40, 0.05, 0.04), M['StoneLight'], coll, root, bevel=0.004)
    L.add_box('包图_台阶二', (-0.03, -0.315, 0.19), (0.49, 0.06, 0.022), M['StoneLight'], coll, root, bevel=0.004)
    root['marker'] = [center[0] - 0.07, center[1] + 0.01, 0.19 + 0.585]
    return root


# --------------------------------------------------------------------------
# 04 — 霍英东体育中心 (white pillow-dome sports hall)
# --------------------------------------------------------------------------
def build_sports_center(M, coll, fonts, center=(-10.75, 6.26)):
    root = L.add_empty('地标_06_霍英东体育中心', (center[0], center[1], 0.19), coll)
    root['landmark'] = '霍英东体育中心——白色充气膜“舒芙蕾”穹顶 + 斜置训练馆'
    # stone plinth
    ob = L.add_cylinder('体育馆_基座', (0, 0, 0.025), 1.0, 0.038, M['StoneLight'], coll, root, vertices=64)
    ob.scale = (0.59, 0.55, 1.0)
    # main body (ellipse wall)
    ob = L.add_cylinder('体育馆_白色外墙', (0, 0, 0.205), 1.0, 0.34, M['WarmWhite'], coll, root, vertices=64)
    ob.scale = (0.535, 0.49, 1.0)
    # ribbon glazing
    ob = L.add_cylinder('体育馆_环窗', (0, 0, 0.155), 1.0, 0.068, M['GlassTeal'], coll, root, vertices=64, smooth=True)
    ob.scale = (0.542, 0.497, 1.0)
    for i in range(16):
        a = 2 * PI * i / 16
        L.add_box('体育馆_环窗竖梃', (0.544 * math.cos(a), 0.499 * math.sin(a), 0.155), (0.015, 0.015, 0.070), M['WindowTrim'], coll, root)
    # overhanging white eave ring
    ob = L.add_cylinder('体育馆_檐口环', (0, 0, 0.385), 1.0, 0.048, M['DomeWhite'], coll, root, vertices=64)
    ob.scale = (0.60, 0.55, 1.0)
    # puffy dome: scalloped membrane
    rx, ry, zbase, H = 0.595, 0.535, 0.405, 0.305
    nr, nt = 18, 72
    verts = [(0, 0, zbase + H)]
    for ir in range(1, nr + 1):
        r = ir / nr
        for it in range(nt):
            th = 2 * PI * it / nt
            x = rx * r * math.cos(th)
            y = ry * r * math.sin(th)
            puff = 0.014 * math.cos(8 * th) * (r ** 1.3) * ((1 - r) ** 0.28)
            z = zbase + H * (1 - r ** 1.9) ** 0.58 + puff
            verts.append((x, y, z))
    faces = []
    for it in range(nt):
        faces.append((0, 1 + it, 1 + (it + 1) % nt))
    for ir in range(1, nr):
        a0 = 1 + (ir - 1) * nt
        b0 = 1 + ir * nt
        for it in range(nt):
            j = (it + 1) % nt
            faces.append((a0 + it, b0 + it, b0 + j, a0 + j))
    L.mesh_obj('体育馆_充气膜穹顶', verts, faces, [M['DomeWhite']], coll, root, smooth=True)
    # fine membrane seams following the lobes
    seam_splines = []
    for k in range(8):
        th = 2 * PI * k / 8
        pts = []
        for q in range(3, nr + 1):
            r = q / nr
            x = rx * r * math.cos(th)
            y = ry * r * math.sin(th)
            puff = 0.014 * math.cos(8 * th) * (r ** 1.3) * ((1 - r) ** 0.28)
            z = zbase + H * (1 - r ** 1.9) ** 0.58 + puff + 0.003
            pts.append((x, y, z))
        seam_splines.append(pts)
    L.add_curve_poly('体育馆_膜缝', seam_splines, 0.004, M['DomeSeam'], coll, root, resolution=0)
    # roof hub
    L.add_cylinder('体育馆_穹顶顶盖', (0, 0, zbase + H + 0.007), 0.045, 0.016, M['DomeSeam'], coll, root, vertices=24)
    # tilted second puff/training hall (soft oval cushion on the north-east flank)
    # an oversized, slightly tilted training-hall cushion pokes out on the
    # north-east flank: the real centre is a pair of white membrane volumes.
    L.add_uv_sphere('体育馆_斜置训练馆', (0.355, 0.155, 0.475), (0.285, 0.255, 0.285), M['DomeWhite'], coll, root, u=40, v=22,
                    rot=(math.radians(12), math.radians(-18), math.radians(24)))
    # three fine meridians over the attached cushion
    lobes = []
    for k in range(3):
        phi = 2 * PI * k / 3 + 0.4
        pts = []
        for q in range(18):
            a = -PI / 2 + PI * q / 17
            # circle meridian in local frame, then approximate the tilt only lightly
            xx = 0.285 * math.cos(a) * math.cos(phi) - 0.255 * math.sin(a) * math.sin(phi) * 0.24
            yy = 0.285 * math.cos(a) * math.sin(phi) + 0.255 * math.sin(a) * math.cos(phi) * 0.24
            pts.append((0.355 + xx + 0.030 * math.sin(a) * 0.55, 0.155 + yy, 0.475 + 0.289 * math.sin(a)))
        lobes.append(pts[:10])
    L.add_curve_poly('体育馆_训练馆膜缝', lobes, 0.0045, M['DomeSeam'], coll, root, resolution=1)
    # main entrance on the south side
    L.add_box('体育馆_入口玻璃', (0, -0.478, 0.17), (0.33, 0.045, 0.19), M['GlassTeal'], coll, root, bevel=0.008)
    L.add_box('体育馆_入口雨棚', (0, -0.535, 0.32), (0.48, 0.16, 0.050), M['DomeWhite'], coll, root, bevel=0.014)
    L.add_box('体育馆_雨棚金边', (0, -0.617, 0.32), (0.48, 0.014, 0.018), M['RidgeGold'], coll, root)
    for sx in (-1, 1):
        L.add_box('体育馆_入口柱', (sx * 0.21, -0.57, 0.19), (0.032, 0.032, 0.24), M['WarmWhite'], coll, root)
    for i, (w, yy, hh) in enumerate([(0.50, -0.63, 0.035), (0.60, -0.67, 0.025), (0.70, -0.71, 0.018)]):
        L.add_box('体育馆_入口台阶', (0, yy, 0.025 + hh / 2 + 0.01), (w, 0.065, hh), M['StoneLight'], coll, root, bevel=0.003)
    root['marker'] = [center[0], center[1], 0.19 + zbase + H + 0.02]
    return root


# --------------------------------------------------------------------------
# 05 — 思源门 (sweeping white arch gate)
# --------------------------------------------------------------------------
def build_siyuan_gate(M, coll, fonts, center=(-8.20, -4.72)):
    root = L.add_empty('地标_05_思源门', (center[0], center[1], 0.19), coll)
    root['landmark'] = '思源门——两根弧形白色拱梁汇成的“人”字形校门桥（俗称“拖鞋门”）'
    # paved forecourt
    L.add_box('思源门_石铺地', (0, 0.02, 0.012), (0.70, 0.37, 0.024), M['StoneLight'], coll, root, bevel=0.020)
    # crosswalk stripes
    for i in range(8):
        L.add_box('思源门_斑马线', (-0.28 + i * 0.08, -0.17, 0.026), (0.042, 0.075, 0.006), M['CreamLetter'], coll, root)

    def arch_point(s, A, H, y0, sweep, zbase):
        x = -A * math.cos(PI * s)
        z = zbase + H * (math.sin(PI * s) ** 0.92)
        y = y0 + sweep * (math.sin(PI * s) ** 1.1)
        return (x, y, z)

    # main ribbon arch
    n = 47
    pts = [arch_point(i / (n - 1), 0.28, 0.755, -0.035, 0.18, 0.024) for i in range(n)]
    radii = [0.027 + 0.016 * (abs(math.cos(PI * i / (n - 1))) ** 1.25) for i in range(n)]
    L.add_tube_from_points('思源门_主拱梁', pts, radii, 12, M['WhiteSculpture'], coll, root)
    # secondary inner ribbon slightly behind, to make the double arc
    n2 = 37
    pts2 = [arch_point(i / (n2 - 1), 0.225, 0.64, -0.015, 0.32, 0.026) for i in range(n2)]
    radii2 = [0.018 + 0.011 * (abs(math.cos(PI * i / (n2 - 1))) ** 1.2) for i in range(n2)]
    L.add_tube_from_points('思源门_副拱梁', pts2, radii2, 10, M['WhiteSculpture'], coll, root)

    # fan of seven slender stays from the arch down to the side plinths
    stay_s = [0.13, 0.22, 0.31, 0.40, 0.60, 0.69, 0.78, 0.87]
    splines = []
    for i, s in enumerate(stay_s):
        p = arch_point(s, 0.28, 0.755, -0.035, 0.18, 0.024)
        if s < 0.5:
            a = (-0.33, -0.03 + 0.04 * s, 0.034)
        else:
            a = (0.33, -0.03 + 0.04 * (1 - s), 0.034)
        splines.append([(p[0], p[1] - 0.022, p[2] - 0.015), a])
    L.add_curve_poly('思源门_七根斜拉索', splines, 0.0042, M['WindowTrim'], coll, root, resolution=1)
    # foot blocks
    for sx in (-1, 1):
        L.add_box('思源门_拱脚', (sx * 0.284, -0.035, 0.035), (0.075, 0.105, 0.048), M['WhiteSculpture'], coll, root, bevel=0.010)

    # crimson medallion with a gold rim at the apex
    apex = arch_point(0.5, 0.28, 0.755, -0.035, 0.18, 0.024)
    L.add_cylinder('思源门_拱顶徽章金圈', (0, apex[1] - 0.024, apex[2]), 0.063, 0.018, M['RidgeGold'], coll, root, vertices=32, rot=(PI / 2, 0, 0))
    L.add_cylinder('思源门_拱顶徽章', (0, apex[1] - 0.038, apex[2]), 0.051, 0.018, M['Crimson'], coll, root, vertices=32, rot=(PI / 2, 0, 0))
    L.add_text('思源门_拱顶徽章字', 'SJTU', (0, apex[1] - 0.048, apex[2]), 0.036, M['GoldLeaf'], coll, font=fonts['latin'],
               extrude=0.002, align_x='CENTER', align_y='CENTER', rotation=(PI / 2, 0, 0), parent=root)

    # upright name stone just outside the right arch foot, set a little forward
    # on the boundary apron so that it reads clearly in front of the neighbouring
    # college building instead of hiding behind it.
    bx, by = 0.430, -0.095
    L.add_box('思源门_校名碑座', (bx, by, 0.028), (0.124, 0.085, 0.056), M['StoneLight'], coll, root, bevel=0.008)
    L.add_box('思源门_校名碑', (bx, by, 0.185), (0.095, 0.048, 0.28), M['StoneLight'], coll, root, bevel=0.008)
    L.add_box('思源门_校名碑碑帽', (bx, by, 0.323), (0.118, 0.062, 0.030), M['StoneLight'], coll, root, bevel=0.006)
    L.add_text('思源门_校名碑字', '思源门', (bx, by - 0.026, 0.185), 0.044, M['Crimson'], coll,
               font=fonts['zh_medium'], extrude=0.003, align_x='CENTER', align_y='CENTER', rotation=(PI / 2, 0, 0), parent=root)

    # small flag-like side wings? low granite walls
    for sx in (-1, 1):
        L.add_box('思源门_矮墙', (sx * 0.375, 0.07, 0.055), (0.030, 0.28, 0.110), M['StoneLight'], coll, root, bevel=0.006)
    root['marker'] = [center[0] + bx, center[1] + by, 0.19 + 0.338]
    return root


# --------------------------------------------------------------------------
# 07 — 南大门 · 凯旋门 (triumphal stone gate)
# --------------------------------------------------------------------------
def build_south_gate(M, coll, fonts, center=(6.94, -4.72)):
    root = L.add_empty('地标_07_南大门_凯旋门', (center[0], center[1], 0.19), coll)
    root['landmark'] = '南大门（凯旋门）——东区中轴线南端的石构拱门与柱廊'
    # forecourt and spreading steps
    L.add_box('凯旋门_广场石铺', (0, -0.015, 0.011), (0.96, 0.40, 0.022), M['StoneLight'], coll, root, bevel=0.012)
    for i, (w, yy, hh) in enumerate([(0.68, -0.24, 0.032), (0.78, -0.285, 0.022), (0.88, -0.33, 0.013)]):
        L.add_box('凯旋门_台阶', (0, yy, hh / 2), (w, 0.074, hh), M['StoneLight'], coll, root, bevel=0.004)
    # main stone block
    L.add_box('凯旋门_主门石构', (0, 0, 0.285), (0.42, 0.22, 0.53), M['ArchStone'], coll, root, bevel=0.009)
    # arch shadow both faces
    arch = _arch_poly(0.088, 0.265, 0.035)
    _mesh_xz_prism('凯旋门_南面拱洞', arch, -0.116, -0.110, M['ArchShadow'], coll, root)
    _mesh_xz_prism('凯旋门_北面拱洞', arch, 0.110, 0.116, M['ArchShadow'], coll, root)
    # stone arch trim outline
    for yy, sign in ((-0.121, -1), (0.121, 1)):
        pts = [(p[0], yy, p[1]) for p in arch] + [(arch[0][0], yy, arch[0][1])]
        L.add_curve_poly('凯旋门_拱券线脚', [pts], 0.010, M['ArchStoneLight'], coll, root, cyclic=True, resolution=1)
    # horizontal bands and cornice
    for zz in (0.05, 0.445):
        L.add_box('凯旋门_石腰线', (0, 0, zz), (0.442, 0.236, 0.025), M['ArchStoneLight'], coll, root, bevel=0.004)
    L.add_box('凯旋门_挑檐', (0, 0, 0.566), (0.52, 0.28, 0.040), M['ArchStoneLight'], coll, root, bevel=0.006)
    L.add_box('凯旋门_阁楼层', (0, 0, 0.615), (0.39, 0.21, 0.060), M['ArchStone'], coll, root, bevel=0.005)
    L.add_box('凯旋门_女儿墙', (0, 0, 0.665), (0.45, 0.24, 0.035), M['ArchStoneLight'], coll, root, bevel=0.005)
    # central inscription plaque (gold on deep red) — facing the viewer (world -Y)
    L.add_box('凯旋门_牌匾', (0, -0.116, 0.49), (0.25, 0.022, 0.060), M['EastRedDeep'], coll, root, bevel=0.004)
    L.add_box('凯旋门_牌匾金边', (0, -0.108, 0.49), (0.265, 0.014, 0.075), M['RidgeGold'], coll, root, bevel=0.003)
    L.add_box('凯旋门_牌匾芯', (0, -0.116, 0.49), (0.247, 0.016, 0.058), M['EastRedDeep'], coll, root)
    L.add_text('凯旋门_牌匾字', '交通大学', (0, -0.127, 0.49), 0.046, M['GoldLeaf'], coll, font=fonts['zh_medium'],
               extrude=0.002, align_x='CENTER', align_y='CENTER', rotation=(PI / 2, 0, 0), parent=root)
    # side colonnades
    for sx in (-1, 1):
        for dx in (0.305, 0.415):
            x = sx * dx
            L.add_box('凯旋门_柱础', (x, 0, 0.039), (0.058, 0.155, 0.052), M['ArchStoneLight'], coll, root, bevel=0.005)
            L.add_cylinder('凯旋门_柱身', (x, -0.04, 0.19), 0.021, 0.29, M['ArchStoneLight'], coll, root, vertices=16)
            L.add_box('凯旋门_柱头', (x, -0.04, 0.345), (0.060, 0.060, 0.035), M['ArchStone'], coll, root, bevel=0.004)
        L.add_box('凯旋门_柱廊额枋', (sx * 0.36, -0.04, 0.393), (0.25, 0.14, 0.064), M['ArchStone'], coll, root, bevel=0.006)
        L.add_box('凯旋门_柱廊压顶', (sx * 0.36, -0.04, 0.434), (0.27, 0.17, 0.020), M['ArchStoneLight'], coll, root, bevel=0.003)
    root['marker'] = [center[0], center[1], 0.19 + 0.685]
    return root


# --------------------------------------------------------------------------
# Lake sculpture: 迸发的力量 (three white sails)
# --------------------------------------------------------------------------
def build_lake_sails(M, coll, center=(-8.25, -1.50)):
    root = L.add_empty('地标_04_思源湖_迸发的力量', (center[0], center[1], 0.191), coll)
    root['landmark'] = '思源湖心雕塑“迸发的力量”——三片鼓起的白色风帆'
    # round base seen just above water
    L.add_cylinder('思源湖_雕塑基座', (0, 0, 0.014), 0.115, 0.024, M['StoneLight'], coll, root, vertices=36)
    # three leaning white sails
    for i in range(3):
        a = 2 * PI * i / 3 + 0.35
        cx, cy = 0.055 * math.cos(a), 0.055 * math.sin(a)
        L.add_uv_sphere('思源湖_风帆', (cx, cy, 0.115), (0.148, 0.028, 0.125), M['WhiteSculpture'], coll, root,
                        u=28, v=16, rot=(0.12 * math.sin(a), 0.35, a))
    # small white crest
    L.add_uv_sphere('思源湖_风帆心', (0, 0, 0.20), (0.035, 0.035, 0.115), M['WhiteSculpture'], coll, root, u=16, v=12)
    return root
