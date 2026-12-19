"""Fallback Overpass: extrai o mesmo cadastro de um recorte regional OSM PBF."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
from math import floor
from pathlib import Path
import re

import osmium

from coletar import ROAD_FILTER, area_for, cities, queries
from referencia_piloto import station_category

CLIENT_KEYS={'amenity','shop','tourism','office','leisure','historic','healthcare','public_transport'}
DRIVE_RULES=[(k,re.compile(p)) for k,p in re.findall(r'\["([^"]+)"!~"([^"]+)"\]',ROAD_FILTER)]


def is_client(tags):
    return any(k in tags for k in CLIENT_KEYS) or ('building' in tags and 'name' in tags)


def is_road(tags):
    return 'highway' in tags and not any(pattern.search(tags.get(k,'')) for k,pattern in DRIVE_RULES)


def center(geometry):
    x=[p['lon'] for p in geometry]
    y=[p['lat'] for p in geometry]
    return dict(lon=(min(x)+max(x))/2,lat=(min(y)+max(y))/2)


def bbox_contains(bounds,x,y):
    lo,bot,hi,top=bounds
    return lo<=x<=hi and bot<=y<=top


class Regional(osmium.SimpleHandler):
    def __init__(self, candidates):
        super().__init__()
        self.bins=defaultdict(list)
        self.way_cities=defaultdict(set)
        self.data=[]
        for i,c in enumerate(candidates):
            area,roads,epsg=area_for(c)
            self.data.append({'city':c,'area':area,'road_area':roads,'epsg':epsg,
                              'bounds':area.bounds,'road_bounds':roads.bounds,
                              'ways':{},'nodes':{},'pois':[], 'relations':[]})
            w,s,e,n=roads.bounds
            for x in range(floor(w*4),floor(e*4)+1):
                for y in range(floor(s*4),floor(n*4)+1):
                    self.bins[(x,y)].append(i)

    def node(self,node):
        x,y=node.location.lon,node.location.lat
        possible=self.bins.get((floor(x*4),floor(y*4)))
        if possible is None or not len(node.tags):
            return
        tags=dict(node.tags)
        poi=is_client(tags)
        station=station_category(tags)
        if not (poi or station or 'entrance' in tags):
            return
        obj=dict(type='node',id=node.id,lon=x,lat=y,tags=tags)
        for i in possible:
            d=self.data[i]
            if bbox_contains(d['road_bounds'],x,y):
                d['nodes'][node.id]=obj
                if poi and bbox_contains(d['bounds'],x,y):
                    d['pois'].append(obj)

    def way(self,way):
        points=[]
        cities_here=set()
        for node in way.nodes:
            if not node.location.valid():
                continue
            x,y=node.lon,node.lat
            points.append((node.ref,x,y))
            for i in self.bins.get((floor(x*4),floor(y*4)),()):
                if i not in cities_here and bbox_contains(self.data[i]['road_bounds'],x,y):
                    cities_here.add(i)
        if not cities_here or len(points)<2:
            return
        tags=dict(way.tags)
        obj=dict(type='way',id=way.id,nodes=[p[0] for p in points],tags=tags,
                 geometry=[dict(lon=x,lat=y) for _,x,y in points])
        self.way_cities[way.id]=cities_here
        for i in cities_here:
            d=self.data[i]
            d['ways'][way.id]=obj
            if is_client(tags) and any(bbox_contains(d['bounds'],x,y) for _,x,y in points):
                d['pois'].append(dict(type='way',id=way.id,tags=tags,center=center(obj['geometry'])))

    def relation(self,rel):
        tags=dict(rel.tags)
        is_station=station_category(tags)
        if not (is_station or is_client(tags)):
            return
        members=[dict(type={'w':'way','n':'node','r':'relation'}[m.type],ref=m.ref,role=m.role)
                 for m in rel.members]
        candidate_ids=set().union(*(self.way_cities.get(m['ref'],set()) for m in members if m['type']=='way'))
        for i in candidate_ids:
            d=self.data[i]
            geom=[p for m in members if m['type']=='way' and m['ref'] in d['ways']
                  for p in d['ways'][m['ref']]['geometry']]
            if not geom or not any(bbox_contains(d['bounds'],p['lon'],p['lat']) for p in geom):
                continue
            d['relations'].append(dict(type='relation',id=rel.id,tags=tags,members=members))
            if is_client(tags):
                d['pois'].append(dict(type='relation',id=rel.id,tags=tags,center=center(geom)))

    def save(self, target, endpoint, timestamp, source_hash):
        for d in self.data:
            city=d['city']
            dst=target/f'{city["cidade"]}_{city["uf"]}'
            dst.mkdir(parents=True,exist_ok=True)
            graph_nodes={}
            roads=[]
            station_ways={}
            stations=[]
            for w in d['ways'].values():
                tags=w['tags']
                if is_road(tags):
                    roads.append({k:v for k,v in w.items() if k!='geometry'})
                    for uid,coord in zip(w['nodes'],w['geometry']):
                        graph_nodes[uid]=dict(type='node',id=uid,**coord)
                if station_category(tags) and any(bbox_contains(d['bounds'],p['lon'],p['lat'])
                                                   for p in w['geometry']):
                    station_ways[w['id']]=w
            for rel in d['relations']:
                if station_category(rel['tags']):
                    stations.append(rel)
                    for m in rel['members']:
                        if m['type']=='way' and m['ref'] in d['ways']:
                            station_ways[m['ref']]=d['ways'][m['ref']]
            stations.extend(station_ways.values())
            stations.extend(n for n in d['nodes'].values()
                            if (station_category(n['tags']) or 'entrance' in n['tags'])
                            and bbox_contains(d['road_bounds'],n['lon'],n['lat']))
            query=queries(d['area'],d['road_area'])
            json_dump={'clientes':d['pois'],'vias':[*roads,*graph_nodes.values()],'estacoes':stations}
            for key,elements in json_dump.items():
                out=dst/f'{key}.json.gz'
                if out.exists() and (dst/f'{key}.json.meta.json').exists():
                    continue
                (dst/f'{key}.overpass').write_text(query[key])
                with gzip.open(out,'wt',encoding='utf-8') as f:
                    json.dump({'osm3s':{'timestamp_osm_base':timestamp},'elements':elements},
                              f,ensure_ascii=False,separators=(',',':'))
                (dst/f'{key}.json.meta.json').write_text(json.dumps({
                    'endpoint':endpoint,'metodo':'extrato OSM Geofabrik PBF', 'source_sha256':source_hash,
                    'consulta_sha256':sha256(query[key].encode()).hexdigest(),
                    'timestamp_osm':timestamp,'obtido_utc':datetime.now(timezone.utc).isoformat(),
                },ensure_ascii=False,indent=2))
            (dst/'recorte.json').write_text(json.dumps({'epsg':d['epsg'],'area':d['area'].__geo_interface__,
                                                       'vias':d['road_area'].__geo_interface__}))
            print(city['cidade'],{k:len(v) for k,v in json_dump.items()},flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('extrato',type=Path)
    p.add_argument('regiao')
    p.add_argument('origem')
    p.add_argument('cache',type=Path)
    args=p.parse_args()
    with osmium.io.Reader(str(args.extrato)) as reader:
        timestamp=reader.header().get('osmosis_replication_timestamp')
    with args.extrato.open('rb') as file:
        import hashlib
        source_hash=hashlib.file_digest(file,'sha256').hexdigest()
    handler=Regional([c for c in cities() if c['regiao']==args.regiao])
    handler.apply_file(str(args.extrato),locations=True,idx='flex_mem')
    handler.save(args.cache,args.origem,timestamp,source_hash)

if __name__=='__main__':
    main()
