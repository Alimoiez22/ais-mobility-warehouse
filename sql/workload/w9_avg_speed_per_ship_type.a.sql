-- W9 (equi-join, group, numeric aggregate): reports and average reported speed per ship type.
SELECT s.ship_type, count(*) AS reports, avg(f.sog_kn)::float8 AS avg_sog_kn
FROM dw.fact_position f
JOIN dw.dim_ship s USING (ship_key)
GROUP BY s.ship_type
ORDER BY s.ship_type
