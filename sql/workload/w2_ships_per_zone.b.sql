-- W2, design B: a ship counts if it visited a cell whose centre lies in the zone.
SELECT z.zone_name, count(DISTINCT v.ship_key) AS ships
FROM dwb.fact_cell_visit v
JOIN dwb.cell_zone cz USING (cell_size_m, cx, cy)
JOIN dw.dim_zone z USING (zone_key)
WHERE v.cell_size_m = :cell_m
GROUP BY z.zone_name
ORDER BY z.zone_name
