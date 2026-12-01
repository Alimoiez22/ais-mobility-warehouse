-- W5 (temporal aggregate): how many different ships reported in each hour of the day.
SELECT d.hour, count(DISTINCT f.ship_key) AS ships
FROM dw.fact_position f
JOIN dw.dim_time d USING (time_key)
GROUP BY d.hour
ORDER BY d.hour
