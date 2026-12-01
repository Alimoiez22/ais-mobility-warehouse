# Index benchmark of 3 November 2026 (default server settings)

The first run of the spatial index benchmark, kept for comparison. It was measured with
PostgreSQL's default settings (`shared_buffers` 128 MB, `work_mem` 4 MB, `random_page_cost` 4;
see `environment.txt`). The current results in `results/bench/` were measured on 1 December
2026 with the settings now fixed in `docker-compose.yml` (`shared_buffers` 1 GB and others).

The two runs differ most on the small-window query with a plain GiST index: 512 ms here,
63 ms in the rerun, for the same plan reading the same 38,131 table pages. Same code, same
data, same queries; only the server settings changed.
