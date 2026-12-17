# Heuro — Data Normalization & Knowledge Graph Challenge

**Study area:** Mataur village (मटौर, code `118661`), Sardhana tehsil (`00732`), Meerut district (`138`), Uttar Pradesh (`09`)
**Primary parcel:** khasra `798` (one of the brief's three pre-verified candidates `798`, `800`, `1361`)
**Anchor point:** verified village centroid `29.137756 N, 77.716220 E` · Census village area `489.94 ha`

This repository acquires real public data for the study area, keeps raw responses untouched, normalizes them with
documented rules, models the entities in PostgreSQL/PostGIS, populates a small OWL ontology + knowledge graph, and answers
the six challenge questions by executing SQL against the database.

> **Honesty first.** During data acquisition on 2026-12-17 the UP Bhulekh portal returned **HTTP 503**, the UP BhuNaksha
> plot API returned **HTTP 401**, and NASA AppEEARS requires an Earthdata Login token. As a result the **owner**, the
> **parcel-level khata / recorded area**, the **cadastral polygon** and **numeric EO metrics** are *not available* and are
> stored as explicit, evidenced **data gaps** — never guessed or fabricated. Every gap carries the attempted URL, HTTP
> status, observed response, impact and mitigation in `heuro.data_gap` / `data/processed/data_gaps.csv`.

---

## Where to look first

| I want to see… | Open |
| --- | --- |
| The six answers (generated from SQL) | [`outputs/answers.md`](outputs/answers.md) (rendered) · [`outputs/answers.json`](outputs/answers.json) (raw rows) |
| The relationship graph visual for khasra 798 | [`outputs/kg_parcel_798.png`](outputs/kg_parcel_798.png) · Mermaid source [`outputs/kg_parcel_798.mmd`](outputs/kg_parcel_798.mmd) |
| Ontology + KG design and rationale | [`ontology/ontology.md`](ontology/ontology.md) · [`ontology/heuro_land_ontology.ttl`](ontology/heuro_land_ontology.ttl) |
| Full knowledge graph exports | [`ontology/heuro_kg.ttl`](ontology/heuro_kg.ttl) · [`ontology/heuro_kg.jsonld`](ontology/heuro_kg.jsonld) · [`ontology/kg_nodes.csv`](ontology/kg_nodes.csv) · [`ontology/kg_edges.csv`](ontology/kg_edges.csv) |
| Database schema (PostgreSQL + PostGIS) | [`sql/schema.sql`](sql/schema.sql) |
| The six question queries | [`sql/queries/`](sql/queries) (`q1_owner.sql` … `q6_relationship_graph.sql`) |
| Cleaned / normalized tables | [`data/processed/`](data/processed) (CSV + `infrastructure.geojson`) |
| Untouched raw downloads + access metadata | [`data/raw/`](data/raw) (each source has a `*.meta.json` with URL, UTC access time, byte count, SHA-256) |
| Normalization audit trail & gaps | [`data/processed/provenance.csv`](data/processed/provenance.csv) (117 rows) · [`data/processed/data_gaps.csv`](data/processed/data_gaps.csv) (7 gaps) |
| Original assignment brief | [`docs/Heuro Data Normalization & Knowledge Graph Challenge.pdf`](docs) |

**Answer status at a glance** (full, query-backed answers are in `outputs/answers.md`):

- **Q1 (owner)** and **Q2 (recorded parcel area)** — data not retrievable from UP Bhulekh (HTTP 503); answered as
  *unknown* with the gap evidence, and the canonical area unit is documented as **hectare (ha)** with an audited
  conversion table. The village Census area (489.94 ha) is shown only as village-level context, never substituted for the parcel.
- **Q3 (village/tehsil/district codes)**, **Q4 (nearby infrastructure + approximate distance)**, **Q5 (NASA climate / EO)**
  and **Q6 (relationship graph)** are populated from real retrieved data, with estimates/proxies labelled as such
  (village-centroid anchor, straight-line geodesic distances, region-representative NASA POWER point, GIBS reference rasters).

---

## Repository layout

```
heuro/
├── README.md
├── requirements.txt
├── docker-compose.yml          # reproducible PostGIS service (port 5433, db heuro)
├── .env.example                # connection settings template (copy to .env)
├── data/
│   ├── raw/                    # untouched responses + metadata sidecars (URL, UTC time, SHA-256)
│   │   ├── nasa_power/         #   POWER daily JSON (primary Oct 2026 + 396-day context)
│   │   ├── osm/                #   OSM API v0.6 /map extract for bbox 77.66,29.08,77.78,29.20
│   │   ├── gibs/               #   WMTS capabilities + true-colour & NDVI-8day tiles + scenes.json
│   │   └── portal_access/      #   HTTP probe evidence for Bhulekh, GeoDashboard, BhuNaksha, AppEEARS
│   └── processed/              # normalized CSVs, GeoJSON, provenance.csv, data_gaps.csv, summary
├── scripts/
│   ├── common.py               # paths, constants, HTTP helper (records failures), DB connection
│   ├── normalize_rules.py      # pure, unit-tested normalization rules
│   ├── 01_fetch_nasa_power.py  # fetch NASA POWER daily data
│   ├── 02_fetch_osm.py         # fetch OSM extract via official API (Overpass fallback documented)
│   ├── 03_fetch_gibs.py        # fetch NASA GIBS WMTS capabilities + tiles
│   ├── 04_probe_portals.py     # attempt government portals / AppEEARS, save HTTP evidence
│   ├── 05_normalize.py         # raw -> canonical processed tables + provenance + gaps
│   ├── 06_load_db.py           # apply schema.sql, load CSVs, compute PostGIS distances, build KG
│   ├── 07_export_graph.py      # KG CSV/Turtle/JSON-LD exports + parcel-centred PNG
│   ├── 08_answer_questions.py  # execute q1..q6.sql -> outputs/answers.md & answers.json
│   ├── run_pipeline.ps1 / .sh  # run everything end-to-end
├── sql/
│   ├── schema.sql              # heuro schema: 17 tables, 2 views, GIST + btree indexes
│   └── queries/q1…q6*.sql      # one query file per question (all start with SET search_path TO heuro, public)
├── ontology/
│   ├── heuro_land_ontology.ttl # OWL 2 ontology (19 classes, 8 object props, 77 datatype props)
│   ├── heuro_kg.ttl / .jsonld  # full instance graph (470 nodes / 469 edges, 7,507 triples)
│   ├── kg_nodes.csv / kg_edges.csv
│   └── ontology.md             # diagram, class/property tables, design rationale, validation
├── outputs/
│   ├── answers.md / .json      # the six answers (generated)
│   ├── kg_parcel_798.png / .mmd# parcel-centred KG visual + Mermaid
│   ├── load_summary.json       # DB load counts + verification checks
│   └── kg_export_summary.json  # export counts / figure selection
├── tests/
│   └── test_normalize_rules.py # 19 stdlib unittest cases for the cleaning rules
└── docs/                       # original challenge PDF
```

---

## Reproducing everything

### Prerequisites

- Python **3.11+** (built with 3.14.9) and the packages in `requirements.txt`
- PostgreSQL **14+** with **PostGIS 3.x** — either Docker (Option A) or an existing server (Option B)
- Internet access for steps 01–04 (steps 05–08 are fully offline once `data/raw` exists)

```bash
# from the repository root
python -m venv .venv
# Windows: .venv\Scripts\activate      Linux/macOS: source .venv/bin/activate
uv pip install -r requirements.txt     # or: pip install -r requirements.txt
```

### Option A — Docker Compose (recommended)

```bash
docker compose up -d          # PostGIS image, db "heuro", user postgres, password heuro, host port 5433
cp .env.example .env          # values already match docker-compose.yml (PGPASSWORD=heuro)
```

### Option B — existing PostgreSQL + PostGIS

Create an empty database (the schema script creates the `heuro` schema and runs `CREATE EXTENSION IF NOT EXISTS postgis`):

```bash
createdb -h localhost -p 5433 -U postgres heuro
```

Copy `.env.example` to `.env` and set `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` (or export the same
variables). `scripts/common.py` defaults to `localhost:5433`, database `heuro`, user `postgres`, empty password.

> **What this submission was actually built with:** Docker was not running on the build machine and the installed
> `postgresql-x64-18` Windows service required administrator rights, so a local PostgreSQL 18 cluster was initialised in
> a temporary directory on port `5433` (trust auth, empty password) and the official PostGIS 3.7.0 Windows bundle was
> registered through `extension_control_path` / `dynamic_library_path`. That server setup is machine-specific and
> deliberately not part of the repo — `docker-compose.yml` + `sql/schema.sql` are the portable reproduction path, and
> `scripts/06_load_db.py` worked against PostgreSQL 18.0 + PostGIS 3.7.0.

### Run the pipeline

```powershell
# PowerShell
.\scripts\run_pipeline.ps1
```

```bash
# bash
bash scripts/run_pipeline.sh
```

or step by step:

```bash
python scripts/01_fetch_nasa_power.py   # -> data/raw/nasa_power/*
python scripts/02_fetch_osm.py          # -> data/raw/osm/*
python scripts/03_fetch_gibs.py         # -> data/raw/gibs/*
python scripts/04_probe_portals.py      # -> data/raw/portal_access/*
python scripts/05_normalize.py          # -> data/processed/*
python scripts/06_load_db.py            # -> PostGIS heuro schema + kg_node/kg_edge
python scripts/07_export_graph.py       # -> ontology/heuro_kg.* + outputs/kg_parcel_798.png
python scripts/08_answer_questions.py   # -> outputs/answers.md + answers.json
python -m unittest discover -s tests -v # 19 rule tests
```

`06_load_db.py` is idempotent: it re-applies `sql/schema.sql` (drops/recreates schema `heuro`), reloads every CSV,
computes `parcel_infrastructure.distance_m` in PostGIS and rebuilds the graph. Steps 07 and 08 only read the database.

To verify manually with `psql`:

```bash
psql -h localhost -p 5433 -U postgres -d heuro -f sql/queries/q3_admin.sql
```

---

## Data sources and exact access log (2026-12-17, UTC date)

| Source | What was requested | Outcome | Raw evidence |
| --- | --- | --- | --- |
| **NASA POWER** daily point API (`power.larc.nasa.gov/api/temporal/daily/point`) | `T2M,PRECTOTCORR,ALLSKY_SFC_SW_DWN`, community `AG`, lat `29.137756`, lon `77.716220`, windows `20261001–20261031` (31 days) and `20251001–20261031` (396 days) | **200 OK**; both windows complete, 0 fill/missing values. Returns solar irradiance in **MJ/m²/day**, unit-converted to kWh/m²/day for the canonical column. | `data/raw/nasa_power/*.json` + `.meta.json` (SHA-256, header of POWER v2.10.5, sources MERRA2/FLASHFLUX) |
| **OpenStreetMap API v0.6** `GET /api/0.6/map?bbox=77.66,29.08,77.78,29.20` | Full map extract around the centroid (~13 × 13 km), used as the single OSM source | **200 OK**; 4,301,878 bytes, 18,322 nodes, 883 ways, 26 relations | `data/raw/osm/osm_map_77.66_29.08_77.78_29.20.xml` + `osm_fetch.meta.json`. Public Overpass instances were unreliable at build time (`overpass-api.de` timeout, `kumi.systems` internal error, `maps.mail.ru` answered small queries but timed out on the full query); `02_fetch_osm.py` keeps an Overpass query as documented fallback. |
| **NASA GIBS WMTS** (`gibs.earthdata.nasa.gov/wmts/epsg4326/best`) | Capabilities XML; `MODIS_Terra_CorrectedReflectance_TrueColor` 2026-10-15 (JPG); `MODIS_Terra_NDVI_8Day` 2026-10-16 (PNG); TMS `250m`, zoom 8, tile row 54 col 229 | **200 OK**; 5,949,614-byte capabilities; tiles 26,274 B and 158,588 B | `data/raw/gibs/*`, `scenes.json`, `WMTSCapabilities.xml.gz` (gzipped raw) |
| **UP Bhulekh Khatauni** (`https://upbhulekh.gov.in/`) | Portal home page (owner, khata, khasra, recorded area) | **HTTP 503 Service Unavailable** (189-byte HTML error page, "Error code: 95") | `data/raw/portal_access/up_bhulekh_home.json` |
| **UP GeoDashboard** (`/GeoDashboard/`, `/GeoDashboard/public_report?distCode=138&tehsilCode=00732`) | Official code / digitization status check | **HTTP 503** (same edge error page) | `up_bhulekh_geodashboard_home.json`, `up_bhulekh_geodashboard_report.json` |
| **UP BhuNaksha** (`https://upbhunaksha.gov.in/`) | Portal home; plot API `POST /bhunakshaserver/v1/khasramap/plot?bhucode=118661&id=798` (also `800`, `1361`) | Home **200 OK** (Angular app, 61,851 B); plot API **HTTP 401** for all three khasras (body `{"error": "Missing or invalid Authorization header"}`, 52 B) — requires an authenticated session; no login/captcha was bypassed | `up_bhunaksha_home.json`, `up_bhunaksha_plot_798/800/1361.json` |
| **NASA AppEEARS** (`https://appeears.earthdatacloud.nasa.gov/api/`) | API root probe for MODIS/Landsat land-cover, NDVI, elevation extraction | **HTTP 200 but HTML API documentation, not data** — requires an Earthdata Login token; not used | `nasa_appeears_api.json`. GIBS reference tiles are recorded instead as `SatelliteScene` entities; no numeric EO metrics fabricated. |
| **Brief PDF** | Pre-verified study-area constants (codes, names, centroid, Census area, candidate khasras, highway alias rule) | Used for verified constants and marked as source in `provenance.csv` | `docs/Heuro Data Normalization & Knowledge Graph Challenge.pdf` |

> **Portal status note:** The HTTP 503/401 outcomes above are the acquisition-time evidence archived on 2026-12-17 (12:55 UTC). A later live recheck on 2026-12-17 returned **HTTP 200** for the Bhulekh home page and GeoDashboard report page (GeoDashboard still displayed "Dashboard Unavailable"), while the BhuNaksha plot API still returned **HTTP 401**. The archived evidence is retained unchanged.

Attribution: OpenStreetMap data © OpenStreetMap contributors, available under the Open Database License (ODbL 1.0).
NASA POWER and NASA GIBS are public NASA services (acknowledge NASA POWER / GIBS per their usage policies).
The brief PDF belongs to Heuro and is included only because it was provided with the assignment.

---

## Data model (PostgreSQL 18 + PostGIS 3.7)

`schema.sql` creates schema `heuro` with **one table per entity** (not a flat table), text codes with leading zeros,
explicit status columns for unknown geometry/area/khata, PostGIS `geometry` columns in EPSG:4326 with GIST indexes, and
JSONB only for open-ended tag/attribute bags.

| group | tables | key points |
| --- | --- | --- |
| Reference | `area_unit_conversion` | `hectare` 1.0, `sq_m` 0.0001, `bigha` 0.252928 (UP kaccha bigha), `biswa` 0.0126464; every conversion is auditable. |
| Admin hierarchy | `state` → `district` → `tehsil` → `village` | codes as text (`09`, `138`, `00732`, `118661`); village has verified centroid `geometry(Point,4326)` and Census area; `boundary geometry(MultiPolygon,4326)` is **NULL** with `boundary_status='unavailable_in_osm'`. |
| Parcel & ownership | `parcel`, `owner`, `parcel_owner` | `parcel.anchor geometry(Point,4326)` = village centroid with `geometry_status='approximate_centroid_anchor'`; `geometry` (polygon) is NULL; `area_value/area_unit/area_ha` NULL with `area_status='unavailable'`; `khata_no` NULL. `owner` and `parcel_owner` exist with 0 rows (foreign keys, unique constraints ready). |
| Infrastructure | `infrastructure`, `infrastructure_feature`, `parcel_infrastructure` | `infrastructure` = 424 deduplicated assets with generic `geometry(Geometry,4326)` (Point/LineString/MultiLineString/Polygon/MultiPolygon) + `attributes jsonb`; `infrastructure_feature` = 544 raw OSM source features (FK to asset, `tags jsonb`, unique `(osm_type,osm_id)`); `parcel_infrastructure` materialises `distance_m` via `ST_Distance(parcel.anchor::geography, infrastructure.geometry::geography)`. |
| Climate | `climate_observation` | 427 daily rows (31 `primary_month` + 396 `context_13m`) with `location geometry(Point,4326)`, `temp_c`, `precip_mm`, `solar_mj_m2_day` (as delivered), `solar_kwh_m2` (canonical), `raw_fill_value` (`-999.0`) and `had_missing`; view `v_climate_series_summary` and `v_climate_monthly`. |
| Earth observation | `satellite_scene` | 2 GIBS tiles with layer, product, date, TMS/zoom/row/col, `bbox geometry(Polygon,4326)`, local image path, URL, SHA-256, notes. |
| Provenance & gaps | `provenance`, `data_gap` | 117 provenance rows (entity type/id, field, source, URL, access date, original → normalized, rule); 7 gap rows with dataset, entity, field, attempted URL, HTTP status, observed, impact, resolution, related entity type/id. |
| Knowledge graph | `kg_node`, `kg_edge` | 470 nodes, 469 edges; node_type = ontology class local name; edge properties in JSONB; indexes on subject/object/predicate; rebuilt deterministically by step 06. |

Load verification (`outputs/load_summary.json`): 0 orphan features, 0 assets without a distance, KG counts consistent with
relational rows. PostGIS geodesic distances differ from the normalization-time haversine sanity check by at most 23.3 m
(mean 7.4 m) because haversine uses a spherical Earth while PostGIS `geography` uses the WGS84 spheroid — the PostGIS value
is authoritative and is what Q4/Q6 use.

---

## Normalization rules (raw → processed)

Rules are implemented in `scripts/normalize_rules.py` (pure functions, 19 unit tests in `tests/test_normalize_rules.py`)
and `scripts/05_normalize.py`; changed values are logged row-by-row in `data/processed/provenance.csv`.

| Area | Rule | Example / result |
| --- | --- | --- |
| Raw immutability | `01–04` write raw bytes untouched with a sidecar (request URL, params, UTC timestamp, HTTP status, SHA-256). `05` only reads raw; `06` only reads processed. | raw JSON/XML/JPG/PNG are never edited |
| Text / whitespace | Unicode **NFC**, NBSP → space, collapse internal whitespace, trim; empty → `NULL` | `"  Mataur\u00a0 village "` → `"Mataur village"` |
| Devanagari vs Latin | Verified Latin name `Mataur` is canonical; Devanagari name retained in `village_name_hi` (`मटौर`); OSM `name:hi` kept as alternate name/`name_hi`; Devanagari digits `०–९` transliterated to ASCII digits when parsing numbers/khasras; no automatic transliteration of names | `village_name='Mataur'`, `village_name_hi='मटौर'`; Daurala alt: `दौराला; DRLA` |
| Identifiers | Codes stored as **text** with leading zeros preserved; non-road refs are identifiers (trim + upper-case only) | state `09`, district `138`, tehsil `00732`, village `118661`, station ref `DRLA` |
| Khasra numbers | Remove whitespace around `/`, Devanagari digits → ASCII, strip leading zeros per segment | `" 798 / 1 "` → `"798/1"`; `"00798/0002"` → `"798/2"` |
| Area units | Parse numeric value, canonicalise unit name; **canonical unit = hectare (ha)** via `area_unit_conversion`: ha ×1, sq_m ×0.0001, bigha ×0.252928, biswa ×0.0126464; unrecognised units yield `NULL` hectares + rule note. Parcel area is `NULL` because the source is unavailable; village Census area (489.94 ha) is kept in `village.census_area_ha` and never substituted. | `"0.45 हेक्टेयर"` → `0.45 ha`; `"4500 वर्ग मीटर"` → `0.45 ha`; `2 बीघा` → `0.505856 ha` |
| Highway aliases | New/old National Highway designations unified: **NH-58 = NH-334 → canonical `NH-334`, alias `NH-58`**; all ways sharing a canonical ref are merged into one asset; other refs normalised `NH 24`→`NH-24`, `SH 57`→`SH-57`, `MDR101W`→`MDR-101W`; unrecognised schemes only whitespace/case-normalised | 7 OSM ways → one asset `INF_ROAD_NH_334` (`ref='NH334'`, `canonical_ref='NH-334'`, `alias_ref='NH-58'`, alt `NH-58`) |
| OSM parsing & dedup | Parse OSM API XML (nodes/ways/relations with full tag retention). Classify: `highway` → road; `railway=station/halt` → railway station; other `railway` → railway line; `waterway` → water body; `power=substation` → power substation; `power=line` with voltage → power line; incidental tags (`platform`, `level_crossing`, `switch`, `buffer_stop`, …) skipped. Keep features whose minimum vertex distance to the centroid is ≤ 6 km. Deduplicate by `(osm_type, osm_id)` at feature level and **group features into one asset** by canonical ref, name, or class (e.g. all unnamed ditches → `INF_WATER_UNNAMED_DITCH`, 14 features; all unnamed 400 kV lines → `INF_POWERLINE_400_KV`, 18 features). Multi-valued tag attributes are joined with `;` in `attributes`; geometries merged to Multi* WKT/GeoJSON. | 544 candidate features → 424 assets: 415 road features → 403 assets (400 unnamed + 3 named/referenced); 129 non-road features (53 power_line, 4 power_substation, 37 railway_line, 3 railway_station, 32 water_body) → 21 assets (5 power_line, 3 power_substation, 5 railway_line, 3 railway_station, 5 water_body) |
| Dates & time | POWER `YYYYMMDD` → ISO `YYYY-MM-DD`; GIBS date kept ISO; access dates stored as UTC date (`YYYY-MM-DD`), access instants in raw meta as `YYYY-MM-DDTHH:MM:SSZ` | `20261001` → `2026-10-01` |
| NASA POWER sentinels | Fill value `-999.0` (and any value ≤ −900) → SQL `NULL`, flagged `had_missing = true`; `raw_fill_value` kept per row to document the sentinel | 0 cells were missing in both windows (documented, still tested: `power_clean(-999.0) is None`) |
| Solar units | NASA POWER returns `ALLSKY_SFC_SW_DWN` in **MJ/m²/day**; store as delivered and convert to canonical **kWh/m²/day** by dividing by **3.6** (1 kWh = 3.6 MJ) | `15.8 MJ/m²/day` → `4.3889 kWh/m²/day` |
| Window naming | `primary_month` = brief's window 2026-10-01..2026-10-31 (31 days); `context_13m` = 2025-10-01..2026-10-31 (396 days, 13 calendar months incl. two Octobers — not a calendar year) | results labelled accordingly in Q5 |
| Distances | Primary: PostGIS `ST_Distance(anchor::geography, geometry::geography)` in metres → `parcel_infrastructure.distance_m`; straight-line to nearest geometry point. Normalization-time haversine is kept only as `min_dist_to_centroid_m` sanity check. | substation `65.9 m`, NH-334 `245.0 m` |
| Geometry status | No boundary or cadastral polygon is invented; when unavailable the geometry column is `NULL` and a status field plus a DataGap explains why | `village.boundary_status='unavailable_in_osm'`, `parcel.geometry_status='approximate_centroid_anchor'` |
| Duplicates | OSM: unique `(osm_type, osm_id)` on features; assets grouped as above. Climate: `UNIQUE(series, observation_date)`. KG: `UNIQUE(subject_id, predicate, object_id)`. | enforced by schema constraints |

---

## Provenance and data gaps

- `data/processed/provenance.csv` / `heuro.provenance` — 117 rows with `entity_type`, `entity_id`, `field`, `source`,
  `source_url`, `access_date`, `original_value`, `normalized_value`, `rule`. Covers brief-derived constants, parcel anchor,
  climate unit conversions, GIBS tiles, and every OSM ref/name change.
- `data/processed/data_gaps.csv` / `heuro.data_gap` — 7 gaps, also materialised as `DataGap` nodes in the KG:

| gap | dataset | what is missing | evidence | mitigation |
| --- | --- | --- | --- | --- |
| `GAP_001` | UP Bhulekh Khatauni | owner(s), khata_no, parcel recorded area, khasra record | HTTP 503 on `https://upbhulekh.gov.in/` | `owner`/`parcel_owner` empty, parcel area NULL, gap linked to parcel |
| `GAP_002` | UP GeoDashboard | digitization status / independent code confirmation | HTTP 503 | brief's pre-verified codes used and labelled `verified_brief` |
| `GAP_003` | UP BhuNaksha | cadastral polygon + adjoining khasras for 798 (selected parcel) | HTTP 401 on plot API | centroid anchor only; no polygon invented |
| `GAP_004` | UP BhuNaksha | cadastral polygon for candidate 800 (not selected) | HTTP 401 | linked to village |
| `GAP_005` | UP BhuNaksha | cadastral polygon for candidate 1361 (not selected) | HTTP 401 | linked to village |
| `GAP_006` | NASA AppEEARS | numeric land-cover/NDVI/elevation extraction | API root HTTP 200 returns HTML docs; Earthdata Login required | GIBS reference tiles saved; no numeric EO values fabricated |
| `GAP_007` | OpenStreetMap | village boundary polygon | HTTP 200 but bbox extract contains no boundary relation/way for Mataur; only feature named "Mataur" is the 765 kV substation (way 105373531) | village kept with centroid + Census area; boundary NULL |

The bbox probe `data/raw/osm/osm_fetch.meta.json` and `portal_access/probe_results.json` keep the machine-readable
evidence for every request.

---

## Ontology and knowledge graph

Full details: [`ontology/ontology.md`](ontology/ontology.md).

- **Ontology** (`ontology/heuro_land_ontology.ttl`): 19 classes (`AdministrativeUnit` → `State`/`District`/`Tehsil`/`Village`,
  `Parcel`, `Owner`, `Infrastructure` → `Road`/`RailwayStation`/`RailwayLine`/`WaterBody`/`PowerSubstation`/`PowerLine`,
  `ClimateObservation`, `ClimateSummary`, `SatelliteScene`, `DataGap`, `ProvenanceRecord`), 8 object properties
  (`partOf` transitive, `locatedIn`, `nearInfrastructure`, `hasClimateObservation`, `hasClimateSummary`,
  `hasSatelliteScene`, `hasDataGap`, and `hasOwner` declared but **not asserted**), 77 datatype properties with domains/ranges/comments.
- **Knowledge graph**: materialised in PostgreSQL as `kg_node` (470) / `kg_edge` (469) from the relational tables, then
  exported to RDF. Counts: 403 Road, 21 other infrastructure (RailwayStation 3, RailwayLine 5, WaterBody 5,
  PowerSubstation 3, PowerLine 5), 5 admin units, 1 Parcel, 31 ClimateObservation, 1 ClimateSummary, 2 SatelliteScene,
  7 DataGap. Edges: 1 `locatedIn`, 3 `partOf`, 424 `nearInfrastructure`, 31 `hasClimateObservation`, 1 `hasClimateSummary`,
  2 `hasSatelliteScene`, 7 `hasDataGap`; 0 `hasOwner`.
- **Why Postgres graph tables (not Neo4j / a triple store)?** One PostGIS database is the single source of truth and
  transactional load; `kg_node`/`kg_edge` are derived and rebuilt on every load. The RDF/OWL exports make the same facts
  portable to any triple store without adding a service dependency. NetworkX + Matplotlib renders the visual.
- **Edge properties**: RDF cannot attach properties to triples, so every edge with properties (`distanceM`, `series`,
  `observationDate`, `dataset`) is asserted directly **and** reified as an `rdf:Statement` (`edge:E_xxxxx`); the JSON-LD
  export uses the same pattern. Property-less edges (`partOf`, `locatedIn`) are plain triples.
- **Node-selection rule**: all real entities are in the KG (all 424 infrastructure assets, all 7 gaps); the 396-day context
  climate series is aggregated in `v_climate_series_summary` and linked as one `ClimateSummary` node while every daily
  value remains in `climate_observation`. The PNG and Mermaid diagram show a readable subset (hierarchy, the 14
  notable / non-road assets within 2 km of the anchor in the PNG and the 10 nearest in the Mermaid diagram, 2 scenes,
  climate summary, all 7 gaps); the caption states exactly what is not drawn.
- **Validation**: `rdflib 7.6.0` parsed all three RDF files — ontology 385 triples, `heuro_kg.ttl` 7,507 triples,
  `heuro_kg.jsonld` 7,507 triples (the same RDF graph; JSON-LD preserves the `@en`/`@hi` language tags and
  `xsd:decimal`/`xsd:date` literal typing present in Turtle). Every `ont:` type/predicate used by instances is declared in the
  ontology; only `rdf:Statement` is a built-in.

---

## Assumptions, limitations and honest caveats

1. **Primary parcel choice**: khasra `798` was selected from the brief's pre-verified candidates `798`, `800`, `1361`
   (798 is the first listed and the example khasra in the brief). The other two are not modelled as parcels; their
   BhuNaksha API failures are recorded as `GAP_004` / `GAP_005`.
2. **Location is approximate**: the cadastral polygon for 798 could not be retrieved (BhuNaksha 401), so the parcel's
   anchor is the verified village centroid. All parcel-to-infrastructure distances are straight-line geodesic metres from
   that centroid anchor to the nearest asset geometry — *approximate*, not survey distances, not road distances. The
   centroid lies ~66 m from the OSM polygon of the 765 kV Mataur substation (`ST_Contains` is false), which does **not**
   mean khasra 798 is near or inside the substation — it is simply the closest asset to the village centre used as anchor.
3. **Owner / khata / recorded area unknown**: UP Bhulekh returned HTTP 503 from this network on the access date. No owner,
   khata number or parcel area is fabricated; `hasOwner` is declared in the ontology but has zero assertions. If the brief's
   deadline is tight, Q1/Q2 are answered as "not retrievable" with evidence rather than guessed.
4. **Village boundary unknown**: OSM has no boundary for Mataur and portals were unreachable; the village is stored with
   its verified centroid and Census area only. The 6 km filter around the centroid is therefore a study buffer, not a
   village-boundary clip.
5. **OSM completeness**: OSM is crowd-sourced; unnamed/residential ways, stations and voltages reflect tags present on
   2026-12-17. Grouping unnamed features by class (e.g. all unnamed ditches into one asset) is a deliberate
   normalization choice for deduplication; feature-level rows are preserved in `infrastructure_feature` so an alternative
   grouping can be derived without re-downloading.
6. **NASA POWER** is a region-representative gridded product returned at the nearest grid point to the requested
   coordinates (the JSON geometry reports `[77.716, 29.138, 224.14]`), not an on-farm sensor. It is used as the brief
   specifies. The 396-day window contains two Octobers; its total is not an annual rainfall statistic and is labelled as a
   396-day context total.
7. **NASA GIBS imagery** is rendered visual reference (true colour JPG, colour-mapped NDVI 8-day PNG) at zoom 8
   (tile bbox `77.625–78.75 E, 28.125–29.25 N`, ~1.125° × 1.125°). Pixel values are not calibrated geophysical
   measurements; no numeric NDVI/land-cover/elevation is reported because AppEEARS requires Earthdata Login.
8. **Unit conversions**: the bigha factor (`0.252928 ha`, i.e. 2,529.28 m²) is the UP kaccha-bigha convention; local
   bigha sizes vary by district and are applied only when a source explicitly states bigha (no source record did; the rule
   is unit-tested). All conversion factors live in `area_unit_conversion`.
9. **Station code alias**: `DRLA` for Daurala station comes from the station's OSM `ref` tag (the script also records the
   brief-based alias map used during normalization; provenance logs only aliases actually attached).
10. **No fabricated placeholders**: every `NULL` is paired with a status column and a gap where relevant; no owner name,
    area number, polygon, NDVI value or climate measurement was invented.

---

## AI-use disclosure

In line with the brief ("AI tools are allowed during the learning process; meaningful use must be disclosed"):

- **Tool used**: an AI coding assistant (OpenCode agent, model *DeepSeek V4.1 Flash 1214 Free*) was used interactively to:
  explore candidate public endpoints and diagnose failures (e.g. finding the OSM API as a working alternative when
  Overpass instances failed, identifying Bhulekh HTTP 503 / BhuNaksha HTTP 401 / AppEEARS login requirement, discovering
  that NASA POWER returns solar irradiance in MJ/m²/day and that GIBS needs a valid layer time value);
  draft and debug the Python pipeline, SQL schema, SQL queries, ontology TTL, export scripts and this documentation;
  and review the generated outputs for inconsistencies.
- **What the AI did not do**: it did not invent or "fill in" missing data. All values in `data/raw` are verbatim
  responses from the named public sources; every number in `data/processed`, the database and `outputs/answers.md` is
  produced by the scripts from those responses. Where a source was unavailable, the gap was recorded as evidence.
- **Human oversight**: the user (candidate) directs the work, reviewed the assignment requirements, and remains
  responsible for verifying the final submission, any portal access performed with their own credentials/browser, and the
  truthfulness of the disclosure and answers. The AI could not and did not bypass logins, captchas or admin restrictions.
- **Reproducibility**: anyone can re-run steps 01–08 to regenerate every processed file, DB row, graph export and answer
  without the AI; the pipeline and tests are deterministic given the archived raw files (only the generation timestamps in
  `outputs/answers.md` / `outputs/answers.json` vary).

---

## Closing the remaining gaps (if data becomes available)

1. Obtain khasra 798's Khatauni record from UP Bhulekh (owner(s), khata number, recorded area with unit) and/or an
   authenticated BhuNaksha extract (parcel polygon, adjoining khasras).
2. Add the values to the normalized CSVs (`owners.csv`, `parcel_owners.csv`, `parcels.csv`, `villages.csv`) and log the
   source in `provenance.csv`; `06_load_db.py` will compute real parcel-to-asset distances from a polygon anchor and rebuild
   the KG (`hasOwner` edges, `area_ha` filled, geometry status `cadastral_polygon`).
3. For numeric EO metrics, use NASA AppEEARS with an Earthdata Login token, download the point/area sample for Mataur, and
   add a `landsat_ndvi` / land-cover table; the existing `DataGap GAP_006` then flips to resolved in the next load.

*No credentials, tokens, `.env` files or machine-specific PostgreSQL data directories are committed to this repository.*
