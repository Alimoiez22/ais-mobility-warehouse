-- W7 (spatial join, per-object result): when each ship was first seen in the Great Belt
-- window. The time is returned as seconds since 1970 so that designs can be compared.
SELECT s.mmsi, extract(epoch FROM min(f.ts))::float8 AS first_seen_epoch
FROM dw.fact_position f
JOIN dw.dim_ship s USING (ship_key)
JOIN dw.dim_zone z ON z.zone_name = 'Great Belt' AND ST_Intersects(f.geom, z.geom)
GROUP BY s.mmsi
ORDER BY s.mmsi
