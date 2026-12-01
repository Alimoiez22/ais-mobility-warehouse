-- W3 (spatial join, group, spatial aggregate): kilometres sailed inside each zone.
-- Design A: the straight leg from each report to the next report of the same ship
-- (legs across a silence of more than 30 minutes are skipped, as in trip building)
-- is credited in full to the zone that contains its START point.
WITH leg AS (
    SELECT geom, ts,
           lead(geom) OVER w AS next_geom,
           lead(ts)   OVER w AS next_ts
    FROM dw.fact_position
    WINDOW w AS (PARTITION BY ship_key ORDER BY ts)
)
SELECT z.zone_name,
       sum(ST_Distance(leg.geom::geography, leg.next_geom::geography)) / 1000.0 AS distance_km
FROM leg
JOIN dw.dim_zone z ON ST_Intersects(leg.geom, z.geom)
WHERE leg.next_ts - leg.ts <= interval '30 minutes'
GROUP BY z.zone_name
ORDER BY z.zone_name
