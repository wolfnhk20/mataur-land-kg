-- Q6. What is the relationship graph for the selected parcel?
-- Returns every KG edge that touches the parcel, plus the three upward hierarchy edges
-- (village -> tehsil -> district -> state) and village-level data gaps, so the answer shows
-- the complete parcel-centred neighbourhood. Edge properties (distance_m, observation_date,
-- series, dataset) are returned alongside the object's own properties.
SET search_path TO heuro, public;

SELECT e.edge_id,
       e.subject_id,
       sn.node_type AS subject_type,
       sn.label     AS subject_label,
       e.predicate,
       e.object_id,
       on_.node_type AS object_type,
       on_.label     AS object_label,
       e.properties  AS edge_properties,
       on_.properties AS object_properties
FROM kg_edge e
JOIN kg_node sn ON sn.node_id = e.subject_id
JOIN kg_node on_ ON on_.node_id = e.object_id
WHERE e.subject_id = 'P_118661_798'
   OR e.object_id = 'P_118661_798'
   OR (e.predicate = 'partOf' AND e.subject_id IN ('VILLAGE_118661', 'TEHSIL_00732', 'DISTRICT_138'))
   OR (e.predicate = 'hasDataGap' AND e.subject_id = 'VILLAGE_118661')
ORDER BY CASE e.predicate
             WHEN 'locatedIn'            THEN 1
             WHEN 'partOf'               THEN 2
             WHEN 'nearInfrastructure'   THEN 3
             WHEN 'hasClimateSummary'    THEN 4
             WHEN 'hasSatelliteScene'    THEN 5
             WHEN 'hasDataGap'           THEN 6
             WHEN 'hasClimateObservation' THEN 7
             ELSE 9
         END,
         CASE WHEN e.predicate = 'partOf' THEN
              CASE sn.node_type WHEN 'Village' THEN 1 WHEN 'Tehsil' THEN 2 WHEN 'District' THEN 3 ELSE 4 END
              ELSE 0 END,
         (e.properties ->> 'distance_m')::numeric NULLS LAST,
         e.edge_id;
