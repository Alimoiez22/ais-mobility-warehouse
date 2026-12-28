# Number audit, 16 December 2026

Checked by Claude on a second computer, before release 1.1.0.

## How the numbers were checked

- **Recomputed:** calculated again from the raw DMA file (SHA-256 as pinned in `data.lock.json`)
  with a different engine, DuckDB with PROJ geodesics. No PostgreSQL, PostGIS or MobilityDB was used.
- **Traced:** compared with the committed raw timings, plans and query answers in `results/`.
  **Not measured again.** Docker could not start on this computer because virtualization is
  switched off in its firmware, so `make all` and `make compare-bench` were not rerun.

## Claims

"Dashboard" means the claim is also on the dashboard page, which is generated from the same
result files.

| Claim | Where | Value found | How | Match |
|---|---|---|---|---|
| 15,808,081 raw reports | README, both reports, dashboard | 15,808,081 | recomputed | yes |
| 38.4% exact duplicates (6,076,234) | README, both reports, dashboard | 38.44% (6,076,234) | recomputed | yes |
| Rules 2 to 6 remove 474,638 / 39,377 / 13,150 / 59,136 / 153 | report, dashboard | the same five values | recomputed | yes |
| 42.1% removed, 9,145,393 kept | README, both reports | 42.1%, 9,145,393 | recomputed | yes |
| 3,218 transmitters; 20,268 at latitude 91; 2,467 above 102.2 kn | report | the same | recomputed | yes |
| 2,944 ships, 13 navigational statuses | README | 2,944 and 13 | recomputed | yes |
| 4,488 trips at 30 min, 10,170 at 10 min | README, both reports | 4,488 and 10,170 | recomputed | yes |
| Trip medians: 423 reports, 433 min, 0.77 km | report | 423, 432.7, 0.77 | recomputed | yes |
| 5 trips average over 50 knots | README, both reports | 5 | recomputed | yes |
| 2,190 to 2,329 ships in every hour | report, dashboard | all 24 hours identical | recomputed | yes |
| Q1, Q2, Q3, Q4, Q6, Q8 answers | report, dashboard | every row identical in the columns compared | recomputed | yes |
| Q5 and Q7 answers | dashboard | counts identical; 3 of 50 rows differ by 0.1 km | recomputed | yes, see note 1 |
| 3,867 km in a day at 87 to 140 knots before rule 6 | README, both reports | 3,866.9 km; cargo trips at 87.1 and 140.3 kn | traced, commit `8b73a2c` | yes |
| Query runtimes Q1 to Q8 | report | `results/olap_runtimes.csv` | traced | yes |
| Small window: 800 ms, 63 ms (12.6×), 8.1 ms (99×) | README, both reports | medians recalculated from raw timings | traced | yes |
| "Fastest window query 102×" and the whole benchmark chart | dashboard, its screenshot | first-run values; the current run gives 99× | traced | **no, fixed** (note 4) |
| First run: 2.0× and 102× | README, report | 2.0× and 102.2× | traced | yes |
| Nearest ten: about 4,200× with GiST | README, report | 4,176× | traced | yes |
| Pages touched in the current run | report | B1 38,131 / 39,149; B2 101,501 / 106,031 / 3,870 | traced, saved plans | **no, fixed** (note 2) |
| "The plans did not change" between runs | report | true for B1, false for B2 | traced, both sets of plans | **no, fixed** (note 2) |
| Conclusion: "barely faster" and "102 times" | report | first-run values only | traced | **no, fixed** |
| Storage 1,851 / 36 / 8 / 224 MB | README, both reports | 1,851.3 / 36.5 / 8.2 / 224.3 MB, fact table and its indexes | traced | yes |
| B is 21–67× and 83–469× faster than A | README, project report | 21.1–66.7 and 83.3–468.6 | traced | yes |
| B is about 25% off on distance, C within 0.5% | README, both reports | mean per zone: B 24.8% (1 km) and 22.6% (5 km), C 0.495%. Total over all zones: 25.1%, 25.3% and 0.59% | traced | yes, as means per zone (note 3) |
| C slower than A on 2 of 6 queries | README, project report | W6 and W7 | traced | yes; missing index now stated |
| Map lines simplified to "about 50 m" | dashboard | 0.001° in SQL (62–111 m), then 0.0005° | traced, code | **no, fixed** to "about 100 m" |
| 1,957 trips drawn | README, dashboard | 1,957 lines stored in the page; not recomputed from raw data | traced | yes |
| A full run takes about 1.5 hours | README | not measured here | TODO: verify | – |

## Notes

1. Trip lengths were measured leg by leg on every report. The warehouse measures the path after
   MobilityDB has dropped redundant points. Total length differs by 0.01% or less (158,970
   against 158,957 km at 30 minutes).
2. The report mixed page counts from the 3 November run with times from the 1 December run.
   They are now all from the current run.
3. Both readings come from `results/workload/accuracy.csv`. "Within 0.5%" is the mean over the
   seven zones. The worst zone is 1.6% off.
4. The dashboard had not been rebuilt after the 1 December run. It was rebuilt with
   `scripts/dashboard.py`, keeping the trip lines already stored in the page. Only the benchmark
   values and the build date changed. `report/Project_Report.pdf` was rebuilt on 28 December with the
   new screenshot.
