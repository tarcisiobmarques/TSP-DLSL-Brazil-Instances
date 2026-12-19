"""Conferência do lote e consolidação transacional dos resultados."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from gerar import REGIONS, SIZES, read_csv, require, table


def consolidate(root):
    cities, configs, metrics = [], [], []
    for marker in sorted(root.glob('[!.]*/validacao/concluida.json')):
        city_dir = marker.parent.parent
        cs = read_csv(city_dir/'configuracao_vicosa.csv')
        ms = read_csv(marker.parent/'resumo_cidade.csv')
        require([int(r['Total_locais']) for r in cs]==list(SIZES),f'tamanhos: {city_dir}')
        require(len(ms)==len(cs)==10,f'métricas: {city_dir}')
        for config, audit in zip(cs,ms):
            require(all(config[k]==audit[k] for k in config),f'configuração divergente: {city_dir}')
            require(int(config['|VC|'])+int(config['|VS|'])+1==int(config['Total_locais']),
                    'total divergente')
            require(int(config['nd'])==SIZES[int(config['Total_locais'])],'nd divergente')
            require(audit['conectividade_dirigida']=='True' and audit['zeros_indevidos']=='False'
                    and audit['matriz_aerea_simetrica']=='True' and audit['VD_viaveis']==config['|VD|'],
                    'auditoria divergente')
        common={k:ms[0][k] for k in ('cidade','uf','regiao','lat','lon','largura_m','altura_m',
                                   'epsg','limites_bbox_lonlat','pontos_osm_distintos','clientes_validos',
                                   'estacoes_validas_incluindo_deposito','locais_matriz_mestra')}
        cities.append(dict(common,instancias_validas=len(cs)))
        configs.extend(cs)
        metrics.extend(ms)
    require(Counter(r['regiao'] for r in cities)==Counter({r:4 for r in REGIONS}) and len(configs)==200,
            f'lote incompleto: {len(cities)} cidades e {len(configs)} instâncias válidas')
    require(len({r['Instância'] for r in configs})==200,'nomes duplicados')
    table(root/'configuracao_geral.csv',configs)
    table(root/'resumo_200_instancias.csv',metrics)
    table(root/'cidades_selecionadas.csv',cities)
    files=[p for p in root.rglob('*') if p.is_file() and not any(
        part.startswith('.') or part=='__pycache__' for part in p.relative_to(root).parts)]
    files=[p for p in files if p.name!='SHA256SUMS.txt']
    with (root/'SHA256SUMS.txt').open('w') as f:
        for path in sorted(files):
            print(f'{sha256(path.read_bytes()).hexdigest()}  {path.relative_to(root)}',file=f)
    print(f'{len(cities)} cidades, {len(configs)} instâncias, {len(files)} arquivos auditados')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('saida',type=Path)
    consolidate(parser.parse_args().saida)
