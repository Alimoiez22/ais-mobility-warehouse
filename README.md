# AIS Mobility Data Warehouse

**[Project report (PDF)](report/Project_Report.pdf)** · [read it on GitHub](report/Project_Report.md)

A reproducible spatiotemporal data warehouse built from one day of real ship-tracking data: **15.8 million AIS position reports** from Danish waters, cleaned with logged rules, turned into ship trips with MobilityDB, modelled as a star schema, queried with OLAP SQL, and used to benchmark spatial indexes.

![PostgreSQL 18](https://img.shields.io/badge/PostgreSQL-18-336791) ![PostGIS 3.6](https://img.shields.io/badge/PostGIS-3.6-5a8f29) ![MobilityDB 1.3](https://img.shields.io/badge/MobilityDB-1.3-1f6feb) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ed) ![Python 3.12](https://img.shields.io/badge/Python-3.12-3776ab) ![License: MIT](https://img.shields.io/badge/License-MIT-lightgrey)

**[Live dashboard](https://alimoiez22.github.io/ais-mobility-warehouse/)** · [Report](docs/report/report.md) · [Design comparison method](docs/design_comparison.md) · [Decision log](docs/decisions.md) · [Generated summary](results/summary.md)

[![ci](https://github.com/Alimoiez22/ais-mobility-warehouse/actions/workflows/ci.yml/badge.svg)](https://github.com/Alimoiez22/ais-mobility-warehouse/actions/workflows/ci.yml)

[![Dashboard: 1,957 ship trips around Denmark on 26 October 2026](docs/figures/dashboard.png)](https://alimoiez22.github.io/ais-mobility-warehouse/)

## Key results

All numbers are produced from the raw file by `make all` (the RQ4 query times by `make compare-bench`) and stored in [`results/`](results/).

| | Result |
|---|---|
| **Data** | 26 Oct 2026, Danish Maritime Authority: 15,808,081 raw reports, 26 columns, 2.86 GB CSV |
| **RQ1: data quality** | 6 cleaning rules removed 6,662,688 reports (42.1%); 9,145,393 kept. The largest problem by far: **38.4% of raw rows are exact duplicates** |
| **RQ2: OLAP on a star schema** | 2 fact tables (9.1 M positions, 4,488 trips) and 4 dimensions answer all 8 business questions (ROLLUP, CUBE, spatial window, temporal window, proximity, ranking) |
| **RQ3: spatial indexes** | With no index a small-area query took 800 ms. A GiST index made it **12.6×** faster (63 ms) although it still had to read 38,131 pages, because the matching rows are scattered over the table; GiST on a spatially sorted copy read 841 pages and was **99×** faster (8.1 ms). For 10-nearest-ship search GiST was about 4,200× faster; with SP-GiST the planner chose a full table scan. An earlier run with PostgreSQL's default 128 MB buffer cache gave only 2.0× for plain GiST on the same plan: [both runs are kept](results/bench_2026-11-03_default_settings/) |
| **RQ4: three storage designs** | The same day takes 1,851 MB as 9.1 M points (A), 36 MB as 196,650 visits to 1 km cells and 8 MB as 45,161 visits to 5 km cells (B), and 224 MB as 4,488 MobilityDB trips (C). On nine queries, warm cache, B was 21–67× (1 km) and 83–469× (5 km) faster than A. B gave exactly A's answers on the three queries with no zone border (ships per hour, ships per 5 km square, speed per ship type) but was about 25% off on distance sailed per zone, where C was within 0.5%. C, measured without a spatial index, was slower than A on two of its six queries. [Tables](results/summary.md#rq4-three-ways-to-store-the-same-positions) |

## Research questions

- **RQ1:** What data-quality problems exist in raw AIS data, and how many rows does each cleaning rule remove?
- **RQ2:** Can a multidimensional model (MultiDim, Vaisman & Zimányi) answer realistic maritime questions with OLAP queries?
- **RQ3:** How much do spatial indexes (none vs GiST vs SP-GiST) change query latency? Five timed runs after two warm-ups, median and IQR, `EXPLAIN (ANALYZE, BUFFERS)` plans saved.
- **RQ4:** For the same day and the same nine queries, how do three storage designs compare on storage, query time and distance from the raw-position answers: a point star schema (A), grid-cell visits at 1 km and 5 km (B), and MobilityDB trips (C)? Warm and cold cache. Method: [`docs/design_comparison.md`](docs/design_comparison.md).

## Architecture

```mermaid
flowchart LR
    A[DMA AIS zip<br/>aisdk-2026-10-26] -->|make download<br/>SHA-256 pinned| B[data/*.csv<br/>2.86 GB]
    B -->|make load<br/>COPY, all TEXT| C[(staging.ais_raw<br/>15.8 M rows)]
    C -->|make profile| P[results/profile.md]
    C -->|make clean<br/>6 logged rules + tests| D[(clean.ais<br/>9.1 M rows)]
    D -->|make trips<br/>MobilityDB tgeompoint| E[(mobility.trips)]
    D -->|make star| F[(dw: fact_position<br/>fact_trip + 4 dims)]
    E --> F
    F -->|make olap| G[results/olap/]
    F -->|make bench<br/>none / GiST / SP-GiST / sorted| H[results/bench/]
    G --> S[results/summary.md]
    H --> S
    F -->|make dashboard| W[docs/index.html<br/>self-contained page]
    subgraph Docker: PostgreSQL 18 + PostGIS + MobilityDB
        C
        D
        E
        F
    end
```

## Pipeline

| Step | Command | What it does | Output |
|---|---|---|---|
| Setup | `make init` | Start the database container (image pinned by digest), enable PostGIS and MobilityDB | database `ais` |
| Download | `make download` | Fetch one day, verify the SHA-256 in `data.lock.json`, unzip | `data/` (not committed) |
| Load | `make load` | Stream the CSV into an all-TEXT staging table | `results/staging_rowcount.csv` |
| Profile | `make profile` | Count missing values, out-of-range values, duplicates, malformed IDs | `results/profile.md` |
| Clean | `make clean` | Typed copy, then 6 rules in order, each logging rows before and after; row-count tests | `results/cleaning.csv` |
| Trips | `make trips` | Split each ship's track at reporting gaps (10 and 30 min compared) into MobilityDB trips; tests | `results/trips_compare.csv` |
| Star schema | `make star` | Four dimensions, two fact tables, foreign keys, integrity tests | `results/star_counts.csv` |
| OLAP | `make olap` | 8 business questions | `results/olap/`, `results/olap_runtimes.csv` |
| Benchmark | `make bench` | 3 spatial queries × 4 setups, 2 warm-ups + 5 runs, plans saved | `results/bench/` |
| Designs | `make designs` | Zones, GiST index, and the grid-cell design B at 1 km and 5 km; each step timed; tests | `results/workload/build_times.csv` |
| Compare | `make compare` | 9 queries on designs A, B (two sizes) and C; every answer saved; B and C measured against A; storage per design | `results/workload/` |
| Compare, timed | `make compare-bench` | The same queries timed: 5 warm runs, then 3 cold runs, each after a PostgreSQL restart and a page-cache drop. Not part of `make all` because it restarts the database many times | `results/workload/timings.csv`, `summary.csv` |
| Figures | `make figures` | Charts from the result files | `docs/figures/` |
| Summary | `make summary` | Headline numbers in one file | `results/summary.md` |
| Dashboard | `make dashboard` | Export simplified trip lines, build a self-contained results page | `docs/index.html` |

`make test` reruns every data test against the current database.

## Tests

Two kinds of test, both run from the Makefile:

| Command | What it checks | Needs the real data? |
|---|---|---|
| `make test` | SQL checks on the loaded warehouse: the cleaning log adds up, every rule holds on the result, every report is in a trip or counted as a single, no orphan keys | Yes |
| `make test-fixture` | Runs the same SQL files on a 155-row synthetic file where the right answer is known in advance (how many rows each rule removes, how many trips each gap value gives, one trip length checked against an independent calculation). Uses a separate database, `ais_test`, so the real data is not touched | No |

The fixture is built by [`tests/make_fixture.py`](tests/make_fixture.py) and contains no DMA data. GitHub Actions runs `make test-fixture`'s test suite on every push ([workflow](.github/workflows/ci.yml)).

## Data model

| Table | Grain | Rows |
|---|---|---|
| `dw.fact_position` | one cleaned position report: one ship at one second | 9,145,393 |
| `dw.fact_trip` | one trip: a ship's continuous movement until a gap of more than 30 minutes | 4,488 |
| `dw.dim_ship` | one vessel (MMSI), attributes = most frequent value over the day | 2,944 |
| `dw.dim_time` | one hour of the day | 24 |
| `dw.dim_cell` | one 0.25° grid cell over 53–59 N, 2–17 E | 1,440 |
| `dw.dim_nav_status` | one navigational status | 13 |

Conceptual design in MultiDim notation (two fact relationships sharing four dimensions; the trip fact uses Time and Cell in two roles each):

![Conceptual schema in MultiDim notation](docs/figures/conceptual_schema.png)

DDL with column comments: [`sql/40_star_schema.sql`](sql/40_star_schema.sql). The diagram is drawn by [`scripts/conceptual_schema.py`](scripts/conceptual_schema.py).

## Tools and why they were chosen

| Tool | What it does here | Why this one |
|---|---|---|
| PostgreSQL 18 and PostGIS | Warehouse, spatial queries and indexes | Star schema, window functions and spatial indexes in one database |
| MobilityDB | Stores each trip as one moving object | Distance, speed and zone crossings come from the trip itself, not from joining points |
| SQL | Cleaning, star schema and all business questions | The logic stays readable and can be rerun file by file |
| Python and matplotlib | Benchmarks, figures and the dashboard page | Only used where SQL is not enough |
| Docker, with the image pinned by digest | The database | The same version on any machine |
| GNU make | One command per step, `make all` for everything | Each step can be rerun alone after a failure |
| pytest and GitHub Actions | Tests on a 155-row file with known answers | Shows that each rule removes exactly the rows it should |

## Build steps

1. **Pin the source.** One day of Danish AIS data is downloaded and checked against a SHA-256.
2. **Load everything as text.** Bad values have to survive the load to be counted.
3. **Profile before cleaning,** so each rule answers a problem that was measured.
4. **Clean with logged rules.** Each rule records the rows before and after it.
5. **Build trips.** A gap of more than 30 minutes starts a new trip.
6. **Build the star schema:** two fact tables, four dimensions, foreign keys and integrity tests.
7. **Answer eight business questions,** then benchmark the indexes and compare three storage designs on the same queries.

## Problems found and how they were solved

| Problem | How it showed up | What fixed it |
|---|---|---|
| Ships that "sailed" 3,867 km in a day | The first longest-trips query showed cargo ships averaging 87 to 140 knots. Each position was valid, but the jump between two positions was not | Rule 6 removes a point only if the speed both into and out of it is over 60 knots, so its good neighbours stay. Five of 4,488 trips still average over 50 knots, which is listed as a limitation |
| 38.4% of the rows were exact copies | Found by profiling, before any analysis | Rule 1 removes them first, so later counts are not inflated |
| An index that barely helped | The first benchmark gave only 2.0× from a GiST index. PostgreSQL's default cache was 128 MB, and matching rows were spread over a third of the table | Server settings are now fixed in Compose (12.6×), and a copy sorted by location shows the effect of layout (99×). Both runs are kept |
| The database kept crashing mid-run | PostgreSQL aborted with I/O errors. I traced it to Docker's virtual disk sitting on a system drive that was 93% full | Moved Docker's disk image and swap file to the second drive |
| Windows stopped the Docker VM | Four times during the 2.86 GB load | Capped the VM at 4 GB of memory with 8 GB of swap |
| Tables found empty after a restart | Unlogged tables load fast but are emptied after a crash, and Docker kills a container after 10 seconds by default. The exact cause was not recorded, so this is the likely one | The container now gets five minutes to stop, and every table can be rebuilt from the source file |
| Map tiles refused to load | Tile servers blocked a page opened from a file | The coastline is embedded, so the dashboard needs no outside service |
| Boat names can identify people | Leisure boats are usually privately owned | The dashboard hides the names of pleasure and sailing boats |

## Repository layout

```
├── Makefile                 every pipeline step is one target; `make all` runs them in order
├── docker-compose.yml       PostgreSQL 18 + PostGIS 3.6 + MobilityDB 1.3, image pinned by digest
├── data.lock.json           URL, size and SHA-256 of the source file
├── sql/                     numbered SQL, run in order (10 load, 2x clean, 3x trips, 4x star schema)
│   ├── olap/                the 8 business questions
│   ├── workload/            the 9 comparison queries, one file per design (.a .b .c)
│   └── tests/               data tests that fail loudly (RAISE EXCEPTION)
├── scripts/                 download, profiling, OLAP runner, summary, dashboard builder
├── benchmarks/              index benchmark (run.py), design comparison (workload.py), plots
├── tests/                   synthetic fixture with known answers; pytest runs the real SQL on it
├── results/                 every generated number (CSV, Markdown, EXPLAIN plans)
└── docs/
    ├── index.html           the dashboard (GitHub Pages)
    ├── report/report.md     the project report
    ├── design_comparison.md method of the three-design comparison (RQ4)
    ├── decisions.md         decision log with reasons and evidence
    └── figures/             generated charts and the dashboard screenshot
```

## How to reproduce

Requirements: Docker with Compose, GNU Make, Git, [uv](https://docs.astral.sh/uv/). About 15 GB of free disk on the drive that holds Docker's data.

```bash
git clone https://github.com/Alimoiez22/ais-mobility-warehouse.git
cd ais-mobility-warehouse
cp .env.example .env    # PowerShell: Copy-Item .env.example .env
make all                # download → load → profile → clean → trips → star → olap → bench → figures → summary → dashboard
```

A full run takes about 1.5 hours on a laptop, plus the download. Steps can be rerun on their own (`make clean`, `make bench`, ...). Other targets: `make status`, `make psql`, `make logs`, `make down` (stop, keep data), `make destroy` (stop and delete the database).

**Windows notes (Docker Desktop with WSL2).** Two settings were needed on the development laptop (16 GB RAM):

1. Cap the WSL2 virtual machine. Without a cap, Windows stopped the VM during the 2.86 GB load. In `%UserProfile%\.wslconfig`, then `wsl --shutdown`:
   ```ini
   [wsl2]
   memory=4GB
   swap=8GB
   swapfile=D:\\wsl\\swap.vhdx

   [experimental]
   autoMemoryReclaim=dropCache
   ```
2. Keep Docker's disk image on a drive with free space (Docker Desktop → Settings → Resources → Advanced → Disk image location). With the image on a 93%-full system drive, Windows refused disk writes (`I/O error`, NTSTATUS `0xC000009A`) and PostgreSQL crashed mid-run. Moving the image to a second drive fixed it.

## Limitations

- One day from one provider: daily and seasonal patterns may differ.
- Timestamps are treated as UTC. Checked on 4 Nov 2026: neither the DMA data pages nor its AIS data policy state the zone, so this stays an assumption; only the hourly figures would shift if it were wrong.
- The spatial dimension is a regular grid, not real sea areas.
- Cleaning rule 6 removes isolated position jumps only. Ships whose positions are wrong for a long stretch are not caught; 5 of 4,488 trips still average more than 50 knots.
- All times are measured on one laptop inside Docker's WSL2 VM with 4 GB of memory, with the benchmark client on the same machine. Absolute times will differ elsewhere; the relative differences and the page counts are the result. The index benchmark (RQ3) is warm-cache only; the design comparison (RQ4) also has cold-cache runs.
- The design comparison covers one day. It says nothing about a month of data or a cluster; for scale see TDWbench (below).
- Design C was measured without a spatial index: design A has a GiST index on its points, but `dw.fact_trip` has none on `trip` or `traj`, so every zone query on C scans all 4,488 trips. C's times on W2, W3, W4, W6 and W7 should be read with that in mind; the effect of an index on them was not measured.
- The zones of the design comparison are seven rectangles chosen for this project, not real sea-area boundaries.
- Staging and warehouse tables are `UNLOGGED` for load speed, so an unclean database shutdown empties them; `make load` rebuilds them from the source file.

## Prior work this builds on

This project follows existing work and does not claim novelty.

- **MobilityDB workshop, chapter "Managing Ship Trajectories (AIS)"** ([PDF](https://mobilitydb.github.io/MobilityDB-workshop/master/mobilitydb-workshop.pdf)): loading a DMA daily file and building `tgeompoint` trips per ship. The trip construction here follows it and adds the split at reporting gaps. The workshop does only basic cleaning (a coordinate window and one row per ship and timestamp) and states that thorough cleaning is out of its scope; the six logged cleaning rules, the star schema and the benchmarks are added here.
- **TDWbench**: Moussa, Bimonte and Wrembel, *How to Implement your Trajectory Data Warehouse? Design and Evaluation*, Workshops of EDBT/ICDT 2026 ([CEUR-WS Vol. 4192](https://ceur-ws.org/Vol-4192/BMDA-paper1.pdf)). It compares a point-based and a cell-based warehouse schema on DMA AIS data by storage, query time and RMSE. RQ4 follows that idea on one day of data and adds MobilityDB trips as a third design, cold-cache runs, and a written definition of what each design computes per query.
- **ULB INFO-H-415 (Advanced Databases)** has an assignment on MobilityDB with DMA AIS data. This project was not done for that course but covers similar ground.
- **MultiDim model**: Vaisman and Zimányi, *Data Warehouse Systems* (2nd ed., Springer 2022), for the conceptual schema.

## Data source and attribution

Contains data from the Danish Maritime Authority that is used in accordance with the conditions for the use of Danish public data. The raw data is not redistributed here: `make download` fetches it and verifies it against the checksum in [`data.lock.json`](data.lock.json).

| Day used | Zip | Uncompressed CSV | Columns | Rows loaded |
|---|---|---|---|---|
| 26 Oct 2026 (`aisdk-2026-10-26.zip`) | 567.5 MB | 2.86 GB | 26 | 15,808,081 (3.8 GB staging table) |

The day was the newest full day available on 29 Oct 2026, and a normal 24-hour day (the daylight-saving change was on 25 Oct). The dashboard coastline is Natural Earth 1:10m land (public domain), via the `world-atlas` 2.0.2 package.

Terms, as checked on 4 Nov 2026 in DMA's [AIS data management policy](https://dma.dk/safety-at-sea/navigational-information/ais-data/ais-data-management-policy): access is granted under the Danish act on the further use of public sector information (act no. 596 of 24 June 2005); DMA does not guarantee the correctness of the data; and the data must not be combined with other data in a way that makes persons identifiable. For that last reason the dashboard withholds the names of pleasure and sailing boats, which are usually privately owned. The policy does not address redistribution, so the raw files are not redistributed. The Danish land-based AIS system is now operated by the Danish Emergency Management Agency.

## How this project was built

Ali Moiez defined the project and its research questions, set up the environment, ran every pipeline step on his own machine, checked the outputs, and worked through the infrastructure failures during the full runs, including tracing repeated crashes to Docker's virtual disk on a full system drive. Much of the code (SQL, Python scripts, Makefile, Docker setup and the dashboard) was written with an AI assistant (Claude) under his direction, which also proposed the initial design decisions. The tests, the continuous-integration workflow and the design comparison (RQ4) were added on 1 December 2026 in the same way: written and run by the AI assistant on his machine, at his request. Every decision is recorded in [`docs/decisions.md`](docs/decisions.md) with its evidence and its review status.

## Citation

If you use this work, please cite it as described in [`CITATION.cff`](CITATION.cff).

## Licence

Code: MIT ([LICENSE](LICENSE)). The DMA data is subject to its own conditions.
