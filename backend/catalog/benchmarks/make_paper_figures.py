"""
Consolidated analysis + publication figures (Uzbek labels) for all experiments.

Reads the latest result files in results/ and writes:
  results/paper_summary.json
  figures/paper/fig1_index.png ... fig4_overview.png

Run (no database needed):
    python catalog/benchmarks/make_paper_figures.py
"""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from catalog.benchmarks import stats_utils as su  # noqa: E402  (pure-Python helpers, no Django needed)

BASE = Path(__file__).resolve().parent
RES = BASE / "results"
FIG = BASE / "figures" / "paper"
FIG.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({"font.family": "Arial", "font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "savefig.dpi": 300, "savefig.bbox": "tight"})
C = {"index": "#2878B5", "bitmap": "#E0A13A", "sequential": "#39876A",
     "normal": "#C0392B", "optimized": "#2878B5", "cached": "#39876A"}
LBL = {"index": "Index Scan", "bitmap": "Bitmap Heap Scan", "sequential": "Sequential Scan",
       "normal": "N+1 (oddiy)", "optimized": "select_related", "cached": "Redis kesh"}


def latest(pattern):
    files = sorted(RES.glob(pattern))
    if not files:
        raise FileNotFoundError(pattern)
    return files[-1]


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def paired(rows, mode, key="execution_ms"):
    d = {(r["repetition"], r["run"]): float(r[key]) for r in rows if r["mode"] == mode}
    return [d[k] for k in sorted(d, key=lambda k: (int(k[0]), int(k[1])))]


summary = {}

# ---------------- Experiment 1: PostgreSQL scan strategies ----------------
idx_files = sorted(RES.glob("index_server_raw_*.csv"))
exp1 = {}
for n, path in enumerate(idx_files, 1):
    rows = read_csv(path)
    s = {m: paired(rows, m) for m in ("index", "bitmap", "sequential")}
    comps = {
        "sequential_vs_index": su.paired_comparison(s["sequential"], s["index"], "sequential_vs_index"),
        "sequential_vs_bitmap": su.paired_comparison(s["sequential"], s["bitmap"], "sequential_vs_bitmap"),
        "bitmap_vs_index": su.paired_comparison(s["bitmap"], s["index"], "bitmap_vs_index"),
    }
    su.holm(comps)
    buffers = {m: sorted({int(r["shared_hit"]) for r in rows if r["mode"] == m}) for m in s}
    exp1[f"run_{n}"] = {"file": path.name, "describe": {m: su.describe(v) for m, v in s.items()},
                        "comparisons": comps, "shared_hit_blocks": buffers}
summary["experiment_1_index"] = exp1

fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
for ax, (name, e) in zip(axes, exp1.items()):
    rows = read_csv(RES / e["file"])
    data = [paired(rows, m) for m in ("index", "bitmap", "sequential")]
    bp = ax.boxplot(data, patch_artist=True, widths=0.55, showfliers=True,
                    medianprops={"color": "black"}, flierprops={"markersize": 3, "alpha": .5})
    for patch, m in zip(bp["boxes"], ("index", "bitmap", "sequential")):
        patch.set_facecolor(C[m]); patch.set_alpha(.75)
    ax.set_xticks([1, 2, 3], [LBL[m] for m in ("index", "bitmap", "sequential")], fontsize=8.5)
    ax.set_yscale("log"); ax.grid(axis="y", ls="--", alpha=.3)
    ax.set_title(f"{name.split('_')[1]}-seriya (n = 90 juftlik)", fontsize=10)
axes[0].set_ylabel("Bajarilish vaqti, ms (log)")
fig.tight_layout(); fig.savefig(FIG / "fig1_index.png"); plt.close(fig)

# ---------------- Experiment 2: ORM N+1 ----------------
orm_json = json.loads(latest("orm_analysis_*.json").read_text())
orm_rows = read_csv(latest("orm_raw_*.csv"))
summary["experiment_2_orm"] = {"file": latest("orm_analysis_*.json").name,
                               "summary": orm_json["summary"], "pooled": orm_json["pooled_comparison"],
                               "per_repetition": orm_json["per_repetition"]}

# ---------------- Experiments 3-4: API ----------------
api_json = json.loads(latest("api_analysis_*.json").read_text())
api_rows = read_csv(latest("api_raw_*.csv"))
summary["experiment_3_4_api"] = {"file": latest("api_analysis_*.json").name,
                                 "summary": api_json["summary"], "comparisons": api_json["comparisons"]}

fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), gridspec_kw={"width_ratios": [2, 3]})
ax = axes[0]
data = [paired(orm_rows, m, "time_ms") for m in ("normal", "optimized")]
bp = ax.boxplot(data, patch_artist=True, widths=0.5, medianprops={"color": "black"},
                flierprops={"markersize": 3, "alpha": .5})
for patch, m in zip(bp["boxes"], ("normal", "optimized")):
    patch.set_facecolor(C[m]); patch.set_alpha(.75)
q = {m: orm_json["summary"][m]["queries_per_run"][0] for m in ("normal", "optimized")}
ax.set_xticks([1, 2], [f"{LBL[m]}\n({q[m]:,} SQL so'rov)".replace(",", " ") for m in ("normal", "optimized")], fontsize=8.5)
ax.set_yscale("log"); ax.set_ylabel("Vaqt, ms (log)"); ax.grid(axis="y", ls="--", alpha=.3)
ax.set_title("a) ORM darajasi (n = 90 juftlik)", fontsize=10)

ax = axes[1]
modes = ("normal", "optimized", "cached")
data = [paired(api_rows, m, "time_ms") for m in modes]
bp = ax.boxplot(data, patch_artist=True, widths=0.5, medianprops={"color": "black"},
                flierprops={"markersize": 3, "alpha": .5})
for patch, m in zip(bp["boxes"], modes):
    patch.set_facecolor(C[m]); patch.set_alpha(.75)
qa = {m: api_json["summary"][m]["queries_per_request"][0] for m in modes}
ax.set_xticks([1, 2, 3], [f"{LBL[m]}\n({qa[m]:,} SQL so'rov)".replace(",", " ") for m in modes], fontsize=8.5)
ax.set_yscale("log"); ax.grid(axis="y", ls="--", alpha=.3)
ax.set_title("b) To'liq DRF API javobi (n = 90 juftlik)", fontsize=10)
fig.tight_layout(); fig.savefig(FIG / "fig2_orm_api.png"); plt.close(fig)

# ---------------- Overview: speed-ups with bootstrap CI of the ratio ----------------
import random
def ratio_ci(base, treat, seed=42, it=10000):
    rng = random.Random(seed); n = len(base); idx = range(n); out = []
    for _ in range(it):
        pick = [rng.randrange(n) for _ in idx]
        out.append(np.mean([base[i] for i in pick]) / np.mean([treat[i] for i in pick]))
    out.sort(); return out[int(.025 * it)], out[int(.975 * it) - 1]

rows1 = read_csv(RES / exp1["run_1"]["file"])
items = [
    ("Index Scan vs Seq Scan\n(PostgreSQL)", paired(rows1, "sequential"), paired(rows1, "index"), C["index"]),
    ("select_related vs N+1\n(ORM)", paired(orm_rows, "normal", "time_ms"), paired(orm_rows, "optimized", "time_ms"), C["optimized"]),
    ("select_related vs N+1\n(API)", paired(api_rows, "normal", "time_ms"), paired(api_rows, "optimized", "time_ms"), C["optimized"]),
    ("Redis kesh vs select_related\n(API)", paired(api_rows, "optimized", "time_ms"), paired(api_rows, "cached", "time_ms"), C["cached"]),
    ("Redis kesh vs N+1\n(API)", paired(api_rows, "normal", "time_ms"), paired(api_rows, "cached", "time_ms"), C["normal"]),
]
overview = []
fig, ax = plt.subplots(figsize=(8.5, 3.9))
for i, (lab, b, t, col) in enumerate(items):
    sp = np.mean(b) / np.mean(t); lo, hi = ratio_ci(b, t)
    overview.append({"label": lab.replace("\n", " "), "speedup": sp, "ci_low": lo, "ci_high": hi})
    ax.barh(i, sp, color=col, alpha=.8)
    ax.errorbar(sp, i, xerr=[[sp - lo], [hi - sp]], color="black", capsize=3, lw=1)
    ax.text(hi * 1.08, i, f"{sp:.1f}×", va="center", fontsize=9, fontweight="bold")
ax.set_yticks(range(len(items)), [x[0] for x in items], fontsize=8.5); ax.invert_yaxis()
ax.set_xscale("log"); ax.set_xlabel("Tezlashish koeffitsienti (o'rtacha vaqtlar nisbati, log), 95% bootstrap CI")
ax.grid(axis="x", ls="--", alpha=.3); ax.set_xlim(1, max(o["ci_high"] for o in overview) * 3)
fig.tight_layout(); fig.savefig(FIG / "fig3_overview.png"); plt.close(fig)
summary["overview_speedups"] = overview

(RES / "paper_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=float))
print("OK", FIG)
for o in overview:
    print(f"{o['label']:45s} {o['speedup']:8.2f}x  CI [{o['ci_low']:.2f}, {o['ci_high']:.2f}]")
