# AIS Mobility Data Warehouse

One day of ship traffic, cleaned and modelled for analysis

**Ali Moiez** | Data engineering project, 2026

[Download as PDF](Project_Report.pdf) | [Repository](https://github.com/Alimoiez22/ais-mobility-warehouse)

I built a warehouse from 15.8 million ship positions recorded around Denmark on 26 October 2026. It cleans the data with logged rules, turns it into trips, answers eight business questions and compares ways to store and index it.

| 15.8 M | 42.1% | 4,488 | 99× |
|---|---|---|---|
| raw position reports | removed by cleaning | ship trips | fastest index speed-up for a small-area query |

## The problem

Raw ship-tracking (AIS) data is large and messy. It has exact copies, impossible positions and invalid ship numbers, so totals taken straight from it are wrong, and questions about an area are slow without the right design.

## Results

**Cleaning.** Six rules removed 6,662,688 reports and kept 9,145,393. Exact duplicates alone were 38.4% of the raw rows.

**Indexes.** Time for one small-area query:

| Setup | Time | Speed-up |
|---|---:|---:|
| No index | 800 ms | 1× |
| GiST index | 63 ms | 12.6× |
| GiST index on a copy sorted by location | 8.1 ms | 99× |

**Storage designs.** The same day stored four ways:

| Design | Size | Speed against points | Accuracy |
|---|---:|---|---|
| Points | 1,851 MB | reference | reference |
| 1 km cells | 36 MB | 21 to 67× faster | exact on 3 queries, about 25% off on distance per zone |
| 5 km cells | 8 MB | 83 to 469× faster | exact on 3 queries, about 25% off on distance per zone |
| MobilityDB trips | 224 MB | slower on 2 of 6 queries | within 0.5% on distance per zone |

Grid cells are small and fast but lose accuracy at zone borders. Trips stay much closer.

## Charts

![Dashboard: ship trips around Denmark](../docs/figures/dashboard.png)

*Dashboard: ship trips around Denmark*

![Conceptual schema: two fact tables sharing four dimensions](../docs/figures/conceptual_schema.png)

*Conceptual schema: two fact tables sharing four dimensions*

![Storage used by each design](../docs/figures/designs_storage.png)

*Storage used by each design*

## Data

One day from the Danish Maritime Authority: 15,808,081 reports in a 2.86 GB file. The raw file is not redistributed. Contains data from the Danish Maritime Authority that is used in accordance with the conditions for the use of Danish public data.

## Tools

| Tool | What it does here | Why this one |
|---|---|---|
| PostgreSQL 18 and PostGIS | Warehouse, spatial queries and indexes | Star schema, window functions and spatial indexes in one database |
| MobilityDB | Stores each trip as one moving object | Distance, speed and zone crossings come from the trip itself, not from joining points |
| SQL | Cleaning, star schema and all business questions | The logic stays readable and can be rerun file by file |
| Python and matplotlib | Benchmarks, figures and the dashboard page | Only used where SQL is not enough |
| Docker, with the image pinned by digest | The database | The same version on any machine |
| GNU make | One command per step, `make all` for everything | Each step can be rerun alone after a failure |
| pytest and GitHub Actions | Tests on a 155-row file with known answers | Shows that each rule removes exactly the rows it should |

## How I built it

1. **Pin the source.** One day of Danish AIS data is downloaded and checked against a SHA-256.
2. **Load everything as text.** Bad values have to survive the load to be counted.
3. **Profile before cleaning,** so each rule answers a problem that was measured.
4. **Clean with logged rules.** Each rule records the rows before and after it.
5. **Build trips.** A gap of more than 30 minutes starts a new trip.
6. **Build the star schema:** two fact tables, four dimensions, foreign keys and integrity tests.
7. **Answer eight business questions,** then benchmark the indexes and compare three storage designs on the same queries.

## Problems found and how they were handled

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

## Limits

- One day from one provider.
- Times were measured on one laptop. The differences between designs matter more than the times.
- Five of 4,488 trips still average more than 50 knots.
- Zones are rectangles and grid cells, not real sea areas.

## How this was built

I defined the project and its questions, ran every pipeline step and worked through the failures. Much of the code was written with an AI assistant (Claude) under my direction. The tests, CI and storage comparison were written and run by the assistant at my request.

---

Report drafted in December 2026 with an AI assistant (Claude) from this repository's documentation and result files.
