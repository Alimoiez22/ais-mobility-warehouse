-- W7, design B: the start of the first visit to a Great Belt cell.
SELECT s.mmsi, extract(epoch FROM min(v.t_enter))::float8 AS first_seen_epoch
FROM dwb.fact_cell_visit v
JOIN dwb.cell_zone cz USING (cell_size_m, cx, cy)
JOIN dw.dim_zone z ON z.zone_key = cz.zone_key AND z.zone_name = 'Great Belt'
JOIN dw.dim_ship s USING (ship_key)
WHERE v.cell_size_m = :cell_m
GROUP BY s.mmsi
ORDER BY s.mmsi
