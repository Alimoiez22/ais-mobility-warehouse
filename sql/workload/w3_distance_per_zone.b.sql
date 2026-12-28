-- W3, design B: the path of a ship is approximated by the centres of the cells it
-- visited, in order. The step from one visit to the next is credited to the zone of
-- the cell it starts from. Movement inside a cell is invisible, which
-- alone would underestimate, but every change of cell counts as a full centre-to-centre step.
-- Measured on the real day the total is about 25% too HIGH at both cell sizes
-- (results/workload/accuracy.csv).
WITH step AS (
    SELECT cell_size_m, cx, cy,
           lead(cx) OVER w AS next_cx,
           lead(cy) OVER w AS next_cy
    FROM dwb.fact_cell_visit
    WHERE cell_size_m = :cell_m
    WINDOW w AS (PARTITION BY ship_key, seg_no ORDER BY visit_no)
)
SELECT z.zone_name,
       sum(sqrt((step.next_cx - step.cx)::float8 ^ 2 + (step.next_cy - step.cy)::float8 ^ 2))
           * :cell_m / 1000.0 AS distance_km
FROM step
JOIN dwb.cell_zone cz USING (cell_size_m, cx, cy)
JOIN dw.dim_zone z USING (zone_key)
WHERE step.next_cx IS NOT NULL
GROUP BY z.zone_name
ORDER BY z.zone_name
