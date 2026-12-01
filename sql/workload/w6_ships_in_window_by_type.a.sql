-- W6 (spatio-temporal range): ships of each type inside the Oresund window, 07:00-09:00 UTC.
SELECT s.ship_type, count(DISTINCT f.ship_key) AS ships
FROM dw.fact_position f
JOIN dw.dim_ship s USING (ship_key)
JOIN dw.dim_zone z ON z.zone_name = 'Oresund' AND ST_Intersects(f.geom, z.geom)
WHERE f.ts >= timestamptz '2026-10-26 07:00:00+00' AND f.ts < timestamptz '2026-10-26 09:00:00+00'
GROUP BY s.ship_type
ORDER BY s.ship_type
