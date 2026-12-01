-- W3, design C: clip every trip to the zone (atGeometry) and measure the clipped path.
-- Different definition from A: the path is cut exactly at the zone border instead of
-- crediting whole legs by their start point. Single-report ships have no trip.
SELECT z.zone_name,
       sum(ST_Length(trajectory(x.part)::geography)) / 1000.0 AS distance_km
FROM dw.fact_trip t
JOIN dw.dim_zone z ON t.traj && z.geom
CROSS JOIN LATERAL (SELECT atGeometry(t.trip, z.geom) AS part) x
WHERE x.part IS NOT NULL
GROUP BY z.zone_name
ORDER BY z.zone_name
