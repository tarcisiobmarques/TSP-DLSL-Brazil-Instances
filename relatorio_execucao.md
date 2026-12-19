# Relatório de execução | PCV-LELD Brasil

200 instâncias passaram pela auditoria independente, com 20 cidades e 20 instâncias de cada tamanho.

## Cidades

- **Norte** — Belem (PA), Macapa (AP), Manaus (AM), Porto Velho (RO)
- **Nordeste** — Fortaleza (CE), Natal (RN), Recife (PE), Salvador (BA)
- **Centro-Oeste** — Brasilia (DF), Campo Grande (MS), Cuiaba (MT), Goiania (GO)
- **Sudeste** — Belo Horizonte (MG), Rio de Janeiro (RJ), Sao Paulo (SP), Uberlandia (MG)
- **Sul** — Curitiba (PR), Florianopolis (SC), Joinville (SC), Londrina (PR)

## Verificações

- 1,460 clientes VD com viabilidade energética individual.
- Distância máxima local–nó de 149.90 m.
- 200 matrizes viárias verificadas por referência à base mestra, com conectividade dirigida e zero ocorrências nulas fora da diagonal.
- 200 matrizes aéreas simétricas e 200 conjuntos de arquivos geográficos validados.
- 4 instâncias precisaram ajustar a contagem inicial de estações.

## Substituições e recuperação

- **Vicosa_MG** — ValueError: base insuficiente após filtragem: 359 clientes, 102 estações
- **Porto_Alegre_RS** — RuntimeError: https://overpass-api.de/api/interpreter: HTTPError 503 Server Error: Service Unavailable | https://maps.mail.ru/osm/tools/overpass/api/interpreter: HTTPError 504 Server Error: Gateway Timeout | https://overpass.private.coffee/api/interpreter: JSONDecodeError Expecting value: line 1 column 1 (char 0) | https://overpass-api.de/api/interpreter: HTTPError 429 Client Error: Too Many Requests | https://maps.mail.ru/osm/tools/overpass/api/interpreter: HTTPError 504 Server Error: Gateway Timeout | https://overpass.private.coffee/api/interpreter: JSONDecodeError Expecting value: line 1 column 1 (char 0)

Camadas com recuperação ou troca de fonte registrada: 41.

- Belem_PA · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Belem_PA · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Belem_PA · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Belo_Horizonte_MG · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Belo_Horizonte_MG · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Brasilia_DF · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Brasilia_DF · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Campo_Grande_MS · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Cuiaba_MT · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Cuiaba_MT · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Curitiba_PR · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Curitiba_PR · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Curitiba_PR · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Florianopolis_SC · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Florianopolis_SC · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Fortaleza_CE · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Fortaleza_CE · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Goiania_GO · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Joinville_SC · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Joinville_SC · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Londrina_PR · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Macapa_AP · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Manaus_AM · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Manaus_AM · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Manaus_AM · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Natal_RN · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Natal_RN · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Porto_Velho_RO · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Porto_Velho_RO · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Recife_PE · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Recife_PE · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Rio_de_Janeiro_RJ · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Rio_de_Janeiro_RJ · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Rio_de_Janeiro_RJ · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Salvador_BA · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Salvador_BA · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Sao_Paulo_SP · clientes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Sao_Paulo_SP · estacoes.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Sao_Paulo_SP · vias.json.meta.json · tentativas anteriores com falha; consulta recuperada
- Uberlandia_MG · estacoes.json.meta.json · extrato OSM Geofabrik PBF
- Uberlandia_MG · vias.json.meta.json · extrato OSM Geofabrik PBF

Os logs regionais preservam as tentativas e os motivos de rejeição. Os resultados nas pastas das cidades são os lotes aceitos.
