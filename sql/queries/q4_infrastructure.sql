-- Q4. What infrastructure is nearby, and how far is it (approximate)?
-- Distances are geodesic metres computed by PostGIS in parcel_infrastructure:
--   ST_Distance(parcel.anchor::geography, infrastructure.geometry::geography)
-- The anchor is the verified Mataur village centroid (29.137756 N, 77.716220 E) because the
-- cadastral polygon for khasra 798 was not retrievable - distances are therefore approximate
-- ("within roughly this distance of the village centre"), straight-line, not road distances.
-- This query returns every asset within 3 km; 08_answer_questions.py presents the nearest asset
-- per type and the classified/named assets.
SET search_path TO heuro, public;

SELECT i.asset_id,
       i.asset_type,
       i.asset_class,
       i.canonical_name,
       i.name,
       i.alt_name,
       i.ref,
       i.canonical_ref,
       i.alias_ref,
       round(pi.distance_m::numeric, 1)                     AS distance_m,
       round((pi.distance_m / 1000.0)::numeric, 2)          AS distance_km,
       i.geometry_type,
       i.n_source_features,
       i.attributes,
       row_number() OVER (PARTITION BY i.asset_type ORDER BY pi.distance_m, i.asset_id) AS rank_in_type
FROM parcel_infrastructure pi
JOIN infrastructure i USING (asset_id)
WHERE pi.parcel_id = 'P_118661_798'
  AND pi.distance_m <= 3000
ORDER BY pi.distance_m, i.asset_id;
