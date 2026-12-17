"""Turn OpenStreetMap SJTU Minhang features into a model-space dataset for Blender.
Model space: X east-ish (long campus axis), Y up-page/north-ish, 1 unit = 100 m.
Campus is rotated so its long boundary edges are horizontal.
Run with: python3 source/preprocess_campus.py
"""
import os, json, math, sys, random, hashlib
ROOT=os.path.dirname(os.path.abspath(__file__))

from shapely.geometry import Polygon,MultiPolygon,LineString,Point,box
from shapely.ops import unary_union
from shapely import constrained_delaunay_triangles
from shapely.geometry.polygon import orient
import numpy as np

LAT0, LON0 = 31.0274, 121.432
THETA = math.radians(-20.0)
CX, CY = 33.5, 10.0
Y_SHIFT = 1.05
SCALE = 0.01

def to_model(lon, lat):
    x=(lon-LON0)*math.cos(math.radians(LAT0))*111320.0
    y=(lat-LAT0)*110540.0
    xr=x*math.cos(THETA)-y*math.sin(THETA)-CX
    yr=x*math.sin(THETA)+y*math.cos(THETA)-CY
    return (xr*SCALE, yr*SCALE+Y_SHIFT)

def poly_parts(g):
    if g is None or g.is_empty: return []
    if g.geom_type=='Polygon': return [g]
    if hasattr(g,'geoms'):
        out=[]
        for h in g.geoms: out += poly_parts(h)
        return out
    return []

def clean_poly(g):
    if g is None or g.is_empty: return None
    try: g.coerce_valid
    except: pass
    if not g.is_valid or g.geom_type not in ('Polygon','MultiPolygon','GeometryCollection'):
        from shapely.validation import make_valid
        g=make_valid(g)
    return g

def rings(g,tol=0.003):
    out=[]
    for p in poly_parts(g):
        p=p.simplify(tol,preserve_topology=True)
        if p.is_empty or p.area<1e-7: continue
        p=orient(p,1.0)
        ext=[[round(x,4),round(y,4)] for x,y in list(p.exterior.coords)[:-1]]
        holes=[[[round(x,4),round(y,4)] for x,y in list(r.coords)[:-1]] for r in p.interiors]
        out.append([ext]+holes)
    return out

def scale_to_boundary(g,Bm,tol=0.003):
    g=clean_poly(g)
    if g is None: return None
    try: g=g.intersection(Bm)
    except: return None
    if g.is_empty: return None
    return g

def main():
    boundary_osm=json.load(open(os.path.join(ROOT,'campus_boundary_osm.json')))['elements'][0]['geometry']
    Bp=[to_model(p['lon'],p['lat']) for p in boundary_osm]
    Bm=Polygon(Bp)
    if not Bm.is_valid: Bm=Bm.buffer(0)
    built=json.load(open(os.path.join(ROOT,'osm_built.json')))['elements']
    land=json.load(open(os.path.join(ROOT,'osm_land.json')))['elements']
    data={'meta':{'source':'OpenStreetMap contributors (ODbL 1.0)','boundary_source':'OSM way 288249651','transform':f'lat0={LAT0}, lon0={LON0}, rotate_deg=-20, units: 1=100m, Y_SHIFT={Y_SHIFT}'},'boundary':rings(Bm,0.0)[0][0]}

    # ------------------------- green layers + farm land -------------------------
    classes={'grass':[],'wood':[],'farm':[]}
    green_sources=[]
    for e in land:
        t=e.get('tags',{}); geom=e.get('geometry',[])
        if not geom or 'lon' not in geom[0]: continue
        try: g=Polygon([to_model(p['lon'],p['lat']) for p in geom])
        except: continue
        g=clean_poly(g)
        if g is None: continue
        g=scale_to_boundary(g,Bm)
        if g is None or g.area<1e-5: continue
        name=t.get('name','')
        if t.get('natural') in ('wood','forest') or t.get('landuse')=='forest':
            cls='wood'
        elif t.get('natural')=='grassland' or t.get('landuse') in ('grass','meadow','orchard'):
            cls='grass'
        elif t.get('landuse') in ('farmland','farmyard'):
            cls='farm'
        else: continue
        classes[cls].append(g)
        green_sources.append((cls,g,name,t.get('natural') or t.get('landuse')))
    # parks and gardens (tagged on ways, not building footprints)
    for e in built:
        t=e.get('tags',{}); geom=e.get('geometry',[])
        if t.get('leisure') in ('park','garden') and geom:
            try:g=Polygon([to_model(p['lon'],p['lat']) for p in geom]);g=scale_to_boundary(g,Bm)
            except:continue
            if g is None or g.area<1e-5:continue
            classes['grass'].append(g)
            green_sources.append(('grass',g,t.get('name',''),t.get('leisure')))
    green_output={}
    green_unions={}
    for cls,gs in classes.items():
        u=clean_poly(unary_union([g.buffer(0) for g in gs])) if gs else None
        green_unions[cls]=u
        green_output[cls]=rings(u,0.006) if u is not None else []
    data['green']=green_output

    # ------------------------- water layers -------------------------
    water_polys=[]; lakes=[]
    for e in land:
        t=e.get('tags',{}); geom=e.get('geometry',[])
        if not geom or 'lon' not in geom[0]: continue
        if t.get('natural')=='water' or (t.get('water') and t.get('water')!='no'):
            try:g=Polygon([to_model(p['lon'],p['lat']) for p in geom]); g=scale_to_boundary(g,Bm)
            except:continue
            if g is None or g.area<5e-5:continue
            water_polys.append(g)
            name=t.get('name')
            if name and g.area>0.03:
                lakes.append({'name':name,'area':round(g.area,4),'centroid':[round(g.representative_point().x,2),round(g.representative_point().y,2)],'bounds':[round(v,2) for v in g.bounds]})
    # waterways as buffered ribbons (pipe into the lakes); width in model units
    width_by_name={'北横泾':0.17,'淡水河':0.14,'蒋家港':0.11,'新蒋家港':0.11,'东新河':0.08,'东二河':0.07,'东四河':0.08,'广场河':0.07,'规划一号河':0.07,'樱桃河':0.11}
    water_lines=[]
    for e in land:
        t=e.get('tags',{}); geom=e.get('geometry',[])
        if not geom or 'lon' not in geom[0]: continue
        if t.get('waterway') in ('river','canal','stream'):
            try:l=LineString([to_model(p['lon'],p['lat']) for p in geom]).intersection(Bm)
            except:continue
            if l.is_empty or l.length<.05: continue
            w=width_by_name.get(t.get('name',''),0.06)
            water_polys.append(l.buffer(w/2,cap_style=1,join_style=1))
            water_lines.append({'name':t.get('name',''),'class':t.get('waterway'),'width':w})
    water_u=clean_poly(unary_union([g.buffer(0) for g in water_polys]))
    water_u=scale_to_boundary(water_u,Bm)
    data['water']=rings(water_u,0.004)
    data['lakes']=lakes
    data['water_lines']=water_lines

    # ------------------------- sports surfaces -------------------------
    tracks=[]; pitches=[]; track_outlines=[]
    for e in built:
        t=e.get('tags',{}); geom=e.get('geometry',[])
        if t.get('leisure') not in ('track','pitch') or not geom: continue
        try:g=Polygon([to_model(p['lon'],p['lat']) for p in geom]); g=scale_to_boundary(g,Bm)
        except:continue
        if g is None or g.area<0.001:continue
        name=t.get('name','')
        if t.get('leisure')=='track':
            tracks.append(g)
        else:
            pitches.append((g,t.get('sport',''),t.get('surface',''),name))
    data['tracks']=rings(unary_union([g.buffer(0) for g in tracks]),0.004) if tracks else []
    pitch_colors={'soccer':'soccer','basketball':'basketball','tennis':'tennis','baseball':'baseball','athletics':'sand','boules':'boules','volleyball':'other','badminton':'other','table_tennis':'other'}
    pitch_groups={}
    for g,sport,surface,name in pitches:
        cl=pitch_colors.get(sport,'other')
        pitch_groups.setdefault(cl,[]).append(g)
    data['pitches']={k:rings(unary_union([g.buffer(0) for g in gs]),0.003) for k,gs in pitch_groups.items()}
    # lane outlines: three inset lines within each track shape
    lane_lines=[]
    for g in tracks:
        for d in (0.022,0.041,0.060):
            try: inset=g.buffer(-d,join_style=1)
            except: continue
            if inset.is_empty:continue
            ring=inset.boundary.buffer(0.0032,cap_style=1,join_style=1)
            lane_lines.append(ring.intersection(g))
    # soccer field outlines / halfway lines / centre circles
    pitch_lines=[]; half_lines=[]; circles=[]
    for g,sport,surface,name in pitches:
        if sport!='soccer': continue
        try:rect=g.minimum_rotated_rectangle; pts=list(rect.exterior.coords)
        except:continue
        w=math.dist(pts[0],pts[1]); h=math.dist(pts[1],pts[2])
        if w<h: w,h=h,w; longvec=np.array(pts[2])-np.array(pts[1])
        else: longvec=np.array(pts[1])-np.array(pts[0])
        longvec=longvec/np.linalg.norm(longvec); c=g.centroid
        # halfway line is perpendicular to the long axis
        perp=np.array([-longvec[1],longvec[0]])
        half=g.intersection(LineString([tuple(np.array([c.x,c.y])-perp*2*w),tuple(np.array([c.x,c.y])+perp*2*w)]))
        if not half.is_empty: half_lines.append(half.buffer(0.0045,cap_style=1))
        r=max(0.025,min(w,h)*0.16)
        # approximate with 24-gon ring
        cc=Point(c.x,c.y).buffer(r,resolution=10)
        circ=cc.boundary.buffer(0.004,resolution=6).intersection(g)
        if not circ.is_empty: circles.append(circ)
        outline=g.boundary.buffer(0.004,resolution=4).intersection(g)
        if not outline.is_empty: pitch_lines.append(outline)
    data['track_lanes']=rings(unary_union(lane_lines),0.0015) if lane_lines else []
    data['pitch_lines']=rings(unary_union(pitch_lines+half_lines+circles),0.0015) if (pitch_lines or half_lines or circles) else []

    # ------------------------- road / path network -------------------------
    road_geoms={'arterial':[],'local':[],'lane':[],'path':[]}
    road_name_lines=[]
    for e in built:
        t=e.get('tags',{}); geom=e.get('geometry',[])
        hw=t.get('highway')
        if not hw or not geom or 'lon' not in geom[0]: continue
        try:l=LineString([to_model(p['lon'],p['lat']) for p in geom]).intersection(Bm)
        except:continue
        if l.is_empty:continue
        if hw in ('primary','secondary','tertiary'):
            cls,w='arterial',0.105
        elif hw in ('residential','living_street'):
            cls,w='local',0.070
        elif hw=='service':
            cls,w='lane',(0.040 if t.get('name') else 0.027)
        elif hw in ('footway','path','pedestrian','cycleway','steps'):
            cls,w='path',(0.018 if hw in ('footway','pedestrian','cycleway') else 0.014)
        else: continue
        try: buf=l.buffer(w/2,cap_style=1,join_style=1)
        except: continue
        road_geoms[cls].append(buf)
        if t.get('name') and hw in ('primary','secondary','tertiary','residential','service'):
            road_name_lines.append((l,t['name'],hw))
    data['roads']={}
    for cls,gs in road_geoms.items():
        u=clean_poly(unary_union([g.buffer(0) for g in gs])) if gs else None
        u=scale_to_boundary(u,Bm,0.0045) if u is not None else None
        data['roads'][cls]=rings(u,0.0045 if cls in ('arterial','local') else 0.0028) if u is not None else []
    # Named lines for avenue tree planting
    data['named_roads']=[]
    # union each name's lines into merged LineStrings
    byname={}
    for l,name,hw in road_name_lines:
        byname.setdefault(name,[]).append(l)
    for name,ls in byname.items():
        try:u=unary_union(ls)
        except:continue
        data['named_roads'].append({'name':name,'lines':[ [[round(x,4),round(y,4)] for x,y in l.coords] for l in (u.geoms if hasattr(u,'geoms') else [u]) if l.geom_type=='LineString']})

    # ------------------------- buildings -------------------------
    custom_ids={279309242,279302450,279301643,1467754477,219751253}
    custom_geoms={}
    custom_names={279309242:'东大门',279302450:'包玉刚图书馆',279301643:'新图书馆',1467754477:'新图书馆',219751253:'霍英东体育中心'}
    for e in built:
        if e['id'] in custom_ids:
            t=e.get('tags',{}); geom=e.get('geometry',[])
            try:g=Polygon([to_model(p['lon'],p['lat']) for p in geom]).intersection(Bm)
            except:continue
            if not g.is_empty: custom_geoms[e['id']]=g
    building_objs=[]; all_building_geoms=[]; seen_names={}
    for e in built:
        t=e.get('tags',{}); geom=e.get('geometry',[])
        if not t.get('building') or not geom: continue
        if e['id'] in custom_ids: continue
        name=t.get('name','')
        if '华东师范大学' in name or '华东师大' in name: continue
        try:g=Polygon([to_model(p['lon'],p['lat']) for p in geom]).intersection(Bm)
        except:continue
        g=clean_poly(g)
        if g is None or g.is_empty:continue
        parts=[p for p in poly_parts(g) if p.area>.004]
        if not parts: continue
        area=sum(p.area for p in parts)
        c=unary_union(parts).centroid
        btype=t.get('building','yes')
        # category
        living = btype in ('apartments','dormitory','residential') or any(k in name for k in ('公寓','宿舍','餐饮','餐厅','食堂','咖啡','超市','美食','商业','银行','招待所','活动中心（改造'))
        public = any(k in name for k in ('体育','游泳','堂','图书馆','文博','博物馆','艺术','展览','剧院','音乐厅','校医院','学生服务中心','服务'))
        academic = btype in ('university','school','college','office','public','construction','hospital','industrial','commercial','retail','yes') and not living and not public
        if btype in ('grandstand','stadium'): public=True; academic=False
        if public: cats='public'
        elif living: cats='living'
        elif academic: cats='academic'
        else: cats='service'
        # floors / height
        def fnum(x):
            try:return float(str(x).split(';')[0].replace('m',''))
            except:return None
        levels=fnum(t.get('building:levels'))
        htag=fnum(t.get('height'))
        if htag is not None: h=htag*0.025
        elif levels is not None: h=levels*0.1
        else:
            if cats=='living': h=0.38+min(0.18, (area**0.5)*0.085)
            elif cats=='public': h=0.36+min(0.22,(area**0.5)*0.10)
            elif cats=='academic': h=0.30+min(0.35,(area**0.5)*0.15)
            else: h=0.25+min(0.20,(area**0.5)*0.095)
        # gentle massing variety, keep landmarks' height tag exact
        if htag is None and levels is None and cats!='service':
            h += ((hashlib.md5(str(e['id']).encode()).digest()[0]/255.0)-0.5)*0.10
        h=max(0.23,min(h,1.25))
        poly_lists=[]
        for p in parts:
            p=orient(p,1.0)
            poly_lists.append([[round(x,4),round(y,4)] for x,y in list(p.exterior.coords)[:-1]])
        obj={'id':e['id'],'name':name,'type':btype,'category':cats,'area':round(area,4),'centroid':[round(c.x,3),round(c.y,3)],'height':round(h,3),'polygons':poly_lists,'levels':levels,'height_tag':htag}
        building_objs.append(obj); all_building_geoms+=parts
    data['buildings']=building_objs
    # custom footprints for builder
    data['custom_footprints']={str(k):{'name':custom_names[k],'rings':rings(g,0.005)} for k,g in custom_geoms.items()}
    # summary stats
    data['stats']={'buildings':len(building_objs),'custom_landmarks':list(custom_names.values()),'area_model_units':round(Bm.area,3),'water_pct':round(100*water_u.intersection(Bm).area/Bm.area,1) if water_u is not None else 0}
    data['_geoms']={'Bm':Bm,'green_unions':green_unions,'water':water_u,'tracks':tracks,'pitches':pitches,'buildings':all_building_geoms,'custom':custom_geoms,'green_sources':green_sources,'road_name_lines':road_name_lines}
    return data

if __name__=='__main__':
    import pickle
    d=main()
    geoms=d.pop('_geoms')
    with open(os.path.join(ROOT,'model_data.pkl'),'wb') as f: pickle.dump({'data':d,'geoms':geoms},f)
    with open(os.path.join(ROOT,'model_data.json'),'w') as f: json.dump(d,f,ensure_ascii=False,separators=(',',':'))
    print('stats',d['stats']);print('roads',{k:sum(len(p) for p in v) for k,v in d['roads'].items()})
    print('green',{k:len(v) for k,v in d['green'].items()},'water parts',len(d['water']),'lakes',[(x['name'],x['centroid']) for x in d['lakes']])
    print('building categories', {c:sum(1 for b in d['buildings'] if b['category']==c) for c in ['academic','living','public','service']})
    print('data json bytes',os.path.getsize(os.path.join(ROOT,'model_data.json')))
