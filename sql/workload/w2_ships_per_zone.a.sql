-- W2 (spatial join, group, distinct count): how many different ships reported from each zone.
-- Design A: a ship counts if at least one of its reports lies in the zone.
SELECT z.zone_name, count(DISTINCT f.ship_key) AS ships
FROM dw.fact_position f
JOIN dw.dim_zone z ON ST_Intersects(f.geom, z.geom)
GROUP BY z.zone_name
ORDER BY z.zone_name
