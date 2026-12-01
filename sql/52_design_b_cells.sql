-- 52_design_b_cells.sql  (design comparison, step 3). Run once per cell size:
--     psql -v cell_m=1000 -f /sql/52_design_b_cells.sql
-- Collapse consecutive reports of a ship inside the same grid cell into one cell visit.
--
-- The cell of a position needs no spatial join: cx = floor(x / size), cy = floor(y / size).
-- "Gaps and islands": a report starts a new visit when its cell differs from the cell
-- of the previous report in the same track piece; a running sum of those starts numbers
-- the visits.

-- One partition per cell size; rebuilding a size drops and recreates its partitions.
DROP TABLE IF EXISTS dwb.fact_cell_visit_:cell_m;
DROP TABLE IF EXISTS dwb.cell_zone_:cell_m;
DROP TABLE IF EXISTS dwb.dim_cell_:cell_m;
CREATE UNLOGGED TABLE dwb.fact_cell_visit_:cell_m PARTITION OF dwb.fact_cell_visit FOR VALUES IN (:cell_m);
CREATE UNLOGGED TABLE dwb.cell_zone_:cell_m       PARTITION OF dwb.cell_zone       FOR VALUES IN (:cell_m);
CREATE UNLOGGED TABLE dwb.dim_cell_:cell_m        PARTITION OF dwb.dim_cell        FOR VALUES IN (:cell_m);

INSERT INTO dwb.fact_cell_visit (cell_size_m, ship_key, seg_no, visit_no, cx, cy, t_enter, t_exit,
                                 n_points, n_sog, sum_sog, max_sog)
WITH c AS (
    SELECT ship_key, seg_no, ts, sog_kn,
           floor(x / :cell_m)::int AS cx, floor(y / :cell_m)::int AS cy
    FROM dwb.position_xy
),
m AS (
    SELECT c.*,
           CASE WHEN lag(cx) OVER w IS DISTINCT FROM cx OR lag(cy) OVER w IS DISTINCT FROM cy
                THEN 1 ELSE 0 END AS starts_visit
    FROM c
    WINDOW w AS (PARTITION BY ship_key, seg_no ORDER BY ts)
),
v AS (
    SELECT m.*,
           sum(starts_visit) OVER (PARTITION BY ship_key, seg_no ORDER BY ts
                                   ROWS UNBOUNDED PRECEDING)::int AS visit_no
    FROM m
)
SELECT :cell_m, ship_key, seg_no, visit_no, cx, cy, min(ts), max(ts),
       count(*), count(sog_kn), sum(sog_kn::double precision), max(sog_kn)
FROM v
GROUP BY ship_key, seg_no, visit_no, cx, cy;

INSERT INTO dwb.dim_cell (cell_size_m, cx, cy, geom)
SELECT DISTINCT :cell_m, cx, cy,
       ST_MakeEnvelope(cx * :cell_m, cy * :cell_m, (cx + 1) * :cell_m, (cy + 1) * :cell_m, 25832)
FROM dwb.fact_cell_visit
WHERE cell_size_m = :cell_m;

INSERT INTO dwb.cell_zone (cell_size_m, cx, cy, zone_key)
SELECT c.cell_size_m, c.cx, c.cy, z.zone_key
FROM dwb.dim_cell c
JOIN dw.dim_zone z ON ST_Contains(z.geom_utm, ST_Centroid(c.geom))
WHERE c.cell_size_m = :cell_m;

ANALYZE dwb.fact_cell_visit; ANALYZE dwb.dim_cell; ANALYZE dwb.cell_zone;
