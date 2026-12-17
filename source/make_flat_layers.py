"""Triangulate every flat cartographic layer; Blender's Python has no Shapely."""
import os,sys,pickle,json
ROOT=os.path.dirname(os.path.abspath(__file__))
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely.validation import make_valid
import shapely
from shapely import constrained_delaunay_triangles

def parts(g):
    if g is None or g.is_empty:return []
    if g.geom_type=='Polygon':return [g]
    if hasattr(g,'geoms'):
        out=[]
        for x in g.geoms:out+=parts(x)
        return out
    return []
def rings_to_geom(rings):
    ps=[]
    for rs in rings:
        try:ps.append(make_valid(Polygon(rs[0],rs[1:])))
        except Exception as e:pass
    return unary_union(ps) if ps else Polygon()
def tris(g,tol=0.0):
    out=[]; total=0
    for p in parts(g):
        if p.area<1e-8: continue
        if tol: p=p.simplify(tol,preserve_topology=True)
        try:
            tc=constrained_delaunay_triangles(p)
        except Exception as e:
            print('triangulation fail',e);continue
        for t in parts(tc):
            if t.area<1e-9:continue
            xs=list(t.exterior.coords)[:3]
            out.append([round(xs[0][0],4),round(xs[0][1],4),round(xs[1][0],4),round(xs[1][1],4),round(xs[2][0],4),round(xs[2][1],4)])
            total+=t.area
    return out,round(total,4)

if __name__=='__main__':
    obj=pickle.load(open(os.path.join(ROOT,'model_data.pkl'),'rb')); d=obj['data']; geoms=obj['geoms']; Bm=geoms['Bm']; water=geoms['water']
    layers={}
    # (triangles from geometry)
    layers['bank']=tris(water.buffer(.032,join_style=1).intersection(Bm),.0025)
    layers['water']=tris(water,.003)
    for k in ['grass','wood','farm']:
        layers['green_'+k]=tris(geoms['green_unions'].get(k),.003)
    layers['tracks']=tris(rings_to_geom(d['tracks']),.003)
    for k,rs in d['pitches'].items(): layers['pitch_'+k]=tris(rings_to_geom(rs),.002)
    layers['track_lanes']=tris(rings_to_geom(d['track_lanes']),.001)
    layers['pitch_lines']=tris(rings_to_geom(d['pitch_lines']),.001)
    for k in ['arterial','local','lane','path']:
        layers['road_'+k]=tris(rings_to_geom(d['roads'].get(k,[])),.002)
    data_out={}
    for k,(ts,area) in layers.items():
        data_out[k]={'tris':ts,'area':area}
        print(k,len(ts),'tris',area,'area')
    json.dump(data_out,open(os.path.join(ROOT,'flat_layers.json'),'w'),separators=(',',':'))
    print('bytes',os.path.getsize(os.path.join(ROOT,'flat_layers.json')))
