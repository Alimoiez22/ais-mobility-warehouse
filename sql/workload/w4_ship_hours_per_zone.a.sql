-- W4 (spatial join, group, temporal aggregate): ship-hours spent inside each zone.
-- Design A: the time from each report to the next report of the same ship (silences of
-- more than 30 minutes are skipped) is credited to the zone that contains the report.
WITH leg AS (
    SELECT geom, ts, lead(ts) OVER w AS next_ts
    FROM dw.fact_position
    WINDOW w AS (PARTITION BY ship_key ORDER BY ts)
)
SELECT z.zone_name,
       sum(extract(epoch FROM leg.next_ts - leg.ts))::float8 / 3600.0 AS ship_hours
FROM leg
JOIN dw.dim_zone z ON ST_Intersects(leg.geom, z.geom)
WHERE leg.next_ts - leg.ts <= interval '30 minutes'
GROUP BY z.zone_name
ORDER BY z.zone_name
