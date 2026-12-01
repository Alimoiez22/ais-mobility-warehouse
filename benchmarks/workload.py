"""Design comparison: one workload, three ways to store the same ship positions.

Usage:
  uv run python benchmarks/workload.py build      build designs B (and zones, GiST index), timed
  uv run python benchmarks/workload.py results    run every query on every design, save the
                                                  answers, and measure each design against A
  uv run python benchmarks/workload.py bench      time every query: warm runs, then cold runs
  uv run python benchmarks/workload.py storage    size of each design on disk

Designs
  A      dw.fact_position      one row per position report (the star schema), GiST on geom
  B1000  dwb.fact_cell_visit   one row per visit of a ship to a 1 km grid cell
  B5000  dwb.fact_cell_visit   the same with 5 km cells
  C      dw.fact_trip          one row per trip, stored as a MobilityDB tgeompoint

Queries: sql/workload/<query>.<a|b|c>.sql. The b file takes the cell size as :cell_m.
A query that a design cannot answer has no file for it and is listed in NOT_APPLICABLE.

Accuracy: design A is the reference because it stores every cleaned report unchanged.
For B and C each result group is matched to A's group by its key columns; the script
reports missing and extra groups and, per measure, RMSE and relative error. For design C
several differences are differences of DEFINITION (interpolated path against discrete
reports), not mistakes; each c.sql file says which.

Timing protocol
  warm  `--warmups` unmeasured runs, then `--runs` measured runs of
        EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON); the latency is the server's Execution Time.
  cold  before EACH single run: CHECKPOINT, stop PostgreSQL cleanly, drop the Linux page
        cache of Docker's virtual machine (sync; echo 3 > /proc/sys/vm/drop_caches, from
        a privileged helper container), start PostgreSQL. So neither PostgreSQL's shared
        buffers nor the operating system holds any table page. `--cold-runs` runs each.
  A query that exceeds --timeout-s is recorded as TIMEOUT, never dropped.

Outputs (results/workload/)
  outputs/<design>/<query>.csv   the answer of every query on every design
  accuracy.csv                   each design against design A
  timings.csv, summary.csv       every measured run; median and IQR per design and query
  plans/<design>_<query>.json    the last warm EXPLAIN plan
  storage.csv                    bytes per design (tables and indexes)
  build_times.csv                how long each build step took
  environment.txt                hardware, software and settings of the run
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import platform
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import dbutil  # noqa: E402

ROOT = dbutil.REPO_ROOT
SQL_DIR = ROOT / "sql" / "workload"
OUT = Path(os.environ.get("WORKLOAD_OUT", ROOT / "results" / "workload"))

# design -> (query file suffix, cell size or None)
DESIGNS: dict[str, tuple[str, int | None]] = {
    "A": ("a", None), "B1000": ("b", 1000), "B5000": ("b", 5000), "C": ("c", None)}

# query -> key columns; every other column is a measure
QUERIES: dict[str, list[str]] = {
    "w1_reports_per_zone": ["zone_name"],
    "w2_ships_per_zone": ["zone_name"],
    "w3_distance_per_zone": ["zone_name"],
    "w4_ship_hours_per_zone": ["zone_name"],
    "w5_ships_per_hour": ["hour"],
    "w6_ships_in_window_by_type": ["ship_type"],
    "w7_first_entry_great_belt": ["mmsi"],
    "w8_ships_per_5km_cell": ["cx5", "cy5"],
    "w9_avg_speed_per_ship_type": ["ship_type"],
}

NOT_APPLICABLE = {
    ("w1_reports_per_zone", "C"): "a trip stores the path, not the individual reports or their reported speed",
    ("w8_ships_per_5km_cell", "C"): "needs a grid; rasterising every trip is a different, much heavier operation",
    ("w9_avg_speed_per_ship_type", "C"): "a trip stores the path, not the reported speed of each report",
}

# What is stored for each design (tables with all their indexes).
STORAGE = {
    "A": ["dw.fact_position", "dw.dim_ship", "dw.dim_time", "dw.dim_cell", "dw.dim_nav_status"],
    "B1000": ["dwb.fact_cell_visit_1000", "dwb.dim_cell_1000", "dwb.cell_zone_1000"],
    "B5000": ["dwb.fact_cell_visit_5000", "dwb.dim_cell_5000", "dwb.cell_zone_5000"],
    "C": ["dw.fact_trip"],
}
SHARED = {"B1000": ["dw.dim_ship", "dw.dim_time"], "B5000": ["dw.dim_ship", "dw.dim_time"],
          "C": ["dw.dim_ship", "dw.dim_time"]}
GIST_A = "fact_position_geom_gist"


# ---------- helpers ----------

def load_sql(query: str, design: str) -> str | None:
    """The SQL text of one query for one design, or None if the design cannot answer it."""
    suffix, cell_m = DESIGNS[design]
    path = SQL_DIR / f"{query}.{suffix}.sql"
    if not path.exists():
        return None
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("--")]
    sql = "\n".join(lines).strip().rstrip(";")
    if cell_m is not None:
        sql = re.sub(r":cell_m\b", str(cell_m), sql)
    return sql


def run_sql_file(name: str, variables: dict[str, object] | None = None) -> float:
    """Run sql/<name> inside the container; return the elapsed seconds."""
    args: list[str] = []
    for key, value in (variables or {}).items():
        args += ["-v", f"{key}={value}"]
    start = time.perf_counter()
    dbutil.run([*args, "-f", f"/sql/{name}"])
    return time.perf_counter() - start


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def compose(*args: str) -> None:
    subprocess.run(["docker", "compose", *args], cwd=ROOT, check=True, capture_output=True)


def environment() -> str:
    lines = [f"measured_at_utc: {time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())}",
             f"git_commit: {git_commit()}",
             f"host_os: {platform.platform()}",
             f"host_cpu: {platform.processor() or platform.machine()}"]
    info = subprocess.run(["docker", "info", "--format",
                           "docker_cpus: {{.NCPU}}\ndocker_mem_bytes: {{.MemTotal}}\ndocker_kernel: {{.KernelVersion}}"],
                          capture_output=True, text=True).stdout.strip()
    lines.append(info or "docker info: not available")
    lines.append("server: " + dbutil.scalar("SELECT version()"))
    lines.append("postgis: " + dbutil.scalar("SELECT postgis_lib_version()"))
    lines.append("mobilitydb: " + dbutil.scalar("SELECT extversion FROM pg_extension WHERE extname = 'mobilitydb'"))
    for setting in ("shared_buffers", "work_mem", "maintenance_work_mem", "effective_cache_size",
                    "max_parallel_workers_per_gather", "random_page_cost", "jit"):
        lines.append(f"{setting}: " + dbutil.scalar(f"SHOW {setting}"))
    for table in ("dw.fact_position", "dw.fact_trip", "dwb.fact_cell_visit_1000", "dwb.fact_cell_visit_5000"):
        lines.append(f"rows_in_{table}: " + dbutil.scalar(f"SELECT count(*) FROM {table}"))
    return "\n".join(lines) + "\n"


def git_commit() -> str:
    out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return out.stdout.strip() or "unknown"


# ---------- build ----------

def build(trip_gap: int, cells: list[int]) -> None:
    """Build what the comparison needs on top of the star schema, timing each step."""
    rows = []

    def step(label: str, design: str, seconds: float) -> None:
        rows.append({"step": label, "design": design, "seconds": round(seconds, 1)})
        print(f"   {label}: {seconds:,.1f} s")

    if dbutil.scalar(f"SELECT count(*) FROM pg_indexes WHERE schemaname='dw' AND indexname='{GIST_A}'") == "0":
        start = time.perf_counter()
        dbutil.run(["-c", f"CREATE INDEX {GIST_A} ON dw.fact_position USING gist (geom)"])
        step("GiST index on fact_position.geom", "A", time.perf_counter() - start)
    step("zones (50_zones.sql)", "all", run_sql_file("50_zones.sql"))
    step("project positions to UTM, number track pieces (51)", "B", run_sql_file(
        "51_design_b_prepare.sql", {"trip_gap": trip_gap}))
    for cell_m in cells:
        step(f"cell visits, {cell_m} m (52)", f"B{cell_m}", run_sql_file(
            "52_design_b_cells.sql", {"cell_m": cell_m}))
    run_sql_file("tests/test_design_b.sql")
    dbutil.run(["-c", "VACUUM ANALYZE dw.fact_position"])
    write_csv(OUT / "build_times.csv", rows)


# ---------- results and accuracy ----------

def results() -> None:
    accuracy = []
    for query, keys in QUERIES.items():
        answers: dict[str, list[dict[str, str]]] = {}
        for design in DESIGNS:
            sql = load_sql(query, design)
            if sql is None:
                continue
            rows = dbutil.query_csv(sql)
            answers[design] = rows
            out = OUT / "outputs" / design / f"{query}.csv"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(dbutil.run(["--csv", "-c", sql]), encoding="utf-8", newline="\n")
            print(f"   {query} on {design}: {len(rows)} rows")
        accuracy += compare(query, keys, answers)
    for (query, design), reason in NOT_APPLICABLE.items():
        accuracy.append({"query": query, "design": design, "measure": "", "groups_ref": "", "groups": "",
                         "missing": "", "extra": "", "rmse": "", "mean_abs_rel_err_pct": "",
                         "max_abs_rel_err_pct": "", "total_ref": "", "total": "", "note": f"N/A: {reason}"})
    accuracy.sort(key=lambda r: (r["query"], r["design"], r["measure"]))
    write_csv(OUT / "accuracy.csv", accuracy)
    print("Wrote results/workload/accuracy.csv")


def compare(query: str, keys: list[str], answers: dict[str, list[dict[str, str]]]) -> list[dict]:
    """Measure every design's answer to one query against design A's answer."""
    def index(rows: list[dict[str, str]]) -> dict[tuple, dict[str, str]]:
        return {tuple(r[k] for k in keys): r for r in rows}

    ref = index(answers["A"])
    measures = [c for c in answers["A"][0] if c not in keys] if answers["A"] else []
    out = []
    for design, rows in answers.items():
        if design == "A":
            continue
        got = index(rows)
        matched = [k for k in ref if k in got]
        for measure in measures:
            pairs = [(float(ref[k][measure]), float(got[k][measure])) for k in matched
                     if ref[k][measure] != "" and got[k][measure] != ""]
            errors = [g - r for r, g in pairs]
            rel = [abs(g - r) / abs(r) * 100 for r, g in pairs if r != 0]
            out.append({
                "query": query, "design": design, "measure": measure,
                "groups_ref": len(ref), "groups": len(got),
                "missing": len(ref) - len(matched), "extra": len(got) - len(matched),
                "rmse": fmt(math.sqrt(sum(e * e for e in errors) / len(errors))) if errors else "",
                "mean_abs_rel_err_pct": fmt(sum(rel) / len(rel)) if rel else "",
                "max_abs_rel_err_pct": fmt(max(rel)) if rel else "",
                "total_ref": fmt(sum(r for r, _ in pairs)), "total": fmt(sum(g for _, g in pairs)),
                "note": "",
            })
    return out


def fmt(x: float) -> str:
    return f"{x:.6g}"


# ---------- timing ----------

def explain(sql: str, timeout_s: int) -> dict | None:
    """One EXPLAIN ANALYZE run; None if the statement timed out."""
    try:
        out = dbutil.run(["-A", "-t", "-c", f"SET statement_timeout = '{timeout_s}s'",
                          "-c", f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql}"])
    except RuntimeError as exc:
        if "statement timeout" in str(exc):
            return None
        raise
    return json.loads(out)[0]


def cold_restart() -> None:
    """Empty PostgreSQL's buffers and the operating system's page cache."""
    dbutil.run(["-c", "CHECKPOINT"])
    compose("stop", "-t", "300", "db")        # clean shutdown: UNLOGGED tables survive
    subprocess.run(["docker", "run", "--rm", "--privileged", "alpine", "sh", "-c",
                    "sync; echo 3 > /proc/sys/vm/drop_caches"], check=True, capture_output=True)
    compose("up", "-d", "--wait", "db")


def bench(runs: int, warmups: int, cold_runs: int, timeout_s: int, only: list[str] | None) -> None:
    (OUT / "plans").mkdir(parents=True, exist_ok=True)
    (OUT / "environment.txt").write_text(environment(), encoding="utf-8", newline="\n")
    run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    commit = git_commit()
    timings: list[dict] = []
    jobs = [(q, d, load_sql(q, d)) for q in QUERIES for d in DESIGNS if not only or q in only]
    jobs = [(q, d, sql) for q, d, sql in jobs if sql is not None]

    def record(query: str, design: str, cache: str, run_no: int, plan: dict | None) -> None:
        top = plan["Plan"] if plan else {}
        timings.append({
            "run_id": run_id, "git_commit": commit, "design": design, "query": query,
            "cache_state": cache, "run": run_no,
            "status": "OK" if plan else "TIMEOUT",
            "execution_ms": round(plan["Execution Time"], 3) if plan else "",
            "planning_ms": round(plan["Planning Time"], 3) if plan else "",
            "shared_hit_blocks": top.get("Shared Hit Blocks", ""),
            "shared_read_blocks": top.get("Shared Read Blocks", ""),
        })

    print("== warm runs")
    for query, design, sql in jobs:
        plan = None
        timed_out = False
        for _ in range(warmups):
            if explain(sql, timeout_s) is None:
                timed_out = True
                break
        for run_no in range(1, runs + 1):
            plan = None if timed_out else explain(sql, timeout_s)
            record(query, design, "warm", run_no, plan)
            if plan is None:
                break
        if plan:
            (OUT / "plans" / f"{design}_{query}.json").write_text(
                json.dumps(plan, indent=2), encoding="utf-8", newline="\n")
        ms = [t["execution_ms"] for t in timings
              if (t["query"], t["design"], t["cache_state"], t["status"]) == (query, design, "warm", "OK")]
        print(f"   {query} on {design}: " + (f"median {statistics.median(ms):,.1f} ms" if ms else "TIMEOUT"))
        write_csv(OUT / "timings.csv", timings)

    if cold_runs:
        print("== cold runs (PostgreSQL restarted and page cache dropped before every run)")
        for query, design, sql in jobs:
            for run_no in range(1, cold_runs + 1):
                cold_restart()
                record(query, design, "cold", run_no, explain(sql, timeout_s))
            last = timings[-1]
            print(f"   {query} on {design}: {last['execution_ms'] or 'TIMEOUT'} ms")
            write_csv(OUT / "timings.csv", timings)

    summarise(timings)


def summarise(timings: list[dict]) -> None:
    summary = []
    seen = sorted({(t["query"], t["design"], t["cache_state"]) for t in timings})
    for query, design, cache in seen:
        rows = [t for t in timings if (t["query"], t["design"], t["cache_state"]) == (query, design, cache)]
        ms = sorted(t["execution_ms"] for t in rows if t["status"] == "OK")
        entry = {"query": query, "design": design, "cache_state": cache, "runs": len(ms),
                 "timeouts": sum(t["status"] == "TIMEOUT" for t in rows),
                 "median_ms": "", "q1_ms": "", "q3_ms": "", "iqr_ms": "", "min_ms": "", "max_ms": ""}
        if len(ms) >= 2:
            q1, med, q3 = statistics.quantiles(ms, n=4, method="inclusive")
            entry.update(median_ms=round(med, 3), q1_ms=round(q1, 3), q3_ms=round(q3, 3),
                         iqr_ms=round(q3 - q1, 3), min_ms=ms[0], max_ms=ms[-1])
        elif ms:
            entry.update(median_ms=ms[0], min_ms=ms[0], max_ms=ms[0])
        summary.append(entry)
    base = {(s["query"], s["cache_state"]): s["median_ms"] for s in summary if s["design"] == "A"}
    for s in summary:
        ref = base.get((s["query"], s["cache_state"]))
        s["speedup_vs_A"] = round(ref / s["median_ms"], 2) if ref and s["median_ms"] else ""
    write_csv(OUT / "summary.csv", summary)
    print("Wrote results/workload/timings.csv and summary.csv")


# ---------- storage ----------

def storage() -> None:
    rows = []
    for design, tables in STORAGE.items():
        for table in tables:
            heap, indexes, n = dbutil.run(["-A", "-t", "-F", "|", "-c", f"""
                SELECT pg_table_size('{table}'), pg_indexes_size('{table}'),
                       (SELECT count(*) FROM {table})"""]).strip().split("|")
            rows.append({"design": design, "table": table, "rows": n,
                         "table_bytes": heap, "index_bytes": indexes,
                         "total_bytes": int(heap) + int(indexes)})
    write_csv(OUT / "storage.csv", rows)
    totals = []
    for design in STORAGE:
        own = [r for r in rows if r["design"] == design]
        fact = own[0]
        totals.append({
            "design": design, "fact_table": fact["table"], "fact_rows": fact["rows"],
            "fact_table_bytes": fact["table_bytes"], "fact_index_bytes": fact["index_bytes"],
            "design_total_bytes": sum(r["total_bytes"] for r in own),
            "shared_dimensions_also_needed": " ".join(SHARED.get(design, [])),
        })
    write_csv(OUT / "storage_summary.csv", totals)
    print("Wrote results/workload/storage.csv and storage_summary.csv")


def main() -> int:
    parser = argparse.ArgumentParser(description="Design comparison workload")
    parser.add_argument("mode", choices=["build", "results", "bench", "storage"])
    parser.add_argument("--trip-gap", type=int, default=int(os.environ.get("TRIP_GAP", 30)))
    parser.add_argument("--cells", type=int, nargs="+", default=[1000, 5000])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--cold-runs", type=int, default=3)
    parser.add_argument("--timeout-s", type=int, default=900)
    parser.add_argument("--only", nargs="+", help="run only these queries")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.mode == "build":
        build(args.trip_gap, args.cells)
    elif args.mode == "results":
        results()
    elif args.mode == "bench":
        bench(args.runs, args.warmups, args.cold_runs, args.timeout_s, args.only)
    else:
        storage()
    return 0


if __name__ == "__main__":
    sys.exit(main())
