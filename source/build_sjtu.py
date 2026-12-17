"""Build the SJTU Minhang Campus architectural diorama in Blender 5.2 LTS.

Usage:
  Blender -b --factory-startup --python build_sjtu.py -- [--preview] [--no-render]

Everything is generated procedurally from the prepared OSM dataset, so the
.blend is a normal editable Blender scene with named objects and collections.
"""
import bpy
import bmesh
import sys
import os
import json
import math
import random
import hashlib
import time
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import diorama_lib as L
import landmarks as LM

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
PREVIEW = '--preview' in ARGS
NO_RENDER = '--no-render' in ARGS

DATA = json.load(open(os.path.join(HERE, 'model_data.json'), encoding='utf-8'))
FLAT = json.load(open(os.path.join(HERE, 'flat_layers.json'), encoding='utf-8'))
TREES = json.load(open(os.path.join(HERE, 'trees.json'), encoding='utf-8'))

Z_TOP_PLATE = 0.075
Z_TERRAIN = 0.176
Z_FLOOR = 0.190
Z_GREEN = 0.1780
Z_BANK = 0.1792
Z_WATER = 0.1810
Z_SPORT = 0.1800
Z_SPORT_OVER = 0.1820
Z_FIELD = 0.1842
Z_PATH = 0.1832
Z_LANE = 0.1852
Z_LOCAL = 0.1870
Z_ARTERIAL = 0.1890
FLOOR_STUDIO = -1.39


# =====================================================================
# scene bootstrap
# =====================================================================
def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = '上海交通大学闵行校区 · 立体沙盘'
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.0
    scene['title'] = '上海交通大学闵行校区 · 校园立体沙盘'
    scene['说明了_scale'] = '1 Blender单位 = 100 m（横向）；建筑高度做了2.5倍左右的示意性夸张。'
    scene['地理数据'] = '© OpenStreetMap contributors · ODbL 1.0 · 校园边界 OSM way 288249651'
    scene['说明'] = '风格化建筑模型，不是测绘或工程成果；标志性建筑为参考照片后的手工再创作。'

    scene.render.engine = 'BLENDER_EEVEE'
    scene.eevee.taa_render_samples = 32 if PREVIEW else 80
    scene.eevee.taa_samples = 16
    try:
        scene.eevee.use_raytracing = True
        scene.eevee.ray_tracing_method = 'SCREEN'
        scene.eevee.use_fast_gi = True
        scene.eevee.fast_gi_method = 'GLOBAL_ILLUMINATION'
        scene.eevee.fast_gi_ray_count = 2
        scene.eevee.fast_gi_step_count = 8
        scene.eevee.shadow_ray_count = 2
        scene.eevee.shadow_step_count = 6
        scene.eevee.use_shadows = True
    except Exception as e:
        print('EEVEE setting note:', e)
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
    scene.render.resolution_x = 2400
    scene.render.resolution_y = 1600
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = 1.0
    scene.render.pixel_aspect_y = 1.0
    scene.render.fps = 24
    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except Exception as e:
        print('color management note', e)
    scene.view_settings.exposure = -0.28
    scene.view_settings.gamma = 1.0

    # world light / background
    w = bpy.data.worlds.new('摄影棚_柔和天光')
    w.use_nodes = True
    scene.world = w
    nt = w.node_tree
    bg = next(n for n in nt.nodes if n.type == 'BACKGROUND')
    bg.inputs['Color'].default_value = L.hex_rgba('#BCC7CA')
    bg.inputs['Strength'].default_value = 0.40
    return scene


def load_fonts():
    paths = {
        'zh_body': '/System/Library/Fonts/Hiragino Sans GB.ttc',
        'zh_medium': '/System/Library/Fonts/STHeiti Medium.ttc',
        'latin': '/System/Library/Fonts/Avenir Next.ttc',
    }
    fonts = {}
    for key, path in paths.items():
        f = bpy.data.fonts.load(path)
        try:
            f.pack()
        except Exception as e:
            print('font pack note:', e)
        fonts[key] = f
    return fonts


# =====================================================================
# plinth, ground, layered cartography
# =====================================================================
def build_plinth(M, coll):
    # foot shadow slab
    foot = L.add_prism('展台_底脚线', L.rounded_rect(30.14, 20.34, 0.66, 10), -1.39, -1.26,
                       M['WalnutFoot'], M['WalnutFoot'], coll, bevel=0.035, bottom=True)
    foot.modifiers[-1].segments = 3
    # main walnut body
    body = L.add_prism('展台_胡桃木台座', L.rounded_rect(30.0, 20.2, 0.58, 12), -1.26, 0.0,
                       M['Walnut'], M['Walnut'], coll, bevel=0.065, bottom=False)
    body.modifiers[-1].segments = 4
    body.modifiers[-1].harden_normals = True
    # vellum top surface
    plate = L.add_prism('展台_暖白卡纸面', L.rounded_rect(29.48, 19.66, 0.42, 10), 0.0, Z_TOP_PLATE,
                        M['Vellum'], M['Vellum'], coll, bevel=0.018)
    plate.modifiers[-1].segments = 3
    # brass inlay line around the vellum surface
    rp = L.rounded_rect(29.29, 19.47, 0.405, 12)
    L.add_curve_poly('展台_黄铜嵌线', [[(x, y, Z_TOP_PLATE + 0.0015) for x, y in rp]], 0.006, M['Brass'], coll,
                     cyclic=True, resolution=2)
    # subtle secondary line just inside the top edge of the walnut
    rp2 = L.rounded_rect(30.03, 20.23, 0.59, 12)
    L.add_curve_poly('展台_黄铜外缘', [[(x, y, -0.012) for x, y in rp2]], 0.010, M['Brass'], coll,
                     cyclic=True, resolution=2)


def _tri_layer(name, key, z, mat, coll):
    ts = FLAT[key]['tris']
    if not ts:
        return None
    verts = []
    faces = []
    for t in ts:
        x1, y1, x2, y2, x3, y3 = t
        # enforce a CCW triangle so the normal points up
        if (x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1) < 0:
            x2, y2, x3, y3 = x3, y3, x2, y2
        i = len(verts)
        verts.extend([(x1, y1, z), (x2, y2, z), (x3, y3, z)])
        faces.append((i, i + 1, i + 2))
    ob = L.mesh_obj(name, verts, faces, [mat], coll)
    ob['triangles'] = len(faces)
    return ob


def build_terrain(M, coll):
    # slightly enlarged footprint = a warm cream cut-paper rim around the campus
    bd = DATA['boundary']
    cx = sum(p[0] for p in bd) / len(bd)
    cy = sum(p[1] for p in bd) / len(bd)
    rim_ring = [(cx + (x - cx) * 1.0072, cy + (y - cy) * 1.0122) for x, y in bd]
    terrain = L.add_prism('校园地形_象牙色切纸基底', rim_ring, 0.0, 0.101, M['TerrainEdge'], M['TerrainBase'], coll, bevel=0.018)
    terrain.modifiers[-1].segments = 2
    terrain.location.z = Z_TOP_PLATE
    terrain['说明'] = '校园轮廓来自 OpenStreetMap way 288249651；外缘略作扩展形成浅色纸边。'

    cfg = [
        ('绿地_草坪与花园', 'green_grass', Z_GREEN, 'Grass'),
        ('绿地_林地与树丛', 'green_wood', Z_GREEN + 0.0008, 'WoodGreen'),
        ('农场_试验田', 'green_farm', Z_GREEN + 0.0003, 'FarmLand'),
        ('河岸_浅色石护岸', 'bank', Z_BANK, 'SandBank'),
        ('水岸_湖池与校河', 'water', Z_WATER, 'Water'),
        ('体育场_塑胶跑道', 'tracks', Z_SPORT, 'Track'),
        ('体育场_足球场', 'pitch_soccer', Z_SPORT_OVER, 'Soccer'),
        ('体育场_网球场', 'pitch_tennis', Z_SPORT_OVER, 'Tennis'),
        ('体育场_篮球场', 'pitch_basketball', Z_SPORT_OVER, 'Basketball'),
        ('体育场_棒球场', 'pitch_baseball', Z_SPORT_OVER, 'Baseball'),
        ('体育场_沙坑与投掷区', 'pitch_sand', Z_SPORT_OVER, 'PitchSand'),
        ('体育场_其他运动场地', 'pitch_other', Z_SPORT_OVER, 'PitchOther'),
        ('体育场_跑道分道线', 'track_lanes', Z_FIELD, 'FieldLine'),
        ('体育场_球场标线', 'pitch_lines', Z_FIELD + 0.0003, 'FieldLine'),
        ('步道_校园小径', 'road_path', Z_PATH, 'RoadPath'),
        ('校道_内部服务道路', 'road_lane', Z_LANE, 'RoadLane'),
        ('校道_生活区道路', 'road_local', Z_LOCAL, 'RoadLocal'),
        ('校道_城市界面道路', 'road_arterial', Z_ARTERIAL, 'RoadArterial'),
    ]
    for name, key, z, mk in cfg:
        _tri_layer(name, key, z, M[mk], coll)


# =====================================================================
# generic buildings from OSM footprints
# =====================================================================
ROOF_FOR = {
    'Terracotta': 'RoofTaupe', 'TerracottaLight': 'RoofSlate', 'Ivory': 'RoofClay',
    'WarmWhite': 'RoofClay', 'SlateBlue': 'RoofDark', 'Honey': 'RoofRust',
    'HoneyLight': 'RoofClay', 'Stone': 'RoofTaupe',
}


def _h01(seed):
    return int(hashlib.md5(seed.encode('utf-8')).hexdigest()[:8], 16) / 0xFFFFFFFF


def pick_building_materials(b):
    r = _h01(str(b['id']))
    x = b['centroid'][0]
    cat = b['category']
    # The three historic teaching halls around Siyuan Lake are red brick
    # with pale stone cornices in reality; keep them recognisable.
    if b.get('name') in ('上院', '中院', '下院', '东下院'):
        return 'Terracotta', 'RoofCream'
    if cat == 'living':
        body = 'Honey' if r < 0.60 else ('HoneyLight' if r < 0.82 else ('Ivory' if r < 0.93 else 'TerracottaLight'))
    elif cat == 'public':
        body = 'SlateBlue' if r < 0.45 else ('WarmWhite' if r < 0.75 else 'Ivory')
    elif cat == 'academic':
        if x < 0.4:
            body = 'Terracotta' if r < 0.46 else ('TerracottaLight' if r < 0.63 else ('Ivory' if r < 0.80 else ('WarmWhite' if r < 0.91 else 'SlateBlue')))
        else:
            body = 'Ivory' if r < 0.34 else ('WarmWhite' if r < 0.51 else ('SlateBlue' if r < 0.73 else ('Terracotta' if r < 0.87 else 'TerracottaLight')))
    else:
        body = 'Stone' if r < 0.6 else 'Ivory'
    return body, ROOF_FOR[body]


def build_generic_buildings(M, bcoll, bldg_root):
    cats = {
        'academic': ('02a_教学科研 · Academic', '教学科研'),
        'living': ('02b_学生生活 · Living', '学生生活'),
        'public': ('02c_文体公共 · Culture', '文体公共'),
        'service': ('02d_校园服务 · Services', '校园服务'),
    }
    cc = {}
    for k, (name, _) in cats.items():
        cc[k] = L.new_col(name, bldg_root)
    count = 0
    for b in DATA['buildings']:
        cmain, cshort = cats[b['category']]
        coll = cc[b['category']]
        body_key, roof_key = pick_building_materials(b)
        body = M[body_key]; roof = M[roof_key]
        h = float(b['height'])
        base_name = b['name'] if b['name'] else f"无名建筑_{b['id']}"
        for ip, ring in enumerate(b['polygons']):
            if len(ring) < 3:
                continue
            name = base_name if len(b['polygons']) == 1 else f"{base_name}_{ip + 1}"
            bev = 0.008 if b['area'] > 0.055 else 0.004
            ob = L.add_prism(name, ring, 0.0, h, body, roof, coll, bevel=bev)
            ob.location.z = Z_FLOOR
            ob['osm_id'] = b['id']
            ob['类别'] = cshort
            ob['建筑类型'] = b['type']
            ob['高度_示意单位'] = round(h, 3)
            if b['name']:
                ob['name_zh'] = b['name']
            count += 1

        # small rooftop plant for compact, sizable buildings
        r = _h01(str(b['id']) + '-roof')
        if b['area'] > 0.06 and b['height'] > 0.32 and len(b['polygons']) == 1 and len(b['polygons'][0]) <= 14 and r < 0.56:
            ring = b['polygons'][0]
            xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
            w = max(xs) - min(xs); d = max(ys) - min(ys)
            if w * d > 0.001 and b['area'] / (w * d) > 0.68:
                bx, by = b['centroid']
                sx = min(0.12, w * 0.22); sy = min(0.10, d * 0.25); ht = min(0.075, max(0.028, h * 0.18))
                mat = M['WindowTrim'] if r < 0.25 else (M['RoofTaupe'] if r < 0.65 else M['WarmWhite'])
                ob = L.add_box(base_name + '_屋顶机房', (bx, by, Z_FLOOR + h + ht / 2), (sx, sy, ht), mat, coll, bevel=0.005)
                ob['说明'] = '屋顶设备 / 采光井示意'
    print('generic building objects:', count)
    return cc


# =====================================================================
# trees: low-poly canopy blobs grouped by palette
# =====================================================================
def _ico_template(subdiv=2):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    bm.verts.ensure_lookup_table()
    vs = [v.co.copy() for v in bm.verts]
    fs = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return vs, fs


def build_trees(M, coll, p_coll):
    tpl_v, tpl_f = _ico_template(2)
    kind_mat = {'sage': 'TreeSage', 'deep': 'TreeDeep', 'light': 'TreeLight', 'gold': 'TreeGold', 'cherry': 'TreeCherry'}
    base_r = {'sage': 0.066, 'deep': 0.070, 'light': 0.063, 'gold': 0.056, 'cherry': 0.056}
    buckets = {k: {'v': [], 'f': []} for k in kind_mat}
    trunk_v = []; trunk_f = []
    rng = random.Random(1896)

    def add_ico(bucket, cx, cy, cz, rx, ry, rz, rot):
        start = len(buckets[bucket]['v'])
        ca, sa = math.cos(rot), math.sin(rot)
        for v in tpl_v:
            x, y, z = v.x * rx, v.y * ry, v.z * rz
            buckets[bucket]['v'].append((cx + x * ca - y * sa, cy + x * sa + y * ca, cz + z))
        for f in tpl_f:
            buckets[bucket]['f'].append(tuple(start + i for i in f))

    def add_trunk(cx, cy, h, rad, z0):
        segs = 6
        start = len(trunk_v)
        for k in range(segs):
            a = 2 * math.pi * k / segs
            trunk_v.append((cx + rad * math.cos(a), cy + rad * math.sin(a), z0))
            trunk_v.append((cx + rad * 0.8 * math.cos(a), cy + rad * 0.8 * math.sin(a), z0 + h))
        for k in range(segs):
            a = start + k * 2; b = start + ((k + 1) % segs) * 2
            trunk_f.append((a, b, b + 1, a + 1))

    for i, t in enumerate(TREES['trees']):
        kind = t['kind']; S = t['size']
        r = base_r[kind] * S * rng.uniform(0.92, 1.10)
        rz = r * rng.uniform(0.82, 0.98)
        trunk_h = 0.072 + 0.045 * S
        cx, cy = t['x'], t['y']
        # slight measure to keep canopies from covering plot neighbours too much
        cz = Z_FLOOR + trunk_h + rz * 0.72
        rot = rng.uniform(0, 2 * math.pi)
        add_ico(kind, cx, cy, cz, r, r * rng.uniform(0.88, 1.04), rz, rot)
        if rng.random() < 0.48:
            a = rng.uniform(0, 2 * math.pi); d = r * rng.uniform(0.42, 0.68)
            rr = r * rng.uniform(0.55, 0.74)
            add_ico(kind, cx + math.cos(a) * d, cy + math.sin(a) * d, cz - rz * rng.uniform(0.22, 0.38),
                    rr, rr * 0.94, rr * 0.82, rot + 1.0)
        add_trunk(cx, cy, trunk_h + rz * 0.25, 0.0095 * S + rng.uniform(0.000, 0.003), Z_FLOOR - 0.003)

    for kind, bk in buckets.items():
        if not bk['f']:
            continue
        ob = L.mesh_obj('树冠_' + {'sage': '鼠尾草绿', 'deep': '深林绿', 'light': '嫩叶绿', 'gold': '银杏金', 'cherry': '樱花粉'}[kind],
                        bk['v'], bk['f'], [M[kind_mat[kind]]], coll, smooth=True)
        ob['tree_count'] = sum(1 for t in TREES['trees'] if t['kind'] == kind)
        ob['说明'] = '与主干合并为可独立隐藏的树木图层；为低多边形风格化行道树/庭园树。'
    if trunk_f:
        ob = L.mesh_obj('树干_全部乔木', trunk_v, trunk_f, [M['TreeTrunk']], coll, smooth=True)
    print('trees built:', len(TREES['trees']), TREES['stats'])


# =====================================================================
# typography, index markers, compass, scale bar, credits
# =====================================================================
def add_flat_label(coll, fonts, M, name, body, x, baseline, size, mat, font_key='zh_body', extrude=0.003, spacing=1.0):
    return L.add_text(name, body, (x, baseline, Z_TOP_PLATE + 0.006), size, mat, coll, font=fonts[font_key],
                      extrude=extrude, align_x='LEFT', align_y='BOTTOM_BASELINE', spacing=spacing)


def measure_text(ob):
    bpy.context.view_layer.update()
    return ob.dimensions.x


def build_typography(M, fonts, coll):
    ink = M['Ink']; muted = M['InkMuted']; crimson = M['Crimson']; brass = M['Brass']; cream = M['CreamLetter']

    # slender cinnabar bookmark on the left edge of the title block
    L.add_box('题签_朱砂竖线', (-14.40, -7.35, Z_TOP_PLATE + 0.008), (0.070, 1.29, 0.014), crimson, coll, bevel=0.004)

    # overline
    add_flat_label(coll, fonts, M, '题签_英文眉题', 'SHANGHAI JIAO TONG UNIVERSITY   ·   EST. 1896   ·   MINHANG CAMPUS',
                   -14.14, -6.95, 0.195, crimson, 'latin', 0.002, spacing=1.06)
    # main title
    t = add_flat_label(coll, fonts, M, '题签_主标题', '上海交通大学 · 闵行校区', -14.17, -8.05, 0.90, ink, 'zh_medium', 0.010, spacing=1.0)
    tw = measure_text(t)
    print('TITLE width', round(tw, 3), 'endx', round(-14.17 + tw, 2))
    # subtitle
    sub = add_flat_label(coll, fonts, M, '题签_副标题', '东川路 800 号   ·   饮水思源，爱国荣校   ·   校园立体沙盘',
                         -14.14, -8.52, 0.25, muted, 'zh_body', 0.003, spacing=1.0)
    print('SUBTITLE width', round(measure_text(sub), 2))
    # fine credit line
    credit = add_flat_label(coll, fonts, M, '题签_数据署名', '地理底图 © OpenStreetMap contributors (ODbL)  ·  建筑与地标为写意再创作，非测绘成果',
                            -14.14, -9.19, 0.15, muted, 'zh_body', 0.002)

    # -------- legend block --------
    x0 = -1.55
    h1 = add_flat_label(coll, fonts, M, '图例_标题', '图例 / KEY', x0, -6.95, 0.22, crimson, 'zh_medium', 0.003, spacing=1.02)
    # small rule under heading
    L.add_box('图例_下划线', (x0 + 0.34, -7.10, Z_TOP_PLATE + 0.007), (0.68, 0.016, 0.010), crimson, coll)
    legend = [('Terracotta', '教学科研'), ('Honey', '学生生活'), ('SlateBlue', '文体公共'),
              ('Water', '水系'), ('Grass', '生态绿地')]
    x = x0
    y_text = -7.58
    for i, (mk, label) in enumerate(legend):
        L.add_box('图例_色块_' + label, (x + 0.10, y_text + 0.085, Z_TOP_PLATE + 0.009), (0.19, 0.19, 0.014),
                  M[mk], coll, bevel=0.028)
        tx = add_flat_label(coll, fonts, M, '图例_文字_' + label, label, x + 0.27, y_text, 0.225, ink, 'zh_body', 0.003)
        x += 0.27 + measure_text(tx) + 0.27
    print('legend end x', round(x, 2))
    note = add_flat_label(coll, fonts, M, '图例_注释', '266 个真实建筑底图  ·  7 处手工地标  ·  建筑高度为示意性夸张',
                          x0, -8.20, 0.17, muted, 'zh_body', 0.002)

    # -------- landmark index --------
    lx = 5.95
    h2 = add_flat_label(coll, fonts, M, '地标索引_标题', '地标索引 / LANDMARKS', lx, -6.95, 0.22, crimson, 'zh_medium', 0.003, spacing=1.02)
    L.add_box('地标索引_下划线', (lx + 0.46, -7.10, Z_TOP_PLATE + 0.007), (0.92, 0.016, 0.010), crimson, coll)
    items = ['01  东大门 · 紫气东来', '02  新图书馆', '03  包玉刚图书馆', '04  思源湖 · 迸发的力量',
             '05  思源门', '06  霍英东体育中心', '07  南大门 · 凯旋门', '08  上院 · 中院 · 下院']
    cols = [lx, 10.05]
    row0 = -7.55
    step = 0.375
    for idx, txt in enumerate(items):
        cx = cols[idx // 4]; cy = row0 - (idx % 4) * step
        add_flat_label(coll, fonts, M, '地标索引_' + txt[:2], txt, cx, cy, 0.25,
                       ink if idx % 4 else ink, 'zh_body', 0.003, spacing=1.0)

    # -------- compass and graphic scale (top margin) --------
    # compass
    ccx, ccy = 13.78, 8.82
    rr = 0.31
    circle = [(ccx + rr * math.cos(2 * math.pi * i / 64), ccy + rr * math.sin(2 * math.pi * i / 64), Z_TOP_PLATE + 0.008) for i in range(64)]
    L.add_curve_poly('指北针_外圈', [circle], 0.008, ink, coll, cyclic=True, resolution=1)
    nvec = Vector((math.sin(math.radians(20)), math.cos(math.radians(20)), 0.0))
    rvec = Vector((nvec.y, -nvec.x, 0.0))
    def cp(v, z=Z_TOP_PLATE + 0.010):
        return (v.x, v.y, z)
    center = Vector((ccx, ccy, Z_TOP_PLATE + 0.010))
    n_tip = center + nvec * 0.26
    s_tip = center - nvec * 0.15
    wN = 0.072
    verts = [cp(center + rvec * wN), cp(n_tip), cp(center - rvec * wN), cp(center), cp(s_tip)]
    faces = [(0, 1, 3), (3, 1, 2), (3, 2, 4), (0, 3, 4)]  # two slender diamonds
    # easier: two triangles per half
    verts = [cp(center + rvec * wN), cp(n_tip), cp(center), cp(center - rvec * wN), cp(center), cp(center + rvec * wN), cp(s_tip)]
    faces = [(0, 1, 2), (2, 1, 3), (4, 5, 6), (2, 4, 6), (2, 6, 5)]  # not relied on visually beyond top side
    # build a clean four-triangle needle instead
    vv = [cp(center + rvec * wN), cp(n_tip), cp(center), cp(center - rvec * wN), cp(s_tip)]
    ff = [(0, 1, 2), (1, 3, 2), (2, 3, 4)]
    arrow = L.mesh_obj('指北针_朱砂北针', vv[:3] + [vv[1], vv[3], vv[2]], [(0, 1, 2), (3, 4, 5)], [crimson], coll)
    vv2 = [cp(center - rvec * wN), cp(center + rvec * wN), cp(s_tip)]
    L.mesh_obj('指北针_浅色南针', vv2, [(0, 1, 2)], [M['Stone']], coll)
    # N marker near arrow tip
    nt = nvec * 0.46
    L.add_text('指北针_N', 'N', (ccx + nt.x, ccy + nt.y, Z_TOP_PLATE + 0.006), 0.185, ink, coll, fonts['latin'],
               extrude=0.003, align_x='CENTER', align_y='CENTER')
    # scale bar 0-100 m: 1 BU=100 m, four alternating 25 m blocks
    sbx, sby = -13.55, 9.06
    seg = 0.25
    L.add_box('比例尺_底线', (sbx + 0.5, sby - 0.016, Z_TOP_PLATE + 0.007), (1.04, 0.055, 0.012), M['Vellum'], coll)
    for i in range(4):
        L.add_box(f'比例尺_段_{i}', (sbx + seg * (i + 0.5), sby, Z_TOP_PLATE + 0.014), (seg, 0.055, 0.013),
                  ink if i % 2 == 0 else crimson, coll)
    for txt, dx in [('0', 0.0), ('50', 0.5), ('100 m', 1.0)]:
        L.add_text('比例尺_注记_' + txt, txt, (sbx + dx, sby - 0.105, Z_TOP_PLATE + 0.006), 0.13, ink, coll, fonts['latin'],
                   extrude=0.001, align_x='CENTER', align_y='TOP')
    # tiny north-up caption
    L.add_text('比例尺_说明', '比例尺（横向）', (sbx + 0.50, sby + 0.087, Z_TOP_PLATE + 0.006), 0.140, muted, coll, fonts['zh_body'],
               extrude=0.001, align_x='CENTER', align_y='BOTTOM_BASELINE')


def build_badge(num, label, pos, M, fonts, coll, show_label=False, scale=1.16):
    """Small crimson enamel map marker with a cream numeral."""
    x, y, z = pos
    # base gold ring + red enamel top
    L.add_cylinder('编号牌_' + num + '_金边', (x, y, z + 0.011), 0.113 * scale, 0.020, M['GoldLeaf'], coll, vertices=36, smooth=True)
    L.add_cylinder('编号牌_' + num + '_珐琅', (x, y, z + 0.023), 0.098 * scale, 0.022, M['Crimson'], coll, vertices=36, smooth=True)
    L.add_text('编号牌_' + num + '_数字', num, (x, y, z + 0.035), 0.154 * scale, M['CreamLetter'], coll, fonts['latin'],
               extrude=0.0015, align_x='CENTER', align_y='CENTER')
    # optional very tiny label under the badge on the map
    if show_label:
        pass


def build_markers(M, fonts, coll, landmarks):
    nl_marker = landmarks['new_library'].get('marker')
    bao_marker = landmarks['bao_library'].get('marker')
    sy_marker = landmarks['siyuan_gate'].get('marker')
    sp_marker = landmarks['sports_center'].get('marker')
    sg_marker = landmarks['south_gate'].get('marker')
    mid = next(b for b in DATA['buildings'] if b.get('name') == '中院')
    markers = [
        ('01', '东大门 · 紫气东来', (11.465, 1.08, Z_FLOOR)),
        ('02', '新图书馆', tuple(nl_marker)),
        ('03', '包玉刚图书馆', tuple(bao_marker)),
        ('04', '思源湖 · 迸发的力量', (-8.62, -1.68, Z_WATER + 0.001)),
        ('05', '思源门', tuple(sy_marker)),
        ('06', '霍英东体育中心', tuple(sp_marker)),
        ('07', '南大门 · 凯旋门', tuple(sg_marker)),
        ('08', '上院 · 中院 · 下院', (mid['centroid'][0], mid['centroid'][1], Z_FLOOR + float(mid['height']) + 0.001)),
    ]
    for num, label, pos in markers:
        build_badge(num, label, pos, M, fonts, coll, scale=0.92 if num == '05' else 1.16)
    print('markers:', [(n, p) for n, _, p in markers])


def add_extra_map_labels(M, fonts, coll):
    """Very small flat geographic labels for water bodies; subtle, dark teal ink."""
    labels = [
        ('思源湖', (-8.06, -2.12), 0.18),
        ('致远湖', (7.10, -0.36), 0.17),
        ('涵泽湖', (-2.22, 1.56), 0.16),
        ('同德湖', (-3.40, 2.78), 0.14),
    ]
    for txt, (x, y), sz in labels:
        L.add_text('水名_' + txt, txt, (x, y, Z_WATER + 0.005), sz, M['GlassTeal'], coll, fonts['zh_body'],
                   extrude=0.001, align_x='CENTER', align_y='CENTER')


# =====================================================================
# studio, lights, cameras, view setup
# =====================================================================
def build_studio(M, scene, coll):
    # cyclorama-like floor: very large warm grey plane
    s = 160.0
    verts = [(-s, -s, FLOOR_STUDIO), (s, -s, FLOOR_STUDIO), (s, s, FLOOR_STUDIO), (-s, s, FLOOR_STUDIO)]
    floor = L.mesh_obj('摄影棚_无缝地面', verts, [(0, 1, 2, 3)], [M['StudioFloor']], coll)
    floor['说明'] = '仅用于渲染的摄影棚地面；不需要时在整个集合禁用渲染。'

    def area(name, loc, target, power, size, color_hex):
        ld = bpy.data.lights.new(name + '_数据', 'AREA')
        ld.energy = power
        ld.shape = 'DISK'
        ld.size = size
        ld.color = L.hex_rgba(color_hex)[:3]
        ob = bpy.data.objects.new(name, ld)
        ob.location = loc
        coll.objects.link(ob)
        L.point_object_at(ob, target)
        return ob

    area('灯光_主光_暖', (-15, -20, 25), (0, -0.5, 0.4), 4900, 15.0, '#FFF0DC')
    area('灯光_辅光_冷', (22, -8, 18), (0, 0, 0), 1600, 16.0, '#DCEEFF')
    area('灯光_轮廓光', (4, 20, 22), (0, 1.0, 0.5), 2800, 13.0, '#FFE9CF')
    # gentle sun for crisp architectural shadows
    ld = bpy.data.lights.new('灯光_日光_平行光_数据', 'SUN')
    ld.energy = 1.72
    ld.angle = math.radians(12)
    ld.color = (1.0, 0.90, 0.78)
    sun = bpy.data.objects.new('灯光_日光_平行光', ld)
    sun.location = (-16, -12, 32)
    coll.objects.link(sun)
    L.point_object_at(sun, (0, 0, 0))

    # hero camera
    cd = bpy.data.cameras.new('相机_总览_数据')
    cd.lens = 51.0
    cd.sensor_width = 36.0
    cd.clip_start = 0.1
    cd.clip_end = 500.0
    cam = bpy.data.objects.new('相机_总览_3-4俯视', cd)
    cam.location = (25.5, -38.0, 28.0)
    coll.objects.link(cam)
    L.point_object_at(cam, (0.0, -0.05, 0.15))
    cam.data.shift_x = 0.008
    cam.data.shift_y = -0.090
    cam.location = (25.5, -38.0, 28.0)
    L.point_object_at(cam, (0.0, -0.80, 0.15))
    scene.camera = cam

    # plan camera
    cd2 = bpy.data.cameras.new('相机_总平面_数据')
    cd2.type = 'ORTHO'
    cd2.ortho_scale = 31.6
    cd2.clip_start = 0.1
    cd2.clip_end = 500.0
    cam2 = bpy.data.objects.new('相机_总平面_正俯视', cd2)
    cam2.location = (0.0, 0.0, 45.0)
    cam2.rotation_euler = (0, 0, 0)
    coll.objects.link(cam2)

    # close-up camera (optional, used for extra render)
    cd3 = bpy.data.cameras.new('相机_西南地标_数据')
    cd3.lens = 70.0
    cd3.sensor_width = 36.0
    cam3 = bpy.data.objects.new('相机_西南地标_近景', cd3)
    cam3.location = (-4.2, -14.2, 8.2)
    coll.objects.link(cam3)
    L.point_object_at(cam3, (-7.45, -2.6, 0.40))
    # extra portrait camera on the palace gate at the east entrance
    cd4 = bpy.data.cameras.new('相机_东大门_数据')
    cd4.lens = 55.0
    cd4.sensor_width = 36.0
    cam4 = bpy.data.objects.new('相机_东大门_近景', cd4)
    cam4.location = (14.6, -2.2, 4.8)
    coll.objects.link(cam4)
    L.point_object_at(cam4, (11.28, 0.62, 0.45))
    return cam, cam2, cam3, cam4


def setup_viewports():
    """Set the Layout workspace to the nice hero view when the file is opened."""
    try:
        scr = bpy.data.screens.get('Layout')
        if scr is None:
            return
        for area in scr.areas:
            if area.type == 'VIEW_3D':
                for sp in area.spaces:
                    if sp.type == 'VIEW_3D':
                        sp.region_3d.view_perspective = 'CAMERA'
                        # In Blender 5.x the camera-view zoom is an additive
                        # edge-offset value; 30 frames the plate nicely inside
                        # a 1470 px wide Layout window.
                        sp.region_3d.view_camera_zoom = 30.0
                        sp.overlay.show_overlays = False
                        sp.show_gizmo = False
                        try:
                            sp.shading.type = 'SOLID'
                            sp.shading.use_scene_lights = True
                            sp.shading.use_scene_world = True
                        except Exception as e:
                            print('shading viewport note', e)
                        break
        # properties panel: data tab for the scene? leave as default
    except Exception as e:
        print('viewport setup note:', e)


def add_readme_text():
    txt = bpy.data.texts.new('开始阅读 · README')
    txt.write('''上海交通大学闵行校区 · 校园立体沙盘
====================================
这是一个用真实校园轮廓制作的风格化建筑模型。

场景结构
- 00_展台与题字：胡桃木台座、象牙卡纸面、标题、图例、比例尺与指北针。
- 01_地形与景观：真实校园轮廓；河流、思源湖/致远湖/涵泽湖/同德湖、操场与道路均由底图生成。
- 02_建筑群：按教学科研 / 学生生活 / 文体公共 / 校园服务分为子集合；每栋建筑独立可选。
- 03_地标精模：东大门（紫气东来）、新图书馆、包玉刚图书馆、思源湖心“迸发的力量”、思源门、霍英东体育中心、南大门（凯旋门）。
- 04_树木与植被：按色彩分组的树冠 + 主干图层，可一键隐藏。
- 05_标识与图例：编号牌、图例文字、水系名、指北针与比例尺。
- 90_摄影棚：灯、相机、地面，仅用于出图。相机包括总览、总平面、西南近景、东大门近景。''')

    txt2 = bpy.data.texts.new('数据来源与比例说明 · SOURCES')
    txt2.write('''数据与精度
- 几何底图：OpenStreetMap contributors，ODbL 1.0，数据快照 2026-12-16。
- 校园边界：OSM way 288249651；建筑 266 栋（裁切到校园边界内）；道路、绿地、水体与运动场来自同次下载。
- 东大门、新图书馆、包玉刚图书馆、思源门、霍英东体育中心、南大门为参考公开照片/资料后的手工风格化再创作；不是 CAD 测绘成果。
- 比例：1 Blender 单位 = 100 m（水平）；建筑高度有示意性夸张；校园长轴已旋转至水平，南方朝画面下方（指北针给出真实北向）。
- 数据许可：© OpenStreetMap contributors, ODbL 1.0 — https://www.openstreetmap.org/copyright
- 制作：DeepSeek Harness / Blender 5.2.0 LTS，2026-12-16。''')

    # A tiny easter egg: favourite motto on the scene metadata
    bpy.context.scene['校训'] = '饮水思源，爱国荣校'
    bpy.context.scene['制作日期'] = '2026-12-16'


# =====================================================================
# main
# =====================================================================
def main():
    t0 = time.time()
    scene = setup_scene()
    fonts = load_fonts()
    M = L.build_materials()
    root = scene.collection
    C = {}
    C['base'] = L.new_col('00_展台与题字 · Plinth & Type', root)
    C['terrain'] = L.new_col('01_地形与景观 · Terrain', root)
    C['bldg_root'] = L.new_col('02_建筑群 · Buildings', root)
    C['land_root'] = L.new_col('03_地标精模 · Landmarks', root)
    C['trees'] = L.new_col('04_树木与植被 · Trees', root)
    C['labels'] = L.new_col('05_标识与图例 · Annotation', root)
    C['studio'] = L.new_col('90_摄影棚 · Studio', root)
    lsc = {}
    for key, title in [('east_gate', '01_东大门_紫气东来'), ('new_library', '02_新图书馆'), ('bao_library', '03_包玉刚图书馆'),
                       ('lake', '04_思源湖_迸发的力量'), ('siyuan_gate', '05_思源门'), ('sports_center', '06_霍英东体育中心'),
                       ('south_gate', '07_南大门_凯旋门')]:
        lsc[key] = L.new_col(title, C['land_root'])

    build_plinth(M, C['base'])
    print('plinth done', round(time.time() - t0, 1))
    build_terrain(M, C['terrain'])
    print('terrain layers done', round(time.time() - t0, 1))
    build_generic_buildings(M, C['bldg_root'], C['bldg_root'])
    print('generic buildings done', round(time.time() - t0, 1))

    landmarks = {}
    landmarks['east_gate'] = LM.build_east_gate(M, lsc['east_gate'], fonts)
    landmarks['new_library'] = LM.build_new_library(M, lsc['new_library'], fonts, DATA)
    landmarks['bao_library'] = LM.build_bao_library(M, lsc['bao_library'], fonts)
    landmarks['lake'] = LM.build_lake_sails(M, lsc['lake'])
    landmarks['siyuan_gate'] = LM.build_siyuan_gate(M, lsc['siyuan_gate'], fonts)
    landmarks['sports_center'] = LM.build_sports_center(M, lsc['sports_center'], fonts)
    landmarks['south_gate'] = LM.build_south_gate(M, lsc['south_gate'], fonts)
    print('landmarks done', round(time.time() - t0, 1))

    build_trees(M, C['trees'], C['trees'])
    print('trees done', round(time.time() - t0, 1))

    build_typography(M, fonts, C['labels'])
    build_markers(M, fonts, C['labels'], landmarks)
    add_extra_map_labels(M, fonts, C['labels'])
    print('annotation done', round(time.time() - t0, 1))

    hero, plan, close, eastcam = build_studio(M, scene, C['studio'])
    add_readme_text()
    setup_viewports()
    print('studio done', round(time.time() - t0, 1))
    print('OBJECTS', len(bpy.data.objects), 'MESHES', len(bpy.data.meshes), 'TRIS', sum(len(o.data.polygons) for o in bpy.data.objects if o.type == 'MESH'))

    out_blend = os.path.join(HERE, 'SJTU_Minhang_Campus.blend')
    bpy.ops.wm.save_as_mainfile(filepath=out_blend, check_existing=False)
    print('saved blend', out_blend, os.path.getsize(out_blend))

    if not NO_RENDER:
        if PREVIEW:
            scene.render.resolution_percentage = 50
            scene.render.filepath = os.path.join(HERE, 'preview_hero.png')
            scene.camera = hero
            bpy.ops.render.render(write_still=True)
            print('preview rendered', round(time.time() - t0, 1))
        else:
            scene.render.resolution_percentage = 100
            scene.camera = hero
            scene.render.filepath = os.path.join(HERE, 'render_overview.png')
            bpy.ops.render.render(write_still=True)
            print('hero rendered', round(time.time() - t0, 1))
            scene.camera = plan
            scene.render.filepath = os.path.join(HERE, 'render_top_plan.png')
            bpy.ops.render.render(write_still=True)
            print('plan rendered', round(time.time() - t0, 1))
            scene.camera = close
            scene.render.resolution_percentage = 100
            scene.render.filepath = os.path.join(HERE, 'render_southwest_closeup.png')
            bpy.ops.render.render(write_still=True)
            print('closeup rendered', round(time.time() - t0, 1))
            scene.camera = eastcam
            scene.render.resolution_percentage = 100
            scene.render.filepath = os.path.join(HERE, 'render_eastgate_closeup.png')
            bpy.ops.render.render(write_still=True)
            print('east gate closeup rendered', round(time.time() - t0, 1))
            scene.camera = hero
            scene.render.resolution_percentage = 100
            scene.render.filepath = os.path.join(HERE, 'render_overview.png')
            bpy.ops.wm.save_as_mainfile(filepath=out_blend, check_existing=False)
    print('ALL DONE', round(time.time() - t0, 1))


if __name__ == '__main__':
    main()
