-- W8, design B: the grid is already stored. 1 km cells nest exactly inside 5 km cells,
-- so both cell sizes give the exact answer.
SELECT floor(v.cx * :cell_m / 5000.0)::int AS cx5, floor(v.cy * :cell_m / 5000.0)::int AS cy5,
       count(DISTINCT v.ship_key) AS ships
FROM dwb.fact_cell_visit v
WHERE v.cell_size_m = :cell_m
GROUP BY 1, 2
ORDER BY 1, 2
