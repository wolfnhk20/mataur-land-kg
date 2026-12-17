-- =====================================================================================
-- Heuro - Data Normalization & Knowledge Graph Challenge
-- Study area: Mataur village (118661), Sardhana tehsil (00732), Meerut district (138),
--             Uttar Pradesh (09). Primary parcel: khasra 798.
--
-- Target: PostgreSQL 18 (works on PostgreSQL 14+ with PostGIS 3.x).
-- Run with:  psql -v ON_ERROR_STOP=1 -f sql/schema.sql
-- (scripts/06_load_db.py executes this file and then loads data/processed/*.csv)
--
-- Design: third-normal-form relational core, one table per entity type (not a flat
-- table), PostGIS geometry columns in EPSG:4326, JSONB only for open-ended tag /
-- attribute bags, and a materialised property-graph layer (kg_node / kg_edge) built
-- from the relational tables. Drops and recreates the `heuro` schema.
-- =====================================================================================

BEGIN;

CREATE EXTENSION IF NOT EXISTS postgis;

DROP SCHEMA IF EXISTS heuro CASCADE;
CREATE SCHEMA heuro;
SET search_path TO heuro, public;

-- -------------------------------------------------------------------------------------
-- Reference: area unit conversion table (drives the documented area normalization rule)
-- -------------------------------------------------------------------------------------
CREATE TABLE heuro.area_unit_conversion (
    unit_code         text PRIMARY KEY,
    symbol            text NOT NULL,
    factor_to_hectare numeric(14, 8) NOT NULL CHECK (factor_to_hectare > 0),
    aliases           text NOT NULL,
    note              text NOT NULL
);
COMMENT ON TABLE heuro.area_unit_conversion IS 'Auditable conversion factors; canonical area unit is hectare (ha).';

-- -------------------------------------------------------------------------------------
-- Administrative hierarchy
-- -------------------------------------------------------------------------------------
CREATE TABLE heuro.state (
    state_code text PRIMARY KEY CHECK (state_code ~ '^[0-9]{2}$'),
    state_name text NOT NULL
);

CREATE TABLE heuro.district (
    district_code text PRIMARY KEY,
    district_name text NOT NULL,
    state_code    text NOT NULL REFERENCES heuro.state (state_code)
);

CREATE TABLE heuro.tehsil (
    tehsil_code   text PRIMARY KEY CHECK (tehsil_code ~ '^[0-9]{5}$'),
    tehsil_name   text NOT NULL,
    district_code text NOT NULL REFERENCES heuro.district (district_code)
);

CREATE TABLE heuro.village (
    village_code    text PRIMARY KEY,
    village_name    text NOT NULL UNIQUE,
    village_name_hi text,
    tehsil_code     text NOT NULL REFERENCES heuro.tehsil (tehsil_code),
    district_code   text NOT NULL REFERENCES heuro.district (district_code),
    state_code      text NOT NULL REFERENCES heuro.state (state_code),
    block_name      text,
    centroid        geometry(Point, 4326) NOT NULL,
    centroid_lat    numeric(9, 6) NOT NULL,
    centroid_lon    numeric(10, 6) NOT NULL,
    census_area_ha  numeric(10, 2),
    boundary        geometry(MultiPolygon, 4326),      -- NULL: not present in OSM / portals unreachable
    boundary_status text NOT NULL,
    name_status     text NOT NULL,
    geometry_status text NOT NULL
);
CREATE INDEX village_centroid_gix ON heuro.village USING gist (centroid);

-- -------------------------------------------------------------------------------------
-- Parcel, Owner, ownership link
-- -------------------------------------------------------------------------------------
CREATE TABLE heuro.parcel (
    parcel_id        text PRIMARY KEY,
    khasra_no        text NOT NULL,
    khasra_no_original text NOT NULL,
    khata_no         text,                                -- NULL: Bhulekh unreachable (HTTP 503)
    khata_status     text NOT NULL,
    village_code     text NOT NULL REFERENCES heuro.village (village_code),
    area_value       numeric(14, 4),                      -- NULL: recorded area not retrievable
    area_unit        text REFERENCES heuro.area_unit_conversion (unit_code),
    area_ha          numeric(14, 6),                      -- always expressed in canonical hectares
    area_status      text NOT NULL,
    anchor           geometry(Point, 4326) NOT NULL,      -- verified village centroid (approximate anchor)
    anchor_lat       numeric(9, 6) NOT NULL,
    anchor_lon       numeric(10, 6) NOT NULL,
    geometry         geometry(MultiPolygon, 4326),        -- NULL: cadastral polygon not retrievable / not fabricated
    geometry_status  text NOT NULL,
    data_status      text NOT NULL,
    source_name      text NOT NULL,
    source_url       text NOT NULL,
    UNIQUE (village_code, khasra_no)
);
CREATE INDEX parcel_anchor_gix ON heuro.parcel USING gist (anchor);

CREATE TABLE heuro.owner (
    owner_id         text PRIMARY KEY,
    owner_name       text NOT NULL,
    owner_name_hi    text,
    owner_name_script text,
    owner_type       text,
    source_name      text,
    source_url       text,
    retrieval_status text NOT NULL
);

CREATE TABLE heuro.parcel_owner (
    parcel_id text NOT NULL REFERENCES heuro.parcel (parcel_id) ON DELETE CASCADE,
    owner_id  text NOT NULL REFERENCES heuro.owner (owner_id) ON DELETE CASCADE,
    share     numeric(6, 4) CHECK (share IS NULL OR (share > 0 AND share <= 1)),
    role      text,
    PRIMARY KEY (parcel_id, owner_id)
);

-- -------------------------------------------------------------------------------------
-- Infrastructure (one row per deduplicated asset) + source OSM features + proximity
-- -------------------------------------------------------------------------------------
CREATE TABLE heuro.infrastructure (
    asset_id                text PRIMARY KEY,
    asset_type              text NOT NULL CHECK (asset_type IN
                              ('road', 'railway_station', 'railway_line', 'water_body', 'power_substation', 'power_line')),
    asset_class             text,
    canonical_name          text NOT NULL,
    name                    text,
    name_hi                 text,
    alt_name                text,
    ref                     text,
    canonical_ref           text,
    alias_ref               text,
    n_source_features       integer NOT NULL CHECK (n_source_features > 0),
    source_feature_ids      text NOT NULL,
    min_dist_to_centroid_m  integer NOT NULL,            -- haversine at normalization time (sanity check vs PostGIS)
    attributes              jsonb NOT NULL DEFAULT '{}'::jsonb,
    geometry                geometry(Geometry, 4326) NOT NULL,
    geometry_type           text NOT NULL,
    distance_m              double precision,            -- geodesic distance from parcel anchor, filled by load step
    distance_source         text
);
CREATE INDEX infrastructure_geometry_gix ON heuro.infrastructure USING gist (geometry);
CREATE INDEX infrastructure_type_ix ON heuro.infrastructure (asset_type);

CREATE TABLE heuro.infrastructure_feature (
    feature_id          text PRIMARY KEY,                -- OSM_NODE_123 / OSM_WAY_456
    asset_id            text NOT NULL REFERENCES heuro.infrastructure (asset_id) ON DELETE CASCADE,
    osm_type            text NOT NULL CHECK (osm_type IN ('node', 'way', 'relation')),
    osm_id              bigint NOT NULL,
    asset_type          text NOT NULL,
    asset_class         text,
    name                text,
    ref                 text,
    canonical_ref       text,
    dist_to_centroid_m  integer NOT NULL,
    geometry            geometry(Geometry, 4326) NOT NULL,
    geometry_type       text NOT NULL,
    tags                jsonb NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (osm_type, osm_id)
);
CREATE INDEX infrastructure_feature_asset_ix ON heuro.infrastructure_feature (asset_id);
CREATE INDEX infrastructure_feature_geometry_gix ON heuro.infrastructure_feature USING gist (geometry);

-- Parcel -> Infrastructure proximity relation, computed in PostGIS from the parcel anchor.
CREATE TABLE heuro.parcel_infrastructure (
    parcel_id       text NOT NULL REFERENCES heuro.parcel (parcel_id) ON DELETE CASCADE,
    asset_id        text NOT NULL REFERENCES heuro.infrastructure (asset_id) ON DELETE CASCADE,
    distance_m      double precision NOT NULL CHECK (distance_m >= 0),
    relation        text NOT NULL DEFAULT 'near',
    distance_method text NOT NULL DEFAULT 'PostGIS ST_Distance(parcel.anchor::geography, infrastructure.geometry::geography); straight-line',
    PRIMARY KEY (parcel_id, asset_id)
);
CREATE INDEX parcel_infrastructure_distance_ix ON heuro.parcel_infrastructure (parcel_id, distance_m);

-- -------------------------------------------------------------------------------------
-- Climate observations (NASA POWER daily) + Earth-observation scenes (NASA GIBS)
-- -------------------------------------------------------------------------------------
CREATE TABLE heuro.climate_observation (
    observation_id   text PRIMARY KEY,
    series           text NOT NULL CHECK (series IN ('primary_month', 'context_13m')),
    source           text NOT NULL,
    source_url       text NOT NULL,
    accessed_date    date NOT NULL,
    observation_date date NOT NULL,
    location         geometry(Point, 4326) NOT NULL,
    lat              numeric(9, 6) NOT NULL,
    lon              numeric(10, 6) NOT NULL,
    temp_c           numeric(6, 2),                      -- NASA POWER T2M, deg C at 2 m
    precip_mm        numeric(8, 2),                      -- NASA POWER PRECTOTCORR, mm/day
    solar_mj_m2_day  numeric(8, 2),                      -- NASA POWER ALLSKY_SFC_SW_DWN as delivered (MJ/m^2/day)
    solar_kwh_m2     numeric(8, 4),                      -- canonical: solar_mj_m2_day / 3.6 (kWh/m^2/day)
    raw_fill_value   numeric(6, 1) NOT NULL,             -- -999.0 sentinel documented for every row
    had_missing      boolean NOT NULL,
    UNIQUE (series, observation_date)
);
CREATE INDEX climate_observation_date_ix ON heuro.climate_observation (series, observation_date);

CREATE TABLE heuro.satellite_scene (
    scene_id        text PRIMARY KEY,
    source          text NOT NULL,
    layer           text NOT NULL,
    product         text NOT NULL,
    observation_date date NOT NULL,
    tile_matrix_set text NOT NULL,
    zoom            integer NOT NULL,
    tile_row        integer NOT NULL,
    tile_col        integer NOT NULL,
    bbox            geometry(Polygon, 4326) NOT NULL,
    image_path      text NOT NULL,
    source_url      text NOT NULL,
    accessed_date   date NOT NULL,
    sha256          text NOT NULL,
    notes           text
);

-- -------------------------------------------------------------------------------------
-- Provenance and data gaps (first-class, queryable)
-- -------------------------------------------------------------------------------------
CREATE TABLE heuro.provenance (
    provenance_id    text PRIMARY KEY,
    entity_type      text NOT NULL,
    entity_id        text NOT NULL,
    field            text NOT NULL,
    source           text NOT NULL,
    source_url       text NOT NULL,
    access_date      date NOT NULL,
    original_value   text,
    normalized_value text,
    rule             text NOT NULL
);
CREATE INDEX provenance_entity_ix ON heuro.provenance (entity_type, entity_id);

CREATE TABLE heuro.data_gap (
    gap_id              text PRIMARY KEY,
    dataset             text NOT NULL,
    entity              text NOT NULL,
    field               text NOT NULL,
    attempted_url       text,
    access_date         date NOT NULL,
    http_status         text,
    observed            text NOT NULL,
    impact              text NOT NULL,
    resolution          text NOT NULL,
    related_entity_type text,
    related_entity_id   text
);
CREATE INDEX data_gap_related_ix ON heuro.data_gap (related_entity_type, related_entity_id);

-- -------------------------------------------------------------------------------------
-- Knowledge graph (materialised property graph, aligned to ontology/heuro_land_ontology.ttl)
-- -------------------------------------------------------------------------------------
CREATE TABLE heuro.kg_node (
    node_id    text PRIMARY KEY,
    node_type  text NOT NULL,                            -- ontology class local name
    label      text NOT NULL,
    properties jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX kg_node_type_ix ON heuro.kg_node (node_type);

CREATE TABLE heuro.kg_edge (
    edge_id    text PRIMARY KEY,
    subject_id text NOT NULL REFERENCES heuro.kg_node (node_id) ON DELETE CASCADE,
    predicate  text NOT NULL,                            -- ontology object-property local name
    object_id  text NOT NULL REFERENCES heuro.kg_node (node_id) ON DELETE CASCADE,
    properties jsonb NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (subject_id, predicate, object_id)
);
CREATE INDEX kg_edge_subject_ix ON heuro.kg_edge (subject_id, predicate);
CREATE INDEX kg_edge_object_ix ON heuro.kg_edge (object_id, predicate);
CREATE INDEX kg_edge_predicate_ix ON heuro.kg_edge (predicate);

-- -------------------------------------------------------------------------------------
-- Convenience views used by the question queries
-- -------------------------------------------------------------------------------------
CREATE VIEW heuro.v_climate_monthly AS
SELECT series,
       date_trunc('month', observation_date)::date AS month,
       count(*)                                    AS n_days,
       round(avg(temp_c), 2)                       AS avg_temp_c,
       round(min(temp_c), 2)                       AS min_temp_c,
       round(max(temp_c), 2)                       AS max_temp_c,
       round(sum(precip_mm), 2)                    AS total_precip_mm,
       round(avg(solar_mj_m2_day), 2)              AS avg_solar_mj_m2_day,
       round(avg(solar_kwh_m2), 3)                 AS avg_solar_kwh_m2_day,
       sum(CASE WHEN had_missing THEN 1 ELSE 0 END) AS days_with_missing_values
FROM heuro.climate_observation
GROUP BY series, date_trunc('month', observation_date)::date;

CREATE VIEW heuro.v_climate_series_summary AS
SELECT series,
       min(observation_date)        AS first_date,
       max(observation_date)        AS last_date,
       count(*)                     AS n_days,
       round(avg(temp_c), 2)        AS avg_temp_c,
       round(min(temp_c), 2)        AS min_temp_c,
       round(max(temp_c), 2)        AS max_temp_c,
       round(sum(precip_mm), 2)     AS total_precip_mm,
       round(avg(precip_mm), 2)     AS avg_daily_precip_mm,
       round(avg(solar_mj_m2_day), 2) AS avg_solar_mj_m2_day,
       round(avg(solar_kwh_m2), 3)  AS avg_solar_kwh_m2_day,
       sum(CASE WHEN had_missing THEN 1 ELSE 0 END) AS days_with_missing_values
FROM heuro.climate_observation
GROUP BY series;

COMMIT;
