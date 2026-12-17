-- Q3. Which village, tehsil and district does the parcel belong to, with official codes?
SET search_path TO heuro, public;

SELECT v.village_code,
       v.village_name,
       v.village_name_hi,
       v.block_name,
       t.tehsil_code,
       t.tehsil_name,
       d.district_code,
       d.district_name,
       s.state_code,
       s.state_name,
       round(ST_Y(v.centroid)::numeric, 6) AS centroid_lat,
       round(ST_X(v.centroid)::numeric, 6) AS centroid_lon,
       v.census_area_ha,
       v.name_status,
       v.geometry_status,
       v.boundary_status
FROM parcel p
JOIN village v   ON v.village_code = p.village_code
JOIN tehsil t    ON t.tehsil_code = v.tehsil_code
JOIN district d  ON d.district_code = v.district_code
JOIN state s     ON s.state_code = v.state_code
WHERE p.parcel_id = 'P_118661_798';
