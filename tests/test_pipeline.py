"""Run the real pipeline on the synthetic fixture and compare with the known answers.

Every expected number comes from make_fixture.EXPECTED, which is derived by hand from
how the fixture is constructed. If a cleaning rule, the trip splitting or the star-schema
load changes behaviour, one of these tests fails.
"""

from __future__ import annotations

import math

import pytest

import make_fixture
from conftest import TRIP_GAP
from make_fixture import EXPECTED, SHIP_A, SHIP_B, SHIP_C, SHIP_D


# ---------- the fixture file itself ----------

def test_committed_fixture_matches_generator():
    """The CSV in the repository is exactly what make_fixture.py produces."""
    assert make_fixture.FIXTURE.read_bytes().decode("utf-8") == make_fixture.render()


def test_fixture_has_the_dma_column_layout():
    header = make_fixture.FIXTURE.read_text(encoding="utf-8").splitlines()[0].split(",")
    assert len(header) == 26
    assert header[0] == "# Timestamp" and header[2] == "MMSI"


# ---------- staging ----------

def test_staging_loads_every_row(db):
    assert int(db.scalar("SELECT count(*) FROM staging.ais_raw")) == EXPECTED["raw_rows"]


# ---------- cleaning (RQ1) ----------

def test_each_cleaning_rule_removes_the_expected_rows(db):
    logged = db.rows("SELECT rule, rows_removed FROM clean.cleaning_log ORDER BY step")
    assert [(rule, int(n)) for rule, n in logged] == EXPECTED["cleaning"]


def test_cleaning_log_adds_up(db):
    log = [(int(b), int(r), int(a)) for b, r, a in
           db.rows("SELECT rows_before, rows_removed, rows_after FROM clean.cleaning_log ORDER BY step")]
    assert log[0][0] == EXPECTED["raw_rows"]
    for (_, _, after), (before, _, _) in zip(log, log[1:]):
        assert before == after
    assert log[-1][2] == EXPECTED["clean_rows"]


def test_only_the_four_valid_ships_survive(db):
    ships = {int(r[0]) for r in db.rows("SELECT DISTINCT mmsi FROM clean.ais")}
    assert ships == {SHIP_A, SHIP_B, SHIP_C, SHIP_D}
    assert int(db.scalar("SELECT count(*) FROM clean.ais")) == EXPECTED["clean_rows"]


def test_position_jump_is_removed_and_its_neighbours_are_kept(db):
    times = make_fixture.ship_a_times()
    jump = times[make_fixture.JUMP_INDEX]
    assert db.scalar(f"SELECT count(*) FROM clean.ais WHERE mmsi = {SHIP_A} AND ts_utc = '{jump}'") == "0"
    for neighbour in (times[make_fixture.JUMP_INDEX - 1], times[make_fixture.JUMP_INDEX + 1]):
        assert db.scalar(
            f"SELECT count(*) FROM clean.ais WHERE mmsi = {SHIP_A} AND ts_utc = '{neighbour}'") == "1"
    assert float(db.scalar(f"SELECT max(lat) FROM clean.ais WHERE mmsi = {SHIP_A}")) == make_fixture.A_LAT


def test_same_second_rule_keeps_the_first_report(db):
    """The conflicting copies had longitude 12.0001; the originals had exactly 12."""
    assert db.scalar(f"SELECT count(*) FROM clean.ais WHERE mmsi = {SHIP_B} AND lon <> 12") == "0"
    assert db.scalar(f"SELECT count(*) FROM clean.ais WHERE mmsi = {SHIP_B}") == "40"


def test_placeholders_become_null(db):
    assert db.scalar(f"SELECT nav_status IS NULL FROM clean.ais WHERE mmsi = {SHIP_C}") == "t"
    assert db.scalar("SELECT count(*) FROM clean.ais WHERE imo = 'Unknown' OR ship_type = 'Undefined'") == "0"


def test_sql_cleaning_checks_pass(db):
    db.file("tests/test_clean.sql")


# ---------- trips ----------

@pytest.mark.parametrize("gap", [10, 30])
def test_trip_counts_per_gap(db, gap):
    expected = EXPECTED["trips"][gap]
    trips, points = db.rows(
        f"SELECT count(*), sum(n_points) FROM mobility.trips WHERE gap_minutes = {gap}")[0]
    singles = db.scalar(f"SELECT single_point FROM mobility.trip_segments WHERE gap_minutes = {gap}")
    assert int(trips) == expected["trips"]
    assert int(points) == expected["points_in_trips"]
    assert int(singles) == expected["single_point"]


def test_gap_value_decides_whether_a_20_minute_silence_splits_a_trip(db):
    """Ship A is silent for 20 minutes: two trips at gap 10, one trip at gap 30."""
    def trips(gap: int) -> int:
        return int(db.scalar(
            f"SELECT count(*) FROM mobility.trips WHERE mmsi = {SHIP_A} AND gap_minutes = {gap}"))
    assert trips(10) == 2
    assert trips(30) == 1


def test_single_report_ship_has_no_trip(db):
    assert db.scalar(f"SELECT count(*) FROM mobility.trips WHERE mmsi = {SHIP_C}") == "0"


def test_moored_ship_is_normalised_to_two_instants(db):
    """15 reports at one position carry no more information than the first and the last."""
    n_points, instants = db.rows(
        f"SELECT n_points, numInstants(trip) FROM mobility.trips "
        f"WHERE mmsi = {SHIP_D} AND gap_minutes = {TRIP_GAP}")[0]
    assert (int(n_points), int(instants)) == (15, 2)


def test_sql_trip_checks_pass(db):
    db.file("tests/test_trips.sql")


# ---------- star schema (RQ2) ----------

def test_star_schema_row_counts(db):
    counts = {name: int(n) for name, n in db.rows(open_sql("42_star_counts.sql"))}
    assert counts == EXPECTED["star"]


def test_every_position_is_in_its_grid_cell(db):
    assert db.scalar("""SELECT count(*) FROM dw.fact_position f JOIN dw.dim_cell c USING (cell_key)
                        WHERE NOT ST_Intersects(f.geom, c.geom)""") == "0"


def test_ship_a_trip_length_matches_an_independent_calculation(db):
    """Compare the warehouse's trip length with a haversine sum computed here in Python."""
    positions = [p for i, p in enumerate(make_fixture.ship_a_positions()) if i != make_fixture.JUMP_INDEX]
    expected_km = sum(haversine_km(a, b) for a, b in zip(positions, positions[1:]))
    length_km, n_points = db.rows(f"""
        SELECT t.length_km, t.n_points FROM dw.fact_trip t JOIN dw.dim_ship s USING (ship_key)
        WHERE s.mmsi = {SHIP_A}""")[0]
    assert int(n_points) == 59
    # PostGIS measures on the WGS84 ellipsoid, haversine on a sphere: allow 0.5 %.
    assert float(length_km) == pytest.approx(expected_km, rel=0.005)


def test_moored_trip_has_zero_length_and_positive_duration(db):
    length_km, duration_min = db.rows(f"""
        SELECT t.length_km, t.duration_min FROM dw.fact_trip t JOIN dw.dim_ship s USING (ship_key)
        WHERE s.mmsi = {SHIP_D}""")[0]
    assert float(length_km) == 0.0
    assert float(duration_min) == 42.0          # 14 intervals of 3 minutes


def test_dim_ship_takes_the_most_frequent_attributes(db):
    name, ship_type, transponder = db.rows(
        f"SELECT name, ship_type, transponder FROM dw.dim_ship WHERE mmsi = {SHIP_B}")[0]
    assert (name, ship_type, transponder) == ("FIXTURE SAIL", "Sailing", "Class B")


def test_sql_star_checks_pass(db):
    db.file("tests/test_star.sql", {"trip_gap": TRIP_GAP})


# ---------- OLAP queries ----------

def test_all_olap_queries_run(db):
    """Every business question executes on the fixture without error."""
    queries = sorted((make_fixture.FIXTURE.parents[2] / "sql" / "olap").glob("q*.sql"))
    assert len(queries) == 8
    for query in queries:
        db.file(f"olap/{query.name}")


# ---------- helpers ----------

def open_sql(name: str) -> str:
    return (make_fixture.FIXTURE.parents[2] / "sql" / name).read_text(encoding="utf-8")


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    (lat1, lon1), (lat2, lon2) = a, b
    h = (math.sin(math.radians(lat2 - lat1) / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
         * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0088 * math.asin(math.sqrt(h))
