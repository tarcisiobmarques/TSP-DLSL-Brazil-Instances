from collections import Counter
from pathlib import Path
import csv
import json
import fitz
import geopandas as gpd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SIZES = dict(zip(range(50,501,50), (5,8,11,13,16,19,22,24,27,30)))


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f,delimiter=';'))


def control(rows, city):
    ids=[int(r['ID']) for r in rows]
    assert ids==list(range(1,len(ids)+1))
    tables=[]
    for basename in ('matriz_caminhao_m.csv','matriz_drone_m.csv'):
        with (city/'dados_osm'/basename).open(encoding='utf-8-sig',newline='') as f:
            reader=csv.reader(f,delimiter=';')
            header=next(reader)
            matrix=list(reader)
        assert list(map(int,header[1:]))==ids
        assert [int(r[0]) for r in matrix]==ids
        value=np.array([r[1:] for r in matrix],dtype=float)
        assert np.isfinite(value).all()
        assert np.all(np.diag(value)==0)
        assert (value[~np.eye(len(ids),dtype=bool)]>0).all()
        tables.append(value)
    assert np.array_equal(tables[1],tables[1].T)
    return tables


def main():
    rows=read(ROOT/'configuracao_geral.csv')
    summary={r['Instância']:r for r in read(ROOT/'resumo_200_instancias.csv')}
    cities={c['cidade']:ROOT/f'{c["cidade"]}_{c["uf"]}' for c in read(ROOT/'cidades_selecionadas.csv')}
    size_counts=Counter()
    results=[]
    for name,city in cities.items():
        master=read(city/'dados_osm'/'pontos_selecionados.csv')
        truck,air=control(master,city)
        for row in (r for r in rows if r['Instância'].rsplit('-',1)[0]==name):
            instance=row['Instância']
            out=city/instance
            n,k,nd,total,vd=map(lambda key:int(row[key]), ('|VC|','|VS|','nd','Total_locais','|VD|'))
            assert nd==SIZES[total] and (3*n+50)//100==vd
            assert n+k+1==total
            mapped=read(out/'mapa_instancia.csv')
            labels=['D',*(f'C{i}' for i in range(n)),*(f'E{i}' for i in range(k))]
            assert labels==[r['Rotulo'] for r in mapped] and len(mapped)==total
            idx=[int(r['ID_Mestre'])-1 for r in mapped]
            assert len(set(idx))==total
            assert len({r['No_OSM'] for r in mapped})==total
            for obj,i in zip(mapped,idx,strict=True):
                for key in ('No_OSM','Longitude','Latitude','osm_id','osm_tipo'):
                    assert obj[key]==master[i][key]
            for file, selected in [('deposito.txt',mapped[:1]),('clientes.txt',mapped[1:n+1]),
                                   ('estacoes.txt',mapped[n+1:])]:
                raw=(out/file).read_text().splitlines()
                assert len(raw)==len(selected)
                for line,obj in zip(raw,selected,strict=True):
                    coords=line.split('|')
                    assert abs(float(coords[0])-float(obj['Longitude']))<1e-9
                    assert abs(float(coords[1])-float(obj['Latitude']))<1e-9
                    if file=='clientes.txt':
                        assert int(coords[2])==(obj['Papel']=='cliente_VD')
            vd_indices=np.array([i for i,r in enumerate(mapped[1:n+1]) if r['Papel']=='cliente_VD'])
            assert len(vd_indices)==vd
            assert len(read(out/'viabilidade_VD.csv'))==vd
            weight=1+.25*(vd_indices%17)
            d=air[np.ix_(np.array(idx[1:n+1])[vd_indices],idx[n+1:])]
            energy=d*(20.2+weight[:,None])*1.25*9.81/(.66*3.5)
            assert (energy.min(axis=1)<=639360).all()
            assert (out/f'{instance}_mapa.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
            with fitz.open(out/f'{instance}_mapa.pdf') as pdf:
                assert len(pdf)==1 and 'OpenStreetMap' in pdf[0].get_text()
            assert len(gpd.list_layers(out/f'{instance}.gpkg'))==2
            assert int(summary[instance]['VD_viaveis'])==vd
            size_counts[total]+=1
            results.append({'instancia':instance,'estado':'validada'})
    assert len(results)==200 and set(size_counts.values())=={20}
    audit={'instancias':len(results),'cidades':len(cities),'por_tamanho':size_counts,'registros':results}
    (ROOT/'auditoria_independente.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2))
    print('200 instâncias verificadas por leitura independente')


if __name__=='__main__':
    main()
