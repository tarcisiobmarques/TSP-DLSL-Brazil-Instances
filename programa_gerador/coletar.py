"""Coleta com cache por consulta e retomada por cidade."""
import argparse
import csv
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path
import time

import requests
from pyproj import CRS, Transformer
from shapely.geometry import box, mapping
from shapely.ops import transform

HERE = Path(__file__).resolve().parent
PRIMARY = 'https://overpass-api.de/api/interpreter'
ENDPOINTS = [PRIMARY, 'https://maps.mail.ru/osm/tools/overpass/api/interpreter',
             'https://overpass.private.coffee/api/interpreter']
STATIONS = ('["amenity"="parking"]', '["place"="square"]', '["leisure"="park"]',
            '["highway"~"^(rest_area|services)$"]')
CLIENTS = tuple(f'["{tag}"]' for tag in ('amenity','shop','tourism','office','leisure',
                                       'historic','healthcare','public_transport')) + ('["building"]["name"]',)
# Perfil drive de OSMnx. A expressão e a versão do pacote ficam no registro.
ROAD_FILTER = '["highway"]["area"!~"yes"]["access"!~"private"]["highway"!~"abandoned|bridleway|bus_guideway|construction|corridor|cycleway|elevator|escalator|footway|no|path|pedestrian|planned|platform|proposed|raceway|razed|rest_area|service|services|steps|track"]["motor_vehicle"!~"no"]["motorcar"!~"no"]["service"!~"alley|driveway|emergency_access|parking|parking_aisle|private"]'


def cities():
    with (HERE/'cidades.csv').open() as f:
        return list(csv.DictReader(f))


def area_for(city):
    lon, lat = float(city['lon']), float(city['lat'])
    zone = int((lon+180)//6)+1
    epsg = (32600 if lat >= 0 else 32700)+zone
    forward = Transformer.from_crs(4326, epsg, always_xy=True)
    reverse = Transformer.from_crs(epsg, 4326, always_xy=True)
    x,y = forward.transform(lon,lat)
    area = transform(reverse.transform, box(x-9950,y-4950,x+9950,y+4950))
    road_area = transform(reverse.transform, box(x-10450,y-5450,x+10450,y+5450))
    return area, road_area, epsg


def statements(filters, bbox):
    return ''.join(f'nwr{f}({bbox});' for f in filters)


def bbox_of(area):
    w,s,e,n = area.bounds
    return f'{s:.7f},{w:.7f},{n:.7f},{e:.7f}'


def queries(area, road_area):
    bbox = bbox_of(area)
    head='[out:json][timeout:120];'
    return {
        'clientes': head + '('+statements(CLIENTS,bbox)+');out center;',
        'estacoes': head + '('+statements(STATIONS,bbox)+');out geom;>;out body;',
        'vias': head + f'way{ROAD_FILTER}({bbox_of(road_area)});out body;>;out skel;',
    }


def download(query, out):
    digest = sha256(query.encode()).hexdigest()
    if out.is_file() and out.with_suffix('.meta.json').is_file():
        meta=json.loads(out.with_suffix('.meta.json').read_text())
        if meta['consulta_sha256']==digest:
            return
    errors = []
    for retry in range(2):
        for endpoint in ENDPOINTS:
            try:
                with requests.get(endpoint, params={'data':query}, timeout=(12,75),
                                  headers={'User-Agent':'PCV-LELD research dataset generator/1.0'}) as req:
                    req.raise_for_status()
                    data=req.json()
                if not data.get('elements') or data.get('remark'):
                    raise ValueError(f'resposta incompleta: {str(data.get("remark","sem elementos"))[:200]}')
                tmp = out.with_suffix('.tmp')
                with gzip.open(tmp,'wt',encoding='utf-8') as f:
                    json.dump(data,f,ensure_ascii=False,separators=(',',':'))
                tmp.replace(out)
                out.with_suffix('.meta.json').write_text(json.dumps({
                    'endpoint':endpoint,'consulta_sha256':digest,'obtido_utc':datetime.now(timezone.utc).isoformat(),
                    'timestamp_osm':data.get('osm3s',{}).get('timestamp_osm_base'),'tentativas_falhas':errors,
                },ensure_ascii=False,indent=2))
                time.sleep(1)
                return
            except (requests.RequestException,ValueError) as exc:
                errors.append(f'{endpoint}: {type(exc).__name__} {str(exc).split(" for url:")[0][:180]}')
        time.sleep(4*(retry+1))
    raise RuntimeError(' | '.join(errors))


def collect(cache, city):
    dest = cache / f'{city["cidade"]}_{city["uf"]}'
    dest.mkdir(parents=True,exist_ok=True)
    area, roads, epsg = area_for(city)
    (dest/'recorte.json').write_text(json.dumps({'epsg':epsg,'area':mapping(area),'vias':mapping(roads)}))
    for name,q in queries(area,roads).items():
        (dest/f'{name}.overpass').write_text(q)
        download(q,dest/f'{name}.json.gz')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--regiao')
    p.add_argument('--cidade')
    opts=p.parse_args()
    for city in cities():
        if (opts.regiao and city['regiao']!=opts.regiao) or (opts.cidade and city['cidade']!=opts.cidade):
            continue
        try:
            collect(opts.cache,city)
            print(city['cidade'],'coletada',flush=True)
        except Exception as exc:
            print(city['cidade'],str(exc),flush=True)

if __name__=='__main__':
    main()
