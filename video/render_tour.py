"""Cinematic camera tour inside the SJTU Minhang Campus diorama (Blender 5.2 LTS).

Renders 11 camera shots in EEVEE to a native 2:1 'cinemascope' frame
(1920x960, 24 fps).  The title sequence, overlays, letterbox, music and final
encode are added by the companion Python/ffmpeg pipeline.

Usage:
  Blender -b --factory-startup --python render_tour.py -- --preview
  Blender -b --factory-startup --python render_tour.py -- --render [--shot s03_library]
"""
import bpy
import sys
import os
import math
import time
from mathutils import Vector, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BLEND = os.path.join(ROOT, 'SJTU_Minhang_Campus.blend')
FRAME_DIR = os.path.join(HERE, 'renders')
PREVIEW_DIR = os.path.join(HERE, 'preview')
os.makedirs(FRAME_DIR, exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)
ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
PREVIEW = '--preview' in ARGS
RENDER = '--render' in ARGS
ONLY = None
if '--shot' in ARGS:
    ONLY = ARGS[ARGS.index('--shot') + 1]


# ---------------------------------------------------------------------------
# Math helpers
# ---------------------------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def sm(t):
    """Smootherstep: zero velocity and acceleration at both ends."""
    t = clamp(t)
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def ease_in_out(t):
    t = clamp(t)
    return 0.5 - 0.5 * math.cos(math.pi * t)


def ease_out_cubic(t):
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def lerp(a, b, t):
    return a + (b - a) * t


def lerp3(a, b, t):
    return Vector((lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)))


def orbit(target, R, az_deg, el_deg):
    """Camera position on a sphere around target. az=0 is from south (-Y), positive toward east (+X)."""
    az = math.radians(az_deg); el = math.radians(el_deg)
    return Vector((target[0] + R * math.sin(az) * math.cos(el),
                   target[1] - R * math.cos(az) * math.cos(el),
                   target[2] + R * math.sin(el)))


def S(loc, target, lens, fstop=0.0, roll=0.0):
    return {'loc': Vector(loc), 'target': Vector(target), 'lens': float(lens), 'fstop': float(fstop), 'roll': float(roll)}


# ---------------------------------------------------------------------------
# Camera choreography — one function per shot. p runs 0..1
# ---------------------------------------------------------------------------
def s01_panorama(p):
    e = sm(p)
    T = lerp3((0.0, -1.15, 0.20), (0.0, -1.45, 0.20), e)
    az = lerp(-12.0, 34.0, e)
    el = lerp(38.0, 28.0, e)
    R = lerp(50.5, 53.5, e)
    lens = lerp(38.0, 38.5, e)
    return S(orbit(T, R, az, el), T, lens, 0.0, roll=lerp(-0.8, 0.0, e))


def s02_eastgate(p):
    e = sm(p)
    T = lerp3((11.20, 0.58, 0.50), (11.16, 0.56, 0.55), e)
    az = lerp(48.0, 80.0, e)
    R = lerp(5.75, 3.80, e)
    el = lerp(29.0, 27.0, e)
    lens = lerp(55.0, 50.0, e)
    return S(orbit(T, R, az, el), T, lens, fstop=lerp(16.0, 11.0, e), roll=lerp(-1.2, 0.0, e))


def s03_library(p):
    e = sm(p)
    T = lerp3((0.25, 1.44, 1.10), (0.25, 1.43, 1.02), e)
    az = lerp(40.0, 4.0, e)
    R = lerp(5.9, 6.2, e)
    el = lerp(26.0, 32.5, e)
    lens = lerp(41.5, 40.5, e)
    return S(orbit(T, R, az, el), T, lens, fstop=lerp(16.0, 22.0, e), roll=lerp(1.6, 0.0, e))


def s04_sports(p):
    e = sm(p)
    T = lerp3((-10.74, 6.25, 0.58), (-10.74, 6.25, 0.55), e)
    az = lerp(-34.0, 6.0, e)
    R = lerp(5.25, 4.65, e)
    el = lerp(23.0, 33.0, e)
    lens = lerp(51.0, 47.0, e)
    return S(orbit(T, R, az, el), T, lens, fstop=12.0, roll=lerp(-1.8, 0.0, e))


def s05_dorms(p):
    e = sm(p)
    # low flight over the honey-coloured residential quarter
    loc = lerp3((-1.75, -0.55, 2.95), (-6.10, 0.70, 2.05), e)
    # gentle arc off the straight chord
    loc += Vector((0.0, -0.42, 0.20)) * math.sin(math.pi * e)
    T = lerp3((-6.30, 2.80, 0.25), (-9.25, 3.50, 0.30), e)
    lens = lerp(43.0, 45.0, e)
    return S(loc, T, lens, fstop=22.0, roll=lerp(2.1, -1.0, e))


def s06_lake(p):
    e = sm(p)
    T = lerp3((-8.23, -1.78, 0.38), (-8.25, -1.49, 0.43), e)
    az = lerp(38.0, 8.0, e)
    R = lerp(3.95, 2.88, e)
    el = lerp(19.0, 12.0, e)
    lens = lerp(50.0, 46.0, e)
    return S(orbit(T, R, az, el), T, lens, fstop=lerp(16.0, 11.0, e), roll=lerp(1.2, 0.0, e))


def s07_bao(p):
    e = sm(p)
    T = lerp3((-7.72, -0.55, 0.53), (-7.72, -0.54, 0.56), e)
    az = lerp(1.0, 40.0, e)
    R = lerp(3.35, 2.55, e)
    el = lerp(22.0, 30.0, e)
    lens = lerp(54.0, 52.0, e)
    return S(orbit(T, R, az, el), T, lens, fstop=lerp(16.0, 13.0, e), roll=lerp(-1.0, 1.2, e))


def s08_siyuan_gate(p):
    e = sm(p)
    loc = lerp3((-7.02, -8.05, 1.68), (-8.03, -6.92, 0.98), e)
    loc += Vector((0.0, 0.0, 0.10)) * math.sin(math.pi * e)
    T = lerp3((-8.13, -4.78, 0.53), (-8.16, -4.66, 0.57), e)
    lens = lerp(44.0, 42.0, e)
    return S(loc, T, lens, fstop=lerp(16.0, 13.0, e), roll=lerp(1.4, 0.0, e))


def s09_south_gate(p):
    e = sm(p)
    loc = lerp3((6.66, -7.24, 1.10), (8.62, -7.92, 3.08), e)
    loc += Vector((0.22, 0.10, 0.0)) * math.sin(math.pi * e)
    T = lerp3((6.95, -4.72, 0.55), (6.98, -4.30, 0.44), e)
    lens = lerp(45.0, 48.0, e)
    return S(loc, T, lens, fstop=16.0, roll=lerp(0.8, -1.0, e))


def s10_commons(p):
    e = sm(p)
    T = lerp3((6.68, -0.34, 0.25), (6.66, -0.30, 0.18), e)
    az = lerp(17.0, -16.0, e)
    R = lerp(7.25, 5.75, e)
    el = lerp(19.0, 54.0, e)
    lens = lerp(43.0, 36.5, e)
    return S(orbit(T, R, az, el), T, lens, fstop=0.0, roll=lerp(1.5, -1.2, e))


def s11_finale(p):
    e = sm(p)
    # Lift-off reveal: begin immersed over the heart of the campus, then soar
    # backwards and upward until the whole numbered diorama is in view.
    T = lerp3((0.45, 0.90, 0.50), (0.0, -1.15, 0.16), e)
    az = lerp(22.0, 34.5, e)
    el = lerp(26.5, 29.5, e)
    R = lerp(15.0, 56.0, e)
    lens = lerp(35.0, 38.5, e)
    return S(orbit(T, R, az, el), T, lens, 0.0, roll=lerp(1.4, 0.0, e))


# global frame ranges; 8 intro beats + 80 EEVEE beats + 6 end beats = 94 beats at 96 BPM
SHOTS = [
    dict(key='s01_panorama', start=120, dur=180, fn=s01_panorama, name='校园全景'),
    dict(key='s02_eastgate', start=300, dur=105, fn=s02_eastgate, name='东大门'),
    dict(key='s03_library', start=405, dur=105, fn=s03_library, name='新图书馆'),
    dict(key='s04_sports', start=510, dur=75, fn=s04_sports, name='霍英东体育中心'),
    dict(key='s05_dorms', start=585, dur=90, fn=s05_dorms, name='学生生活区'),
    dict(key='s06_lake', start=675, dur=105, fn=s06_lake, name='思源湖'),
    dict(key='s07_bao', start=780, dur=90, fn=s07_bao, name='包玉刚图书馆'),
    dict(key='s08_siyuan_gate', start=870, dur=90, fn=s08_siyuan_gate, name='思源门'),
    dict(key='s09_south_gate', start=960, dur=90, fn=s09_south_gate, name='南大门'),
    dict(key='s10_commons', start=1050, dur=120, fn=s10_commons, name='东区大草坪与致远湖'),
    dict(key='s11_finale', start=1170, dur=150, fn=s11_finale, name='终章全景'),
]

# ---------------------------------------------------------------------------
# Blender driver
# ---------------------------------------------------------------------------
bpy.ops.wm.open_mainfile(filepath=BLEND)
scene = bpy.context.scene
cam = scene.camera
cam.name = 'TourCamera'
cam.data.shift_x = 0.0
cam.data.shift_y = 0.0
cam.data.sensor_width = 36.0
cam.data.sensor_fit = 'HORIZONTAL'

# The miniature's tiny 2D graphic scale sits near the sports-centre edge and
# can clip awkwardly into the top of a few low-angle frames; the film carries
# its own title graphics, so keep the physical model's scale strip out of the
# tour render only (the .blend itself is untouched on disk).
for ob in bpy.data.objects:
    if ob.name.startswith('比例尺_'):
        ob.hide_render = True

scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 1920
scene.render.resolution_y = 960
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.image_settings.color_depth = '8'
scene.render.image_settings.compression = 18
scene.render.fps = 24
scene.render.fps_base = 1.0
scene.render.use_file_extension = True
try:
    scene.render.use_persistent_data = True
except Exception:
    pass
scene.eevee.taa_render_samples = 12
try:
    scene.eevee.use_raytracing = True
    scene.eevee.ray_tracing_method = 'SCREEN'
    scene.eevee.use_fast_gi = True
    scene.eevee.fast_gi_method = 'GLOBAL_ILLUMINATION'
except Exception as e:
    print('EEVEE note:', e)
# colour management is already AgX / Medium High Contrast / -0.28 from the .blend


def apply_pose(pose):
    cam.location = pose['loc']
    direction = pose['target'] - pose['loc']
    q = direction.to_track_quat('-Z', 'Y')
    if abs(pose['roll']) > 1e-5:
        q = q @ Quaternion((0.0, 0.0, 1.0), math.radians(pose['roll']))
    cam.rotation_mode = 'QUATERNION'
    cam.rotation_quaternion = q
    cam.data.lens = pose['lens']
    dist = direction.length
    if pose['fstop'] > 0:
        cam.data.dof.use_dof = True
        cam.data.dof.focus_distance = dist
        cam.data.dof.aperture_fstop = pose['fstop']
    else:
        cam.data.dof.use_dof = False


def run_preview():
    scene.eevee.taa_render_samples = 10
    scene.render.resolution_x = 960
    scene.render.resolution_y = 480
    scene.render.image_settings.file_format = 'JPEG'
    scene.render.image_settings.quality = 93
    for shot in SHOTS:
        if ONLY and shot['key'] != ONLY:
            continue
        for i, p in enumerate((0.0, 0.5, 1.0)):
            pose = shot['fn'](p)
            apply_pose(pose)
            scene.render.filepath = os.path.join(PREVIEW_DIR, f"{shot['key']}_{i}.jpg")
            bpy.ops.render.render(write_still=True)
            print(f"PREVIEW {shot['key']} p={p:.2f} loc={tuple(round(v,2) for v in pose['loc'])} target={tuple(round(v,2) for v in pose['target'])} lens={pose['lens']:.1f}", flush=True)


def run_render():
    t0 = time.time()
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 960
    scene.render.image_settings.file_format = 'PNG'
    scene.eevee.taa_render_samples = 12
    total = 0
    for shot in SHOTS:
        if ONLY and shot['key'] != ONLY:
            continue
        total += shot['dur']
    done = 0
    for shot in SHOTS:
        if ONLY and shot['key'] != ONLY:
            continue
        dur = shot['dur']
        for k in range(dur):
            gf = shot['start'] + k
            out = os.path.join(FRAME_DIR, f'{gf:05d}.png')
            if os.path.exists(out) and os.path.getsize(out) > 5000:
                done += 1
                continue
            p = k / max(1, dur - 1)
            pose = shot['fn'](p)
            apply_pose(pose)
            scene.render.filepath = out
            t1 = time.time()
            bpy.ops.render.render(write_still=True)
            dt = time.time() - t1
            done += 1
            if done <= 10 or done % 15 == 0 or k == dur - 1:
                el = time.time() - t0
                print(f"PROGRESS {shot['key']} frame {gf} [{k + 1}/{dur}] total {done}/{total} last={dt:.2f}s elapsed={el:.0f}s", flush=True)
    print('TOUR_RENDER_DONE', round(time.time() - t0, 1), flush=True)


if PREVIEW:
    run_preview()
elif RENDER:
    run_render()
else:
    print('Specify --preview or --render')
