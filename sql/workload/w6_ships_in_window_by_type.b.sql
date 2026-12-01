-- W6, design B: visits to Oresund cells that overlap 07:00-09:00 UTC.
SELECT s.ship_type, count(DISTINCT v.ship_key) AS ships
FROM dwb.fact_cell_visit v
JOIN dwb.cell_zone cz USING (cell_size_m, cx, cy)
JOIN dw.dim_zone z ON z.zone_key = cz.zone_key AND z.zone_name = 'Oresund'
JOIN dw.dim_ship s USING (ship_key)
WHERE v.cell_size_m = :cell_m
  AND v.t_enter < timestamptz '2026-10-26 09:00:00+00' AND v.t_exit >= timestamptz '2026-10-26 07:00:00+00'
GROUP BY s.ship_type
ORDER BY s.ship_type
