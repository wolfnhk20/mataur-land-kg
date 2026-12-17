"""Step 06 - apply sql/schema.sql, load processed CSVs into PostGIS, compute distances, build KG.

Idempotent: schema.sql drops and recreates the `heuro` schema, then this script loads
every entity table, computes parcel -> infrastructure geodesic distances in PostGIS
(ST_Distance on geography), and materialises the knowledge graph (kg_node / kg_edge).

Run:  python scripts/06_load_db.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any, Callable, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    OUTPUTS,
    PROCESSED,
    ROOT,
    SQL_DIR,
    STUDY_AREA,
    db_connect,
    write_json,
)

PARCEL_ID = f"P_{STUDY_AREA['village_code']}_{STUDY_AREA['primary_khasra']}"
VILLAGE_ID = STUDY_AREA["village_code"]
TEHSIL_ID = STUDY_AREA["tehsil_code"]
DISTRICT_ID = STUDY_AREA["district_code"]
STATE_ID = STUDY_AREA["state_code"]

INFRA_CLASS_MAP = {
    "road": "Road",
    "railway_station": "RailwayStation",
    "railway_line": "RailwayLine",
    "water_body": "WaterBody",
    "power_substation": "PowerSubstation",
    "power_line": "PowerLine",
}


def read_csv(name: str) -> list[dict[str, str]]:
    path = PROCESSED / name
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def nn(v: Any) -> Any:
    """Empty string -> None (CSV null convention)."""
    if v is None:
        return None
    if isinstance(v, str) and v == "":
        return None
    return v


def nf(v: Any) -> float | None:
    v = nn(v)
    return None if v is None else float(v)


def ni(v: Any) -> int | None:
    v = nn(v)
    return None if v is None else int(float(v))


def nb(v: Any) -> bool | None:
    v = nn(v)
    if v is None:
        return None
    return str(v).strip().lower() in ("true", "t", "1", "yes")


def jsonb(v: Any) -> str:
    v = nn(v)
    return v if v is not None else "{}"


def insert_many(cur, sql: str, rows: Iterable[Iterable[Any]]) -> int:
    rows = list(rows)
    if not rows:
        return 0
    cur.executemany(sql, rows)
    return len(rows)


# ======================================================================================
# Relational load
# ======================================================================================
def load_relational(conn) -> dict[str, int]:
    counts: dict[str, int] = {}
    with conn.cursor() as cur:
        # -- reference + admin -----------------------------------------------------------
        counts["area_unit_conversion"] = insert_many(
            cur,
            "INSERT INTO heuro.area_unit_conversion (unit_code, symbol, factor_to_hectare, aliases, note) VALUES (%s,%s,%s,%s,%s)",
            [(r["unit_code"], r["symbol"], nf(r["factor_to_hectare"]), r["aliases"], r["note"]) for r in read_csv("area_unit_conversion.csv")],
        )
        counts["state"] = insert_many(
            cur, "INSERT INTO heuro.state (state_code, state_name) VALUES (%s,%s)",
            [(r["state_code"], r["state_name"]) for r in read_csv("states.csv")],
        )
        counts["district"] = insert_many(
            cur, "INSERT INTO heuro.district (district_code, district_name, state_code) VALUES (%s,%s,%s)",
            [(r["district_code"], r["district_name"], r["state_code"]) for r in read_csv("districts.csv")],
        )
        counts["tehsil"] = insert_many(
            cur, "INSERT INTO heuro.tehsil (tehsil_code, tehsil_name, district_code) VALUES (%s,%s,%s)",
            [(r["tehsil_code"], r["tehsil_name"], r["district_code"]) for r in read_csv("tehsils.csv")],
        )
        counts["village"] = insert_many(
            cur,
            """INSERT INTO heuro.village (village_code, village_name, village_name_hi, tehsil_code, district_code, state_code,
                   block_name, centroid, centroid_lat, centroid_lon, census_area_ha, boundary, boundary_status, name_status, geometry_status)
               VALUES (%s,%s,%s,%s,%s,%s,%s, ST_SetSRID(ST_MakePoint(%s,%s),4326), %s,%s,%s,
                       CASE WHEN %s::text IS NULL THEN NULL ELSE ST_Multi(ST_GeomFromText(%s::text,4326)) END, %s,%s,%s)""",
            [
                (
                    r["village_code"], r["village_name"], nn(r["village_name_hi"]), r["tehsil_code"], r["district_code"],
                    r["state_code"], nn(r["block_name"]), nf(r["centroid_lon"]), nf(r["centroid_lat"]),
                    nf(r["centroid_lat"]), nf(r["centroid_lon"]), nf(r["census_area_ha"]),
                    nn(r["boundary_wkt"]), nn(r["boundary_wkt"]), r["boundary_status"], r["name_status"], r["geometry_status"],
                )
                for r in read_csv("villages.csv")
            ],
        )
        # -- parcel / owner --------------------------------------------------------------
        counts["parcel"] = insert_many(
            cur,
            """INSERT INTO heuro.parcel (parcel_id, khasra_no, khasra_no_original, khata_no, khata_status, village_code,
                   area_value, area_unit, area_ha, area_status, anchor, anchor_lat, anchor_lon, geometry, geometry_status,
                   data_status, source_name, source_url)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, ST_SetSRID(ST_GeomFromText(%s),4326), %s,%s,
                       CASE WHEN %s::text IS NULL THEN NULL ELSE ST_Multi(ST_GeomFromText(%s::text,4326)) END, %s,%s,%s,%s)""",
            [
                (
                    r["parcel_id"], r["khasra_no"], r["khasra_no_original"], nn(r["khata_no"]), r["khata_status"], r["village_code"],
                    nf(r["area_value"]), nn(r["area_unit"]), nf(r["area_ha"]), r["area_status"], r["anchor_geometry_wkt"],
                    nf(r["anchor_lat"]), nf(r["anchor_lon"]), nn(r["parcel_geometry_wkt"]), nn(r["parcel_geometry_wkt"]),
                    r["geometry_status"], r["data_status"], r["source_name"], r["source_url"],
                )
                for r in read_csv("parcels.csv")
            ],
        )
        counts["owner"] = insert_many(
            cur,
            "INSERT INTO heuro.owner (owner_id, owner_name, owner_name_hi, owner_name_script, owner_type, source_name, source_url, retrieval_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            [
                (r["owner_id"], r["owner_name"], nn(r["owner_name_hi"]), nn(r["owner_name_script"]), nn(r["owner_type"]),
                 nn(r["source_name"]), nn(r["source_url"]), r["retrieval_status"])
                for r in read_csv("owners.csv")
            ],
        )
        counts["parcel_owner"] = insert_many(
            cur, "INSERT INTO heuro.parcel_owner (parcel_id, owner_id, share, role) VALUES (%s,%s,%s,%s)",
            [(r["parcel_id"], r["owner_id"], nf(r["share"]), nn(r["role"])) for r in read_csv("parcel_owners.csv")],
        )
        # -- provenance / gaps -----------------------------------------------------------
        counts["provenance"] = insert_many(
            cur,
            """INSERT INTO heuro.provenance (provenance_id, entity_type, entity_id, field, source, source_url, access_date,
                   original_value, normalized_value, rule) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            [
                (r["provenance_id"], r["entity_type"], r["entity_id"], r["field"], r["source"], r["source_url"],
                 r["access_date"], nn(r["original_value"]), nn(r["normalized_value"]), r["rule"])
                for r in read_csv("provenance.csv")
            ],
        )
        counts["data_gap"] = insert_many(
            cur,
            """INSERT INTO heuro.data_gap (gap_id, dataset, entity, field, attempted_url, access_date, http_status, observed,
                   impact, resolution, related_entity_type, related_entity_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            [
                (r["gap_id"], r["dataset"], r["entity"], r["field"], nn(r["attempted_url"]), r["access_date"], nn(r["http_status"]),
                 r["observed"], r["impact"], r["resolution"], nn(r.get("related_entity_type")), nn(r.get("related_entity_id")))
                for r in read_csv("data_gaps.csv")
            ],
        )
        # -- climate / satellite ---------------------------------------------------------
        counts["climate_observation"] = insert_many(
            cur,
            """INSERT INTO heuro.climate_observation (observation_id, series, source, source_url, accessed_date, observation_date,
                   location, lat, lon, temp_c, precip_mm, solar_mj_m2_day, solar_kwh_m2, raw_fill_value, had_missing)
               VALUES (%s,%s,%s,%s,%s,%s, ST_SetSRID(ST_MakePoint(%s,%s),4326), %s,%s,%s,%s,%s,%s,%s,%s)""",
            [
                (r["observation_id"], r["series"], r["source"], r["source_url"], r["accessed_date"], r["observation_date"],
                 nf(r["lon"]), nf(r["lat"]), nf(r["lat"]), nf(r["lon"]), nf(r["temp_c"]), nf(r["precip_mm"]),
                 nf(r["solar_mj_m2_day"]), nf(r["solar_kwh_m2"]), nf(r["raw_fill_value"]), nb(r["had_missing"]))
                for r in read_csv("climate_observations.csv")
            ],
        )
        counts["satellite_scene"] = insert_many(
            cur,
            """INSERT INTO heuro.satellite_scene (scene_id, source, layer, product, observation_date, tile_matrix_set, zoom,
                   tile_row, tile_col, bbox, image_path, source_url, accessed_date, sha256, notes)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s, ST_MakeEnvelope(%s,%s,%s,%s,4326), %s,%s,%s,%s,%s)""",
            [
                (r["scene_id"], r["source"], r["layer"], r["product"], r["observation_date"], r["tile_matrix_set"], ni(r["zoom"]),
                 ni(r["tile_row"]), ni(r["tile_col"]), nf(r["min_lon"]), nf(r["min_lat"]), nf(r["max_lon"]), nf(r["max_lat"]),
                 r["image_path"], r["source_url"], r["accessed_date"], r["sha256"], nn(r["notes"]))
                for r in read_csv("satellite_scenes.csv")
            ],
        )
        # -- infrastructure --------------------------------------------------------------
        counts["infrastructure"] = insert_many(
            cur,
            """INSERT INTO heuro.infrastructure (asset_id, asset_type, asset_class, canonical_name, name, name_hi, alt_name, ref,
                   canonical_ref, alias_ref, n_source_features, source_feature_ids, min_dist_to_centroid_m, attributes,
                   geometry, geometry_type)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb, ST_GeomFromText(%s,4326), %s)""",
            [
                (r["asset_id"], r["asset_type"], nn(r["asset_class"]), r["canonical_name"], nn(r["name"]), nn(r["name_hi"]),
                 nn(r["alt_name"]), nn(r["ref"]), nn(r["canonical_ref"]), nn(r["alias_ref"]), ni(r["n_source_features"]),
                 r["source_feature_ids"], ni(r["min_dist_to_centroid_m"]), jsonb(r["attributes_json"]), r["geometry_wkt"],
                 r["geometry_type"])
                for r in read_csv("infrastructure.csv")
            ],
        )
        counts["infrastructure_feature"] = insert_many(
            cur,
            """INSERT INTO heuro.infrastructure_feature (feature_id, asset_id, osm_type, osm_id, asset_type, asset_class, name, ref,
                   canonical_ref, dist_to_centroid_m, geometry, geometry_type, tags)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, ST_GeomFromText(%s,4326), %s, %s::jsonb)""",
            [
                (r["feature_id"], r["asset_id"], r["osm_type"], int(r["osm_id"]), r["asset_type"], nn(r["asset_class"]),
                 nn(r["name"]), nn(r["ref"]), nn(r["canonical_ref"]), ni(r["dist_to_centroid_m"]), r["geometry_wkt"],
                 r["geometry_type"], jsonb(r["tags_json"]))
                for r in read_csv("infrastructure_features.csv")
            ],
        )

        # -- proximity relation: computed in PostGIS from the parcel anchor --------------
        cur.execute(
            """
            INSERT INTO heuro.parcel_infrastructure (parcel_id, asset_id, distance_m)
            SELECT p.parcel_id, i.asset_id,
                   ST_Distance(p.anchor::geography, i.geometry::geography) AS distance_m
            FROM heuro.parcel p CROSS JOIN heuro.infrastructure i
            """
        )
        counts["parcel_infrastructure"] = cur.rowcount
        cur.execute(
            """
            UPDATE heuro.infrastructure i
            SET distance_m = pi.distance_m,
                distance_source = pi.distance_method
            FROM heuro.parcel_infrastructure pi
            WHERE pi.asset_id = i.asset_id
            """
        )
    conn.commit()
    return counts


# ======================================================================================
# Knowledge graph materialisation (built from the loaded relational data)
# ======================================================================================
class GraphBuilder:
    def __init__(self) -> None:
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []
        self._edge_keys: set[tuple[str, str, str]] = set()

    def node(self, node_id: str, node_type: str, label: str, **props: Any) -> None:
        if node_id in self.nodes:
            raise KeyError(f"duplicate node id {node_id}")
        self.nodes[node_id] = {"node_id": node_id, "node_type": node_type, "label": label, "properties": props}

    def edge(self, subject: str, predicate: str, obj: str, **props: Any) -> None:
        key = (subject, predicate, obj)
        if key in self._edge_keys:
            return
        self._edge_keys.add(key)
        self.edges.append({"subject_id": subject, "predicate": predicate, "object_id": obj, "properties": props})


def build_kg(conn) -> tuple[int, int]:
    g = GraphBuilder()
    with conn.cursor() as cur:
        # --- admin hierarchy ------------------------------------------------------------
        cur.execute("SELECT state_code, state_name FROM heuro.state")
        for code, name in cur.fetchall():
            g.node(f"STATE_{code}", "State", name, state_code=code)
        cur.execute("SELECT district_code, district_name, state_code FROM heuro.district")
        for code, name, sc in cur.fetchall():
            g.node(f"DISTRICT_{code}", "District", name, district_code=code)
            g.edge(f"DISTRICT_{code}", "partOf", f"STATE_{sc}")
        cur.execute("SELECT tehsil_code, tehsil_name, district_code FROM heuro.tehsil")
        for code, name, dc in cur.fetchall():
            g.node(f"TEHSIL_{code}", "Tehsil", name, tehsil_code=code)
            g.edge(f"TEHSIL_{code}", "partOf", f"DISTRICT_{dc}")
        cur.execute(
            "SELECT village_code, village_name, village_name_hi, tehsil_code, block_name, census_area_ha, centroid_lat, centroid_lon,"
            " boundary_status, geometry_status, name_status FROM heuro.village"
        )
        for code, name, hi, tc, block, area, lat, lon, bstat, gstat, nstat in cur.fetchall():
            g.node(
                f"VILLAGE_{code}", "Village", name,
                village_code=code, village_name_hi=hi, block_name=block, census_area_ha=float(area),
                centroid_lat=float(lat), centroid_lon=float(lon), boundary_status=bstat, geometry_status=gstat, name_status=nstat,
            )
            g.edge(f"VILLAGE_{code}", "partOf", f"TEHSIL_{tc}")

        # --- parcel ---------------------------------------------------------------------
        cur.execute(
            "SELECT parcel_id, khasra_no, khata_no, khata_status, village_code, area_ha, area_status, anchor_lat, anchor_lon,"
            " geometry_status, data_status FROM heuro.parcel WHERE parcel_id = %s", (PARCEL_ID,)
        )
        row = cur.fetchone()
        if row is None:
            raise RuntimeError(f"parcel {PARCEL_ID} missing after load")
        pid, khasra, khata, khata_status, vcode, area_ha, area_status, lat, lon, geom_status, data_status = row
        g.node(
            pid, "Parcel", f"Khasra {khasra} (Mataur)",
            parcel_id=pid, khasra_no=khasra, khata_no=khata, khata_status=khata_status, area_ha=area_ha,
            area_status=area_status, anchor_lat=float(lat), anchor_lon=float(lon),
            geometry_status=geom_status, data_status=data_status,
        )
        g.edge(pid, "locatedIn", f"VILLAGE_{vcode}")

        # --- infrastructure: all assets, with PostGIS distance --------------------------
        cur.execute(
            """SELECT i.asset_id, i.asset_type, i.asset_class, i.canonical_name, i.name_hi, i.alt_name, i.ref, i.canonical_ref,
                      i.alias_ref, i.n_source_features, i.geometry_type, i.attributes, pi.distance_m
               FROM heuro.infrastructure i
               JOIN heuro.parcel_infrastructure pi ON pi.asset_id = i.asset_id
               WHERE pi.parcel_id = %s
               ORDER BY pi.distance_m, i.asset_id""", (PARCEL_ID,)
        )
        for aid, atype, aclass, cname, name_hi, alt_name, ref, canon_ref, alias_ref, nfeat, gtype, attrs, dist in cur.fetchall():
            cls = INFRA_CLASS_MAP[atype]
            props = {
                "asset_type": atype,
                "asset_class": aclass,
                "alt_name": alt_name,
                "ref": ref,
                "canonical_ref": canon_ref,
                "alias_ref": alias_ref,
                "n_source_features": nfeat,
                "geometry_type": gtype,
                "distance_m": round(float(dist), 1),
            }
            if name_hi:
                props["name_hi"] = name_hi
            if attrs:
                props["attributes"] = attrs
            g.node(aid, cls, cname, **props)
            g.edge(
                pid, "nearInfrastructure", aid,
                distance_m=round(float(dist), 1),
                distance_basis="straight_line_geodesic_from_village_centroid_anchor",
                parcel_geometry_status=geom_status,
            )

        # --- climate: daily observations of the primary window + context summary -------
        cur.execute(
            """SELECT observation_id, observation_date, temp_c, precip_mm, solar_mj_m2_day, solar_kwh_m2, had_missing
               FROM heuro.climate_observation WHERE series = 'primary_month' ORDER BY observation_date"""
        )
        for oid, odate, t, p, smj, skwh, miss in cur.fetchall():
            g.node(
                oid, "ClimateObservation", f"NASA POWER daily {odate.isoformat()}",
                observation_date=odate.isoformat(), temp_c=float(t), precip_mm=float(p),
                solar_mj_m2_day=float(smj), solar_kwh_m2=float(skwh), had_missing=bool(miss),
                source="NASA POWER", series="primary_month",
            )
            g.edge(pid, "hasClimateObservation", oid, series="primary_month")

        cur.execute(
            """SELECT series, first_date, last_date, n_days, avg_temp_c, min_temp_c, max_temp_c, total_precip_mm,
                      avg_daily_precip_mm, avg_solar_mj_m2_day, avg_solar_kwh_m2_day, days_with_missing_values
               FROM heuro.v_climate_series_summary WHERE series = 'context_13m'"""
        )
        for r in cur.fetchall():
            g.node(
                "CLIMATE_SUMMARY_CONTEXT_13M", "ClimateSummary",
                f"NASA POWER context summary {r[1].isoformat()} to {r[2].isoformat()}",
                series=r[0], first_date=r[1].isoformat(), last_date=r[2].isoformat(), n_days=int(r[3]),
                avg_temp_c=float(r[4]), min_temp_c=float(r[5]), max_temp_c=float(r[6]), total_precip_mm=float(r[7]),
                avg_daily_precip_mm=float(r[8]), avg_solar_mj_m2_day=float(r[9]), avg_solar_kwh_m2_day=float(r[10]),
                days_with_missing_values=int(r[11]), source="NASA POWER",
            )
            g.edge(pid, "hasClimateSummary", "CLIMATE_SUMMARY_CONTEXT_13M", series="context_13m")

        # --- Earth-observation scenes ---------------------------------------------------
        cur.execute(
            """SELECT scene_id, layer, product, observation_date, tile_matrix_set, zoom, tile_row, tile_col, image_path,
                      source_url, accessed_date, sha256, notes FROM heuro.satellite_scene ORDER BY observation_date, scene_id"""
        )
        for sid, layer, product, odate, tms, zoom, trow, tcol, ipath, surl, adate, sha, notes in cur.fetchall():
            g.node(
                sid, "SatelliteScene", product,
                layer=layer, product=product, observation_date=odate.isoformat(), tile_matrix_set=tms, zoom=zoom,
                tile_row=trow, tile_col=tcol, image_path=ipath, source_url=surl, accessed_date=adate.isoformat(),
                sha256=sha, notes=notes,
            )
            g.edge(pid, "hasSatelliteScene", sid, observation_date=odate.isoformat())

        # --- data gaps as nodes ---------------------------------------------------------
        cur.execute(
            """SELECT gap_id, dataset, entity, field, http_status, observed, impact, resolution, attempted_url,
                      related_entity_type, related_entity_id FROM heuro.data_gap ORDER BY gap_id"""
        )
        for gid, dataset, entity, field, status, observed, impact, resolution, url, rtype, rid in cur.fetchall():
            g.node(
                gid, "DataGap", f"{dataset}: {field}",
                dataset=dataset, entity=entity, field=field, http_status=status, observed=observed,
                impact=impact, resolution=resolution, attempted_url=url,
            )
            if rtype == "Parcel" and rid == PARCEL_ID:
                g.edge(pid, "hasDataGap", gid, dataset=dataset)
            elif rtype == "Village" and rid == VILLAGE_ID:
                g.edge(f"VILLAGE_{VILLAGE_ID}", "hasDataGap", gid, dataset=dataset)

    with conn.cursor() as cur:
        cur.execute("TRUNCATE heuro.kg_edge, heuro.kg_node")
        cur.executemany(
            "INSERT INTO heuro.kg_node (node_id, node_type, label, properties) VALUES (%s,%s,%s,%s::jsonb)",
            [(n["node_id"], n["node_type"], n["label"], json.dumps(n["properties"], ensure_ascii=False, default=str)) for n in g.nodes.values()],
        )
        edge_rows = []
        for i, e in enumerate(g.edges, start=1):
            edge_rows.append((
                f"E_{i:05d}", e["subject_id"], e["predicate"], e["object_id"],
                json.dumps(e["properties"], ensure_ascii=False, default=str),
            ))
        cur.executemany(
            "INSERT INTO heuro.kg_edge (edge_id, subject_id, predicate, object_id, properties) VALUES (%s,%s,%s,%s,%s::jsonb)",
            edge_rows,
        )
    conn.commit()
    return len(g.nodes), len(g.edges)


# ======================================================================================
# Verification + summary
# ======================================================================================
def verify_and_summarise(conn, table_counts: dict[str, int], n_nodes: int, n_edges: int) -> dict:
    summary: dict[str, Any] = {"tables": table_counts, "kg": {"nodes": n_nodes, "edges": n_edges}}
    with conn.cursor() as cur:
        cur.execute("SELECT postgis_lib_version(), postgis_lib_build_date()")
        summary["postgis"] = {"version": cur.fetchone()[0]}
        cur.execute("SELECT version()")
        summary["postgres"] = cur.fetchone()[0].split(" on ")[0]

        # PostGIS geodesic distance vs normalization-time haversine sanity check
        cur.execute(
            """SELECT max(abs(pi.distance_m - i.min_dist_to_centroid_m)), avg(abs(pi.distance_m - i.min_dist_to_centroid_m))
               FROM heuro.parcel_infrastructure pi JOIN heuro.infrastructure i USING (asset_id)"""
        )
        mx, av = cur.fetchone()
        summary["distance_check"] = {"max_abs_diff_m_vs_haversine": round(float(mx), 3), "avg_abs_diff_m": round(float(av), 4)}

        cur.execute("SELECT count(*) FROM heuro.infrastructure_feature f LEFT JOIN heuro.infrastructure i USING (asset_id) WHERE i.asset_id IS NULL")
        summary["orphan_features"] = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM heuro.infrastructure i LEFT JOIN heuro.parcel_infrastructure pi USING (asset_id) WHERE pi.asset_id IS NULL")
        summary["assets_without_distance"] = cur.fetchone()[0]

        cur.execute("SELECT node_type, count(*) FROM heuro.kg_node GROUP BY node_type ORDER BY node_type")
        summary["kg_nodes_by_type"] = dict(cur.fetchall())
        cur.execute("SELECT predicate, count(*) FROM heuro.kg_edge GROUP BY predicate ORDER BY predicate")
        summary["kg_edges_by_predicate"] = dict(cur.fetchall())
        cur.execute("SELECT count(*) FROM heuro.owner")
        summary["owners"] = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM heuro.data_gap")
        summary["data_gaps"] = cur.fetchone()[0]
    return summary


def main() -> int:
    schema_sql = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
    conn = db_connect()
    try:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
        conn.commit()
        print("[load] schema applied (heuro)")

        counts = load_relational(conn)
        print("[load] relational tables:", json.dumps(counts))

        n_nodes, n_edges = build_kg(conn)
        print(f"[load] knowledge graph: {n_nodes} nodes, {n_edges} edges")

        summary = verify_and_summarise(conn, counts, n_nodes, n_edges)
        write_json(OUTPUTS / "load_summary.json", summary)
        print("[load] verification:", json.dumps({k: summary[k] for k in ("postgis", "distance_check", "orphan_features", "assets_without_distance", "kg_nodes_by_type", "kg_edges_by_predicate")}, indent=2))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
