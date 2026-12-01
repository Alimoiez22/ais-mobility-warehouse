-- 51_design_b_prepare.sql  (design comparison, step 2). Run with -v trip_gap=30.
-- Prepare the input of the grid-cell design (design B): every cleaned position with
-- metric coordinates and the number of the track piece it belongs to.
--
-- * x, y: the position in ETRS89 / UTM zone 32N (EPSG:25832), in metres. A grid of
--   square cells needs a metric system; in longitude/latitude a "0.01 degree" cell
--   is not square and its width changes with latitude. UTM 32N is the system the
--   MobilityDB workshop uses for DMA data. The data spans 2-17 E, wider than the
--   zone (6-12 E), so distances at the far east and west edges are slightly stretched.
-- * seg_no: a ship's track is cut wherever two consecutive reports are more than
--   :trip_gap minutes apart, exactly as in 31_trips.sql. Unlike mobility.trips, pieces
--   with a single report are KEPT here, so design B covers every cleaned position.

DROP SCHEMA IF EXISTS dwb CASCADE;
CREATE SCHEMA dwb;

CREATE UNLOGGED TABLE dwb.position_xy AS
WITH p AS (
    SELECT position_id, ship_key, ts, sog_kn, ST_Transform(geom, 25832) AS g
    FROM dw.fact_position
),
q AS (
    SELECT position_id, ship_key, ts, sog_kn, g,
           CASE WHEN lag(ts) OVER w IS NULL
                  OR ts - lag(ts) OVER w > make_interval(mins => :trip_gap)
                THEN 1 ELSE 0 END AS starts_piece
    FROM p
    WINDOW w AS (PARTITION BY ship_key ORDER BY ts)
)
SELECT position_id, ship_key, ts, sog_kn,
       ST_X(g) AS x, ST_Y(g) AS y,
       sum(starts_piece) OVER (PARTITION BY ship_key ORDER BY ts ROWS UNBOUNDED PRECEDING)::int AS seg_no
FROM q;

ANALYZE dwb.position_xy;

-- Design B tables. Each table is partitioned by cell size, one partition per size
-- (created by 52_design_b_cells.sql), so the storage of each cell size can be measured
-- on its own with pg_total_relation_size. The partitions are UNLOGGED like the rest of
-- the warehouse; PostgreSQL 18 does not allow UNLOGGED on the partitioned parent itself,
-- and the parent stores no rows.

CREATE TABLE dwb.dim_cell (
    cell_size_m  int NOT NULL,
    cx           int NOT NULL,      -- floor(x / cell_size_m)
    cy           int NOT NULL,      -- floor(y / cell_size_m)
    geom         geometry(Polygon, 25832) NOT NULL,
    PRIMARY KEY (cell_size_m, cx, cy)
) PARTITION BY LIST (cell_size_m);

-- Which zone a cell belongs to: the zone that contains the centre point of the cell.
-- A cell on a zone border is therefore counted wholly inside or wholly outside;
-- this is one source of error in design B and it grows with the cell size.
CREATE TABLE dwb.cell_zone (
    cell_size_m  int NOT NULL,
    cx           int NOT NULL,
    cy           int NOT NULL,
    zone_key     int NOT NULL REFERENCES dw.dim_zone,
    PRIMARY KEY (cell_size_m, cx, cy, zone_key)
) PARTITION BY LIST (cell_size_m);

-- GRAIN: one row per cell visit = one ship staying inside one cell without leaving it.
-- A ship that leaves a cell and comes back gets a new visit.
CREATE TABLE dwb.fact_cell_visit (
    cell_size_m  int NOT NULL,
    ship_key     int NOT NULL,
    seg_no       int NOT NULL,      -- track piece of the ship (see above)
    visit_no     int NOT NULL,      -- order of the visit inside the track piece
    cx           int NOT NULL,
    cy           int NOT NULL,
    t_enter      timestamptz NOT NULL,   -- first report inside the cell
    t_exit       timestamptz NOT NULL,   -- last report inside the cell
    n_points     int NOT NULL,           -- reports collapsed into this visit
    n_sog        int NOT NULL,           -- reports that carried a speed
    sum_sog      double precision,       -- sum of those speeds: keeps averages exact
    max_sog      real,
    PRIMARY KEY (cell_size_m, ship_key, seg_no, visit_no)
) PARTITION BY LIST (cell_size_m);

CREATE INDEX fact_cell_visit_cell_idx ON dwb.fact_cell_visit (cx, cy);
CREATE INDEX fact_cell_visit_time_idx ON dwb.fact_cell_visit (t_enter, t_exit);
