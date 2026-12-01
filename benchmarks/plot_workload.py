"""Figures for the design comparison, drawn from results/workload/ (no database needed).

Usage: uv run python benchmarks/plot_workload.py

  docs/figures/designs_storage.png    size on disk of each design (table and indexes)
  docs/figures/designs_runtime.png    median latency per query and design, warm and cold
  docs/figures/designs_accuracy.png   relative error of designs B and C against design A
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = Path(os.environ.get("WORKLOAD_OUT", ROOT / "results" / "workload"))
FIGURES = Path(os.environ.get("WORKLOAD_FIGURES", ROOT / "docs" / "figures"))
DESIGNS = ["A", "B1000", "B5000", "C"]
LABELS = {"A": "A: points", "B1000": "B: 1 km cells", "B5000": "B: 5 km cells", "C": "C: MobilityDB trips"}
COLORS = {"A": "#8c8c8c", "B1000": "#2f6fb0", "B5000": "#7fb2e0", "C": "#d9822b"}


def read(name: str) -> list[dict[str, str]]:
    with (RESULTS / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def style(ax) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)


def short(query: str) -> str:
    number, _, rest = query.partition("_")
    return f"{number.upper()} {rest.replace('_', ' ')}"


def storage_figure() -> None:
    rows = {r["design"]: r for r in read("storage_summary.csv")}
    fig, ax = plt.subplots(figsize=(8, 3.2))
    order = DESIGNS[::-1]
    table = [int(rows[d]["fact_table_bytes"]) / 2**20 for d in order]
    index = [int(rows[d]["fact_index_bytes"]) / 2**20 for d in order]
    ax.barh([LABELS[d] for d in order], table, color=[COLORS[d] for d in order], label="table")
    ax.barh([LABELS[d] for d in order], index, left=table, color=[COLORS[d] for d in order],
            alpha=0.45, hatch="//", edgecolor="white", label="indexes")
    for y, d in enumerate(order):
        total = table[y] + index[y]
        ax.text(total, y, f"  {total:,.0f} MB, {int(rows[d]['fact_rows']):,} rows", va="center", fontsize=9)
    ax.set_xscale("log")
    ax.set_xlim(right=max(t + i for t, i in zip(table, index)) * 30)
    ax.set_xlabel("Fact table size on disk, MB (log scale; hatched part = indexes)")
    ax.set_title("Storage of the same day of ship positions in each design", loc="left", fontsize=11)
    style(ax)
    fig.tight_layout()
    fig.savefig(FIGURES / "designs_storage.png", dpi=150)
    plt.close(fig)


def runtime_figure() -> None:
    rows = read("summary.csv")
    queries = list(dict.fromkeys(r["query"] for r in rows))
    states = [s for s in ("warm", "cold") if any(r["cache_state"] == s for r in rows)]
    fig, axes = plt.subplots(1, len(states), figsize=(6.2 * len(states), 6.4), sharey=True, squeeze=False)
    height = 0.8 / len(DESIGNS)
    for ax, state in zip(axes[0], states):
        for i, design in enumerate(DESIGNS):
            data = {r["query"]: r for r in rows if r["design"] == design and r["cache_state"] == state}
            for q, query in enumerate(queries):
                r = data.get(query)
                y = len(queries) - 1 - q - (i - (len(DESIGNS) - 1) / 2) * height
                if r is None:
                    continue
                if not r["median_ms"]:
                    ax.text(1, y, "timeout", va="center", fontsize=7, color=COLORS[design])
                    continue
                med = float(r["median_ms"])
                err = None
                if r["q1_ms"] and r["q3_ms"]:
                    err = [[med - float(r["q1_ms"])], [float(r["q3_ms"]) - med]]
                ax.barh(y, med, height=height * 0.9, color=COLORS[design], xerr=err,
                        error_kw={"elinewidth": 1, "capsize": 2})
        ax.set_xscale("log")
        ax.set_xlabel("Median execution time, ms (log scale)")
        ax.set_title(f"{state.capitalize()} cache", loc="left", fontsize=11)
        ax.set_yticks(range(len(queries)), [short(q) for q in queries[::-1]])
        style(ax)
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLORS[d]) for d in DESIGNS]
    axes[0][-1].legend(handles, [LABELS[d] for d in DESIGNS], frameon=False, fontsize=9, loc="lower right")
    fig.suptitle("Nine queries on three designs (no bar = the design cannot answer the query)",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIGURES / "designs_runtime.png", dpi=150)
    plt.close(fig)


def accuracy_figure() -> None:
    rows = [r for r in read("accuracy.csv") if r["measure"] and r["mean_abs_rel_err_pct"] != ""]
    series = list(dict.fromkeys((r["query"], r["measure"]) for r in rows))
    designs = [d for d in DESIGNS if d != "A"]
    fig, ax = plt.subplots(figsize=(8.5, 0.5 * len(series) + 1.6))
    height = 0.8 / len(designs)
    for i, design in enumerate(designs):
        data = {(r["query"], r["measure"]): float(r["mean_abs_rel_err_pct"]) for r in rows if r["design"] == design}
        for s, key in enumerate(series):
            if key not in data:
                continue
            y = len(series) - 1 - s - (i - (len(designs) - 1) / 2) * height
            ax.barh(y, data[key], height=height * 0.9, color=COLORS[design])
            ax.text(data[key], y, f" {data[key]:.2g}%", va="center", fontsize=7)
    for design in designs:
        ax.barh(0, 0, color=COLORS[design], label=LABELS[design])
    ax.set_yticks(range(len(series)), [f"{short(q).split(' ')[0]} {m.replace('_', ' ')}" for q, m in series[::-1]])
    ax.set_xlabel("Mean absolute relative difference from design A, % (per result group)")
    ax.set_title("How far each design's answers are from the point design", loc="left", fontsize=11)
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    style(ax)
    fig.tight_layout()
    fig.savefig(FIGURES / "designs_accuracy.png", dpi=150)
    plt.close(fig)


def main() -> int:
    if not (RESULTS / "storage_summary.csv").exists():
        print("No design comparison results yet (run `make compare`); nothing drawn.")
        return 0
    FIGURES.mkdir(parents=True, exist_ok=True)
    storage_figure()
    accuracy_figure()
    if (RESULTS / "summary.csv").exists():
        runtime_figure()
    print(f"Wrote figures to {FIGURES}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
