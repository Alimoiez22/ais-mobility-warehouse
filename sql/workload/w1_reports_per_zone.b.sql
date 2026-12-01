-- W1, design B: sum the visits of the cells whose centre lies in the zone.
-- The stored speed sums keep the average exact for the cells that are counted;
-- the error comes only from border cells being wholly in or wholly out.
SELECT z.zone_name, sum(v.n_points) AS reports,
       sum(v.sum_sog) / nullif(sum(v.n_sog), 0) AS avg_sog_kn
FROM dwb.fact_cell_visit v
JOIN dwb.cell_zone cz USING (cell_size_m, cx, cy)
JOIN dw.dim_zone z USING (zone_key)
WHERE v.cell_size_m = :cell_m
GROUP BY z.zone_name
ORDER BY z.zone_name
