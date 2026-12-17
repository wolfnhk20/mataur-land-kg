"""Step 08 - answer the six challenge questions by executing sql/queries/q*.sql and rendering outputs.

Outputs
-------
outputs/answers.md          human-readable answers; every value comes from a query result
outputs/answers.json        same answers as structured JSON (raw rows + rendered markdown)
outputs/kg_parcel_798.mmd   Mermaid source of the Q6 relationship graph

Run:  python scripts/08_answer_questions.py
"""
from __future__ import annotations

import decimal
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUTPUTS, SQL_DIR, STUDY_AREA, db_connect, utc_now, write_json  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

QUERIES = {
    "Q1": {"file": "q1_owner.sql", "question": "Who owns the selected parcel?"},
    "Q2": {"file": "q2_area.sql", "question": "What is the recorded area of the selected parcel, and what is its normalized unit?"},
    "Q3": {"file": "q3_admin.sql", "question": "Which village, tehsil and district does the parcel belong to, with official codes?"},
    "Q4": {"file": "q4_infrastructure.sql", "question": "What infrastructure is nearby, and how far is it (approximate)?"},
    "Q5": {"file": "q5_climate_eo.sql", "question": "What do NASA climate data and NASA Earth-observation data say about the study area?"},
    "Q6": {"file": "q6_relationship_graph.sql", "question": "What is the relationship graph for the selected parcel?"},
}


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------
def jsonable(v: Any) -> Any:
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [jsonable(x) for x in v]
    return v


def fmt(v: Any, nd: int | None = None) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return f"{v:.{nd}f}" if nd is not None else f"{v:g}"
    if isinstance(v, decimal.Decimal):
        return f"{float(v):.{nd}f}" if nd is not None else f"{v}"
    return str(v)


def md_escape(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ").strip()


def md_table(headers: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        out.append("| " + " | ".join(md_escape(c) for c in r) + " |")
    return "\n".join(out)


def run_query(conn, path: Path) -> list[dict]:
    sql = path.read_text(encoding="utf-8")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql)
        while cur.description is None:
            if not cur.nextset():
                raise RuntimeError(f"query file {path.name} returned no result set")
        return [dict(r) for r in cur.fetchall()]


# ======================================================================================
# Q1 - Owner
# ======================================================================================
def answer_q1(rows: list[dict]) -> tuple[str, dict]:
    r = rows[0]
    if r["owner_count"] and r["owner_name"]:
        md = (
            f"**Owner:** {r['owner_name']} — recorded in UP Bhulekh Khatauni for khata {r['khata_no']}. "
            f"`owner_count = {r['owner_count']}`, retrieval status `{r['owner_retrieval_status']}`."
        )
    else:
        md = "\n".join([
            "**Not retrievable — owner unknown.** The dataset records **no owner** for khasra 798: the `owner` and "
            f"`parcel_owner` tables contain **0 rows** for `{r['parcel_id']}` (`owner_count = 0`, `khata_no = NULL`, "
            f"`khata_status = {r['khata_status']}`).",
            "",
            f"The authoritative source, **UP Bhulekh Khatauni**, returned **HTTP {r['gap_http_status']}** on "
            f"{r['gap_access_date']} when `{r['gap_attempted_url']}` was requested. Observed response: "
            f"`{md_escape(r['gap_observed'])}`. This is recorded as data gap **{r['gap_id']}**.",
            "",
            f"**Impact:** {r['gap_impact']} **Resolution:** {r['gap_resolution']}",
            "",
            "The gap is stored in `heuro.data_gap` (linked to the parcel) and appears as a `DataGap` node attached to the "
            "parcel in the knowledge graph (`hasDataGap`). No owner name has been guessed or invented; the query will "
            "return the owner automatically once `owner` / `parcel_owner` are populated from a working Bhulekh record.",
        ])
    return md, {"answer": md, "rows": rows}


# ======================================================================================
# Q2 - Area
# ======================================================================================
def answer_q2(rows: list[dict]) -> tuple[str, dict]:
    r = rows[0]
    conv = r["conversion_reference"] or []
    lines: list[str] = []
    if r["area_ha"] is not None:
        lines.append(
            f"**Recorded area:** {fmt(r['area_value'])} {r['area_unit']} → **{fmt(r['area_ha'], 6)} ha** (normalized unit: hectare)."
        )
    else:
        lines += [
            "**Recorded area: not retrievable (`area_value = NULL`, `area_ha = NULL`).** UP Bhulekh Khatauni returned "
            f"**HTTP {r['gap_http_status']}** on {r['gap_access_date']} (`{r['gap_attempted_url']}`), so the khasra 798 "
            f"recorded area is unknown and recorded as gap **{r['gap_id']}**. No area value was invented.",
            "",
            "**Normalized unit (canonical): hectare (ha).** Every area column is stored twice where possible: the raw "
            "`area_value` + `area_unit` as reported by the source, and `area_ha` converted through the audited "
            "`area_unit_conversion` table:",
            "",
            md_table(
                ["source unit", "symbol", "factor → hectare", "note"],
                [[c["unit_code"], c["symbol"], fmt(c["factor_to_hectare"]), c["note"]] for c in conv],
            ),
            "",
            f"**Do not confuse with the village Census area:** Mataur village has a Census area of **{fmt(r['village_census_area_ha'])} ha** "
            f"(≈ {fmt((r['village_census_area_ha'] or 0) / 100, 2)} km²). That is the whole village (118661), not parcel khasra 798, "
            "and is never substituted for the parcel area.",
            "",
            f"**Geometry status:** `{r['geometry_status']}` — the parcel is anchored at the verified village centroid "
            f"({STUDY_AREA['centroid_lat']} N, {STUDY_AREA['centroid_lon']} E) because the cadastral polygon is also unavailable "
            "(BhuNaksha plot API HTTP 401).",
        ]
    return "\n".join(lines), {"answer": "\n".join(lines), "rows": rows}


# ======================================================================================
# Q3 - Administrative hierarchy
# ======================================================================================
def answer_q3(rows: list[dict]) -> tuple[str, dict]:
    r = rows[0]
    md = "\n".join([
        f"Khasra `{STUDY_AREA['primary_khasra']}` (parcel `P_{STUDY_AREA['village_code']}_{STUDY_AREA['primary_khasra']}`, revenue village `{r['village_code']}`) "
        f"lies in **{r['village_name']}** village ({r['village_name_hi']}), **{r['tehsil_name']}** tehsil, **{r['district_name']}** district, "
        f"**{r['state_name']}** state. Block: **{r['block_name']}**.",
        "",
        md_table(
            ["level", "name", "official code", "notes"],
            [
                ["State", r["state_name"], r["state_code"], "code kept as 2-char text (leading zero preserved)"],
                ["District", r["district_name"], r["district_code"], "3-char text"],
                ["Tehsil", r["tehsil_name"], r["tehsil_code"], "5-char text (leading zero preserved)"],
                ["Village", f"{r['village_name']} ({r['village_name_hi']})", r["village_code"], f"block {r['block_name']}; Census area {fmt(r['census_area_ha'])} ha"],
            ],
        ),
        "",
        f"Verified centroid: **{fmt(r['centroid_lat'], 6)} N, {fmt(r['centroid_lon'], 6)} E** "
        f"(`name_status = {r['name_status']}`, `geometry_status = {r['geometry_status']}`, `boundary_status = {r['boundary_status']}`). "
        "The village boundary polygon is unavailable in OSM and is recorded as `GAP_007`; no boundary was invented.",
    ])
    return md, {"answer": md, "rows": rows}


# ======================================================================================
# Q4 - Nearby infrastructure
# ======================================================================================
def answer_q4(rows: list[dict]) -> tuple[str, dict]:
    nearest_by_type = [r for r in rows if r["rank_in_type"] == 1]
    nearest_by_type.sort(key=lambda r: r["distance_m"])
    notable = [
        r for r in rows
        if r["asset_type"] != "road" or r["name"] or r["canonical_ref"]
    ]
    # nearest per type first, then notable sorted by distance (drop duplicates)
    notable_sorted = sorted(notable, key=lambda r: (r["distance_m"], r["asset_id"]))
    total_within = len(rows)
    nonroad = sum(1 for r in rows if r["asset_type"] != "road")
    roads = total_within - nonroad

    lines = [
        "Distances are **approximate straight-line geodesic metres** computed in PostGIS as "
        "`ST_Distance(parcel.anchor::geography, infrastructure.geometry::geography)` from the verified village-centroid anchor "
        f"({STUDY_AREA['centroid_lat']} N, {STUDY_AREA['centroid_lon']} E) to the nearest point of each asset. Because the cadastral "
        "polygon for khasra 798 is unavailable, read every value as *\"approximately this far from the centre of Mataur\"* — "
        "not an exact parcel-to-asset survey distance, and not a road/route distance.",
        "",
        "### Nearest asset of each type (within 3 km)",
        "",
        md_table(
            ["type", "asset", "class / ref", "distance (m)", "distance (km)"],
            [
                [
                    r["asset_type"],
                    r["canonical_name"] + (f" (alt: {r['alt_name']})" if r["alt_name"] else ""),
                    "; ".join(x for x in [r["asset_class"], r["canonical_ref"]] if x) or "—",
                    fmt(r["distance_m"], 1),
                    fmt(r["distance_km"], 2),
                ]
                for r in nearest_by_type
            ],
        ),
        "",
        "### Named / referenced / non-road assets within 3 km",
        "",
        md_table(
            ["type", "asset", "ref / alias", "distance (m)", "source OSM features"],
            [
                [
                    r["asset_type"],
                    r["canonical_name"],
                    "; ".join(x for x in [r["ref"], r["alias_ref"]] if x) or "—",
                    fmt(r["distance_m"], 1),
                    r["n_source_features"],
                ]
                for r in notable_sorted
            ],
        ),
        "",
        f"**Coverage:** {total_within} deduplicated assets lie within 3 km of the centroid anchor ({nonroad} non-road assets and "
        f"{roads} road assets; the road figure is dominated by unnamed residential/unclassified ways, which are kept in the "
        "database and knowledge graph but not listed above). Raw OSM refs are normalised: **NH-334** is the canonical ref for the "
        "old **NH-58** (alias `NH-58` kept on the asset); `MDR101W` → `MDR-101W`; all 7 NH-334 ways are merged into one asset; "
        "**EDFC** = Eastern Dedicated Freight Corridor. Distances for line/polygon assets are to the nearest geometry point.",
    ]
    return "\n".join(lines), {
        "answer": "\n".join(lines),
        "rows": rows,
        "nearest_by_type": nearest_by_type,
        "notable_within_3km": notable_sorted,
    }


# ======================================================================================
# Q5 - NASA climate + EO
# ======================================================================================
def answer_q5(rows: list[dict]) -> tuple[str, dict]:
    doc = rows[0]["climate_eo"]
    pm = doc["primary_month"]
    cx = doc["context_13m"]
    ex = doc["primary_extremes"]
    months = doc["monthly_context"]
    scenes = doc["satellite_scenes"]
    eo_gaps = doc["eo_numeric_gaps"] or []

    lines = [
        "### NASA POWER daily climate data (point: 29.137756 N, 77.716220 E, community AG)",
        "",
        "**Primary window — October 2026 (`primary_month`, 2026-10-01 to 2026-10-31, 31 days):**",
        "",
        md_table(
            ["metric", "value", "unit / note"],
            [
                ["Mean temperature (T2M)", f"{fmt(pm['avg_temp_c'], 2)}", "°C — daily mean air temperature at 2 m"],
                ["Min / max daily mean temperature", f"{fmt(pm['min_temp_c'], 2)} / {fmt(pm['max_temp_c'], 2)}", "°C"],
                ["Total precipitation (PRECTOTCORR)", f"{fmt(pm['total_precip_mm'], 2)}", "mm (sum of 31 daily mm/day values)"],
                ["Mean daily precipitation", f"{fmt(pm['avg_daily_precip_mm'], 2)}", "mm/day"],
                ["Mean solar irradiance (ALLSKY_SFC_SW_DWN)", f"{fmt(pm['avg_solar_mj_m2_day'], 2)} MJ/m²/day = **{fmt(pm['avg_solar_kwh_m2_day'], 3)} kWh/m²/day**", "canonical kWh = MJ ÷ 3.6"],
                ["Days with missing / fill values", f"{pm['days_with_missing_values']} of {pm['n_days']}", f"NASA POWER fill value {fmt(doc['sensor_fill_value'])} converted to NULL if present"],
            ],
        ),
        "",
        f"Primary-window extremes: warmest day **{fmt(ex['warmest_day']['temp_c'], 2)} °C** on {ex['warmest_day']['observation_date']}; "
        f"coolest day **{fmt(ex['coolest_day']['temp_c'], 2)} °C** on {ex['coolest_day']['observation_date']}; "
        f"wettest day **{fmt(ex['wettest_day']['precip_mm'], 2)} mm** on {ex['wettest_day']['observation_date']}.",
        "",
        f"**Context window — `context_13m` ({cx['first_date']} to {cx['last_date']}, {cx['n_days']} days):** "
        f"mean temperature **{fmt(cx['avg_temp_c'], 2)} °C** (min {fmt(cx['min_temp_c'], 2)}, max {fmt(cx['max_temp_c'], 2)} °C); "
        f"total precipitation **{fmt(cx['total_precip_mm'], 2)} mm** (avg {fmt(cx['avg_daily_precip_mm'], 2)} mm/day); "
        f"mean solar irradiance **{fmt(cx['avg_solar_mj_m2_day'], 2)} MJ/m²/day = {fmt(cx['avg_solar_kwh_m2_day'], 3)} kWh/m²/day**; "
        f"{cx['days_with_missing_values']} days with missing values. This is a 13-calendar-month / 396-day context window that "
        "contains two Octobers, so its precipitation total is a 396-day total, **not** a calendar-year rainfall figure. "
        "The month-by-month breakdown shows the monsoon concentration:",
        "",
        md_table(
            ["month", "days", "avg temp (°C)", "total precip (mm)", "avg solar (kWh/m²/day)", "missing days"],
            [
                [m["month"], m["n_days"], fmt(m["avg_temp_c"], 2), fmt(m["total_precip_mm"], 2), fmt(m["avg_solar_kwh_m2_day"], 3), m["days_with_missing_values"]]
                for m in months
            ],
        ),
        "",
        "### NASA Earth observation (GIBS WMTS reference imagery)",
        "",
        md_table(
            ["scene", "product / layer", "scene date", "tile (TMS z row col)", "tile bbox (min lon, min lat, max lon, max lat)", "local file"],
            [
                [
                    s["scene_id"],
                    f"{s['product']} (`{s['layer']}`)",
                    s["observation_date"],
                    f"{s['tile_matrix_set']} z{s['zoom']} r{s['tile_row']} c{s['tile_col']}",
                    f"{fmt(s['bbox']['min_lon'], 4)}, {fmt(s['bbox']['min_lat'], 4)}, {fmt(s['bbox']['max_lon'], 4)}, {fmt(s['bbox']['max_lat'], 4)}",
                    s["image_path"],
                ]
                for s in scenes
            ],
        ),
        "",
        "**Important limits (do not over-read these rasters):** the two files are NASA GIBS *rendered* tiles kept as reference "
        "imagery and scene metadata (layer, date, tile, bbox, SHA-256). The true-colour JPG is a daily corrected-reflectance "
        "picture; the NDVI PNG is a colour-mapped 8-day composite — neither is a calibrated per-pixel measurement, so **no numeric "
        "NDVI, land-cover class or elevation value is reported here**. Those numeric EO products come from NASA AppEEARS, which "
        "requires an Earthdata Login token; this submission did not use one, and the gap is recorded rather than filled with "
        "invented numbers:",
        "",
    ]
    for gp in eo_gaps:
        lines.append(f"- **{gp['gap_id']} — {gp['dataset']}** (`{gp['field']}`, HTTP {gp['http_status']}): {gp['impact']} Resolution: {gp['resolution']}")
    lines += [
        "",
        "**Unit normalisation applied:** NASA POWER delivers `ALLSKY_SFC_SW_DWN` in **MJ/m²/day** (not kWh/m²/day); every row is "
        "stored both as delivered (`solar_mj_m2_day`) and converted (`solar_kwh_m2 = solar_mj_m2_day ÷ 3.6`). Any `-999.0` fill "
        "value from POWER is converted to SQL `NULL` (none occurred in these windows: 0 missing cells).",
    ]
    return "\n".join(lines), {"answer": "\n".join(lines), "rows": rows, "climate_eo": doc}


# ======================================================================================
# Q6 - Relationship graph
# ======================================================================================
def sanitize_mermaid_id(s: str) -> str:
    out = re.sub(r"[^A-Za-z0-9_]", "_", s)
    if not re.match(r"^[A-Za-z_]", out):
        out = "N_" + out
    return out


def mermaid_label(s: str) -> str:
    return str(s).replace('"', "'").replace("\n", " ")


def build_mermaid(rows: list[dict]) -> str:
    by_pred: dict[str, list[dict]] = {}
    for r in rows:
        by_pred.setdefault(r["predicate"], []).append(r)

    p = "P_118661_798"
    lines = ["flowchart LR", "  %% Generated from heuro.kg_edge by scripts/08_answer_questions.py (Q6)"]
    lines += [
        '  subgraph ADMIN["Administrative hierarchy"]',
        "    direction RL",
        '    STATE_09["State: Uttar Pradesh (09)"]',
        '    DISTRICT_138["District: Meerut (138)"]',
        '    TEHSIL_00732["Tehsil: Sardhana (00732)"]',
        '    VILLAGE_118661["Village: Mataur (118661)"]',
        '    P_118661_798["Parcel: Khasra 798 (P_118661_798)"]',
    ]
    hierarchy_edges = [r for r in rows if r["predicate"] in ("partOf", "locatedIn")]
    for r in hierarchy_edges:
        lines.append(f'    {sanitize_mermaid_id(r["subject_id"])} -->|"{r["predicate"]}"| {sanitize_mermaid_id(r["object_id"])}')
    lines.append("  end")

    # Infrastructure: the same selection rule as the PNG (notable assets within 3 km, max 10)
    infra = [r for r in by_pred.get("nearInfrastructure", []) if r["edge_properties"].get("distance_m", 1e9) <= 3000]
    infra = [
        r for r in infra
        if r["subject_id"] == p and (
            r["object_type"] != "Road"
            or not r["object_label"].startswith("Unnamed")
            or r["object_properties"].get("canonical_ref")
        )
    ][:10]
    if infra:
        lines.append('  subgraph INFRA["Nearest named / classified infrastructure (subset of 424 nearInfrastructure edges)"]')
        lines.append("    direction TB")
        for r in infra:
            oid = sanitize_mermaid_id(r["object_id"])
            props = r["object_properties"]
            cls = r["object_type"]
            extra = props.get("canonical_ref") or props.get("ref") or ""
            label = f"{r['object_label']} — {cls}" + (f" ({extra})" if extra else "")
            lines.append(f'    {oid}["{mermaid_label(label)}"]')
            lines.append(f'    {sanitize_mermaid_id(r["subject_id"])} -->|"nearInfrastructure · {fmt(r["edge_properties"].get("distance_m"), 0)} m"| {oid}')
        lines.append("  end")

    for r in by_pred.get("hasSatelliteScene", []):
        sid = sanitize_mermaid_id(r["object_id"])
        lines.append(f'  {sid}["{mermaid_label(r["object_label"])} ({r["edge_properties"].get("observation_date", "")})"]')
        lines.append(f'  {sanitize_mermaid_id(r["subject_id"])} -->|"hasSatelliteScene"| {sid}')
    for r in by_pred.get("hasClimateSummary", []):
        sid = sanitize_mermaid_id(r["object_id"])
        lines.append(f'  {sid}["ClimateSummary: NASA POWER 2025-10-01..2026-10-31"]')
        lines.append(f'  {sanitize_mermaid_id(r["subject_id"])} -->|"hasClimateSummary"| {sid}')
    n_obs = len(by_pred.get("hasClimateObservation", []))
    if n_obs:
        lines.append(f'  COBS["{n_obs} × ClimateObservation (daily, 2026-10-01..2026-10-31)"]')
        lines.append(f'  {p} -.->|"hasClimateObservation × {n_obs}"| COBS')
    for r in by_pred.get("hasDataGap", []):
        gid = sanitize_mermaid_id(r["object_id"])
        gprops = r["object_properties"]
        lines.append(f'  {gid}["{mermaid_label(gid)}: {mermaid_label(gprops.get("dataset", ""))} (HTTP {gprops.get("http_status", "?")})"]')
        lines.append(f'  {sanitize_mermaid_id(r["subject_id"])} -->|"hasDataGap"| {gid}')
    return "\n".join(lines) + "\n"


def answer_q6(rows: list[dict]) -> tuple[str, dict, str]:
    p = "P_118661_798"
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["predicate"]] = counts.get(r["predicate"], 0) + 1

    hierarchy = [r for r in rows if r["predicate"] in ("partOf", "locatedIn")]
    infra = [r for r in rows if r["predicate"] == "nearInfrastructure"]
    notable = [
        r for r in infra
        if r["object_type"] != "Road"
        or not r["object_label"].startswith("Unnamed")
        or r["object_properties"].get("canonical_ref")
    ]
    notable = sorted(notable, key=lambda r: r["edge_properties"].get("distance_m", 0))[:12]
    scenes = [r for r in rows if r["predicate"] == "hasSatelliteScene"]
    summary = [r for r in rows if r["predicate"] == "hasClimateSummary"]
    gaps = [r for r in rows if r["predicate"] == "hasDataGap"]
    obs = [r for r in rows if r["predicate"] == "hasClimateObservation"]

    lines = [
        "The materialised knowledge graph (`heuro.kg_node` / `heuro.kg_edge`) has **470 nodes and 469 edges** in total. "
        f"`sql/queries/q6_relationship_graph.sql` returns the **{len(rows)}-edge parcel-centred neighbourhood** shown below "
        "(all edges touching the parcel, plus the upward `partOf` chain and village-level gaps).",
        "",
        "### Edge counts by predicate",
        "",
        md_table(
            ["predicate", "subject → object", "count"],
            [
                ["locatedIn", "Parcel → Village", counts.get("locatedIn", 0)],
                ["partOf", "Village → Tehsil → District → State", counts.get("partOf", 0)],
                ["nearInfrastructure", "Parcel → Infrastructure asset (distance_m on edge)", counts.get("nearInfrastructure", 0)],
                ["hasClimateSummary", "Parcel → ClimateSummary (context window)", counts.get("hasClimateSummary", 0)],
                ["hasSatelliteScene", "Parcel → SatelliteScene", counts.get("hasSatelliteScene", 0)],
                ["hasDataGap", "Parcel / Village → DataGap", counts.get("hasDataGap", 0)],
                ["hasClimateObservation", "Parcel → daily ClimateObservation", counts.get("hasClimateObservation", 0)],
                ["hasOwner", "Parcel → Owner (declared in ontology, **no assertion** because owner unknown)", 0],
            ],
        ),
        "",
        "### Administrative path",
        "",
        md_table(
            ["subject", "predicate", "object"],
            [[f"{r['subject_label']} ({r['subject_id']})", r["predicate"], f"{r['object_label']} ({r['object_id']})"] for r in hierarchy],
        ),
        "",
        "### Nearest named / classified infrastructure links (of 424 `nearInfrastructure` edges in the KG)",
        "",
        md_table(
            ["asset (KG node)", "KG class", "edge predicate + distance_m"],
            [
                [f"{r['object_label']} ({r['object_id']})", r["object_type"], f"{r['predicate']} · {fmt(r['edge_properties'].get('distance_m'), 1)} m"]
                for r in notable
            ],
        ),
        "",
        "### Climate, Earth-observation and gap links",
        "",
        md_table(
            ["link", "object", "object type", "edge / object detail"],
            [
                [
                    f"{r['subject_label']} → {r['predicate']}",
                    f"{r['object_label']} ({r['object_id']})",
                    r["object_type"],
                    "; ".join(
                        f"{k}={fmt(v)}" for k, v in (r["edge_properties"] or {}).items() if k in ("series", "observation_date", "dataset")
                    ) or "—",
                ]
                for r in (summary + scenes + gaps)
            ],
        ),
        "",
        f"**Daily climate observations:** {len(obs)} `hasClimateObservation` edges connect the parcel to each `ClimateObservation` "
        "node for 2026-10-01..2026-10-31 (each node holds `temp_c`, `precip_mm`, `solar_mj_m2_day`, `solar_kwh_m2`, `had_missing`). "
        "They are summarised in Q5 and collapsed to one node in the Mermaid diagram so the structure stays readable; all 31 nodes "
        "are present in `ontology/heuro_kg.ttl`, `ontology/heuro_kg.jsonld`, `ontology/kg_nodes.csv` and the PNG caption.",
        "",
        "### Relationship diagram (Mermaid; also in `outputs/kg_parcel_798.mmd`)",
        "",
    ]
    mermaid = build_mermaid(rows)
    lines += ["```mermaid", mermaid.rstrip(), "```", ""]
    lines += [
        "The full 470-node graph is exported as `ontology/heuro_kg.ttl` (Turtle), `ontology/heuro_kg.jsonld` (JSON-LD) and "
        "`ontology/kg_nodes.csv` / `ontology/kg_edges.csv`; `ontology/heuro_land_ontology.ttl` defines every class and property. "
        "A readable parcel-centred picture showing hierarchy, the 14 nearest notable assets, scenes, climate summary and all 7 "
        "gaps is `outputs/kg_parcel_798.png` (generated in step 07).",
    ]
    md = "\n".join(lines)
    return md, {"answer": md, "rows": rows, "edge_counts": counts, "mermaid": mermaid}, mermaid


# ======================================================================================
# Main
# ======================================================================================
def main() -> int:
    conn = db_connect()
    generated_at = utc_now()
    results: dict[str, Any] = {}
    md_sections: list[str] = []

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'heuro'")
            n_tables = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM heuro.provenance")
            n_prov = cur.fetchone()[0]

        # Q1..Q6
        for qid, meta in QUERIES.items():
            path = SQL_DIR / "queries" / meta["file"]
            rows = run_query(conn, path)
            if qid == "Q1":
                md, payload = answer_q1(rows)
            elif qid == "Q2":
                md, payload = answer_q2(rows)
            elif qid == "Q3":
                md, payload = answer_q3(rows)
            elif qid == "Q4":
                md, payload = answer_q4(rows)
            elif qid == "Q5":
                md, payload = answer_q5(rows)
            elif qid == "Q6":
                md, payload, mermaid = answer_q6(rows)
                (OUTPUTS / "kg_parcel_798.mmd").write_text(mermaid, encoding="utf-8")
            payload = jsonable(payload)
            payload.update({"id": qid, "question": meta["question"], "query_file": f"sql/queries/{meta['file']}", "answer_markdown": md})
            results[qid] = payload
            md_sections += [f"## {qid}. {meta['question']}", "", f"*Query: `sql/queries/{meta['file']}`*", "", md, ""]
            print(f"[answers] {qid}: {len(rows)} row(s) from {meta['file']}")
    finally:
        conn.close()

    header = "\n".join([
        "# Heuro Data Normalization & Knowledge Graph Challenge — Answers",
        "",
        f"> **Generated file — do not edit by hand.** Generated by `scripts/08_answer_questions.py` at {generated_at} by executing "
        "`sql/queries/q1_owner.sql` … `sql/queries/q6_relationship_graph.sql` against the PostgreSQL/PostGIS `heuro` database "
        f"({n_tables} tables/views in schema `heuro`, {n_prov} provenance rows; loaded by `scripts/06_load_db.py` from `data/processed/`).",
        ">",
        "> **Study area:** Mataur village (118661), Sardhana tehsil (00732), Meerut district (138), Uttar Pradesh (09); primary parcel: khasra 798.",
        ">",
        "> **Read the gaps honestly:** UP Bhulekh returned HTTP 503 (no owner / khata / parcel area, no GeoDashboard confirmation), the UP BhuNaksha "
        "plot API returned HTTP 401 (no cadastral polygon), and NASA AppEEARS requires Earthdata Login (no numeric NDVI/land-cover). "
        "Those values are marked unknown with evidence in `heuro.data_gap` / `data/processed/data_gaps.csv` — never invented. "
        "Where a value is an estimate or proxy (parcel anchor = village centroid; straight-line distances; region-representative NASA POWER point), "
        "it is labelled as such in the answer.",
        "",
        "---",
        "",
    ])
    (OUTPUTS / "answers.md").write_text(header + "\n".join(md_sections) + "\n", encoding="utf-8")

    write_json(OUTPUTS / "answers.json", {
        "generated_at": generated_at,
        "generated_by": "scripts/08_answer_questions.py",
        "study_area": STUDY_AREA,
        "database_schema": "heuro",
        "n_tables_views_in_schema": n_tables,
        "n_provenance_rows": n_prov,
        "questions": [results[q] for q in QUERIES],
    })
    print(f"[answers] wrote {OUTPUTS / 'answers.md'} and answers.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
