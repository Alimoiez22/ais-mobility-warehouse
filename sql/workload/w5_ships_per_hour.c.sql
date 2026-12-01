-- W5, design C: a ship counts in an hour if one of its trips is under way in that hour.
-- Same over-count as design B across silent stretches; single-report ships are missing.
SELECT d.hour, count(DISTINCT t.ship_key) AS ships
FROM dw.dim_time d
JOIN dw.fact_trip t
  ON t.start_ts <  (d.day + make_interval(hours => d.hour + 1)) AT TIME ZONE 'UTC'
 AND t.end_ts   >= (d.day + make_interval(hours => d.hour::int)) AT TIME ZONE 'UTC'
GROUP BY d.hour
ORDER BY d.hour
