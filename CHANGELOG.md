# Changelog

## 1.1.0 (December 2026)

### Added
- **Design comparison (RQ4):** the same day stored as points, as grid-cell visits (1 km and 5 km) and as MobilityDB trips, compared on storage, query time and accuracy over nine queries, with warm and cold cache.
- **Tests with known answers:** the real SQL runs on a synthetic 155-row file in a separate database, on every push through GitHub Actions.
- Short project report (`report/`), number audit (`docs/number_audit.md`) and this changelog.

### Changed
- PostgreSQL settings are fixed in `docker-compose.yml`, and the index benchmark was run again with them. On the small window, plain GiST went from 2.0× to 12.6×, and GiST on location-sorted rows from 102× to 99×. The first run is kept in `results/bench_2026-11-03_default_settings/`.
- The container gets five minutes to stop, so an ordinary stop does not empty the unlogged tables.

### Corrected
- The MobilityDB workshop was described as not cleaning its data. It does basic cleaning, and the README and method note now say so.
- The report combined page counts from the first benchmark run with times from the second. All page counts now come from the current run.
- The report said the query plans were the same in both runs. That holds for the small window but not for the large one.
- The report's conclusion quoted only the first run.
- The trips in RQ4 were measured without a spatial index. This is now stated as a limitation.
- The dashboard and its screenshot still showed the first benchmark run (102×). They now show the current one (99×).
- The dashboard said map lines are simplified to about 50 m. It is about 100 m.
- Fixed a dead link to DMA's AIS data policy.

## 1.0.0 (4 November 2026)

First release: one day of Danish AIS data cleaned with six logged rules, MobilityDB trips, a star schema with eight OLAP queries, a spatial index benchmark, report and dashboard.
