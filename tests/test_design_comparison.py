"""Tests for the design comparison: grid-cell design B and the shared workload.

Built on the same fixture database as test_pipeline.py. The fixture sends ship A east
through the Great Belt window (it leaves the window at 11.2 E) and moors ship D inside
the Oresund window from 07:30, so the zone queries have known answers.
"""

from __future__ import annotations

import math
import sys
from datetime import timezone

import pytest

import make_fixture
from conftest import REPO_ROOT, TEST_DB, TRIP_GAP
from make_fixture import A_LAT, A_LON0, A_LON_STEP, EXPECTED, JUMP_INDEX, SHIP_A

sys.path.insert(0, str(REPO_ROOT / "benchmarks"))
import workload  # noqa: E402

GREAT_BELT_EAST = 11.2      # east edge of the Great Belt window in sql/50_zones.sql


@pytest.fixture(scope="module")
def designs(db, monkeypatch_module, tmp_path_factory):
    """Zones and design B (1 km and 5 km) on top of the star schema; workload answers."""
    monkeypatch_module.setenv("POSTGRES_DB", TEST_DB)
    monkeypatch_module.setattr(workload, "OUT", tmp_path_factory.mktemp("workload"))
    db.file("50_zones.sql")
    db.file("51_design_b_prepare.sql", {"trip_gap": TRIP_GAP})
    db.file("52_design_b_cells.sql", {"cell_m": 1000})
    db.file("52_design_b_cells.sql", {"cell_m": 5000})
    db.psql(["-c", "CREATE INDEX IF NOT EXISTS fact_position_geom_gist ON dw.fact_position USING gist (geom)"])
    workload.results()
    return db


@pytest.fixture(scope="module")
def monkeypatch_module():
    patcher = pytest.MonkeyPatch()
    yield patcher
    patcher.undo()


def answer(query: str, design: str) -> list[dict[str, str]]:
    import csv
    with (workload.OUT / "outputs" / design / f"{query}.csv").open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def haversine_km(lat: float, lon1: float, lon2: float) -> float:
    h = math.cos(math.radians(lat)) ** 2 * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


# ---------- design B ----------

def test_sql_design_b_checks_pass(designs):
    designs.file("tests/test_design_b.sql")


@pytest.mark.parametrize("cell_m", [1000, 5000])
def test_cell_visits_cover_every_position(designs, cell_m):
    total = designs.scalar(f"SELECT sum(n_points) FROM dwb.fact_cell_visit WHERE cell_size_m = {cell_m}")
    assert int(total) == EXPECTED["clean_rows"]


def test_moored_ship_is_one_visit(designs):
    """15 reports at one position collapse into a single cell visit at both cell sizes."""
    rows = designs.rows("""
        SELECT v.cell_size_m, count(*), sum(v.n_points)
        FROM dwb.fact_cell_visit v JOIN dw.dim_ship s USING (ship_key)
        WHERE s.mmsi = 265000004 GROUP BY 1 ORDER BY 1""")
    assert rows == [["1000", "1", "15"], ["5000", "1", "15"]]


def test_smaller_cells_give_more_visits(designs):
    n1000, n5000 = (int(designs.scalar(
        f"SELECT count(*) FROM dwb.fact_cell_visit WHERE cell_size_m = {m}")) for m in (1000, 5000))
    assert n1000 > n5000 > 0


def test_rebuilding_one_cell_size_is_repeatable(designs):
    before = designs.scalar("SELECT count(*) FROM dwb.fact_cell_visit WHERE cell_size_m = 1000")
    designs.file("52_design_b_cells.sql", {"cell_m": 1000})
    assert designs.scalar("SELECT count(*) FROM dwb.fact_cell_visit WHERE cell_size_m = 1000") == before
    assert designs.scalar("SELECT count(*) FROM dwb.fact_cell_visit WHERE cell_size_m = 5000") != "0"


# ---------- the workload ----------

def test_every_query_has_a_design_a_version_and_runs_on_every_design(designs):
    for query in workload.QUERIES:
        assert workload.load_sql(query, "A") is not None
        for design in workload.DESIGNS:
            if workload.load_sql(query, design) is None:
                assert (query, design) in workload.NOT_APPLICABLE
            else:
                assert (workload.OUT / "outputs" / design / f"{query}.csv").exists()


@pytest.mark.parametrize("query", ["w8_ships_per_5km_cell", "w9_avg_speed_per_ship_type"])
@pytest.mark.parametrize("design", ["B1000", "B5000"])
def test_design_b_is_exact_where_no_zone_border_is_involved(designs, query, design):
    got, want = answer(query, design), answer(query, "A")
    assert len(got) == len(want) > 0
    for g, w in zip(got, want):
        assert g.keys() == w.keys()
        for column in w:
            if column == "ship_type" or w[column] == "":
                assert g[column] == w[column]
            else:
                assert float(g[column]) == pytest.approx(float(w[column]))


def test_distance_in_great_belt_design_a_credits_whole_legs(designs):
    """A credits each leg to the zone of its start point: the last start point inside
    the window is the report at exactly 11.2 E, whose leg ends 0.005 degrees further east."""
    km = float(next(r for r in answer("w3_distance_per_zone", "A") if r["zone_name"] == "Great Belt")["distance_km"])
    assert km == pytest.approx(haversine_km(A_LAT, A_LON0, GREAT_BELT_EAST + A_LON_STEP), rel=0.005)


def test_distance_in_great_belt_design_c_clips_at_the_border(designs):
    km = float(next(r for r in answer("w3_distance_per_zone", "C") if r["zone_name"] == "Great Belt")["distance_km"])
    assert km == pytest.approx(haversine_km(A_LAT, A_LON0, GREAT_BELT_EAST), rel=0.005)


def test_first_seen_in_great_belt_is_ship_a_at_0800(designs):
    first = make_fixture.ship_a_times()[0].replace(tzinfo=timezone.utc).timestamp()
    for design in workload.DESIGNS:
        rows = answer("w7_first_entry_great_belt", design)
        assert [(int(r["mmsi"]), float(r["first_seen_epoch"])) for r in rows] == [(SHIP_A, first)]


def test_ships_in_oresund_window_is_the_moored_passenger_ship(designs):
    for design in workload.DESIGNS:
        assert answer("w6_ships_in_window_by_type", design) == [{"ship_type": "Passenger", "ships": "1"}]


def test_accuracy_report_covers_every_query_and_design(designs):
    import csv
    with (workload.OUT / "accuracy.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    covered = {(r["query"], r["design"]) for r in rows}
    assert covered == {(q, d) for q in workload.QUERIES for d in workload.DESIGNS if d != "A"}
    exact = [r for r in rows if r["query"] == "w9_avg_speed_per_ship_type" and r["design"] != "C"]
    assert exact and all(float(r["rmse"]) == 0 for r in exact)


def test_jump_report_is_not_in_any_design(designs):
    """The removed position jump (one degree north) must not appear in the grid design."""
    assert JUMP_INDEX > 0
    north = designs.scalar("""
        SELECT count(*) FROM dwb.position_xy p JOIN dw.dim_ship s USING (ship_key)
        WHERE s.mmsi = 219000001 AND p.y > 6200000""")     # 56 N is about y = 6,206,000 m in UTM 32N
    assert north == "0"
