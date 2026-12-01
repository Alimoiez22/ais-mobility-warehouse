-- W4, design B: a visit lasts from its first report until the first report of the
-- next visit in the same track piece (or until its own last report if it is the last).
SELECT z.zone_name,
       sum(extract(epoch FROM coalesce(v.next_enter, v.t_exit) - v.t_enter))::float8 / 3600.0 AS ship_hours
FROM (
    SELECT cell_size_m, cx, cy, t_enter, t_exit,
           lead(t_enter) OVER (PARTITION BY ship_key, seg_no ORDER BY visit_no) AS next_enter
    FROM dwb.fact_cell_visit
    WHERE cell_size_m = :cell_m
) v
JOIN dwb.cell_zone cz USING (cell_size_m, cx, cy)
JOIN dw.dim_zone z USING (zone_key)
GROUP BY z.zone_name
ORDER BY z.zone_name
