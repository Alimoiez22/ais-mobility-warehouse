-- W9, design B: no geography is involved, so the stored counts and speed sums give
-- exactly the same answer as design A from far fewer rows.
SELECT s.ship_type, sum(v.n_points) AS reports,
       sum(v.sum_sog) / nullif(sum(v.n_sog), 0) AS avg_sog_kn
FROM dwb.fact_cell_visit v
JOIN dw.dim_ship s USING (ship_key)
WHERE v.cell_size_m = :cell_m
GROUP BY s.ship_type
ORDER BY s.ship_type
