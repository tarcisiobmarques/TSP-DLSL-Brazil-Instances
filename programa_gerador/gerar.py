"""Geração e auditoria de instâncias. Retoma cidades validadas e reaproveita o cache."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import gzip
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import shutil
import unicodedata

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
from pyproj import Transformer
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import Point, shape

from coletar import cities, collect, queries, area_for
from referencia_piloto import (
    CAPACITY, GEOD, draw, key, load_stations, read_csv, spread,
    station_category, table, write_matrix,
)

SIZES = dict(zip(range(50,501,50),(5,8,11,13,16,19,22,24,27,30)))
REGIONS = ('Norte','Nordeste','Centro-Oeste','Sudeste','Sul')
MAP_FIELDS = ['Rotulo','ID_Mestre','No_OSM','Nome','Latitude','Longitude','Papel','osm_tipo',
              'osm_id','Categoria','Distancia_ate_no_m','No_Acesso_OSM','Metodo_Acesso','Tags_OSM']
EX_FIELDS = ['osm_tipo','osm_id','Nome','Categoria','Motivo']
REQUIRED = ['deposito.txt','clientes.txt','estacoes.txt','mapa_instancia.csv','viabilidade_VD.csv']


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def json_write(dest, data):
    dest.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')


def load_snapshot(dest, name):
    with gzip.open(dest/f'{name}.json.gz','rt',encoding='utf-8') as f:
        return json.load(f)


def metadata_valid(cache, city):
    area, roads, _ = area_for(city)
    for name,q in queries(area,roads).items():
        meta=cache/f'{name}.json.meta.json'
        if not meta.exists() or not (cache/f'{name}.json.gz').exists():
            return False
        if json.loads(meta.read_text())['consulta_sha256'] != sha256(q.encode()).hexdigest():
            return False
    return True


def norm_name(name):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',name.casefold())
                            if not unicodedata.combining(c) and (c.isalnum() or c.isspace())).split())


def make_graph(raw, forward):
    graph = ox.graph._create_graph([raw],bidirectional=False)
    # A mesma componente dá acesso dirigido nos dois sentidos entre todos os locais.
    connected = sorted(max(nx.strongly_connected_components(graph),key=lambda c:(len(c),-min(c))))
    graph = graph.subgraph(connected).copy()
    gx,gy = forward.transform([graph.nodes[u]['x'] for u in connected],
                              [graph.nodes[u]['y'] for u in connected])
    return graph, connected, np.column_stack((gx,gy))


def source_row(obj):
    tags = obj.get('tags',{})
    category = station_category(tags)
    if not category:
        category = next((f'{tag}:{tags[tag]}' for tag in
                         ('amenity','shop','tourism','office','leisure','historic','healthcare',
                          'public_transport','building') if tag in tags),'outro')
    return {'osm_tipo':obj['type'],'osm_id':obj['id'],'Nome':tags.get('name',''),
            'Categoria':category,'Tags_OSM':json.dumps(tags,ensure_ascii=False,sort_keys=True)}


def make_places(client_raw, station_raw, area, forward, connected, graph_xy):
    import referencia_piloto as piloto
    piloto.PROJ = forward
    tree = cKDTree(graph_xy)
    candidates, exclusions = load_stations(station_raw,area,tree,connected)
    raw_stations = {(o['type'],o['id']) for o in station_raw if station_category(o.get('tags',{}))}
    rows, occupied, coords = [], set(), set()
    station_names = {}
    for row, options in sorted(candidates,key=lambda p:(len(p[1]),key(p[0]))):
        for _, dist, lon, lat, ref, method, idx in options:
            node = connected[idx]
            if node in occupied or (lon,lat) in coords:
                continue
            rows.append(dict(row, Longitude=lon, Latitude=lat, No_OSM=node,
                             Distancia_ate_no_m=float(dist),No_Acesso_OSM=ref or '',Metodo_Acesso=method))
            occupied.add(node)
            coords.add((lon,lat))
            if row['Nome']:
                station_names.setdefault(norm_name(row['Nome']),[]).append(forward.transform(lon,lat))
            break
        else:
            exclusions.append(dict(row,Motivo='estação sem associação distinta entre os acessos elegíveis'))
    nstations=len(rows)
    pending=[]
    for obj in client_raw:
        row=source_row(obj)
        tags=obj.get('tags',{})
        if key(row) in raw_stations or station_category(tags):
            continue
        if (tags.get('amenity') in {'parking_space','parking_entrance'} or tags.get('entrance')
                or tags.get('public_transport')=='stop_position'):
            exclusions.append(dict(row,Motivo='infraestrutura de acesso ou posição de parada'))
            continue
        pt=obj.get('center',obj)
        if not {'lon','lat'} <= pt.keys():
            exclusions.append(dict(row,Motivo='sem coordenada OSM'))
            continue
        lon,lat=pt['lon'],pt['lat']
        if not area.covers(Point(lon,lat)):
            exclusions.append(dict(row,Motivo='fora do recorte projetado'))
            continue
        x,y = forward.transform(lon,lat)
        dist,idx = tree.query((x,y))
        if dist>150:
            exclusions.append(dict(row,Motivo='associação acima de 150 m'))
        else:
            pending.append((0 if row['Nome'] else 1,dist,key(row),row,lon,lat,connected[idx],x,y))
    names={}
    for _, dist, _, row, lon, lat, node, x, y in sorted(pending,key=lambda x:x[:3]):
        name=norm_name(row['Nome'])
        if node in occupied or (lon,lat) in coords:
            reason='nó viário ou coordenada já associados'
        elif name and any((x-a)**2+(y-b)**2 <= 60**2
                          for a,b in (*station_names.get(name,[]),*names.get(name,[]))):
            reason='mesmo nome normalizado em até 60 m'
        else:
            rows.append(dict(row,Longitude=lon,Latitude=lat,No_OSM=node,Distancia_ate_no_m=float(dist),
                             No_Acesso_OSM='',Metodo_Acesso='nó viário mais próximo'))
            occupied.add(node)
            coords.add((lon,lat))
            if name:
                names.setdefault(name,[]).append((x,y))
            continue
        exclusions.append(dict(row,Motivo=reason))
    require(len(rows)>=500 and nstations>=6,
            f'base insuficiente após filtragem: {len(rows)-nstations} clientes, {nstations} estações')
    for i,row in enumerate(rows,1):
        row['ID']=i
    return rows, nstations, exclusions, len(raw_stations)


def air_between(rows, left, right):
    left = [rows[i] for i in left]
    right = [rows[i] for i in right]
    lo = np.repeat([r['Longitude'] for r in left],len(right))
    la = np.repeat([r['Latitude'] for r in left],len(right))
    l2 = np.tile([r['Longitude'] for r in right],len(left))
    a2 = np.tile([r['Latitude'] for r in right],len(left))
    return GEOD.inv(lo,la,l2,a2)[2].reshape(len(left),len(right))


def station_order(coords, air, vd_viable, count):
    selected=[]
    remaining=list(range(len(coords)))
    uncovered=np.ones(vd_viable.shape[0],dtype=bool)
    nearest=None
    separation=None
    while len(selected)<count:
        if not selected:
            score=-air.mean(axis=0)
        else:
            improvement=np.maximum(nearest[:,None]-air,0).mean(axis=0)
            score=(.65*separation/max(separation[remaining].max(),1e-9)
                   +.35*improvement/max(improvement[remaining].max(),1e-9))
        gains=vd_viable[uncovered].sum(axis=0)
        best=max(remaining,key=lambda j:(gains[j],score[j],-j))
        selected.append(best)
        remaining.remove(best)
        uncovered &= ~vd_viable[:,best]
        straight=np.linalg.norm(coords-coords[best],axis=1)
        separation=straight if separation is None else np.minimum(separation,straight)
        nearest=air[:,best] if nearest is None else np.minimum(nearest,air[:,best])
    return selected


def plan_instances(rows, ns, xy):
    center=np.median(xy,axis=0)
    parking=[i for i in range(ns) if rows[i]['Categoria']=='amenity:parking']
    require(parking,'sem estacionamento validado para depósito')
    depot=min(parking,key=lambda i:(np.sum((xy[i]-center)**2),i))
    stations=[i for i in range(ns) if i!=depot]
    poi=list(range(ns,len(rows)))
    client_order=spread(xy,poi,[depot],min(len(poi),499))
    pool_air=air_between(rows,client_order,stations)
    plans=[]
    for total,nd in SIZES.items():
        target=(total+5)//10
        low=max(1,total-1-len(client_order),min(target,len(stations)))
        high=min(len(stations),total-2,max(low,target+max(5,(target+3)//4)))
        for k in range(low,high+1):
            n=total-1-k
            vd_n=(3*n+50)//100
            aws=pool_air[:n]
            w=1+.25*(np.arange(n)%17)
            energy=aws*(20.2+w[:,None])*1.25*9.81/(.66*3.5)
            viable=np.flatnonzero((energy<=CAPACITY).any(axis=1)).tolist()
            if len(viable)<vd_n:
                continue
            vd_sources=spread(xy,[client_order[i] for i in viable],[depot],vd_n)
            vd_index=[client_order.index(i) for i in vd_sources]
            positions=station_order(xy[stations],aws,(energy<=CAPACITY)[vd_index],k)
            if not (energy[np.ix_(vd_index,positions)]<=CAPACITY).any(axis=1).all():
                continue
            nearest=aws[:,positions].min(axis=1)
            baseline=aws.min(axis=1)
            p95=float(np.percentile(nearest,95))
            escala=float(np.linalg.norm(np.ptp(xy[client_order[:n]],axis=0)))/np.sqrt(k)
            limit=max(1600.,.58*escala,float(np.percentile(baseline,95))+950.)
            if p95>limit or nearest.max()>max(3200.,.78*escala,baseline.max()+1800.):
                continue
            selected=[stations[j] for j in positions]
            clients=client_order[:n]
            plans.append(dict(depot=depot,clients=clients,stations=selected,vd=vd_index, nd=nd,
                target=target,cobertura_p95_m=p95,cobertura_p95_limite_m=limit,
                cobertura_p95_base_m=float(np.percentile(baseline,95)),
                ajuste=('' if k==target else
                        'ajuste por disponibilidade, cobertura ou energia; preservado o total')))
            break
        else:
            raise ValueError(f'{total} locais: cobertura ou energia insuficiente para {low}–{high} estações')
    return plans


def master_distances(rows, ordered, graph, connected):
    node_index={node:i for i,node in enumerate(connected)}
    weights={}
    for u,v,a in graph.edges(data=True):
        p=node_index[u],node_index[v]
        weights[p]=min(weights.get(p,np.inf),float(a['length']))
    u,v=zip(*weights)
    sparse=csr_matrix((list(weights.values()),(u,v)),shape=(len(graph),len(graph)))
    indices=[node_index[rows[i]['No_OSM']] for i in ordered]
    # Blocos limitam o pico de memória em cidades com grafos maiores.
    truck=np.vstack([dijkstra(sparse, directed=True,indices=indices[i:i+32])[:,indices]
                     for i in range(0,len(indices),32)])
    air=air_between(rows,ordered,ordered)
    air=(air+air.T)/2
    for matrix in (truck,air):
        np.fill_diagonal(matrix,0)
        off=~np.eye(len(indices),dtype=bool)
        require(np.isfinite(matrix).all() and (matrix[off]>0).all(),'matriz mestra inválida')
    return truck,air


def validate_output(out, nome, places, config):
    table_rows=read_csv(out/'mapa_instancia.csv')
    require([r['Rotulo'] for r in table_rows]==[p['Rotulo'] for p in places], 'mapa fora de ordem')
    require(len({r['No_OSM'] for r in table_rows})==config['Total_locais']==len(places),
            'nós repetidos ou total incorreto')
    require(len({(r['osm_tipo'],r['osm_id']) for r in table_rows})==len(places),
            'objetos OSM repetidos')
    require(len({(r['Longitude'],r['Latitude']) for r in table_rows})==len(places),
            'coordenadas repetidas')
    for file,prefix in [('deposito.txt','D'),('clientes.txt','C'),('estacoes.txt','E')]:
        txt=(out/file).read_text().splitlines()
        wanted=[p for p in places if p['Rotulo'].startswith(prefix)]
        require(len(txt)==len(wanted),'contagem TXT divergente')
        for line,row in zip(txt,wanted):
            expected=f'{row["Longitude"]:.9f}|{row["Latitude"]:.9f}'
            if prefix=='C':
                expected+=f'|{int(row["Papel"]=="cliente_VD")}'
            require(line==expected,'coordenada ou papel divergente no TXT')
    require(sum(r['Papel']=='cliente_VD' for r in table_rows)==config['|VD|'],'VD divergente')
    require(sum(r['Rotulo'].startswith('C') for r in table_rows)==config['|VC|'],'VC divergente')
    require(sum(r['Rotulo'].startswith('E') for r in table_rows)==config['|VS|'],'VS divergente')
    for f in REQUIRED+[f'{nome}_mapa.png',f'{nome}_mapa.pdf',f'{nome}.gpkg']:
        require((out/f).stat().st_size>0,f'arquivo vazio: {f}')
    layers=gpd.list_layers(out/f'{nome}.gpkg')
    require(set(layers['name'])=={'locais','area_estudo'},'GeoPackage sem camadas obrigatórias')
    require(len(gpd.read_file(out/f'{nome}.gpkg',layer='locais',columns=[]))==len(places),
            'GeoPackage com contagem divergente')


def export_instance(dest, city, plan, rows, ids, truck, air, graph, connected, graph_xy, xy, area, common):
    clients,stations=plan['clients'],plan['stations']
    selected=[plan['depot'],*clients,*stations]
    n,k=len(clients),len(stations)
    total=1+n+k
    nome=f'{city["cidade"]}-{total}'
    out=dest/nome
    out.mkdir(exist_ok=True)
    labels=['D',*[f'C{i}' for i in range(n)],*[f'E{i}' for i in range(k)]]
    vd=set(plan['vd'])
    roles=['deposito',*['cliente_VD' if i in vd else 'cliente_VDT' for i in range(n)],
           *['estacao_candidata']*k]
    places=[dict(rows[i],ID_Mestre=ids[i]+1,Rotulo=label,Papel=role)
            for i,label,role in zip(selected,labels,roles)]
    table(out/'mapa_instancia.csv',places,MAP_FIELDS)
    for prefix,file in [('D','deposito.txt'),('C','clientes.txt'),('E','estacoes.txt')]:
        lines=[]
        for p in places:
            if p['Rotulo'].startswith(prefix):
                line=f'{p["Longitude"]:.9f}|{p["Latitude"]:.9f}'
                if prefix=='C':
                    line+=f'|{int(p["Papel"]=="cliente_VD")}'
                lines.append(line)
        (out/file).write_text('\n'.join(lines)+'\n',encoding='utf-8')
    indices=[ids[i] for i in selected]
    a=air[np.ix_(indices,indices)]
    t=truck[np.ix_(indices,indices)]
    require(np.array_equal(a,a.T),'matriz aérea assimétrica')
    off=~np.eye(total,dtype=bool)
    require((a[off]>0).all() and (t[off]>0).all() and np.isfinite(t).all()
            and (t.diagonal()==0).all(),'distância inválida na submatriz')
    weight=1+.25*(np.arange(n)%17)
    dist=a[1:n+1,n+1:]
    energy=dist*(20.2+weight[:,None])*1.25*9.81/(.66*3.5)
    audit=[]
    for j in sorted(vd):
        best=int(energy[j].argmin())
        eu=float(energy[j,best])
        require(eu<=CAPACITY,'VD sem energia viável')
        audit.append({'Cliente':f'C{j}','Estacao':f'E{best}','Peso_kg':weight[j],
                      'Distancia_m':dist[j,best],'Energia_J':eu,
                      'Estacoes_viaveis':int((energy[j]<=CAPACITY).sum())})
    table(out/'viabilidade_VD.csv',audit)
    config={'Instância':nome,'|VC|':n,'|VS|':k,'|VD|':len(vd),'nd':plan['nd'],'Total_locais':total}
    require(total in SIZES and plan['nd']==SIZES[total] and len(vd)==(3*n+50)//100,'parâmetros inconsistentes')
    geometry=gpd.points_from_xy([p['Longitude'] for p in places],[p['Latitude'] for p in places])
    gpkg=out/f'{nome}.gpkg'
    gpd.GeoDataFrame(places,geometry=geometry,crs=4326).to_file(gpkg,layer='locais')
    gpd.GeoDataFrame(geometry=[area],crs=4326).to_file(gpkg,layer='area_estudo')
    draw(graph,connected,graph_xy,xy[selected],roles,output=out,nome=nome)
    station_dist=a[n+1:,n+1:][np.triu_indices(k,1)]
    nearest=dist.min(axis=1)
    metrics=dict(config,**common,VDT=n-len(vd),estacoes_referencia=plan['target'],ajuste=plan['ajuste'],
        p95_cliente_estacao_m=float(np.percentile(nearest,95)),p95_referencia_pool_m=plan['cobertura_p95_base_m'],
        p95_limite_m=plan['cobertura_p95_limite_m'],media_cliente_estacao_m=float(nearest.mean()),
        max_cliente_estacao_m=float(nearest.max()),clientes_ate_500m=int((nearest<=500).sum()),
        clientes_ate_1000m=int((nearest<=1000).sum()),
        extensao_amostra_x_m=float(np.ptp(xy[selected,0])),extensao_amostra_y_m=float(np.ptp(xy[selected,1])),
        extensao_estacoes_x_m=float(np.ptp(xy[stations,0])),extensao_estacoes_y_m=float(np.ptp(xy[stations,1])),
        media_dist_estacoes_m=float(station_dist.mean()) if k>1 else None,
        min_dist_estacoes_m=float(station_dist.min()) if k>1 else None,
        min_dist_geodesica_m=float(a[off].min()),max_dist_geodesica_m=float(a.max()),
        min_dist_viaria_m=float(t[off].min()),max_dist_viaria_m=float(t.max()),
        max_local_no_m=max(p['Distancia_ate_no_m'] for p in places),
        pares_caminhao_menor_geodesica=int((t<a-1e-6).sum()),conectividade_dirigida=True,
        zeros_indevidos=False,matriz_aerea_simetrica=True,VD_viaveis=len(audit),
        maior_menor_energia_J=max(r['Energia_J'] for r in audit))
    validate_output(out,nome,places,config)
    json_write(out/'validacao.json',metrics)
    return config,metrics


def generate(root, cache, city):
    dirname=f'{city["cidade"]}_{city["uf"]}'
    cached=cache/dirname
    dest=root/f'.{dirname}.work'
    if dest.exists():
        shutil.rmtree(dest)
    for name in ('dados_osm','matrizes','validacao'):
        (dest/name).mkdir(parents=True,exist_ok=True)
    area,_,epsg=area_for(city)
    forward=Transformer.from_crs(4326,epsg,always_xy=True)
    graph,connected,graph_xy=make_graph(load_snapshot(cached,'vias'),forward)
    points=load_snapshot(cached,'clientes')['elements']
    station_raw=load_snapshot(cached,'estacoes')['elements']
    rows,ns,exclusions,raw_ns=make_places(points,station_raw,area,forward,connected,graph_xy)
    xy=np.column_stack(forward.transform([r['Longitude'] for r in rows],[r['Latitude'] for r in rows]))
    plans=plan_instances(rows,ns,xy)
    used=sorted({i for p in plans for i in [p['depot'],*p['clients'],*p['stations']]})
    ids={i:j for j,i in enumerate(used)}
    t,a=master_distances(rows,used,graph,connected)
    master=[dict(rows[i],ID=ids[i]+1) for i in used]
    for place in (dest/'dados_osm',dest/'matrizes'):
        # V4 lê as matrizes diretamente em dados_osm. A pasta matrizes guarda a trilha de índices.
        if place.name=='dados_osm':
            write_matrix(place/'matriz_caminhao_m.csv',t,range(1,len(used)+1),'ID')
            write_matrix(place/'matriz_drone_m.csv',a,range(1,len(used)+1),'ID')
        table(place/'pontos_selecionados.csv',master)
    ox.save_graphml(graph,dest/'dados_osm'/'rede_viaria_nao_simplificada.graphml')
    for f in cached.iterdir():
        if f.suffix!='.tmp':
            shutil.copy2(f,dest/'dados_osm'/f.name)
    basis=[dict(r,ID_Cadastro=r['ID'],ID_Mestre=ids[i]+1 if i in ids else '',
                Tipo='estacao_elegivel' if i<ns else 'cliente_elegivel') for i,r in enumerate(rows)]
    table(dest/'dados_osm'/'cadastro_validado.csv',basis,
          list(dict.fromkeys(['ID_Cadastro','ID_Mestre','Tipo',*MAP_FIELDS])))
    table(dest/'validacao'/'pontos_excluidos.csv',exclusions,EX_FIELDS)
    dims=np.ptp(np.column_stack(forward.transform(*area.exterior.xy)),axis=0)
    require(dims[0]<=20000.01 and dims[1]<=10000.01,'recorte excede o limite')
    common={**city,'largura_m':round(dims[0],4),'altura_m':round(dims[1],4),'epsg':epsg,
            'limites_bbox_lonlat':json.dumps(area.bounds),
            'data_osm_pois':json.loads((cached/'clientes.json.meta.json').read_text())['timestamp_osm'],
            'data_osm_estacoes':json.loads((cached/'estacoes.json.meta.json').read_text())['timestamp_osm'],
            'data_osm_vias':json.loads((cached/'vias.json.meta.json').read_text())['timestamp_osm'],
            'pontos_osm_distintos':len({(o['type'],o['id']) for o in points}|
                {(o['type'],o['id']) for o in station_raw if station_category(o.get('tags',{}))}),
            'objetos_categoria_estacao':raw_ns,'estacoes_validas_incluindo_deposito':ns,
            'clientes_validos':len(rows)-ns,'pontos_excluidos':len(exclusions),
            'motivos_exclusao':json.dumps(Counter(r['Motivo'] for r in exclusions),ensure_ascii=False),
            'nos_componente':len(graph),'locais_matriz_mestra':len(used)}
    outputs=[export_instance(dest,city,p,rows,ids,t,a,graph,connected,graph_xy,xy,area,common) for p in plans]
    configs,metrics=map(list,zip(*outputs))
    require([r['Total_locais'] for r in configs]==list(SIZES),'cidade com lista de tamanhos incompleta')
    table(dest/'configuracao_vicosa.csv',configs)
    table(dest/'validacao'/'resumo_cidade.csv',metrics)
    json_write(dest/'validacao'/'cidade.json',common)
    (dest/'matrizes'/'LEIA_ME.md').write_text('As matrizes mestras por ID estão em `../dados_osm/`. '
            'Cada `mapa_instancia.csv` é a correspondência exata para extração das submatrizes.\n')
    json_write(dest/'validacao'/'concluida.json',{'validas':len(outputs)})
    dest.replace(root/dirname)
    return common


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--saida',type=Path,required=True)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--somente-cache',action='store_true')
    p.add_argument('--regiao')
    opts=p.parse_args()
    opts.saida.mkdir(parents=True,exist_ok=True)
    for region in [opts.regiao] if opts.regiao else REGIONS:
        accepted=0
        for city in [c for c in cities() if c['regiao']==region]:
            name=f'{city["cidade"]}_{city["uf"]}'
            dest=opts.saida/name
            if (dest/'validacao'/'concluida.json').exists():
                accepted+=1
            else:
                if not metadata_valid(opts.cache/name,city) and opts.somente_cache:
                    continue
                try:
                    if not opts.somente_cache:
                        collect(opts.cache,city)
                    generate(opts.saida,opts.cache,city)
                    accepted+=1
                    print(name,'10 instâncias validadas',flush=True)
                    status='VALIDADA'
                    reason=''
                except Exception as exc:
                    print(name,type(exc).__name__,str(exc),flush=True)
                    status='FALHA'
                    reason=f'{type(exc).__name__}: {exc}'
                with (opts.saida/f'execucao_{region}.jsonl').open('a',encoding='utf-8') as f:
                    print(json.dumps({'cidade':name,'utc':datetime.now(timezone.utc).isoformat(),
                                      'status':status,'motivo':reason},ensure_ascii=False),file=f)
            if accepted==4:
                break


if __name__=='__main__':
    main()
