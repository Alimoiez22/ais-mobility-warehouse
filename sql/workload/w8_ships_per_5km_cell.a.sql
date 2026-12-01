-- W8 (grid aggregate): how many different ships reported from each 5 km square.
-- Design A has no metric grid: every position is projected to UTM 32N at query time.
SELECT floor(ST_X(p.g) / 5000)::int AS cx5, floor(ST_Y(p.g) / 5000)::int AS cy5,
       count(DISTINCT p.ship_key) AS ships
FROM (SELECT ship_key, ST_Transform(geom, 25832) AS g FROM dw.fact_position) p
GROUP BY 1, 2
ORDER BY 1, 2
