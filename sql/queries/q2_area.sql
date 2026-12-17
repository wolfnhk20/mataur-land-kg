-- Q2. What is the recorded area of the selected parcel, and what is its normalized unit?
-- Canonical unit = hectare (ha). The parcel's recorded area is NULL (Bhulekh HTTP 503), so the
-- query also returns the village-level Census area (clearly named) and the conversion reference
-- table that defines every allowed source unit -> hectare conversion.
SET search_path TO heuro, public;

SELECT p.parcel_id,
       p.khasra_no,
       p.area_value,                -- NULL: recorded parcel area not retrievable
       p.area_unit,                 -- NULL: follows area_value
       p.area_ha,                   -- canonical normalized area in hectares (NULL)
       p.area_status,
       p.geometry_status,
       p.data_status,
       v.village_name,
       v.census_area_ha             AS village_census_area_ha,   -- village-level, NOT parcel area
       g.gap_id,
       g.dataset                    AS gap_dataset,
       g.field                      AS gap_field,
       g.http_status                AS gap_http_status,
       g.attempted_url              AS gap_attempted_url,
       g.access_date                AS gap_access_date,
       g.observed                   AS gap_observed,
       g.impact                     AS gap_impact,
       g.resolution                 AS gap_resolution,
       (SELECT jsonb_agg(jsonb_build_object(
                   'unit_code', unit_code,
                   'symbol', symbol,
                   'factor_to_hectare', factor_to_hectare,
                   'note', note)
               ORDER BY factor_to_hectare DESC)
          FROM area_unit_conversion) AS conversion_reference
FROM parcel p
JOIN village v USING (village_code)
LEFT JOIN data_gap g
       ON g.related_entity_type = 'Parcel'
      AND g.related_entity_id = p.parcel_id
      AND g.dataset = 'UP Bhulekh Khatauni'
WHERE p.parcel_id = 'P_118661_798';
