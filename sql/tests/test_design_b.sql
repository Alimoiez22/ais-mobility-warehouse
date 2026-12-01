-- test_design_b.sql: integrity checks for the grid-cell design. Fails loudly on any problem.
DO $$
DECLARE s int; n_pos bigint;
BEGIN
    SELECT count(*) INTO n_pos FROM dw.fact_position;
    IF (SELECT count(*) FROM dwb.position_xy) <> n_pos THEN
        RAISE EXCEPTION 'position_xy rows <> fact_position rows';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM dwb.fact_cell_visit) THEN RAISE EXCEPTION 'no cell visits built'; END IF;

    FOR s IN SELECT DISTINCT cell_size_m FROM dwb.fact_cell_visit LOOP
        -- every cleaned position is inside exactly one visit
        IF (SELECT sum(n_points) FROM dwb.fact_cell_visit WHERE cell_size_m = s) <> n_pos THEN
            RAISE EXCEPTION 'cell size %: visits do not cover every position', s;
        END IF;
        -- the same holds for every single track piece
        IF EXISTS (
            SELECT 1 FROM (SELECT ship_key, seg_no, count(*) AS n FROM dwb.position_xy GROUP BY 1, 2) p
            JOIN (SELECT ship_key, seg_no, sum(n_points) AS n FROM dwb.fact_cell_visit
                  WHERE cell_size_m = s GROUP BY 1, 2) v USING (ship_key, seg_no)
            WHERE p.n <> v.n) THEN
            RAISE EXCEPTION 'cell size %: a track piece lost or gained positions', s;
        END IF;
        -- consecutive visits of a track piece are in different cells and do not overlap in time
        IF EXISTS (
            SELECT 1 FROM (
                SELECT cx, cy, t_enter,
                       lag(cx) OVER w AS pcx, lag(cy) OVER w AS pcy, lag(t_exit) OVER w AS pexit
                FROM dwb.fact_cell_visit WHERE cell_size_m = s
                WINDOW w AS (PARTITION BY ship_key, seg_no ORDER BY visit_no)) x
            WHERE (cx = pcx AND cy = pcy) OR t_enter <= pexit) THEN
            RAISE EXCEPTION 'cell size %: consecutive visits share a cell or overlap in time', s;
        END IF;
        IF EXISTS (SELECT 1 FROM dwb.fact_cell_visit
                   WHERE cell_size_m = s AND (t_exit < t_enter OR n_points < 1 OR n_sog > n_points)) THEN
            RAISE EXCEPTION 'cell size %: impossible visit row', s;
        END IF;
        -- a cell centre lies in at most one zone (the zones do not overlap)
        IF EXISTS (SELECT 1 FROM dwb.cell_zone WHERE cell_size_m = s
                   GROUP BY cx, cy HAVING count(*) > 1) THEN
            RAISE EXCEPTION 'cell size %: a cell is assigned to two zones', s;
        END IF;
    END LOOP;
    -- the total of the stored speed sums equals the total over the positions
    IF EXISTS (
        SELECT 1 FROM (SELECT cell_size_m, sum(sum_sog) AS total FROM dwb.fact_cell_visit GROUP BY 1) v
        WHERE abs(v.total - (SELECT sum(sog_kn::double precision) FROM dw.fact_position))
              > 1e-6 * greatest(1, abs(v.total))) THEN
        RAISE EXCEPTION 'speed sums in the visits do not match the positions';
    END IF;
    RAISE NOTICE 'test_design_b: all checks passed';
END $$;
