"""Step 05 - normalize raw sources into canonical processed tables.

Reads untouched raw files from data/raw/ and writes canonical CSVs/GeoJSON to
data/processed/. Every transformation rule that matters is logged in provenance.csv;
gaps in source coverage are logged in data_gaps.csv.

Run:  python scripts/05_normalize.py
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (  # noqa: E402
    PROCESSED,
    RAW,
    STUDY_AREA,
    read_json,
    today_iso,
    write_json,
)

PROCESSED.mkdir(parents=True, exist_ok=True)

SEARCH_RADIUS_M = 6000  # infrastructure kept if its nearest vertex is within 6 km of centroid
CENTROID = (STUDY_AREA["centroid_lat"], STUDY_AREA["centroid_lon"])
ACCESS_DATE = today_iso()

# --------------------------------------------------------------------------------------
# Generic normalizers (pure rules live in normalize_rules.py and are unit-tested)
# --------------------------------------------------------------------------------------
from normalize_rules import (  # noqa: E402
    AREA_UNITS_TO_HA,
    DEVANAGARI_DIGITS,
    NH_ALIASES,
    POWER_FILL_VALUE,
    clean_text,
    mj_to_kwh,
    nfc,
    normalize_area,
    normalize_khasra,
    normalize_route_ref,
    power_clean,
    to_ascii_digits,
)

def split_multi(val: str | None) -> list[str]:
    if not val:
        return []
    return [clean_text(p) for p in re.split(r"[;]", val) if clean_text(p)]


def slugify(s: str) -> str:
    s = nfc(s).upper()
    s = re.sub(r"[^A-Z0-9]+", "_", s).strip("_")
    return s or "X"


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


# --------------------------------------------------------------------------------------
# Provenance / gaps collectors
# --------------------------------------------------------------------------------------
provenance: list[dict] = []
gaps: list[dict] = []


def add_prov(entity_type: str, entity_id: str, field: str, source: str, source_url: str, original: Any, normalized: Any, rule: str) -> None:
    provenance.append(
        {
            "provenance_id": "",
            "entity_type": entity_type,
            "entity_id": entity_id,
            "field": field,
            "source": source,
            "source_url": source_url,
            "access_date": ACCESS_DATE,
            "original_value": "" if original is None else str(original),
            "normalized_value": "" if normalized is None else str(normalized),
            "rule": rule,
        }
    )


def add_gap(dataset: str, entity: str, field: str, url: str, http_status: Any, observed: str, impact: str, resolution: str,
            related_entity_type: str | None = None, related_entity_id: str | None = None) -> None:
    gaps.append(
        {
            "gap_id": f"GAP_{len(gaps) + 1:03d}",
            "dataset": dataset,
            "entity": entity,
            "field": field,
            "attempted_url": url,
            "access_date": ACCESS_DATE,
            "http_status": "" if http_status is None else str(http_status),
            "observed": observed,
            "impact": impact,
            "resolution": resolution,
            "related_entity_type": related_entity_type or "",
            "related_entity_id": related_entity_id or "",
        }
    )


def write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


# ======================================================================================
# 1. Administrative hierarchy (verified constants from the brief)
# ======================================================================================
BRIEF_SOURCE = "Heuro challenge brief v2 - pre-verified study area"
BRIEF_URL = "docs/Heuro Data Normalization & Knowledge Graph Challenge.pdf"

states = [{"state_code": STUDY_AREA["state_code"], "state_name": STUDY_AREA["state_name"]}]
districts = [{"district_code": STUDY_AREA["district_code"], "district_name": STUDY_AREA["district_name"], "state_code": STUDY_AREA["state_code"]}]
tehsils = [{"tehsil_code": STUDY_AREA["tehsil_code"], "tehsil_name": STUDY_AREA["tehsil_name"], "district_code": STUDY_AREA["district_code"]}]
villages = [
    {
        "village_code": STUDY_AREA["village_code"],
        "village_name": STUDY_AREA["village_name"],
        "village_name_hi": STUDY_AREA["village_name_hi"],
        "tehsil_code": STUDY_AREA["tehsil_code"],
        "district_code": STUDY_AREA["district_code"],
        "state_code": STUDY_AREA["state_code"],
        "block_name": STUDY_AREA["block_name"],
        "centroid_lat": STUDY_AREA["centroid_lat"],
        "centroid_lon": STUDY_AREA["centroid_lon"],
        "census_area_ha": STUDY_AREA["census_area_ha"],
        "boundary_wkt": "",
        "boundary_status": "unavailable_in_osm",
        "name_status": "verified_brief",
        "geometry_status": "verified_centroid",
    }
]

add_prov("Village", "118661", "village_name", BRIEF_SOURCE, BRIEF_URL, "à¤®à¤Ÿà¥Œà¤° / MATAUR", "Mataur",
         "Devanagari form kept in village_name_hi; canonical Latin name taken from the verified brief; NFC + whitespace normalized")
add_prov("Village", "118661", "census_area_ha", BRIEF_SOURCE, BRIEF_URL, "489.94 hectares (4.90 kmÂ²)", "489.94",
         "Village-level Census area kept in hectares (canonical area unit); NOT used as parcel area")
add_prov("Village", "118661", "village_code", BRIEF_SOURCE, BRIEF_URL, "118661", "118661",
         "Official Bhulekh/LGD/Census village code from the verified brief; kept as text to preserve leading zeros elsewhere")
add_prov("Tehsil", "00732", "tehsil_code", BRIEF_SOURCE, BRIEF_URL, "00732", "00732",
         "Kept as 5-character text with leading zeros (LGD/Bhulekh code)")
add_prov("District", "138", "district_code", BRIEF_SOURCE, BRIEF_URL, "138", "138", "Kept as 3-character text")
add_prov("State", "09", "state_code", BRIEF_SOURCE, BRIEF_URL, "09", "09", "Kept as 2-character text with leading zero")

# ======================================================================================
# 2. Parcel (khasra 798 selected) - cadastral record unavailable; centroid anchor only
# ======================================================================================
primary_khasra_raw = "798"
primary_khasra = normalize_khasra(primary_khasra_raw)
parcels = [
    {
        "parcel_id": f"P_{STUDY_AREA['village_code']}_{primary_khasra}",
        "khasra_no": primary_khasra,
        "khasra_no_original": primary_khasra_raw,
        "khata_no": "",
        "khata_status": "unavailable",
        "village_code": STUDY_AREA["village_code"],
        "area_value": "",
        "area_unit": "",
        "area_ha": "",
        "area_status": "unavailable",
        "anchor_lat": STUDY_AREA["centroid_lat"],
        "anchor_lon": STUDY_AREA["centroid_lon"],
        "anchor_geometry_wkt": f"POINT({STUDY_AREA['centroid_lon']} {STUDY_AREA['centroid_lat']})",
        "parcel_geometry_wkt": "",
        "geometry_status": "approximate_centroid_anchor",
        "data_status": "partial",
        "source_name": BRIEF_SOURCE,
        "source_url": BRIEF_URL,
    }
]
add_prov("Parcel", parcels[0]["parcel_id"], "khasra_no", BRIEF_SOURCE, BRIEF_URL, primary_khasra_raw, primary_khasra,
         "Selected one primary parcel from the three pre-verified candidates (798, 800, 1361); khasra normalized by stripping whitespace/leading zeros per segment")
add_prov("Parcel", parcels[0]["parcel_id"], "anchor_geometry", BRIEF_SOURCE, BRIEF_URL,
         "29.137756, 77.716220", f"POINT({STUDY_AREA['centroid_lon']} {STUDY_AREA['centroid_lat']})",
         "Verified village centroid used as parcel anchor because cadastral polygon was not retrievable; geometry_status=approximate_centroid_anchor. All distances are straight-line from this point (approximate).")

write_csv(PROCESSED / "states.csv", states)
write_csv(PROCESSED / "districts.csv", districts)
write_csv(PROCESSED / "tehsils.csv", tehsils)
write_csv(PROCESSED / "villages.csv", villages)
write_csv(PROCESSED / "parcels.csv", parcels)

# owners: table structure exists, zero rows because Bhulekh is unreachable (no fabrication)
owner_fields = ["owner_id", "owner_name", "owner_name_hi", "owner_name_script", "owner_type", "source_name", "source_url", "retrieval_status"]
write_csv(PROCESSED / "owners.csv", [], owner_fields)
write_csv(PROCESSED / "parcel_owners.csv", [], ["parcel_id", "owner_id", "share", "role"])

# ======================================================================================
# 3. Portal probe evidence -> data gaps
# ======================================================================================
probe_path = RAW / "portal_access" / "probe_results.json"
if probe_path.exists():
    probe = read_json(probe_path)
    by_key = {r["key"]: r for r in probe["results"]}

    def probe_obs(key: str) -> tuple[Any, str, str]:
        r = by_key.get(key, {})
        status = r.get("http_status")
        preview = ""
        f = RAW / "portal_access" / f"{key}.json"
        if f.exists():
            preview = read_json(f).get("body_preview", "")
        flat = re.sub(r"\s+", " ", preview)[:180]
        return status, r.get("url", ""), flat

    st, url, obs = probe_obs("up_bhulekh_home")
    add_gap("UP Bhulekh Khatauni", "Parcel P_118661_798 / Village 118661", "owner(s), khata_no, parcel recorded area, khasra record",
            url, st, f"HTTP {st}: {obs}",
            "Owner, khata number and parcel-level recorded area are unknown; not fabricated.",
            "Left NULL; owner table has zero rows; gap marked in provenance and linked to the parcel in the KG as a DataGap node. Retry when portal is reachable.",
            "Parcel", "P_118661_798")
    st, url, obs = probe_obs("up_bhulekh_geodashboard_report")
    add_gap("UP GeoDashboard", "Village 118661 / Tehsil 00732", "Khatauni digitization status / official village-code confirmation",
            url, st, f"HTTP {st}: {obs}",
            "Could not independently confirm village-code digitization status on GeoDashboard; codes taken from the pre-verified brief.",
            "Documented; brief values used as verified constants.",
            "Village", "118661")
    for k in ("up_bhunaksha_plot_798", "up_bhunaksha_plot_800", "up_bhunaksha_plot_1361"):
        khasra = k.rsplit("_", 1)[1]
        st, url, obs = probe_obs(k)
        rel_type, rel_id = ("Parcel", "P_118661_798") if khasra == "798" else ("Village", "118661")
        add_gap("UP BhuNaksha", "Khasra " + khasra, "cadastral polygon geometry, adjoining Khasra IDs",
                url, st, f"HTTP {st}: {obs}",
                "Parcel polygon boundary and adjoining khasra list are unknown; parcel geometry is NOT fabricated.",
                "Parcel anchored at the verified village centroid (geometry_status=approximate_centroid_anchor); BhuNaksha homepage was reachable (200) but the plot API requires an authenticated session (401).",
                rel_type, rel_id)
    st, url, obs = probe_obs("nasa_appeears_api")
    add_gap("NASA AppEEARS", "Mataur centroid", "MODIS/Landsat land cover, NDVI, elevation tabular extraction",
            url, st, f"HTTP {st}: {obs}",
            "AppEEARS API returned HTML documentation, not data; a NASA Earthdata Login token is required. No NDVI/land-cover numeric values are fabricated.",
            "NASA GIBS WMTS reference imagery (true colour + NDVI 8-day tile) downloaded instead and recorded as SatelliteScene entities.",
            "Parcel", "P_118661_798")
    add_gap("OpenStreetMap", "Village Mataur (118661)", "village administrative boundary polygon",
            "https://api.openstreetmap.org/api/0.6/map?bbox=77.66,29.08,77.78,29.20", 200,
            "OSM bbox response contains no boundary relation/way for Mataur; the only feature named 'Mataur' is a 765 kV power substation (way 105373531).",
            "Village boundary unavailable; village kept with verified centroid and Census area. Village extent not invented.",
            "boundary_wkt is empty, boundary_status=unavailable_in_osm; village centroid used for the parcel anchor.",
            "Village", "118661")
else:
    add_gap("Portal probes", "all", "probe evidence", "", None, "probe_results.json not found (04_probe_portals.py not run)", "Portal status unknown", "Run scripts/04_probe_portals.py",
            None, None)

# ======================================================================================
# 4. NASA POWER climate observations
# ======================================================================================
climate_rows: list[dict] = []


def parse_power_window(name: str, series: str, id_prefix: str) -> dict:
    meta = read_json(RAW / "nasa_power" / f"nasa_power_mataur_{name}.meta.json")
    payload = read_json(RAW / "nasa_power" / f"nasa_power_mataur_{name}.json")
    params = payload["properties"]["parameter"]
    units = payload.get("parameters", {})
    fill_value = payload.get("header", {}).get("fill_value", -999.0)
    request_url = meta["request_url"] + "?" + "&".join(f"{k}={v}" for k, v in meta["request_params"].items())
    accessed = meta.get("accessed_at_utc", "")[:10]
    dates = sorted(params["T2M"].keys())
    n_null = 0
    for d in dates:
        iso = f"{d[0:4]}-{d[4:6]}-{d[6:8]}"
        raw = {p: params[p].get(d) for p in ("T2M", "PRECTOTCORR", "ALLSKY_SFC_SW_DWN")}

        def val(p: str) -> float | None:
            nonlocal n_null
            v = raw[p]
            if v is None:
                n_null += 1
                return None
            v = float(v)
            if abs(v - float(fill_value)) < 1e-6 or v <= -900:
                n_null += 1
                return None
            return v

        t2m = val("T2M")
        precip = val("PRECTOTCORR")
        solar_mj = val("ALLSKY_SFC_SW_DWN")
        solar_kwh = round(solar_mj / 3.6, 4) if solar_mj is not None else None
        obs_id = f"{id_prefix}{iso}"
        climate_rows.append(
            {
                "observation_id": obs_id,
                "series": series,
                "source": "NASA POWER",
                "source_url": request_url,
                "accessed_date": accessed,
                "observation_date": iso,
                "lat": STUDY_AREA["centroid_lat"],
                "lon": STUDY_AREA["centroid_lon"],
                "temp_c": "" if t2m is None else t2m,
                "precip_mm": "" if precip is None else precip,
                "solar_mj_m2_day": "" if solar_mj is None else solar_mj,
                "solar_kwh_m2": "" if solar_kwh is None else solar_kwh,
                "raw_fill_value": fill_value,
                "had_missing": "true" if None in (t2m, precip, solar_mj) else "false",
            }
        )
        # provenance: only primary series in full detail + sentinel conversions for both series
        if series == "primary_month" or None in (t2m, precip, solar_mj):
            def rule_for(p: str, is_missing: bool) -> str:
                if is_missing:
                    return f"NASA POWER fill/sentinel value ({fill_value}) converted to explicit NULL"
                if p == "ALLSKY_SFC_SW_DWN":
                    return "Unit conversion: NASA POWER returns MJ/m^2/day; divided by 3.6 to kWh/m^2/day (1 kWh = 3.6 MJ)"
                if p == "PRECTOTCORR":
                    return "Kept as reported (mm/day); no unit change"
                return "Kept as reported (Â°C); no unit change"

            add_prov("ClimateObservation", obs_id, "temp_c", "NASA POWER", request_url, raw["T2M"], "" if t2m is None else t2m, rule_for("T2M", t2m is None))
            add_prov("ClimateObservation", obs_id, "precip_mm", "NASA POWER", request_url, raw["PRECTOTCORR"], "" if precip is None else precip, rule_for("PRECTOTCORR", precip is None))
            add_prov("ClimateObservation", obs_id, "solar_kwh_m2", "NASA POWER", request_url,
                     f"{raw['ALLSKY_SFC_SW_DWN']} {units.get('ALLSKY_SFC_SW_DWN', {}).get('units', '')}",
                     "" if solar_kwh is None else solar_kwh, rule_for("ALLSKY_SFC_SW_DWN", solar_mj is None))
    return {"window": name, "series": series, "days": len(dates), "missing_cells": n_null, "first": dates[0], "last": dates[-1]}


power_summary = [
    parse_power_window("primary_2026-10", "primary_month", "NASA_POWER_"),
    parse_power_window("context_2025-10_2026-10", "context_13m", "NASA_POWER_CTX_"),
]

climate_fields = ["observation_id", "series", "source", "source_url", "accessed_date", "observation_date", "lat", "lon",
                  "temp_c", "precip_mm", "solar_mj_m2_day", "solar_kwh_m2", "raw_fill_value", "had_missing"]
write_csv(PROCESSED / "climate_observations.csv", climate_rows, climate_fields)

# ======================================================================================
# 5. Satellite scenes (NASA GIBS)
# ======================================================================================
scene_rows: list[dict] = []
scenes_path = RAW / "gibs" / "scenes.json"
if scenes_path.exists():
    scenes = read_json(scenes_path)
    for sc in scenes.get("scenes", []):
        sid = "GIBS_" + sc["layer"] + "_" + sc["observation_date"]
        scene_rows.append(
            {
                "scene_id": sid,
                "source": sc["source"],
                "layer": sc["layer"],
                "product": sc["product"],
                "observation_date": sc["observation_date"],
                "tile_matrix_set": sc["tile_matrix_set"],
                "zoom": sc["zoom"],
                "tile_row": sc["tile_row"],
                "tile_col": sc["tile_col"],
                "min_lon": sc["bbox_min_lon"],
                "min_lat": sc["bbox_min_lat"],
                "max_lon": sc["bbox_max_lon"],
                "max_lat": sc["bbox_max_lat"],
                "image_path": sc["image_path"],
                "source_url": sc["source_url"],
                "accessed_date": sc.get("accessed_at_utc", "")[:10],
                "sha256": sc["sha256"],
                "notes": sc["notes"],
            }
        )
        add_prov("SatelliteScene", sid, "image", "NASA GIBS", sc["source_url"],
                 f"WMTS tile {sc['tile_matrix_set']} z{sc['zoom']} row={sc['tile_row']} col={sc['tile_col']} time={sc['observation_date']}",
                 sc["image_path"], "Tile downloaded unchanged; date is the GIBS layer time parameter; bbox derived from the WMTS TileMatrix grid definition (EPSG:4326)")
scene_fields = ["scene_id", "source", "layer", "product", "observation_date", "tile_matrix_set", "zoom", "tile_row", "tile_col",
                "min_lon", "min_lat", "max_lon", "max_lat", "image_path", "source_url", "accessed_date", "sha256", "notes"]
write_csv(PROCESSED / "satellite_scenes.csv", scene_rows, scene_fields)

# ======================================================================================
# 6. OpenStreetMap infrastructure
# ======================================================================================
OSM_DIR = RAW / "osm"
osm_meta = read_json(OSM_DIR / "osm_fetch.meta.json")
OSM_SOURCE_URL = osm_meta["meta"].get("request_url") or osm_meta["meta"].get("request_url", "")
OSM_ACCESSED = osm_meta["meta"].get("accessed_at_utc", "")[:10] or ACCESS_DATE
osm_xml = OSM_DIR / "osm_map_77.66_29.08_77.78_29.20.xml"

# station codes / aliases supplied by the verified brief (not from OSM)
BRIEF_STATION_ALIASES = {"daurala": "DRLA"}


def parse_osm_root(path: Path):
    nodes: dict[str, tuple[float, float]] = {}
    ways: dict[str, tuple[list[str], dict]] = {}
    relations: dict[str, tuple[dict, list[tuple[str, str, str]]]] = {}
    root = ET.parse(path).getroot()
    for el in root:
        if el.tag == "node":
            nid = el.get("id")
            t = {c.get("k"): c.get("v") for c in el if c.tag == "tag"}
            nodes[nid] = (float(el.get("lat")), float(el.get("lon")), t)  # type: ignore[assignment]
        elif el.tag == "way":
            wid = el.get("id")
            refs = [c.get("ref") for c in el if c.tag == "nd"]
            t = {c.get("k"): c.get("v") for c in el if c.tag == "tag"}
            ways[wid] = (refs, t)
        elif el.tag == "relation":
            rid = el.get("id")
            t = {c.get("k"): c.get("v") for c in el if c.tag == "tag"}
            members = [(m.get("type"), m.get("ref"), m.get("role")) for m in el if m.tag == "member"]
            relations[rid] = (t, members)
    return nodes, ways, relations


nodes, ways, relations = parse_osm_root(osm_xml)


def classify(tags: dict, is_node: bool = False) -> tuple[str | None, str | None]:
    if "highway" in tags:
        return "road", tags["highway"]
    if "railway" in tags:
        v = tags["railway"]
        if v in ("station", "halt"):
            return "railway_station", v
        if v in ("platform", "buffer_stop", "level_crossing", "switch", "signal", "crossing", "tram_stop", "stop"):
            return None, None
        return "railway_line", v
    if "waterway" in tags:
        return "water_body", tags["waterway"]
    if tags.get("power") == "substation":
        return "power_substation", "substation"
    if tags.get("power") == "line" and tags.get("voltage"):
        return "power_line", tags["voltage"]
    return None, None


def polygon_coords(coords: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Ensure ring closed."""
    if coords[0] != coords[-1]:
        return coords + [coords[0]]
    return coords


def feature_geometry(kind: str, coords: list[tuple[float, float]], tags: dict) -> dict:
    """Return {'type': Point|LineString|Polygon, 'coordinates': ...} in lon/lat."""
    if kind == "node":
        lat, lon = coords[0]
        return {"type": "Point", "coordinates": (lon, lat)}
    closed = len(coords) >= 4 and coords[0] == coords[-1]
    area_like = ("power" in tags) or ("landuse" in tags) or ("building" in tags) or tags.get("area") == "yes"
    if closed and area_like:
        ring = polygon_coords([(lon, lat) for lat, lon in coords])
        return {"type": "Polygon", "coordinates": [ring]}
    return {"type": "LineString", "coordinates": [(lon, lat) for lat, lon in coords]}


def min_dist_to_centroid(coords_wgs: list[tuple[float, float]]) -> float:
    lat0, lon0 = CENTROID
    return min(haversine_m(lat0, lon0, la, lo) for la, lo in coords_wgs)


def coord_to_wkt(c: tuple[float, float]) -> str:
    return f"{c[0]:.7f} {c[1]:.7f}"


def geom_to_wkt(g: dict) -> str:
    t = g["type"]
    if t == "Point":
        return f"POINT({coord_to_wkt(g['coordinates'])})"
    if t == "LineString":
        return "LINESTRING(" + ", ".join(coord_to_wkt(c) for c in g["coordinates"]) + ")"
    if t == "Polygon":
        rings = ["(" + ", ".join(coord_to_wkt(c) for c in ring) + ")" for ring in g["coordinates"]]
        return "POLYGON(" + ", ".join(rings) + ")"
    if t == "MultiPoint":
        return "MULTIPOINT(" + ", ".join("(" + coord_to_wkt(c) + ")" for c in g["coordinates"]) + ")"
    if t == "MultiLineString":
        return "MULTILINESTRING(" + ", ".join("(" + ", ".join(coord_to_wkt(c) for c in line) + ")" for line in g["coordinates"]) + ")"
    if t == "MultiPolygon":
        polys = []
        for poly in g["coordinates"]:
            rings = ["(" + ", ".join(coord_to_wkt(c) for c in ring) + ")" for ring in poly]
            polys.append("(" + ", ".join(rings) + ")")
        return "MULTIPOLYGON(" + ", ".join(polys) + ")"
    if t == "GeometryCollection":
        return "GEOMETRYCOLLECTION(" + ", ".join(geom_to_wkt(x) for x in g["geometries"]) + ")"
    raise ValueError(t)


def merge_geometries(geoms: list[dict]) -> dict:
    if len(geoms) == 1:
        return geoms[0]
    types = {g["type"] for g in geoms}
    if types == {"Point"}:
        return {"type": "MultiPoint", "coordinates": [g["coordinates"] for g in geoms]}
    if types == {"LineString"}:
        return {"type": "MultiLineString", "coordinates": [g["coordinates"] for g in geoms]}
    if types == {"Polygon"}:
        return {"type": "MultiPolygon", "coordinates": [g["coordinates"] for g in geoms]}
    return {"type": "GeometryCollection", "geometries": geoms}


# Collect candidate features -----------------------------------------------------------
features: list[dict] = []
skipped_far = 0

for nid, (lat, lon, t) in nodes.items():
    asset_type, asset_class = classify(t, is_node=True)
    if not asset_type:
        continue
    d = haversine_m(CENTROID[0], CENTROID[1], lat, lon)
    if d > SEARCH_RADIUS_M:
        skipped_far += 1
        continue
    features.append({
        "osm_type": "node", "osm_id": nid, "asset_type": asset_type, "asset_class": asset_class,
        "tags": t, "geom": {"type": "Point", "coordinates": (lon, lat)}, "dist_m": d,
        "coords_latlon": [(lat, lon)],
    })

for wid, (refs, t) in ways.items():
    asset_type, asset_class = classify(t)
    if not asset_type:
        continue
    coords = [nodes[r] for r in refs if r in nodes]
    if len(coords) < 2:
        continue
    latlon = [(c[0], c[1]) for c in coords]
    d = min_dist_to_centroid(latlon)
    if d > SEARCH_RADIUS_M:
        skipped_far += 1
        continue
    features.append({
        "osm_type": "way", "osm_id": wid, "asset_type": asset_type, "asset_class": asset_class,
        "tags": t, "geom": feature_geometry("way", latlon, t), "dist_m": d, "coords_latlon": latlon,
    })


def ref_candidates(tags: dict) -> list[str]:
    keys = ["ref", "ref:IN", "official_ref"]
    out = []
    for k in keys:
        if tags.get(k):
            out.extend(split_multi(tags[k]))
    return out


def build_identity(f: dict) -> dict:
    """Return canonical identity fields + grouping key for an OSM feature."""
    tags = f["tags"]
    atype = f["asset_type"]
    name = clean_text(tags.get("name"))
    name_hi = clean_text(tags.get("name:hi"))
    alt_names: list[str] = []
    for k in ("alt_name", "old_name", "name:en", "name:hi", "official_name"):
        alt_names.extend(split_multi(tags.get(k)))

    # road refs -----------------------------------------------------------------------
    ref_raw = None
    canon_ref = None
    alias_ref = None
    ref_rule = None
    if atype == "road":
        for cand in ref_candidates(tags):
            r = normalize_route_ref(cand)
            if r["canonical_ref"]:
                ref_raw = ref_raw or r["raw"]
                canon_ref = canon_ref or r["canonical_ref"]
                alias_ref = alias_ref or r["alias_ref"]
                ref_rule = ref_rule or r["rule"]
    else:
        # non-road refs (station code like DRLA, corridor code like EDFC) are identifiers,
        # not route numbers: keep them as-is, only trim/upper-case.
        raw_nonroad = clean_text(tags.get("ref"))
        if raw_nonroad:
            ref_raw = raw_nonroad
            canon_ref = raw_nonroad.upper()
    if alias_ref:
        alt_names.append(alias_ref)

    # special brief-provided aliases (station codes) ------------------------------------
    brief_rule = None
    if atype == "railway_station" and name and name.lower() in BRIEF_STATION_ALIASES:
        code = BRIEF_STATION_ALIASES[name.lower()]
        if code not in alt_names:
            alt_names.append(code)
        brief_rule = f"Station code '{code}' attached from pre-verified brief (verified study area infrastructure list); OSM feature carries no ref tag"

    # identity --------------------------------------------------------------------------
    if atype == "road":
        display = canon_ref or name or "Unnamed road"
        if canon_ref:
            key = f"road|ref|{canon_ref}"
            aid = f"INF_ROAD_{slugify(canon_ref)}"
        elif name:
            key = f"road|name|{name.lower()}"
            aid = f"INF_ROAD_{slugify(name)}"
        else:
            key = f"road|unnamed|{f['osm_type']}{f['osm_id']}"
            aid = f"INF_ROAD_UNNAMED_{f['osm_type'].upper()}_{f['osm_id']}"
        alt_names = [a for a in alt_names if a.lower() != (name or "").lower()]
        asset_class = f["asset_class"]
    elif atype == "railway_line":
        display = name or f"Unnamed railway line ({f['asset_class']})"
        key = f"rail_line|name|{name.lower()}" if name else f"rail_line|class|{f['asset_class']}"
        aid = f"INF_RAIL_LINE_{slugify(name)}" if name else f"INF_RAIL_LINE_UNNAMED_{slugify(f['asset_class'])}"
        asset_class = f["asset_class"]
    elif atype == "railway_station":
        display = name or f"Unnamed railway station ({f['osm_type']} {f['osm_id']})"
        key = f"station|name|{name.lower()}" if name else f"station|osm|{f['osm_type']}{f['osm_id']}"
        aid = f"INF_STATION_{slugify(name)}" if name else f"INF_STATION_UNNAMED_{f['osm_type'].upper()}_{f['osm_id']}"
        asset_class = f["asset_class"]
    elif atype == "water_body":
        display = name or f"Unnamed {f['asset_class']}"
        key = f"water|name|{name.lower()}" if name else f"water|class|{f['asset_class']}"
        aid = f"INF_WATER_{slugify(name)}" if name else f"INF_WATER_UNNAMED_{slugify(f['asset_class'])}"
        asset_class = f["asset_class"]
    elif atype == "power_substation":
        volts = clean_text(tags.get("voltage"))
        kv = None
        if volts:
            try:
                kv = int(max(int(float(v)) for v in volts.split(";") if v.strip()) / 1000)
            except Exception:  # noqa: BLE001
                kv = None
        if name:
            display = name
            key = f"substation|name|{name.lower()}|{volts or ''}"
            aid = f"INF_SUBSTATION_{slugify(name)}"
        else:
            display = f"Unnamed {kv} kV substation" if kv else "Unnamed power substation"
            key = f"substation|kv|{volts or 'unknown'}"
            aid = f"INF_SUBSTATION_UNNAMED_{kv or 'UNKNOWN'}KV"
        asset_class = "substation"
        if kv:
            alt_names.append(f"{kv} kV")
    elif atype == "power_line":
        volts = clean_text(tags.get("voltage")) or "unknown"
        try:
            kv = int(max(int(float(v)) for v in volts.split(";") if v.strip()) / 1000)
            kv_txt = f"{kv} kV"
        except Exception:  # noqa: BLE001
            kv, kv_txt = None, f"{volts} V"
        display = f"Power transmission line ({kv_txt})"
        key = f"power_line|voltage|{volts}"
        aid = f"INF_POWERLINE_{slugify(kv_txt)}"
        asset_class = "power_line"
        alt_names.append(kv_txt)
    else:
        raise ValueError(atype)

    # dedupe alt names, drop blanks and duplicates of display/name
    seen = set()
    alts = []
    for a in alt_names:
        a = clean_text(a)
        if not a or a.lower() in seen or a.lower() in {display.lower(), (name or "").lower()}:
            continue
        seen.add(a.lower())
        alts.append(a)

    return {
        "asset_id": aid,
        "group_key": key,
        "asset_type": atype,
        "asset_class": asset_class,
        "canonical_name": display,
        "name": name,
        "name_hi": name_hi,
        "alt_name": "; ".join(alts) if alts else None,
        "ref_raw": ref_raw,
        "canonical_ref": canon_ref,
        "alias_ref": alias_ref,
        "ref_rule": ref_rule,
        "brief_rule": brief_rule,
        "voltage_raw": clean_text(tags.get("voltage")),
    }


for f in features:
    f.update(build_identity(f))

# Group features into assets -----------------------------------------------------------
grouped: dict[str, list[dict]] = defaultdict(list)
for f in features:
    grouped[f["group_key"]].append(f)

infra_rows: list[dict] = []
feature_rows: list[dict] = []

for key, members in sorted(grouped.items()):
    members.sort(key=lambda m: (m["dist_m"], m["osm_type"], int(m["osm_id"])))
    first = members[0]
    geoms = [m["geom"] for m in members]
    merged = merge_geometries(geoms)
    wkt = geom_to_wkt(merged)
    # dominant class: most common, tie-break alphabetical
    classes = [m["asset_class"] for m in members if m["asset_class"]]
    dominant_class = sorted(set(classes), key=lambda c: (-classes.count(c), c))[0] if classes else ""
    names = [m["name"] for m in members if m["name"]]
    name_val = first["name"] or (names[0] if names else None)
    alts: list[str] = []
    for m in members:
        for a in (m["alt_name"] or "").split("; "):
            if a and a not in alts:
                alts.append(a)
    if name_val and name_val in alts:
        alts.remove(name_val)
    for m in members:
        if m["name"] and m["name"] != name_val and m["name"] not in alts:
            alts.append(m["name"])
    refs = [m["canonical_ref"] for m in members if m["canonical_ref"]]
    ref_raws = [m["ref_raw"] for m in members if m["ref_raw"]]
    alias_refs = [m["alias_ref"] for m in members if m["alias_ref"]]
    # per-asset attributes worth keeping as structured properties
    attrs: dict[str, Any] = {}
    for m in members:
        for k in ("railway", "usage", "service", "waterway", "highway", "voltage", "operator", "place", "layer", "bridge", "tunnel"):
            v = m["tags"].get(k)
            if v is not None:
                s = attrs.setdefault(k, [])
                if v not in s:
                    s.append(v)
    attrs = {k: (";".join(v) if len(v) > 1 else v[0]) for k, v in attrs.items()}
    if first["asset_type"] == "power_substation" and attrs.get("voltage"):
        try:
            attrs["max_voltage_kv"] = int(max(int(float(v)) for v in str(attrs["voltage"]).split(";") if v.strip()) / 1000)
        except Exception:  # noqa: BLE001
            pass
    asset = {
        "asset_id": first["asset_id"],
        "asset_type": first["asset_type"],
        "asset_class": dominant_class,
        "canonical_name": first["canonical_name"] if not (first["asset_type"] == "road" and first["canonical_ref"]) else first["canonical_ref"],
        "name": name_val,
        "name_hi": next((m["name_hi"] for m in members if m["name_hi"]), None),
        "alt_name": "; ".join(alts) if alts else "",
        "ref": "; ".join(dict.fromkeys(ref_raws)) if ref_raws else "",
        "canonical_ref": "; ".join(dict.fromkeys(refs)) if refs else "",
        "alias_ref": "; ".join(dict.fromkeys(alias_refs)) if alias_refs else "",
        "n_source_features": len(members),
        "source_feature_ids": ";".join(f"OSM_{m['osm_type'].upper()}_{m['osm_id']}" for m in members),
        "min_dist_to_centroid_m": round(min(m["dist_m"] for m in members)),
        "attributes_json": json.dumps(attrs, ensure_ascii=False, sort_keys=True),
        "geometry_wkt": wkt,
        "geometry_type": merged["type"],
    }
    infra_rows.append(asset)

    for m in members:
        feature_rows.append({
            "feature_id": f"OSM_{m['osm_type'].upper()}_{m['osm_id']}",
            "asset_id": m["asset_id"],
            "osm_type": m["osm_type"],
            "osm_id": m["osm_id"],
            "asset_type": m["asset_type"],
            "asset_class": m["asset_class"],
            "name": m["name"] or "",
            "ref": m["ref_raw"] or "",
            "canonical_ref": m["canonical_ref"] or "",
            "dist_to_centroid_m": round(m["dist_m"]),
            "geometry_wkt": geom_to_wkt(m["geom"]),
            "geometry_type": m["geom"]["type"],
            "tags_json": json.dumps(m["tags"], ensure_ascii=False, sort_keys=True),
        })
        # provenance for changed refs / names / brief aliases
        if m["ref_rule"] and m["ref_raw"]:
            add_prov("Infrastructure", m["asset_id"], "canonical_ref", "OpenStreetMap", OSM_SOURCE_URL, m["ref_raw"], m["canonical_ref"], m["ref_rule"])
        raw_name = m["tags"].get("name")
        if raw_name and clean_text(raw_name) != raw_name:
            add_prov("Infrastructure", m["asset_id"], "name", "OpenStreetMap", OSM_SOURCE_URL, raw_name, clean_text(raw_name), "NFC + whitespace collapse")
        if m["brief_rule"]:
            add_prov("Infrastructure", m["asset_id"], "alt_name", BRIEF_SOURCE, BRIEF_URL, m["name"], m["alt_name"], m["brief_rule"])

infra_fields = ["asset_id", "asset_type", "asset_class", "canonical_name", "name", "name_hi", "alt_name", "ref", "canonical_ref", "alias_ref",
                "n_source_features", "source_feature_ids", "min_dist_to_centroid_m", "attributes_json", "geometry_wkt", "geometry_type"]
write_csv(PROCESSED / "infrastructure.csv", infra_rows, infra_fields)
feature_fields = ["feature_id", "asset_id", "osm_type", "osm_id", "asset_type", "asset_class", "name", "ref", "canonical_ref",
                  "dist_to_centroid_m", "geometry_wkt", "geometry_type", "tags_json"]
write_csv(PROCESSED / "infrastructure_features.csv", feature_rows, feature_fields)

# GeoJSON of asset geometries
gj_features = []
for a in infra_rows:
    # rebuild geojson from WKT is lossy; re-derive from merged geoms stored during grouping
    pass
for key, members in grouped.items():
    merged = merge_geometries([m["geom"] for m in members])
    a = next(x for x in infra_rows if x["asset_id"] == members[0]["asset_id"])
    gj_features.append({
        "type": "Feature",
        "id": a["asset_id"],
        "properties": {
            "asset_id": a["asset_id"], "asset_type": a["asset_type"], "asset_class": a["asset_class"],
            "canonical_name": a["canonical_name"], "alt_name": a["alt_name"], "ref": a["ref"],
            "canonical_ref": a["canonical_ref"], "n_source_features": a["n_source_features"],
        },
        "geometry": merged,
    })
write_json(PROCESSED / "infrastructure.geojson", {"type": "FeatureCollection", "name": "mataur_infrastructure", "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}}, "features": gj_features})

# ======================================================================================
# 7. Provenance + gaps + summary
# ======================================================================================
# Reference table behind the area normalization rule (canonical unit = hectare).
area_units = [
    {"unit_code": "hectare", "symbol": "ha", "factor_to_hectare": 1.0, "aliases": "hectare; hectares; ha; हेक्टेयर",
     "note": "Canonical unit. 1 ha = 10,000 m^2."},
    {"unit_code": "sq_m", "symbol": "m^2", "factor_to_hectare": 0.0001, "aliases": "sq_m; sqm; m2; square_metre; वर्ग मीटर",
     "note": "1 m^2 = 0.0001 ha (divide by 10,000). Used by BhuNaksha/Bhulekh for small plots."},
    {"unit_code": "bigha", "symbol": "bigha", "factor_to_hectare": 0.252928, "aliases": "bigha; बीघा",
     "note": "UP kaccha bigha assumed = 2529.28 m^2. Local bigha sizes vary by district; only applied when a source explicitly states bigha."},
    {"unit_code": "biswa", "symbol": "biswa", "factor_to_hectare": 0.0126464, "aliases": "biswa",
     "note": "1/20 of a UP bigha = 126.464 m^2; applied only when a source explicitly states biswa."},
]
write_csv(PROCESSED / "area_unit_conversion.csv", area_units,
          ["unit_code", "symbol", "factor_to_hectare", "aliases", "note"])
add_prov("Reference", "area_unit_conversion", "factor_to_hectare", "Method decision", "", "various units", "hectare",
         "Canonical area unit = hectare; conversion factors kept in area_unit_conversion table so every conversion is auditable")

for i, row in enumerate(provenance, start=1):
    row["provenance_id"] = f"PRV_{i:05d}"

prov_fields = ["provenance_id", "entity_type", "entity_id", "field", "source", "source_url", "access_date", "original_value", "normalized_value", "rule"]
write_csv(PROCESSED / "provenance.csv", provenance, prov_fields)
gap_fields = ["gap_id", "dataset", "entity", "field", "attempted_url", "access_date", "http_status", "observed", "impact", "resolution",
              "related_entity_type", "related_entity_id"]
write_csv(PROCESSED / "data_gaps.csv", gaps, gap_fields)

summary = {
    "generated_at": ACCESS_DATE,
    "study_area": STUDY_AREA,
    "counts": {
        "states": len(states), "districts": len(districts), "tehsils": len(tehsils), "villages": len(villages),
        "parcels": len(parcels), "owners": 0, "climate_observations": len(climate_rows),
        "satellite_scenes": len(scene_rows), "osm_features_total_in_bbox": len(nodes) + len(ways) + len(relations),
        "osm_candidate_infrastructure_features": len(features), "osm_features_skipped_beyond_radius": skipped_far,
        "infrastructure_assets": len(infra_rows), "provenance_rows": len(provenance), "data_gaps": len(gaps),
    },
    "infrastructure_assets_by_type": dict(sorted(defaultdict(int, {t: sum(1 for a in infra_rows if a["asset_type"] == t) for t in {a["asset_type"] for a in infra_rows}}).items())),
    "infrastructure_features_by_type": dict(sorted(defaultdict(int, {t: sum(1 for a in feature_rows if a["asset_type"] == t) for t in {a["asset_type"] for a in feature_rows}}).items())),
    "power_summary": power_summary,
    "rules_applied": [
        "Text: Unicode NFC, NBSP->space, collapse whitespace, trim",
        "Identifiers: kept as text with leading zeros (state 09, district 138, tehsil 00732, village 118661)",
        "Devanagari digits transliterated to ASCII; Devanagari village name retained in village_name_hi",
        "Khasra: whitespace around '/' removed; leading zeros stripped per segment",
        "Area: numeric parsed, unit canonicalized to hectare; sq_m->ha x0.0001, bigha->ha x0.252928 (UP), biswa->ha x0.0126464; parcel area unavailable and left NULL",
        "Highway alias: NH-58 / NH 334 / NH334 -> canonical NH-334, alias NH-58 (per brief)",
        "Road refs: SH* -> SH-*, MDR* -> MDR-*; unknown schemes whitespace/case normalized only",
        "NASA POWER: fill_value -999.0 -> NULL; ALLSKY_SFC_SW_DWN MJ/m^2/day -> kWh/m^2/day (/3.6)",
        "OSM: features filtered to <= 6 km of the verified centroid; parsed from OSM API XML",
        "OSM dedup/grouping: features sharing a canonical ref (e.g. all NH-334 ways), name, or class are merged into one Infrastructure asset; feature-level rows retained",
        "OSM distances: straight-line from verified centroid anchor (haversine in normalization, PostGIS ST_Distance on geography in DB)",
        "Village boundary: absent in OSM -> left NULL, status unavailable_in_osm",
    ],
}
write_json(PROCESSED / "normalization_summary.json", summary)

print("[normalize] processed tables written to", PROCESSED)
print(json.dumps(summary["counts"], indent=2))
print("by type (assets):", summary["infrastructure_assets_by_type"])
print("by type (features):", summary["infrastructure_features_by_type"])
print("power windows:", power_summary)
print("top assets by proximity:")
for a in sorted(infra_rows, key=lambda x: x["min_dist_to_centroid_m"])[:12]:
    print(f"  {a['asset_id']:<42} {a['asset_type']:<16} {a['canonical_name']:<34} {a['min_dist_to_centroid_m']}m  n={a['n_source_features']}")
