-- W4, design C: the duration of each trip restricted to the zone. Entry and exit times
-- are interpolated at the zone border.
SELECT z.zone_name,
       sum(extract(epoch FROM duration(x.part)))::float8 / 3600.0 AS ship_hours
FROM dw.fact_trip t
JOIN dw.dim_zone z ON t.traj && z.geom
CROSS JOIN LATERAL (SELECT atGeometry(t.trip, z.geom) AS part) x
WHERE x.part IS NOT NULL
GROUP BY z.zone_name
ORDER BY z.zone_name
