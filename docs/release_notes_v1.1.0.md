A reproducible warehouse built from one day of Danish ship-tracking (AIS) data: cleaned with logged rules, turned into trips with MobilityDB, modelled as a star schema, queried with OLAP SQL, and used to compare spatial indexes and storage designs.

**Dashboard:** https://alimoiez22.github.io/ais-mobility-warehouse/

## Key results

- **Data quality:** six rules removed 42.1% of 15,808,081 reports. Exact duplicates alone were 38.4%.
- **Warehouse:** 9,145,393 positions and 4,488 trips in two fact tables answer eight questions, including ROLLUP, CUBE and proximity.
- **Spatial index:** for a small-area query, a GiST index was 12.6× faster than no index, and the same index on rows stored in location order was 99× faster. With PostgreSQL's default 128 MB cache the figures were 2.0× and 102×. Both runs are in the repository.
- **Storage designs (new):** 1 km grid cells take 36 MB against 1,851 MB for points and answer the nine queries 21 to 67× faster, but overstate distance per zone by about 25%. MobilityDB trips take 224 MB and stay within 0.5% on distance, averaged over the zones.

## New since 1.0.0

The design comparison, tests on a file with known answers, fixed server settings with a second benchmark run, and several corrections to the text. See `CHANGELOG.md`.

## Limits

- One day from one provider, measured on one laptop with a 4 GB virtual machine.
- The trips in the design comparison had no spatial index, while the points had one.
- Five of 4,488 trips still average more than 50 knots, so some position errors remain.
- Timestamps are assumed to be UTC. Cells and zones are rectangles, not real sea areas.

## Reproduce

You need Docker, GNU Make, Git and uv, and about 15 GB of free disk space.

```bash
git clone https://github.com/Alimoiez22/ais-mobility-warehouse.git
cd ais-mobility-warehouse
cp .env.example .env
make all            # everything except the timed design comparison
make compare-bench  # RQ4 query times; restarts the database many times
```

The raw data is not included. `make download` fetches it from the Danish Maritime Authority and checks its SHA-256.

Much of the code was written with an AI assistant (Claude) under the author's direction. `docs/decisions.md` records each decision and its review status. Contains data from the Danish Maritime Authority that is used in accordance with the conditions for the use of Danish public data.
