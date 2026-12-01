"""Build the synthetic test fixture tests/fixtures/ais_fixture.csv.

Usage: uv run python tests/make_fixture.py

The fixture is SYNTHETIC. It contains no Danish Maritime Authority data; it only copies
the 26-column header layout of the DMA daily file. Every row is constructed here, so the
effect of every cleaning rule and of trip splitting is known in advance and written down
in EXPECTED below. tests/test_pipeline.py runs the real SQL pipeline on this file and
compares what the database produces with EXPECTED.

What the file contains (all on 26/10/2026, the day dim_time is built for):

  Valid ships
    A 219000001  Class A  60 reports, one per minute from 08:00, heading east at 55.3 N (leaves the
                          Great Belt window of sql/50_zones.sql at 11.2 E),
                          with a 20-minute silence after the 40th report
    B 219000002  Class B  40 reports, one every 2 minutes from 10:00, with a 45-minute
                          silence after the 30th report
    C 219000003  Class A  1 report (a single report cannot form a trip)
    D 265000004  Class A  15 reports, one every 3 minutes from 07:30, moored in the Oresund window

  Deliberate problems, one group per cleaning rule
    rule 1  12 exact copies of ship A reports
    rule 2  8 base-station reports + 3 aid-to-navigation reports
    rule 3  4 reports with MMSI 111000001 + 2 with MMSI 99999
    rule 4  5 reports at latitude 91 (the AIS "not available" code) + 2 at 60.5 N
    rule 5  3 extra ship B reports that share a second with an existing ship B report
            but give a slightly different position
    rule 6  1 ship A report moved one degree north (about 111 km in one minute)
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ais_fixture.csv"

HEADER = ["# Timestamp", "Type of mobile", "MMSI", "Latitude", "Longitude", "Navigational status",
          "ROT", "SOG", "COG", "Heading", "IMO", "Callsign", "Name", "Ship type", "Cargo type",
          "Width", "Length", "Type of position fixing device", "Draught", "Destination", "ETA",
          "Data source type", "A", "B", "C", "D"]

DAY = datetime(2026, 10, 26)
SHIP_A, SHIP_B, SHIP_C, SHIP_D = 219000001, 219000002, 219000003, 265000004
JUMP_INDEX = 20          # which ship A report is moved north (rule 6)
A_LAT, A_LON0, A_LON_STEP = 55.3, 11.0, 0.005   # ship A: 0.005 degrees of longitude per minute

# What the pipeline must produce from this file. Derived by hand from the lists above.
EXPECTED = {
    "raw_rows": 155,
    # (rule name, rows removed), in the order the rules run
    "cleaning": [
        ("typed_copy", 0),
        ("exact_duplicates", 12),
        ("non_vessel_transmitter", 11),
        ("invalid_ship_mmsi", 6),
        ("outside_study_area", 7),
        ("same_ship_same_second", 3),
        ("position_jumps", 1),
    ],
    "clean_rows": 115,
    "clean_ships": 4,
    # gap in minutes -> trips, single-report pieces, reports inside trips
    "trips": {
        10: {"trips": 5, "single_point": 1, "points_in_trips": 114},
        30: {"trips": 4, "single_point": 1, "points_in_trips": 114},
    },
    "star": {"dim_ship": 4, "dim_time": 24, "dim_cell": 1440, "dim_nav_status": 4,
             "fact_position": 115, "fact_trip": 4},
}


def row(ts: datetime, mobile: str, mmsi: int, lat: float, lon: float, nav: str = "Unknown value",
        sog: str = "", cog: str = "", name: str = "", ship_type: str = "Undefined",
        width: str = "", length: str = "") -> list[str]:
    return [ts.strftime("%d/%m/%Y %H:%M:%S"), mobile, str(mmsi), f"{lat:.6f}", f"{lon:.6f}", nav,
            "", sog, cog, "", "Unknown", "Unknown", name, ship_type, "", width, length,
            "Undefined", "", "Unknown", "", "AIS", "", "", "", ""]


def ship_a_times() -> list[datetime]:
    first = [DAY.replace(hour=8) + timedelta(minutes=i) for i in range(40)]          # 08:00-08:39
    second = [first[-1] + timedelta(minutes=20 + i) for i in range(20)]              # 08:59-09:18
    return first + second


def ship_a_positions() -> list[tuple[float, float]]:
    """Where ship A really is at each report, ignoring the injected jump."""
    return [(A_LAT, A_LON0 + A_LON_STEP * i) for i in range(60)]


def build_rows() -> list[list[str]]:
    rows: list[tuple[datetime, int, list[str]]] = []   # (timestamp, insertion order, row)

    def add(r: list[str], ts: datetime) -> None:
        rows.append((ts, len(rows), r))

    # Ship A, with one report moved one degree north.
    a_rows = []
    for i, (ts, (lat, lon)) in enumerate(zip(ship_a_times(), ship_a_positions())):
        if i == JUMP_INDEX:
            lat += 1.0
        r = row(ts, "Class A", SHIP_A, lat, lon, "Under way using engine", "10.0", "90.0",
                "FIXTURE CARGO", "Cargo", "20", "120")
        a_rows.append((ts, r))
        add(r, ts)

    # Ship B, plus 3 conflicting reports in the same second (added after the originals,
    # so the original has the lower row number and is the one kept).
    b_first = [DAY.replace(hour=10) + timedelta(minutes=2 * i) for i in range(30)]   # 10:00-10:58
    b_second = [b_first[-1] + timedelta(minutes=45 + 2 * i) for i in range(10)]      # 11:43-12:01
    b_times = b_first + b_second
    for i, ts in enumerate(b_times):
        add(row(ts, "Class B", SHIP_B, 56.0 + 0.002 * i, 12.0, "Under way sailing", "5.0", "0.0",
                "FIXTURE SAIL", "Sailing", "4", "12"), ts)
    for i in (3, 12, 33):
        add(row(b_times[i], "Class B", SHIP_B, 56.0 + 0.002 * i + 0.0001, 12.0001,
                "Under way sailing", "5.0", "0.0", "FIXTURE SAIL", "Sailing", "4", "12"), b_times[i])

    # Ship C: one report only.
    ts = DAY.replace(hour=13)
    add(row(ts, "Class A", SHIP_C, 57.0, 10.0, name="FIXTURE SINGLE", ship_type="Tanker"), ts)

    # Ship D: moored, same position every 3 minutes.
    for i in range(15):
        ts = DAY.replace(hour=7, minute=30) + timedelta(minutes=3 * i)
        add(row(ts, "Class A", SHIP_D, 55.7, 12.6, "Moored", "0.0", "", "FIXTURE MOORED",
                "Passenger", "10", "60"), ts)

    # Rule 1: 12 exact copies of ship A reports (not the moved one).
    for i in (0, 1, 2, 5, 8, 13, 30, 35, 41, 45, 50, 59):
        ts, r = a_rows[i]
        add(list(r), ts)

    # Rule 2: transmitters that are not ships.
    for i in range(8):
        ts = DAY.replace(hour=6) + timedelta(minutes=10 * i)
        add(row(ts, "Base Station", 2190001, 55.5, 9.5), ts)
    for i in range(3):
        ts = DAY.replace(hour=7) + timedelta(minutes=10 * i)
        add(row(ts, "AtoN", 992190001, 55.6, 9.6), ts)

    # Rule 3: MMSIs that cannot be ships.
    for i in range(4):
        ts = DAY.replace(hour=15) + timedelta(minutes=i)
        add(row(ts, "Class A", 111000001, 55.2, 10.2, "Under way using engine", "8.0", "45.0"), ts)
    for i in range(2):
        ts = DAY.replace(hour=16) + timedelta(minutes=i)
        add(row(ts, "Class A", 99999, 55.3, 10.3, "Under way using engine", "8.0", "45.0"), ts)

    # Rule 4: positions outside the study area (53-59 N, 2-17 E).
    for i in range(5):
        ts = DAY.replace(hour=17) + timedelta(minutes=i)
        add(row(ts, "Class B", 219000005, 91.0, 0.0), ts)
    for i in range(2):
        ts = DAY.replace(hour=18) + timedelta(minutes=i)
        add(row(ts, "Class A", 219000006, 60.5, 10.0, "Under way using engine", "12.0", "0.0"), ts)

    # The real file is in time order. Sort by time, keeping insertion order within a second.
    rows.sort(key=lambda item: (item[0], item[1]))
    return [r for _, _, r in rows]


def render() -> str:
    """The fixture file as text (LF line endings)."""
    import io
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(build_rows())
    return buffer.getvalue()


def main() -> int:
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(render(), encoding="utf-8", newline="\n")
    print(f"Wrote {FIXTURE} ({len(build_rows())} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
