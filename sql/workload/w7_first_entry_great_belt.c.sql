-- W7, design C: the first instant of the trip restricted to the zone. This is the
-- interpolated border crossing, so it is usually a little EARLIER than the first
-- report inside the zone that design A returns.
SELECT s.mmsi, extract(epoch FROM min(startTimestamp(x.part)))::float8 AS first_seen_epoch
FROM dw.fact_trip t
JOIN dw.dim_ship s USING (ship_key)
JOIN dw.dim_zone z ON z.zone_name = 'Great Belt' AND t.traj && z.geom
CROSS JOIN LATERAL (SELECT atGeometry(t.trip, z.geom) AS part) x
WHERE x.part IS NOT NULL
GROUP BY s.mmsi
ORDER BY s.mmsi
