"""Generate stylised campus-tree positions from the prepared geometry."""
import os,sys,pickle,json,math,random
ROOT=os.path.dirname(os.path.abspath(__file__))
from shapely.geometry import Polygon,Point,LineString,MultiPolygon
from shapely.ops import unary_union
import numpy as np

def parts(g):
    if g is None or g.is_empty:return []
    if g.geom_type=='Polygon':return [g]
    if hasattr(g,'geoms'):
        out=[]
        for x in g.geoms:out+=parts(x)
        return out
    return []
def rings_to_union(rs):
    ps=[]
    for rings in rs:
        try:ps.append(Polygon(rings[0],rings[1:]))
        except:pass
    return unary_union(ps) if ps else Polygon()

def main():
    obj=pickle.load(open(os.path.join(ROOT,'model_data.pkl'),'rb')); data=obj['data']; geoms=obj['geoms']
    rng=random.Random(20261216); np_rng=np.random.default_rng(20261216)
    Bm=geoms['Bm']; water=geoms['water']
    green=geoms['green_unions']
    buildings=unary_union(geoms['buildings']+list(geoms['custom'].values()))
    tracks=unary_union(geoms['tracks']) if geoms['tracks'] else Polygon()
    pitches=unary_union([p[0] for p in geoms['pitches']]) if geoms['pitches'] else Polygon()
    roadu=unary_union([rings_to_union(data['roads'][k]) for k in data['roads'] if data['roads'][k]])
    pathu=rings_to_union(data['roads'].get('path',[]))
    water_bank=water.buffer(.025)
    blocked=unary_union([buildings.buffer(.035),water.buffer(.02),tracks.buffer(.015),pitches.buffer(.008),roadu.buffer(.008)])
    # do not plant into water/road interiors; allow just beside path but not on it
    tree_pts=[]; tree_kinds=[]; tree_sizes=[]
    def too_close(p,dist=.068):
        if not tree_pts:return False
        arr=np.array(tree_pts)
        return np.min((arr[:,0]-p[0])**2+(arr[:,1]-p[1])**2)<dist*dist
    def allowed(x,y,on_green=True,check_block=True,close=.068):
        p=Point(x,y)
        if not Bm.contains(p):return False
        if check_block and blocked.contains(p):return False
        if on_green and not (green['grass'].contains(p) or green['wood'].contains(p) or green['farm'].contains(p)):return False
        if too_close((x,y),close):return False
        return True
    def add(x,y,kind,size):
        # jitter kind size colour by random
        tree_pts.append((round(x,4),round(y,4))); tree_kinds.append(kind); tree_sizes.append(round(size,4))
    def pick_kind(style='mixed'):
        if style=='deep':return rng.choices(['deep','sage','light'],[0.55,0.3,0.15])[0]
        if style=='garden':return rng.choices(['sage','light','deep','gold'],[0.34,0.28,0.24,0.14])[0]
        return rng.choices(['sage','deep','light','gold'],[0.38,0.27,0.27,0.08])[0]
    def random_in_poly(poly,n):
        minx,miny,maxx,maxy=poly.bounds; got=0; tries=0
        while got<n and tries<n*40+100:
            tries+=1; x=rng.uniform(minx,maxx); y=rng.uniform(miny,maxy); pt=Point(x,y)
            if poly.contains(pt) and not blocked.contains(pt) and Bm.contains(pt) and not too_close((x,y)):
                add(x,y,pick_kind(),rng.uniform(.88,1.16)); got+=1
        return got
    # sources: union geometry could overlap on boundaries, so sample directly per source
    sources=sorted(geoms['green_sources'],key=lambda z: (0 if (z[2] in ('园林标本植物园','樱花园','蔷薇园')) else 1 if z[0]=='wood' else 2 if z[0]=='grass' else 3))
    open_lawns=[]; added=0
    for cls,g,name,tag in sources:
        if g.is_empty or g.area<.015:continue
        if name in ('园林标本植物园','蔷薇园'):
            n=int(g.area*15); 
            for i in range(n):
                minx,miny,maxx,maxy=g.bounds
                for _ in range(40):
                    x=rng.uniform(minx,maxx); y=rng.uniform(miny,maxy); pt=Point(x,y)
                    if g.contains(pt) and not blocked.contains(pt) and not too_close((x,y)):
                        add(x,y,pick_kind('garden'),rng.uniform(.82,1.10)); added+=1;break
            continue
        if name=='樱花园':
            n=int(g.area*18); 
            for i in range(n):
                minx,miny,maxx,maxy=g.bounds
                for _ in range(40):
                    x=rng.uniform(minx,maxx); y=rng.uniform(miny,maxy); pt=Point(x,y)
                    if g.contains(pt) and not blocked.intersection(pt).is_empty is False and not blocked.contains(pt) and not too_close((x,y)):
                        add(x,y,'cherry',rng.uniform(.78,1.05)); added+=1;break
            continue
        if cls=='farm': continue
        if cls=='wood':
            n=int(g.area*24)
            for i in range(n): random_in_poly(g,1)
            continue
        # grass source
        if name=='电院大草坪' or (tag in ('grass','grassland') and g.area>1.0):
            open_lawns.append(g); continue
        dens=9.5 if g.area<.8 else 7.5
        n=max(1,int(g.area*dens)) if g.area>.03 else 0
        for i in range(n): random_in_poly(g,1)
    # plant a ring around the open lawns (perimeter, not the lawn itself)
    for g in open_lawns:
        try: b=g.boundary
        except: continue
        if b.is_empty:continue
        L=b.length
        n=max(6,int(L/.17))
        for i in range(n):
            p=b.interpolate((i+.5)*L/n)
            x,y=p.x,p.y
            for _ in range(6):
                ang=rng.uniform(0,2*math.pi); rr=rng.uniform(.055,.13)
                q=(x+math.cos(ang)*rr,y+math.sin(ang)*rr)
                if allowed(q[0],q[1],on_green=True,close=.075):
                    add(q[0],q[1],pick_kind(),rng.uniform(.83,1.12));break
    # avenue trees along named campus roads
    named={r['name']:r['lines'] for r in data['named_roads']}
    avenues=[('宣怀大道',.16,.25),('南洋南路',.26,.24),('南洋北路',.26,.24),('思源南路',.24,.24),('南洋西路',.25,.22),('南洋东路',.24,.24)]
    for road,spacing,sprob in avenues:
        for line in named.get(road,[]):
            if len(line)<2:continue
            ls=LineString(line); L=ls.length
            if L<.25:continue
            nmax=int(L/spacing)
            for i in range(nmax):
                f=(i+.5)/nmax; p=ls.interpolate(f*L)
                # tangent
                if f<.01:q=ls.interpolate(min(1,f+.01))
                elif f>.99:q=ls.interpolate(max(0,f-.01))
                else:q=ls.interpolate(f+.01)
                dx=q.x-p.x; dy=q.y-p.y; n=math.hypot(dx,dy) or 1; nx=-dy/n; ny=dx/n
                for sgn in (1,-1):
                    if rng.random()>sprob:continue
                    for off in (.058,.079,.101,.126):
                        x=p.x+sgn*nx*off+rng.uniform(-.01,.01); y=p.y+sgn*ny*off+rng.uniform(-.01,.01)
                        if allowed(x,y,on_green=False,close=.075):
                            kind='gold' if (road=='宣怀大道' and rng.random()<.16) else pick_kind('mixed')
                            add(x,y,kind,rng.uniform(.88,1.12));break
    # Cherry blossom belt around Siyuan Lake
    lake_candidates=[p for p in parts(water) if p.contains(Point(-8.25,-1.5))]
    if lake_candidates:
        lake=max(lake_candidates,key=lambda p:p.area).buffer(.002)
        ls=lake.exterior; L=ls.length
        for i in range(32):
            p=ls.interpolate((i+.3)*L/32)
            # estimate outward normal: vector from an interior point near (not centroid), or check both directions
            q=ls.interpolate(((i+.3)*L/32+.01)%1*L); dx=q.x-p.x; dy=q.y-p.y; n=math.hypot(dx,dy) or 1; nx=-dy/n; ny=dx/n
            for sgn in (1,-1):
                for off in (.055,.085,.115):
                    x=p.x+sgn*nx*off; y=p.y+sgn*ny*off
                    if Point(x,y).within(lake): continue
                    if allowed(x,y,on_green=True,close=.07):
                        add(x,y,'cherry',rng.uniform(.80,1.04));break
                else: continue
                break
    # add a few accent blossom trees near lake path (even if outside green source, but inside bank zone)
    extra=0
    for i in range(50):
        if extra>=9:break
        ang=rng.uniform(0,2*math.pi); rr=rng.uniform(.15,.23); x=-8.25+math.cos(ang)*rr*1.5; y=-1.5+math.sin(ang)*rr
        if allowed(x,y,on_green=False,close=.09) and not water.buffer(.05).contains(Point(x,y)):
            add(x,y,'cherry',rng.uniform(.82,1.05)); extra+=1
    # small ornamental gold clusters at central library plaza edge (subtle)
    for cx,cy in [(1.5,0.75),(1.9,2.2),(-2.6,3.7),(9.3,0.3)]:
        for i in range(4):
            x=cx+rng.uniform(-.2,.2); y=cy+rng.uniform(-.16,.16)
            if allowed(x,y,on_green=False,check_block=True,close=.08):
                add(x,y,'gold',rng.uniform(.78,.95))
    trees=[{'x':x,'y':y,'kind':k,'size':s} for (x,y),k,s in zip(tree_pts,tree_kinds,tree_sizes)]
    out={'trees':trees,'stats':{'total':len(trees),'kinds':{k:sum(1 for t in trees if t['kind']==k) for k in sorted(set(tree_kinds))}}}
    json.dump(out,open(os.path.join(ROOT,'trees.json'),'w'),ensure_ascii=False,separators=(',',':'))
    print(out['stats']); print('bounds',min(t['x'] for t in trees),max(t['x'] for t in trees),min(t['y'] for t in trees),max(t['y'] for t in trees))
if __name__=='__main__': main()
