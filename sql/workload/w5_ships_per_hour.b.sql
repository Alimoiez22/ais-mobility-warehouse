-- W5, design B: a ship counts in an hour if one of its cell visits overlaps the hour.
-- A visit can span an hour in which the ship sent no report (reports inside a visit may
-- be up to 30 minutes apart), so this can count slightly more ships than A.
SELECT d.hour, count(DISTINCT v.ship_key) AS ships
FROM dw.dim_time d
JOIN dwb.fact_cell_visit v
  ON v.t_enter <  (d.day + make_interval(hours => d.hour + 1)) AT TIME ZONE 'UTC'
 AND v.t_exit  >= (d.day + make_interval(hours => d.hour::int)) AT TIME ZONE 'UTC'
WHERE v.cell_size_m = :cell_m
GROUP BY d.hour
ORDER BY d.hour
