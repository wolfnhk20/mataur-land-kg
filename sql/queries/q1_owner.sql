-- Q1. Who owns the selected parcel (khasra 798)?
-- Expected live result: zero owner rows (UP Bhulekh returned HTTP 503 on 2026-12-17) plus the
-- explicit DataGap evidence. The query is written so a normal owner row would be returned
-- unchanged once the source becomes reachable and the owner/parcel_owner tables are populated.
SET search_path TO heuro, public;

SELECT p.parcel_id,
       p.khasra_no,
       p.khata_no,
       p.khata_status,
       count(po.owner_id)                 AS owner_count,
       min(o.owner_name)                  AS owner_name,
       min(o.retrieval_status)            AS owner_retrieval_status,
       g.gap_id,
       g.dataset                          AS gap_dataset,
       g.field                            AS gap_field,
       g.http_status                      AS gap_http_status,
       g.attempted_url                    AS gap_attempted_url,
       g.access_date                      AS gap_access_date,
       g.observed                         AS gap_observed,
       g.impact                           AS gap_impact,
       g.resolution                       AS gap_resolution
FROM parcel p
LEFT JOIN parcel_owner po ON po.parcel_id = p.parcel_id
LEFT JOIN owner o ON o.owner_id = po.owner_id
LEFT JOIN data_gap g
       ON g.related_entity_type = 'Parcel'
      AND g.related_entity_id = p.parcel_id
      AND g.dataset = 'UP Bhulekh Khatauni'
WHERE p.parcel_id = 'P_118661_798'
GROUP BY p.parcel_id, p.khasra_no, p.khata_no, p.khata_status,
         g.gap_id, g.dataset, g.field, g.http_status, g.attempted_url, g.access_date,
         g.observed, g.impact, g.resolution;
