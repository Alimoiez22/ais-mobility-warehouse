-- W1 (spatial join, group, numeric aggregate): reports and average reported speed per zone.
-- Design A: point-in-polygon test on every position.
SELECT z.zone_name, count(*) AS reports, avg(f.sog_kn)::float8 AS avg_sog_kn
FROM dw.fact_position f
JOIN dw.dim_zone z ON ST_Intersects(f.geom, z.geom)
GROUP BY z.zone_name
ORDER BY z.zone_name
