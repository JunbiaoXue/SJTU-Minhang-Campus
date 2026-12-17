import urllib.request, urllib.parse, json, time, os, sys
BBOX='31.0185,121.4178,31.0363,121.4466'
queries={
 'built': f'''[out:json][timeout:180];(
   way["building"]({BBOX});
   way["highway"]({BBOX});
   way["leisure"]({BBOX});
   way["amenity"]({BBOX});
   way["tourism"]({BBOX});
   way["barrier"]({BBOX});
 );out geom;''',
 'land': f'''[out:json][timeout:180];(
   way["landuse"]({BBOX});
   way["natural"]({BBOX});
   way["waterway"]({BBOX});
   relation["natural"="water"]({BBOX});
   relation["landuse"]({BBOX});
   relation["leisure"]({BBOX});
 );out geom;''',
}
for name,q in queries.items():
    path=f'SJTU_Minhang_Campus/osm_{name}.json'
    if os.path.exists(path) and os.path.getsize(path)>1000:
        print('cached',name,os.path.getsize(path)); continue
    last=''
    for attempt in range(5):
        try:
            req=urllib.request.Request('https://overpass-api.de/api/interpreter',data=urllib.parse.urlencode({'data':q}).encode(),headers={'User-Agent':'SJTU-campus-diorama/1.0'})
            with urllib.request.urlopen(req,timeout=220) as r: b=r.read()
            j=json.loads(b); assert j.get('elements'); open(path,'wb').write(b)
            print('OK',name,len(j['elements']),len(b)); break
        except Exception as e:
            last=e; print('retry',name,e); time.sleep(5+attempt*5)
    else: print('FAILED',name,last)
