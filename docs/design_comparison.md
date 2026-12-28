# Design comparison: three ways to store a ship trajectory

This note describes the method of the design comparison (RQ4). It contains no results:
every number is generated into [`results/summary.md`](../results/summary.md) and
[`results/workload/`](../results/workload/) by `make designs compare compare-bench`.

## Question

For one day of cleaned AIS positions and one fixed set of analytical queries, how do three
storage designs compare on **storage**, **query time** and **how far their answers are from
the answers computed on the raw positions**?

## Prior work this follows

This comparison is not a new idea and does not claim to be.

- **TDWbench** (Moussa, Bimonte and Wrembel, 2026) compares a point-based and a cell-based
  trajectory data warehouse schema on Danish Maritime Authority AIS data, at two spatial
  resolutions, and measures storage, query time and query accuracy (RMSE of the cell-based
  answers against the point-based ones). The idea of comparing designs A and B, the use of
  RMSE against the point design, and the way the queries are grouped (spatial join or
  equi-join or no join; grouped or not; numeric or spatial aggregate) all follow that paper.
- **The MobilityDB workshop, chapter "Managing Ship Trajectories (AIS)"** (Zimányi, Sakr and
  others) shows how to load a DMA daily file, build `tgeompoint` sequences per ship and query
  them, and uses EPSG:25832 for DMA data. Design C and the choice of EPSG:25832 for the grid
  follow it. The workshop does only basic cleaning (a coordinate window and one row per ship
  and timestamp), states that thorough cleaning is out of its scope, and does not compare designs.
- **ULB course INFO-H-415 (Advanced Databases)** sets an assignment on MobilityDB with DMA AIS
  data. This project was not written for that course, but it covers similar ground.

What this project adds on its own, on a much smaller scale (one day, one laptop): a third
design (MobilityDB trips) measured on the same queries as the other two; a written definition
of what each design actually computes for each query, so that differences of *definition* are
kept apart from *errors*; a cold-cache measurement next to the warm one; and tests that run
all three designs on a synthetic file with known answers.

## The three designs

| | Design | Table | One row is | Built by |
|---|---|---|---|---|
| A | Point star schema | `dw.fact_position` | one cleaned position report | `sql/41_star_etl.sql` |
| B | Grid-cell visits, 1 km and 5 km cells | `dwb.fact_cell_visit` | one stay of one ship inside one grid cell | `sql/51_design_b_prepare.sql`, `sql/52_design_b_cells.sql` |
| C | MobilityDB trips | `dw.fact_trip` | one trip, stored as a `tgeompoint` sequence | `sql/31_trips.sql`, `sql/41_star_etl.sql` |

All three share `dw.dim_ship` and `dw.dim_time`.

**Design A** keeps every report with its own position, time and reported speed. It has a GiST
index on the position and B-tree indexes on ship, hour and timestamp. It is the reference for
accuracy.

**Design B** lays a square grid over the area in ETRS89 / UTM zone 32N (EPSG:25832), so a cell
is `floor(x / size), floor(y / size)` and no spatial join is needed to find it. Consecutive
reports of a ship inside the same cell collapse into one *visit* with the time of the first
and last report, the number of reports, and the count, sum and maximum of the reported speed.
Storing the sum and the count (not the average) keeps averages exact when visits are added up.
A ship that leaves a cell and returns gets a new visit. A cell belongs to a zone if the centre
of the cell lies in the zone.

**Design C** keeps one continuous path per trip. MobilityDB interpolates linearly between
reports and drops reports that lie exactly on the line between their neighbours. A ship's
track is cut into trips where two reports are more than 30 minutes apart; a piece with a
single report is not a trip and is not stored.

## Zones

`sql/50_zones.sql` defines seven named rectangles in longitude and latitude (Øresund, Great
Belt, Kattegat, Skagerrak, Fehmarn Belt, Bornholm, North Sea). They are analysis windows chosen
for this project, not legal or hydrographic boundaries.

## Workload

Nine queries in `sql/workload/`, one file per design (`.a.sql`, `.b.sql`, `.c.sql`). The
pattern names follow TDWbench.

| | Question | Pattern | A | B | C |
|---|---|---|---|---|---|
| W1 | Reports and average reported speed per zone | spatial join, group, numeric aggregate | yes | yes | no |
| W2 | Different ships per zone | spatial join, group, distinct count | yes | yes | yes |
| W3 | Kilometres sailed inside each zone | spatial join, group, spatial aggregate | yes | yes | yes |
| W4 | Ship-hours spent inside each zone | spatial join, group, temporal aggregate | yes | yes | yes |
| W5 | Different ships per hour of the day | temporal aggregate | yes | yes | yes |
| W6 | Ships per type inside the Øresund window, 07:00–09:00 | spatio-temporal range | yes | yes | yes |
| W7 | When each ship was first seen in the Great Belt window | spatial join, one row per ship | yes | yes | yes |
| W8 | Different ships per 5 km square | grid aggregate | yes | yes | no |
| W9 | Reports and average reported speed per ship type | equi-join, group, numeric aggregate | yes | yes | no |

Design C cannot answer W1 and W9 because a trip stores the path, not the individual reports
or their reported speed, and W8 because it would have to rasterise every trip.

### What each design computes

The three designs do not always compute the same quantity. These are the differences, stated
before any number was measured.

| | Design A (reference) | Design B | Design C |
|---|---|---|---|
| W1, W2, W6 | A report is in a zone if its point is in the zone | A visit is in a zone if the **centre of its cell** is in the zone, so border cells are wholly in or wholly out | W2, W6: a trip counts if its **interpolated path** touches the zone, also between two reports; single-report ships are missing |
| W3 | Each leg between two reports is credited in full to the zone of its **start point** | The path is the chain of **cell centres**; movement inside a cell is not seen | The path is **clipped exactly** at the zone border |
| W4 | Time to the next report, credited to the zone of the report | Time from entering a cell to entering the next | Duration of the path inside the zone, with interpolated entry and exit times |
| W5 | A ship counts in an hour if it **reported** in that hour | A ship counts if a visit **overlaps** the hour | A ship counts if a trip overlaps the hour |
| W7 | Time of the **first report** inside the zone | Start of the first visit to a cell of the zone | **Interpolated crossing** of the zone border |
| W8, W9 | Exact | Exact: no zone border is involved, and 1 km cells nest in 5 km squares | not applicable |

So for design C a difference from A is partly a difference of definition, not an error:
neither "first report inside the zone" nor "interpolated border crossing" is the true moment
the ship crossed the line.

## Measurements

**Accuracy** (`results/workload/accuracy.csv`). Each result group of B and C is matched to the
group of A with the same key. Reported per query, design and measure: groups in A, groups
missing and extra, RMSE, mean and maximum relative difference, and the totals.

**Storage** (`results/workload/storage.csv`). `pg_table_size` and `pg_indexes_size` of every
table of each design. Design B is partitioned by cell size, so each size is measured alone.

**Query time** (`results/workload/timings.csv`, `summary.csv`). The latency is the server's
`Execution Time` from `EXPLAIN (ANALYZE, BUFFERS)`, so client and network time are excluded.

- *Warm:* one unmeasured run, then five measured runs; median and interquartile range.
- *Cold:* before **every** run, `CHECKPOINT`, stop PostgreSQL cleanly, drop the Linux page
  cache of Docker's virtual machine (`sync; echo 3 > /proc/sys/vm/drop_caches` from a
  privileged helper container), start PostgreSQL. Three runs per query and design. Neither
  PostgreSQL nor the operating system holds a table page when the query starts.
- A query that runs longer than 15 minutes is recorded as `TIMEOUT`.
- Hardware, versions, settings and row counts are written to `environment.txt` on every run.
  The server settings are fixed in `docker-compose.yml`, each with its reason.

**Build time** (`results/workload/build_times.csv`). Wall-clock time of each build step.

## Limits

- One day of data and one laptop. Nothing here says how the designs behave at a month of data
  or on a server; TDWbench is the place to look for scale.
- One machine runs both the database and the benchmark client, inside Docker's virtual machine
  with 4 GB of memory.
- Design C was measured without a spatial index: design A has a GiST index on its points, but `dw.fact_trip` has none on `trip` or `traj`, so every zone query on C scans all 4,488 trips. C's times on W2, W3, W4, W6 and W7 should be read with that in mind; the effect of an index on them was not measured.
- The zones are rectangles. Real sea areas have longer, more irregular borders, which would
  raise the border error of design B.
- UTM zone 32N is used for the whole area (2–17 °E), which is wider than the zone; distances
  measured on the grid are slightly stretched at the eastern and western edges.
- Design A is the reference, not the truth. Its own answers depend on how often a ship reports.
- The workload has nine queries chosen by the author. A different mix would weigh the designs
  differently.

## References

- Moussa, R., Bimonte, S. and Wrembel, R. (2026). How to Implement your Trajectory Data
  Warehouse? Design and Evaluation. *Proceedings of the Workshops of the EDBT/ICDT 2026 Joint
  Conference*, Tampere, Finland. CEUR-WS Vol. 4192. <https://ceur-ws.org/Vol-4192/BMDA-paper1.pdf>
- MobilityDB Workshop, chapter "Managing Ship Trajectories (AIS)".
  <https://mobilitydb.github.io/MobilityDB-workshop/master/mobilitydb-workshop.pdf>
- Zimányi, E., Sakr, M. and Lesuisse, A. (2020). MobilityDB: A Mobility Database Based on
  PostgreSQL and PostGIS. *ACM Transactions on Database Systems* 45(4).
- Université libre de Bruxelles, INFO-H-415 Advanced Databases, assignment on MobilityDB and AIS.
  <https://cs.ulb.ac.be/public/_media/teaching/infoh415/assignment_2_-_mobilitydb_-_ais.1.1-fixed.pdf>
