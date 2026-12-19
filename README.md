# TSP-DLSL Brazil Instances

Benchmark for the Traveling Salesman Problem with Drone Launch Station Location
(TSP-DLSL; PCV-LELD in Portuguese). It comprises 200 instances derived from
OpenStreetMap geographic data, covering 20 Brazilian cities (four in each
of the five geographic regions).

Each city contributes 10 instances, with 50 to 500 locations in steps of 50.
A location is a depot, a customer, or a candidate drone launch station.
The geographic selection area is 19.9 × 9.9 km (approximately 20 × 10 km).
Truck distances are directed shortest-path lengths on the road network;
drone distances are geodesic lengths on the WGS 84 ellipsoid. Both are in metres.

## Download the dataset

Use the versioned [release v1.0.0](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/tag/v1.0.0).
Each ZIP preserves the original city directory, including all ten instances,
the city-level distance matrices, location indices, geographic files, source OSM
query data and the validation files.

| City | Instances | Download | ZIP size (MiB) |
|---|---:|---|---:|
| Belem PA | 10 | [Belem_PA.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Belem_PA.zip) | 27.4 |
| Belo Horizonte MG | 10 | [Belo_Horizonte_MG.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Belo_Horizonte_MG.zip) | 50.1 |
| Brasilia DF | 10 | [Brasilia_DF.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Brasilia_DF.zip) | 35.9 |
| Campo Grande MS | 10 | [Campo_Grande_MS.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Campo_Grande_MS.zip) | 39.6 |
| Cuiaba MT | 10 | [Cuiaba_MT.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Cuiaba_MT.zip) | 40.4 |
| Curitiba PR | 10 | [Curitiba_PR.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Curitiba_PR.zip) | 55.0 |
| Florianopolis SC | 10 | [Florianopolis_SC.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Florianopolis_SC.zip) | 24.8 |
| Fortaleza CE | 10 | [Fortaleza_CE.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Fortaleza_CE.zip) | 54.0 |
| Goiania GO | 10 | [Goiania_GO.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Goiania_GO.zip) | 47.2 |
| Joinville SC | 10 | [Joinville_SC.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Joinville_SC.zip) | 28.8 |
| Londrina PR | 10 | [Londrina_PR.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Londrina_PR.zip) | 32.0 |
| Macapa AP | 10 | [Macapa_AP.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Macapa_AP.zip) | 18.6 |
| Manaus AM | 10 | [Manaus_AM.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Manaus_AM.zip) | 32.5 |
| Natal RN | 10 | [Natal_RN.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Natal_RN.zip) | 32.1 |
| Porto Velho RO | 10 | [Porto_Velho_RO.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Porto_Velho_RO.zip) | 27.8 |
| Recife PE | 10 | [Recife_PE.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Recife_PE.zip) | 50.9 |
| Rio de Janeiro RJ | 10 | [Rio_de_Janeiro_RJ.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Rio_de_Janeiro_RJ.zip) | 40.5 |
| Salvador BA | 10 | [Salvador_BA.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Salvador_BA.zip) | 51.9 |
| Sao Paulo SP | 10 | [Sao_Paulo_SP.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Sao_Paulo_SP.zip) | 84.8 |
| Uberlandia MG | 10 | [Uberlandia_MG.zip](https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/download/v1.0.0/Uberlandia_MG.zip) | 37.9 |

Download all city ZIPs and the checksum file from the release, or use:

```bash
mkdir -p dataset
gh release download v1.0.0 --repo tarcisiobmarques/TSP-DLSL-Brazil-Instances --dir dataset
cd dataset
sha256sum -c SHA256SUMS-archives.txt
for archive in *.zip; do unzip -q "$archive"; done
```

Alternatively, download the desired ZIPs from the table and extract them.

## Contents and use

- Each city has ten folders, containing the depot, customers, candidate stations,
  location metadata, map/GIS files and energy-feasibility checks.
- `dados_osm/matriz_caminhao_m.csv` and `dados_osm/matriz_drone_m.csv`:
  city-level master distance matrices in metres. Use the location identifiers
  in `mapa_instancia.csv` and the indices in `dados_osm/pontos_selecionados.csv`
  to select the rows and columns for a particular instance.
- The per-city configuration lists customer/station counts and the number of
  batteries (`nd`). Both the legacy and city-specific CSV names are included for
  compatibility; their contents are identical.
- `configuracao_geral.csv`, `cidades_selecionadas.csv`, and
  `resumo_200_instancias.csv`: benchmark tables.
- `programa_gerador/`: original generation and validation scripts and dependencies.
- [Generation methodology](metodologia_geracao.md) and
  [execution report](relatorio_execucao.md) (Portuguese).
- `auditoria_independente.json`: original independent audit report.
- `SHA256SUMS.original.txt`: original file-level checksums; it can be checked
  from the repository root after extracting all city ZIPs into that root.
  Each city ZIP additionally contains its own file-level checksums.

## Reproducibility

The original generator and the archived OSM query responses are included.
Follow the reproduction instructions in `metodologia_geracao.md`.
The Portuguese source file and directory names are retained so that the existing
generator and readers remain compatible. Install the dependencies listed in
`programa_gerador/requirements.txt` and the audit requirements if needed.

The mapped locations and network are based on real geographical data. Demand
weights, drone-only classifications, and operational parameters are experimental.
Candidate stations are not evidence of official permission for drone operations.

## Citation

If you use this benchmark, cite this repository and the release version:
**TSP-DLSL Brazil Instances, v1.0.0 (2026)**.
https://github.com/tarcisiobmarques/TSP-DLSL-Brazil-Instances/releases/tag/v1.0.0

## Licenses

Geographic data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
OSM-derived databases are made available under the
[Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
See [LICENSE-DATA.md](LICENSE-DATA.md).

The original generation software is MIT-licensed; see
[programa_gerador/LICENSE-MIT.txt](programa_gerador/LICENSE-MIT.txt).
Copyright (c) 2026 Tarcísio Barroso Marques and contributors. The MIT license applies to the software,
not to the OSM-derived geographic database.
