#!/usr/bin/env python3
"""Build smooth, collision-checked FPV drone paths for the SJTU diorama spin-off.

FPV programme @24 fps (22.5 s = 540 frames, matching the last 22.5 s of the
original procedural score, from beat 58 at 36.25 s to the Fmaj9 resolution):
  shot 0  0.. 89  ( 90 f, 3.75 s)  Xuanhuai Avenue dive & tree-lined corridor
  shot 1 90..179  ( 90 f, 3.75 s)  under Siyuan Gate arch -> low pass over Siyuan Lake
  shot 2 180..299 (120 f, 5.00 s)  residential canyons along Siyuan North Road
  shot 3 300..449 (150 f, 6.25 s)  spiral dive / close orbit / climb around New Library tower
  endcard 450..539 (90 f, 3.75 s)  FPV end card

Outputs paths.json (camera poses, keyed by shot-local frame) and telemetry.json.
"""
from __future__ import annotations
import json, math, os, sys
from pathlib import Path
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FPS = 24
FLOOR = 0.19
# ---------------------------------------------------------------- shot data
# Keys: (u, x, y, z) or for aim (u, x, y, z).  PCHIP avoids overshoot.
S0_PATH = [
 (0.00, 9.92, 0.622, 1.46), (0.07, 9.55, 0.620, 1.21), (0.15, 9.10, 0.617, 0.82),
 (0.24, 8.60, 0.614, 0.62), (0.38, 7.52, 0.607, 0.595), (0.52, 6.26, 0.600, 0.588),
 (0.66, 4.96, 0.591, 0.590), (0.79, 3.74, 0.581, 0.612), (0.89, 2.94, 0.574, 0.72),
 (0.95, 2.46, 0.590, 0.86), (1.00, 2.12, 0.655, 1.03),
]
S0_AIM = [
 (0.00, 9.00, 0.618, 0.94), (0.10, 8.55, 0.615, 0.58), (0.24, 7.55, 0.607, 0.47),
 (0.45, 5.68, 0.598, 0.46), (0.66, 3.95, 0.583, 0.47), (0.79, 2.83, 0.576, 0.55),
 (0.89, 1.62, 0.92, 1.08), (0.95, 0.75, 1.18, 1.36), (1.00, 0.11, 1.28, 1.52),
]
S1_PATH = [
 (0.00, -9.06, -6.28, 1.50), (0.10, -8.83, -5.82, 0.99), (0.21, -8.53, -5.25, 0.62),
 (0.32, -8.275, -4.81, 0.535), (0.375, -8.20, -4.62, 0.535), (0.43, -8.28, -4.25, 0.56),
 (0.50, -8.36, -3.83, 0.61), (0.57, -8.30, -3.42, 0.64), (0.62, -8.05, -3.12, 0.65),
 (0.66, -7.80, -2.85, 0.645), (0.70, -7.70, -2.55, 0.63), (0.735, -7.70, -2.30, 0.575), (0.77, -7.70, -2.06, 0.42),
 (0.80, -7.73, -1.85, 0.315), (0.85, -7.82, -1.58, 0.305), (0.90, -8.07, -1.24, 0.35),
 (0.94, -8.39, -1.15, 0.54), (0.97, -8.52, -1.13, 0.68), (1.00, -8.58, -1.12, 0.78),
]
S1_AIM = [
 (0.00, -8.20, -4.72, 0.80), (0.21, -8.21, -4.65, 0.66), (0.32, -8.20, -4.58, 0.52),
 (0.375, -8.31, -4.26, 0.53), (0.43, -8.42, -3.84, 0.57), (0.50, -8.29, -3.45, 0.58),
 (0.57, -8.06, -3.06, 0.60), (0.64, -7.77, -2.62, 0.58), (0.70, -7.70, -2.17, 0.52),
 (0.77, -7.71, -1.74, 0.35), (0.85, -7.86, -1.22, 0.36), (0.90, -7.95, -0.95, 0.45),
 (0.94, -7.80, -0.72, 0.62), (0.97, -7.72, -0.58, 0.78), (1.00, -7.72, -0.55, 0.88),
]
S2_PATH = [
 (0.00, -2.760, -1.95, 1.72), (0.06, -2.760, -1.62, 1.35), (0.12, -2.765, -1.20, 1.02),
 (0.18, -2.77, -0.72, 0.82), (0.24, -2.78, -0.28, 0.72), (0.30, -2.78, 0.08, 0.655),
 (0.37, -2.695, 0.62, 0.62), (0.46, -2.645, 1.36, 0.605), (0.58, -2.65, 2.28, 0.588),
 (0.68, -2.65, 3.05, 0.578), (0.78, -2.64, 3.82, 0.588), (0.84, -2.60, 4.28, 0.64),
 (0.88, -2.45, 4.53, 0.73), (0.92, -2.15, 4.72, 0.86), (0.96, -1.72, 4.85, 1.00),
 (1.00, -1.20, 4.90, 1.15),
]
S2_AIM = [
 (0.00, -2.73, -0.10, 0.95), (0.12, -2.73, 0.55, 0.60), (0.24, -2.70, 1.28, 0.50),
 (0.37, -2.66, 2.35, 0.48), (0.50, -2.65, 3.26, 0.47), (0.62, -2.64, 4.10, 0.48),
 (0.72, -2.53, 4.82, 0.40), (0.80, -2.15, 5.08, 0.42), (0.86, -1.45, 5.10, 0.48),
 (0.92, -0.55, 5.00, 0.58), (0.96, 0.05, 4.86, 0.68), (1.00, 0.62, 4.72, 0.82),
]
# Shot 3: spiral orbit around the glass tower at world (0.11, 1.28).
S3_THETA = [  # degrees, unwrapped
 (0.00,-66), (0.08,-49), (0.16,-33), (0.26,-17), (0.36,7), (0.46,40), (0.56,79),
 (0.66,120), (0.76,163), (0.86,207), (0.94,250), (1.00,282),
]
S3_R = [(0.00,3.34),(0.08,3.06),(0.16,2.70),(0.26,2.16),(0.36,1.68),(0.46,1.51),(0.56,1.49),(0.66,1.49),(0.76,1.53),(0.86,1.59),(0.94,1.67),(1.00,1.79)]
S3_Z = [(0.00,2.58),(0.08,2.42),(0.16,2.18),(0.26,1.86),(0.36,1.60),(0.46,1.78),(0.56,1.90),(0.66,1.94),(0.76,1.98),(0.86,2.05),(0.94,2.14),(1.00,2.30)]
S3_C = (0.11, 1.28)
SHOTS = [
 dict(key='s00_xuanhuai', n=90, path=S0_PATH, aim=S0_AIM, lens=18.5, max_bank=12.0, bank_gain=0.22, bank_smooth=0.14, micro=0.30),
 dict(key='s01_arch_lake', n=90, path=S1_PATH, aim=S1_AIM, lens=17.0, max_bank=13.0, bank_gain=0.16, bank_smooth=0.16, micro=0.35),
 dict(key='s02_dorm_canyon', n=120, path=S2_PATH, aim=S2_AIM, lens=18.0, max_bank=16.0, bank_gain=0.22, bank_smooth=0.14, micro=0.30),
 dict(key='s03_tower_spiral', n=150, spiral=True, lens=17.5, max_bank=23.0, bank_gain=0.29, bank_smooth=0.11, micro=0.25),
]

def pchip(keys, idx):
    a = np.asarray(keys, float)
    return PchipInterpolator(a[:,0], a[:,idx+1], extrapolate=True)

def norm(v):
    v = np.asarray(v, float); n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)

def trace_shot(sh, oversample=4):
    n = sh['n']; N = (n - 1) * oversample + 1
    u = np.linspace(0, 1, N)
    if sh.get('spiral'):
        th = np.deg2rad(pchip(S3_THETA,0)(u)); R = pchip(S3_R,0)(u); z = pchip(S3_Z,0)(u)
        cx, cy = S3_C
        pos = np.stack([cx + R*np.cos(th), cy + R*np.sin(th), z], axis=-1)
        # Camera looks at a point slightly above the tower's middle, with a small
        # tangential look-ahead so the motion feels like FPV flight, not a locked gimbal.
        look_ahead = np.radians(11.0) * (1.0 - 0.25*np.sin(np.pi*u))
        tha = th + look_ahead
        ra = np.maximum(R, 1.6)
        aim = np.stack([cx + .42*ra*np.cos(tha)* 1.0 + 0.0, cy + .42*ra*np.sin(tha), 1.49 + 0.20*np.sin(np.pi*u)], axis=-1)
        # Blend toward the tower so it anchors the shot while drifting with the flight.
        tower = np.stack([np.full(N,cx), np.full(N,cy), 1.55 + 0.06*np.sin(np.pi*u)], axis=-1)
        aim = 0.52*aim + 0.48*tower
    else:
        px, py, pz = [pchip(sh['path'], i)(u) for i in range(3)]
        pos = np.stack([px,py,pz], axis=-1)
        ax, ay, az = [pchip(sh['aim'], i)(u) for i in range(3)]
        aim = np.stack([ax,ay,az], axis=-1)
    # per-frame position at u = f/(n-1)
    step = oversample
    P = pos[::step]; A = aim[::step]; assert len(P)==n and len(A)==n
    time = np.arange(n)/FPS
    # forward directions from camera to look target; smooth slightly to avoid aim kinks
    fwd = norm(A-P)
    # yaw/pitch of forward
    yaw = np.unwrap(np.arctan2(fwd[:,1], fwd[:,0]))
    pitch = np.arcsin(np.clip(fwd[:,2], -1, 1))
    yaw_rate = np.gradient(yaw, time) # rad/s, positive = turning left / CCW
    yr_deg = np.rad2deg(yaw_rate)
    # Slight extra bank in orbit; clip & smooth. Positive bank = left roll.
    target_bank = np.clip(sh['bank_gain']*yr_deg, -sh['max_bank'], sh['max_bank'])
    bank = gaussian_filter1d(target_bank, sigma=FPS*sh.get('bank_smooth', 0.10), mode='nearest')
    if sh['n'] < 30: bank[:] = 0
    # organic micro-drone motion (very subtle)
    t = time
    k = sh['micro']
    bank += k*np.sin(2*np.pi*0.42*t + 0.8)
    pitch += np.deg2rad(0.22*k)*np.sin(2*np.pi*1.27*t + 0.3)
    yaw_tiny = np.deg2rad(0.19*k)*np.sin(2*np.pi*0.83*t + 1.1)
    cy, sy = np.cos(yaw_tiny), np.sin(yaw_tiny)
    fwd[:,0], fwd[:,1] = fwd[:,0]*cy - fwd[:,1]*sy, fwd[:,0]*sy + fwd[:,1]*cy
    fwd = norm(fwd)
    return dict(pos=P, fwd=fwd, bank=bank, pitch=np.rad2deg(pitch), yaw=yaw, aim=A, time=time)

def quat_from_forward_bank(f, phi):
    """Quaternion (w,x,y,z) for a camera with forward f and roll phi around local Z."""
    f = np.asarray(f,float); f/=np.linalg.norm(f)
    up=np.array([0.,0.,1.])
    right=norm(np.cross(f,up)); upc=norm(np.cross(right,f))
    if right[0]==0 and right[1]==0: right=np.array([1.,0.,0.]); upc=np.array([0.,1.,0.])
    # force right = cross(up,?) We want R matrix columns = [right, upc, -f] for camera looking -Z
    # With f=(1,0,0): right should be (0,-1,0) to give screen-right; upc=(0,0,1). good.
    c,s=np.cos(phi),np.sin(phi)
    rx = c*right + s*upc; uy = -s*right + c*upc
    R=np.stack([rx,uy,-f],axis=1)
    # rotation matrix -> quaternion
    m=R; tr=np.trace(m)
    if tr>0:
        S=np.sqrt(tr+1.0)*2; w=0.25*S; x=(m[2,1]-m[1,2])/S; y=(m[0,2]-m[2,0])/S; z=(m[1,0]-m[0,1])/S
    elif m[0,0]>m[1,1] and m[0,0]>m[2,2]:
        S=np.sqrt(1.0+m[0,0]-m[1,1]-m[2,2])*2; w=(m[2,1]-m[1,2])/S; x=0.25*S; y=(m[0,1]+m[1,0])/S; z=(m[0,2]+m[2,0])/S
    elif m[1,1]>m[2,2]:
        S=np.sqrt(1.0+m[1,1]-m[0,0]-m[2,2])*2; w=(m[0,2]-m[2,0])/S; x=(m[0,1]+m[1,0])/S; y=0.25*S; z=(m[1,2]+m[2,1])/S
    else:
        S=np.sqrt(1.0+m[2,2]-m[0,0]-m[1,1])*2; w=(m[1,0]-m[0,1])/S; x=(m[0,2]+m[2,0])/S; y=(m[1,2]+m[2,1])/S; z=0.25*S
    q=np.array([w,x,y,z]); return q/np.linalg.norm(q)

# ------------------------------------------------------------ clearance model

from shapely.geometry import Polygon, Point
from shapely.strtree import STRtree

def load_obstacles():
    m=json.load(open(ROOT/'source/model_data.json')); trees=json.load(open(ROOT/'source/trees.json'))['trees']
    def rings(poly): return poly if isinstance(poly[0][0],(list,tuple)) else [poly]
    bld=[]
    for b in m['buildings']:
        # height in model units; world roof z roughly FLOOR + height
        top=FLOOR+b['height']
        for poly in b['polygons']:
            ext=rings(poly)[0]
            if len(ext)>=3:
                p=Polygon(ext)
                if p.is_valid and p.area>1e-5: bld.append((p,top,b['name']))
    return m,trees,bld

def check_clearance(allshots):
    m,trees,bld=load_obstacles()
    tree_xy=np.array([[t['x'],t['y'],t['size']] for t in trees])
    # conservative landmark boxes/circles (world coords, z range)
    boxes=[]
    # library bases, wings and gallery/terraces
    boxes += [(-0.68,1.38,0.975,2.04,FLOOR+0.215,'lib base'),(-.52,1.33,1.49,2.03,FLOOR+0.78+0.42,'lib gallery/terraces'),
              (-.52,-.20,1.14,1.88,FLOOR+0.58,'lib west wing'),(.55,1.25,1.07,1.37,FLOOR+0.61,'lib east wing')]
    # bao library (stepped tiers, conservative outer bbox)
    boxes += [(-8.20,-7.25,-.76,-.33,FLOOR+0.22,'bao tier1'),(-8.15,-7.30,-.72,-.36,FLOOR+0.67,'bao upper')]
    def box_dist(x,y,b):
        x0,x1,y0,y1,top,name=b
        dx=max(x0-x,0,x-x1);dy=max(y0-y,0,y-y1);return math.hypot(dx,dy),top,name
    circles=[(.11,1.28,.255,FLOOR+2.195,'lib tower'),(-8.25,-1.50,.215,FLOOR+.27,'lake sails')]
    # Physical 3D numbered enamel discs on the model (build_badge(scale=1.16/0.92)).
    badges=[('01',11.465,1.08,FLOOR),('02',.11,1.28,FLOOR+1.75+.23),('03',-7.79,-.54,FLOOR+.585),
            ('04',-8.62,-1.68,.182),('05',-7.77,-4.815,FLOOR+.338),('06',-10.75,6.26,FLOOR+.685+.02),
            ('07',6.94,-4.72,FLOOR+.685),('08',-7.043,-2.51,FLOOR+.50+.001)]
    for num,bx,by,bz in badges:
        circles.append((bx,by,round(.113*(.92 if num=='05' else 1.16),4),bz+.045,'badge '+num))
    report={}
    for sh,tr in zip(SHOTS,allshots):
        P=tr['pos']; bad=[]; min_tree=9; min_bld=9; min_box=9
        for fi,p in enumerate(P):
            x,y,z=p
            # generic buildings
            for poly,top,nm in bld:
                if z > top+0.055: continue
                d=poly.distance(Point(x,y)); min_bld=min(min_bld,d)
                if d<0.065:
                    # ignore if above top raised by 0.02 (safety slack)
                    bad.append((fi,'BLD',nm,round(d,3),round(z-top,3)))
            # trees (approx canopy envelope)
            dx=tree_xy[:,0]-x; dy=tree_xy[:,1]-y; dist=np.hypot(dx,dy)
            tops=0.274+0.19*tree_xy[:,2] # conservative canopy top
            rad=0.077*tree_xy[:,2]
            mask=(tops+0.035>z)
            if mask.any():
                clr=(dist-rad)[mask]; j=np.argmin(clr); mmin=clr[j]; min_tree=min(min_tree,mmin)
                if mmin<0.045: bad.append((fi,'TREE',round(float(mmin),3),round(float(z),3),round(float(tops[mask][j]),3)))
            for b in boxes:
                if z>b[4]+0.05: continue
                d,top,nm=box_dist(x,y,b); min_box=min(min_box,d)
                if d<0.06: bad.append((fi,'BOX',nm,round(d,3),round(z-top,3)))
            for cx,cy,rad,top,nm in circles:
                if z>top+0.055: continue
                d=math.hypot(x-cx,y-cy)-rad; min_box=min(min_box,d)
                if d<0.055: bad.append((fi,'CIRC',nm,round(d,3),round(z-top,3)))
        report[sh['key']]=dict(min_bld=round(float(min_bld),3),min_tree=round(float(min_tree),3),min_box=round(float(min_box),3),hits=bad[:24],nhits=len(bad))
    return report

def main():
    allshots=[]; paths={}; tel=[]; gf=0
    for sh in SHOTS:
        tr=trace_shot(sh); allshots.append(tr)
        n=sh['n']; keys=sh['key']; rec={'lens':sh['lens'],'frames':[]}
        qprev=None
        # velocity in model units / s (use path gradient)
        vel=np.gradient(tr['pos'],tr['time'],axis=0)
        spd=np.linalg.norm(vel,axis=1)
        for fi in range(n):
            fwd=tr['fwd'][fi]; bank=np.deg2rad(tr['bank'][fi]); q=quat_from_forward_bank(fwd,bank)
            if qprev is not None and np.dot(q,qprev)<0: q=-q
            qprev=q
            heading_compass=(90.0-math.degrees(math.atan2(fwd[1],fwd[0])))%360 # 0=N(+Y), 90=E(+X)
            rec['frames'].append(dict(pos=[round(float(v),6) for v in tr['pos'][fi]], quat=[round(float(v),7) for v in q],
                lens=sh['lens'], roll=round(float(tr['bank'][fi]),3), pitch=round(float(tr['pitch'][fi]),3)))
            speed_kmh=float(spd[fi]*20.0)
            alt_m=float(tr['pos'][fi][2]*12.0)
            tc=gf/FPS; hh=int(tc//3600); mm=int((tc%3600)//60); ss=int(tc%60); ff=gf%24
            battery=97.5 - 10.5*(gf/449.0) + 0.15*math.sin(gf*0.11)
            tel.append(dict(frame=gf,shot=sh.get('key',keys),local_frame=fi,heading_deg=round(float(heading_compass),1),
                pitch_deg=round(float(tr['pitch'][fi]),1),roll_deg=round(float(tr['bank'][fi]),1),speed_kmh=round(speed_kmh,1),
                altitude_m=round(alt_m,2),battery_pct=round(battery,1),timecode=f'{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}',
                pos=[round(float(v),4) for v in tr['pos'][fi]]))
            gf+=1
        paths[keys]=rec
    json.dump({'fps':FPS,'total_frames':gf,'shots':paths},open(HERE/'paths.json','w'),separators=(',',':'))
    json.dump({'fps':FPS,'frames':tel},open(HERE/'telemetry.json','w'),separators=(',',':'))
    report=check_clearance(allshots); json.dump(report,open(HERE/'clearance_report.json','w'),indent=2,ensure_ascii=False)
    print('== clearance ==')
    for k,r in report.items(): print(k,'min_bld',r['min_bld'],'min_tree',r['min_tree'],'min_box',r['min_box'],'hits',r['nhits'],r['hits'][:6])
    # debug renders of top-down paths
    try:
        from PIL import Image,ImageDraw,ImageFont
        im=Image.open(HERE/'map_plan2.png').convert('RGB'); dr=ImageDraw.Draw(im)
        cols=['#ff3040','#ffb000','#00b8ff','#9c27ff']
        for sh,tr,col in zip(SHOTS,allshots,cols):
            pts=[((p[0]+12.5)*100,(9.5-p[1])*100) for p in tr['pos']]
            dr.line(pts,fill=col,width=5)
            dr.ellipse((pts[0][0]-7,pts[0][1]-7,pts[0][0]+7,pts[0][1]+7),fill='white',outline=col,width=3)
            dr.ellipse((pts[-1][0]-7,pts[-1][1]-7,pts[-1][0]+7,pts[-1][1]+7),fill=col)
        im.save(HERE/'fpv_routes_map.jpg',quality=90)
    except Exception as e: print('map overlay skipped',e)

if __name__=='__main__': main()
