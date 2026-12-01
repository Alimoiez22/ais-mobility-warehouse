-- W2, design C: a ship counts if one of its trips ever intersects the zone.
-- Different definition from A: the trip is a continuous line, so a ship that crosses a
-- corner of the zone BETWEEN two reports is counted here but not in A; a ship with a
-- single report has no trip and is counted in A but not here.
SELECT z.zone_name, count(DISTINCT t.ship_key) AS ships
FROM dw.fact_trip t
JOIN dw.dim_zone z ON t.traj && z.geom AND eIntersects(t.trip, z.geom)
GROUP BY z.zone_name
ORDER BY z.zone_name
