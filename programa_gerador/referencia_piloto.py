"""Regenera Viçosa-300 a partir dos insumos OSM arquivados no pacote."""
from pathlib import Path
from importlib.metadata import version
import csv
import json

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import networkx as nx
import numpy as np
import osmnx as ox
from pyproj import Transformer, Geod
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "fontes"
DATA = ROOT / "dados_osm"
OUT = ROOT / "instancias_vicosa" / "Vicosa-300"
CAPACITY = 8000 * 22.2 / 1000 * 3600
PROJ = Transformer.from_crs(4326, 32723, always_xy=True)
GEOD = Geod(ellps="WGS84")


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter=";"))


def table(path, rows, columns=None):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns or list(rows[0]), delimiter=";",
                                extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def key(row):
    return row["osm_tipo"], int(row["osm_id"])


def project(rows):
    return np.column_stack(PROJ.transform([float(p["Longitude"]) for p in rows],
                                          [float(p["Latitude"]) for p in rows]))


def station_category(tags):
    for tag, values in (("amenity", {"parking"}), ("place", {"square"}),
                        ("leisure", {"park"}), ("highway", {"rest_area", "services"})):
        if tags.get(tag) in values:
            return f"{tag}:{tags[tag]}"
    return None


def load_stations(objects, area, tree, nodes):
    by_key = {(e["type"], e["id"]): e for e in objects}
    road_ids = set(nodes)
    stations, rejected = [], []
    for (kind, oid), e in sorted(by_key.items()):
        tags = e.get("tags", {})
        category = station_category(tags)
        if category is None:
            continue
        if kind == "node":
            candidates = [(e["lon"], e["lat"], oid, "nó do objeto", 0)]
        else:
            members = [e] if kind == "way" else [
                m for m in e.get("members", []) if m["type"] == "way"
                and m.get("role") != "inner"]
            candidates = []
            for member in members:
                way = by_key.get(("way", member.get("ref")), {})
                geometry = member.get("geometry", way.get("geometry", []))
                refs = member.get("nodes", way.get("nodes", []))
                if len(refs) != len(geometry):
                    refs = [None] * len(geometry)
                for coord, ref in zip(geometry, refs):
                    if not coord:
                        continue
                    nt = by_key.get(("node", ref), {}).get("tags", {})
                    if nt.get("entrance") not in (None, "no", "emergency"):
                        rank, method = 0, "entrada OSM na geometria"
                    elif ref in road_ids:
                        rank, method = 1, "nó compartilhado com via"
                    else:
                        rank, method = 2, "vértice mapeado próximo à via"
                    candidates.append((coord["lon"], coord["lat"], ref, method, rank))
        row = {"osm_tipo": kind, "osm_id": oid, "Nome": tags.get("name", ""),
               "Categoria": category, "Tags_OSM": json.dumps(tags, ensure_ascii=False)}
        eligible = []
        for lon, lat, ref, method, rank in candidates:
            if area.covers(Point(lon, lat)):
                distance, index = tree.query(PROJ.transform(lon, lat))
                if distance <= 150:
                    eligible.append((rank, distance, lon, lat, ref or 0, method, index))
        if not eligible:
            rejected.append(dict(row, Motivo="sem geometria no recorte com nó viário a até 150 m"))
            continue
        # Guarda alternativas reais para manter dois locais próximos com nós distintos.
        stations.append((row, sorted(set(eligible))))
    return stations, rejected


def spread(xy, available, anchors, limit):
    available = list(available)
    nearest = np.min(np.sum((xy[:, None, :] - xy[anchors][None, :, :]) ** 2, axis=2),
                     axis=1)
    chosen = []
    for _ in range(limit):
        idx = max(available, key=lambda i: (nearest[i], -i))
        available.remove(idx)
        chosen.append(idx)
        nearest = np.minimum(nearest, np.sum((xy - xy[idx]) ** 2, axis=1))
    return chosen


def write_matrix(path, mat, ids, label):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow([label, *ids])
        for idx, line in zip(ids, mat):
            writer.writerow([idx, *(f"{value:.6f}" for value in line)])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    snapshot = json.loads((SRC / "estacoes.json").read_text())
    if snapshot.get("remark") or not snapshot.get("elements"):
        raise ValueError("Resposta Overpass vazia ou incompleta")
    area = shape(json.loads((SRC / "area_estudo.geojson").read_text())["features"][0]["geometry"])
    graph = ox.load_graphml(DATA / "rede_viaria_nao_simplificada.graphml")
    connected = sorted(max(nx.strongly_connected_components(graph), key=len))
    graph = graph.subgraph(connected)
    gx, gy = PROJ.transform([graph.nodes[u]["x"] for u in connected],
                            [graph.nodes[u]["y"] for u in connected])
    graph_xy = np.column_stack((gx, gy))
    tree = cKDTree(graph_xy)
    station_options, rejected = load_stations(snapshot["elements"], area, tree, connected)
    previous = read_csv(SRC / "piloto_anterior.csv")
    depot_old = next(row for row in previous if row["Rotulo"] == "D")
    originals = read_csv(SRC / "pontos_2026-11-12.csv")
    depot = dict(next(row for row in originals if key(row) == key(depot_old)))
    rows = [depot]
    occupied = {int(depot["No_OSM"])}
    coordinates = {(float(depot["Longitude"]), float(depot["Latitude"]))}
    for row, options in sorted(station_options, key=lambda pair: (len(pair[1]), key(pair[0]))):
        if key(row) == key(depot):
            continue
        for _, distance, lon, lat, ref, method, idx in options:
            node = connected[idx]
            if node in occupied or (lon, lat) in coordinates:
                continue
            rows.append(dict(row, Longitude=lon, Latitude=lat, No_OSM=node,
                             Distancia_ate_no_m=distance, No_Acesso_OSM=ref or "",
                             Metodo_Acesso=method))
            occupied.add(node)
            coordinates.add((lon, lat))
            break
        else:
            rejected.append(dict(row, Motivo="sem nó e coordenada distintos entre os acessos elegíveis"))
    stations = list(range(1, len(rows)))
    existing = {key(row) for row, _ in station_options} | {key(depot)}
    snapshot_stations = {key(row) for row in rejected} | existing
    preferred = {key(r) for r in previous if r["Rotulo"].startswith("C")}
    for row in sorted(originals, key=lambda r: (key(r) not in preferred, int(r["ID"]))):
        lon, lat = float(row["Longitude"]), float(row["Latitude"])
        node = int(row["No_OSM"])
        if key(row) in snapshot_stations:
            continue
        if station_category(row):
            rejected.append(dict(row, Motivo="categoria de estação no cadastro anterior sem confirmação na consulta atual"))
        elif not area.covers(Point(lon, lat)):
            rejected.append(dict(row, Motivo="fora da área projetada"))
        elif node in occupied or (lon, lat) in coordinates:
            rejected.append(dict(row, Motivo="nó ou coordenada já associado a outro local"))
        elif node not in graph or float(row["Distancia_ate_no_m"]) > 150:
            rejected.append(dict(row, Motivo="associação viária fora do limite ou componente"))
        else:
            rows.append(row)
            occupied.add(node)
            coordinates.add((lon, lat))
    xy = project(rows)
    count = 299 - len(stations)
    pool = list(range(1 + len(stations), len(rows)))
    if not stations or not 0 < count <= len(pool):
        raise ValueError(f"Composição indisponível: {len(stations)} estações, {len(pool)} clientes")
    keep = [i for i in pool if key(rows[i]) in preferred]
    other = [i for i in pool if key(rows[i]) not in preferred]
    anchors = [0, *stations]
    clients = (spread(xy, keep, anchors, count) if len(keep) >= count else
               keep + spread(xy, other, anchors + keep, count - len(keep)))
    order = [0, *clients, *stations]
    for i in set(pool) - set(clients):
        rejected.append(dict(rows[i], Motivo="elegível; fora da amostra de 300 locais"))
    n = len(order)
    labels = ["D", *[f"C{i}" for i in range(count)], *[f"E{i}" for i in range(len(stations))]]
    selected = [rows[i] for i in order]
    road = [int(row["No_OSM"]) for row in selected]
    road_index = {node: i for i, node in enumerate(connected)}
    lengths = {}
    for u, v, edge in graph.edges(data=True):
        pair = road_index[u], road_index[v]
        lengths[pair] = min(lengths.get(pair, np.inf), edge["length"])
    source, target = zip(*lengths)
    sparse = csr_matrix((list(lengths.values()), (source, target)), shape=(len(graph), len(graph)))
    indices = [road_index[u] for u in road]
    truck = dijkstra(sparse, directed=True, indices=indices)[:, indices]
    air = np.zeros((n, n))
    lng = np.array([float(row["Longitude"]) for row in selected])
    lat = np.array([float(row["Latitude"]) for row in selected])
    for i in range(n):
        _, _, air[i] = GEOD.inv(np.full(n, lng[i]), np.full(n, lat[i]), lng, lat)
    air = (air + air.T) / 2
    off = ~np.eye(n, dtype=bool)
    for mat in (truck, air):
        assert np.isfinite(mat).all() and (mat[off] > 0).all() and (mat.diagonal() == 0).all()
    assert np.array_equal(air, air.T) and len(set(road)) == n == 300
    weights = 1 + 0.25 * (np.arange(count) % 17)
    energy = air[1:count+1, count+1:] * (20.2 + weights[:, None]) * 1.25 * 9.81 / (0.66 * 3.5)
    min_energy = energy.min(axis=1)
    eligible = np.flatnonzero(min_energy <= CAPACITY).tolist()
    closest = energy.argmin(axis=1)
    vd_count = (3 * count + 50) // 100
    if len(eligible) < vd_count:
        raise ValueError("Quantidade insuficiente de clientes energeticamente viáveis")
    vd = set(spread(xy, [clients[i] for i in eligible], [0], vd_count))
    roles = ["deposito", *["cliente_VD" if i in vd else "cliente_VDT" for i in clients],
             *["estacao_candidata"] * len(stations)]
    for i, (row, label, role) in enumerate(zip(selected, labels, roles), 1):
        row.update(ID=i, ID_Mestre=i, Rotulo=label, Papel=role)
    for role, filename in (("deposito", "deposito.txt"), ("cliente", "clientes.txt"),
                           ("estacao", "estacoes.txt")):
        lines = []
        for row in selected:
            if row["Papel"].startswith(role):
                line = f'{float(row["Longitude"]):.9f}|{float(row["Latitude"]):.9f}'
                if role == "cliente":
                    line += f'|{int(row["Papel"] == "cliente_VD")}'
                lines.append(line)
        (OUT / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")
    columns = ["Rotulo", "ID_Mestre", "No_OSM", "Nome", "Latitude", "Longitude", "Papel",
               "osm_tipo", "osm_id", "Categoria", "Distancia_ate_no_m", "No_Acesso_OSM",
               "Metodo_Acesso", "Tags_OSM", "amenity", "shop", "tourism", "office",
               "leisure", "building", "historic", "sport"]
    table(OUT / "mapa_instancia.csv", selected, columns)
    table(DATA / "pontos_selecionados.csv", selected, ["ID", *columns])
    table(ROOT / "exclusoes_piloto.csv", rejected, ["osm_tipo", "osm_id", "Nome", "Categoria", "Motivo"])
    config = {"Instância": OUT.name, "|VC|": count, "|VS|": len(stations), "|VD|": vd_count,
              "nd": 19, "Total_locais": n}
    table(ROOT / "configuracao_vicosa.csv", [config])
    for filename, mat in (("matriz_caminhao_m.csv", truck), ("matriz_drone_m.csv", air)):
        write_matrix(DATA / filename, mat, range(1, n+1), "ID")
        write_matrix(OUT / filename, mat, labels, "Ponto")
    audit = [{"Cliente": f"C{i}", "Peso_kg": weights[i], "Estacao": f"E{closest[i]}",
              "Distancia_m": air[i+1, count+1+closest[i]], "Energia_J": min_energy[i],
              "Estacoes_viaveis": int((energy[i] <= CAPACITY).sum())}
             for i, c in enumerate(clients) if c in vd]
    table(OUT / "viabilidade_VD.csv", audit)
    bbox = list(area.bounds)
    inv = Transformer.from_crs(32723, 4326, always_xy=True)
    corners = np.column_stack(PROJ.transform(*area.exterior.xy))
    center = inv.transform(*(corners.min(0) + corners.max(0)) / 2)
    sub = air[count+1:, count+1:]
    report = dict(config, VDT=count-vd_count, clientes_do_piloto_anterior=sum(
        key(rows[c]) in preferred for c in clients), area_bbox_lonlat=bbox,
        area_centro_lonlat=center, area_dimensoes_m=np.ptp(corners, axis=0).round(6).tolist(),
        crs_medicao="EPSG:32723", crs_entrega="EPSG:4326",
        extensao_amostra_m=np.ptp(xy[order], axis=0).tolist(),
        timestamp_overpass=snapshot["osm3s"]["timestamp_osm_base"],
        objetos_classificados_consulta_estacoes=len(station_options)+sum(
            r["Motivo"].startswith("sem geometria") for r in rejected),
        base_pois_anterior=571, base_pois_validados_anterior=363,
        excluidos_e_nao_amostrados=len(rejected), componente_fortemente_conexa_nos=len(graph),
        distancia_geodesica_min_m=float(air[off].min()),
        distancia_geodesica_max_m=float(air.max()),
        distancia_viaria_min_m=float(truck[off].min()), distancia_viaria_max_m=float(truck.max()),
        distancia_media_entre_estacoes_m=float(sub[np.triu_indices(len(sub), 1)].mean()),
        distancia_maxima_local_no_m=max(float(p["Distancia_ate_no_m"]) for p in selected),
        pares_direcionados_caminhao_menor_que_geodesica=int((truck < air - 1e-6).sum()),
        zeros_fora_diagonal_caminhao=0, matriz_aerea_simetrica=True,
        conectividade_total=True, clientes_VD_viaveis=len(audit), energia_bateria_J=CAPACITY,
        versoes={name: version(name) for name in (
            "numpy", "networkx", "osmnx", "pyproj", "scipy", "geopandas", "matplotlib")})
    (ROOT / "validacao.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    gdf = gpd.GeoDataFrame(selected, geometry=gpd.points_from_xy(lng, lat), crs=4326)
    gpkg = OUT / "Vicosa-300.gpkg"
    gpkg.unlink(missing_ok=True)
    gdf.to_file(gpkg, layer="locais", driver="GPKG")
    gpd.GeoDataFrame(geometry=[area], crs=4326).to_file(gpkg, layer="area_estudo", driver="GPKG")
    draw(graph, connected, graph_xy, xy[order], roles)
    print(json.dumps(report, ensure_ascii=False, indent=2))


def draw(graph, connected, graph_xy, xy, roles, output=OUT, nome="Vicosa-300", frame=None):
    lookup = dict(zip(connected, graph_xy))
    fig, ax = plt.subplots(figsize=(10, 6.8))
    ax.add_collection(LineCollection([(lookup[u], lookup[v]) for u, v in graph.edges()],
                                     colors="#ced6dc", linewidths=0.38))
    for role, color, marker, size, label in [
        ("cliente_VDT", "#2775b6", "o", 12, "Clientes VDT"),
        ("cliente_VD", "#c72832", "o", 38, "Clientes VD"),
        ("estacao_candidata", "#ffcc38", "*", 83, "Estações candidatas"),
        ("deposito", "#15191b", "s", 55, "Depósito"),
    ]:
        points = xy[np.array(roles) == role]
        ax.scatter(*points.T, s=size, c=color, marker=marker, label=f"{label} ({len(points)})",
                   edgecolors="#554212" if marker == "*" else "white", linewidths=.45, zorder=4)
    points_for_frame = xy if frame is None else frame
    lo = points_for_frame.min(0)
    hi = points_for_frame.max(0)
    margin = max(hi-lo) * .06
    ax.set(xlim=(lo[0]-margin, hi[0]+margin), ylim=(lo[1]-margin, hi[1]+margin), aspect="equal")
    ax.axis("off")
    ax.set_title(nome.replace("Vicosa", "Viçosa").replace("_", " "), loc="left", fontsize=12)
    ax.legend(loc="upper right", framealpha=.95, fontsize=9)
    x, y = lo - margin * .55
    ax.plot([x, x+1000], [y, y], c="#15191b", lw=2)
    ax.text(x+500, y+margin*.08, "1 km", ha="center", fontsize=8)
    fig.text(.97, .035, "© OpenStreetMap contributors · WGS 84 / UTM", ha="right", fontsize=8)
    for ext in ("png", "pdf"):
        fig.savefig(output / f"{nome}_mapa.{ext}", dpi=320, bbox_inches="tight", pad_inches=.3)
    plt.close(fig)


if __name__ == "__main__":
    main()
