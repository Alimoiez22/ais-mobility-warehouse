-- W6, design C: restrict each trip to 07:00-09:00 UTC (atTime), then test it against the zone.
SELECT s.ship_type, count(DISTINCT t.ship_key) AS ships
FROM dw.fact_trip t
JOIN dw.dim_ship s USING (ship_key)
JOIN dw.dim_zone z ON z.zone_name = 'Oresund' AND t.traj && z.geom
CROSS JOIN LATERAL (
    SELECT atTime(t.trip, tstzspan '[2026-10-26 07:00:00+00, 2026-10-26 09:00:00+00)') AS part
) x
WHERE t.start_ts < timestamptz '2026-10-26 09:00:00+00' AND t.end_ts >= timestamptz '2026-10-26 07:00:00+00'
  AND x.part IS NOT NULL AND eIntersects(x.part, z.geom)
GROUP BY s.ship_type
ORDER BY s.ship_type
