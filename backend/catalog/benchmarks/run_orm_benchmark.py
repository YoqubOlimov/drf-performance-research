"""
Experiment 2: Django ORM N+1 problem vs select_related().

Both modes load every product and read product.category.name,
which is exactly what ProductSerializer does.

Run:
    python manage.py shell -c "from catalog.benchmarks.run_orm_benchmark import run; run()"
"""

import random
import time

from django.db import connection, reset_queries

from catalog.models import Product
from catalog.benchmarks import stats_utils as su

RUNS = 30
WARMUP = 5
REPETITIONS = 3
EXPECTED_PRODUCTS = 10000
MODES = ("normal", "optimized")


def build_queryset(mode):
    if mode == "normal":
        return Product.objects.all().order_by("id")
    if mode == "optimized":
        return Product.objects.select_related("category").order_by("id")
    raise ValueError(mode)


def execute(mode):
    query_count = 0

    def counter(execute_, sql, params, many, context):
        nonlocal query_count
        query_count += 1
        return execute_(sql, params, many, context)

    start = time.perf_counter()
    with connection.execute_wrapper(counter):
        products = list(build_queryset(mode))
        names = [p.category.name for p in products]
    elapsed_ms = (time.perf_counter() - start) * 1000

    return {
        "time_ms": elapsed_ms,
        "queries": query_count,
        "rows": len(products),
        "checksum": hash(tuple(names)),
    }


def run():
    su.prepare()
    stamp = su.timestamp()
    total = Product.objects.count()
    if total != EXPECTED_PRODUCTS:
        raise ValueError(f"Expected {EXPECTED_PRODUCTS} products, found {total}")

    print("\n===== EXPERIMENT 2: ORM N+1 vs select_related =====")
    rng = random.Random(su.RANDOM_SEED)
    raw = []

    for rep in range(1, REPETITIONS + 1):
        for mode in MODES:
            for _ in range(WARMUP):
                execute(mode)
        for run_no in range(1, RUNS + 1):
            order = list(MODES)
            rng.shuffle(order)
            pair = {}
            for mode in order:
                pair[mode] = execute(mode)
            if pair["normal"]["checksum"] != pair["optimized"]["checksum"]:
                raise AssertionError("Results differ between modes")
            for mode in MODES:
                r = pair[mode]
                if r["rows"] != EXPECTED_PRODUCTS:
                    raise AssertionError("Unexpected row count")
                raw.append({"repetition": rep, "run": run_no, "mode": mode,
                            "time_ms": round(r["time_ms"], 4), "queries": r["queries"], "rows": r["rows"]})
            print(f"rep {rep} run {run_no:02d}: normal={pair['normal']['time_ms']:.1f} ms "
                  f"({pair['normal']['queries']} q) | optimized={pair['optimized']['time_ms']:.1f} ms "
                  f"({pair['optimized']['queries']} q)")
        reset_queries()

    def series(mode, rep=None):
        return [r["time_ms"] for r in raw if r["mode"] == mode and (rep is None or r["repetition"] == rep)]

    summary = {m: {**su.describe(series(m)),
                   "mean_ci_95": su.bootstrap_mean_ci(series(m)),
                   "queries_per_run": sorted({r["queries"] for r in raw if r["mode"] == m})}
               for m in MODES}

    pooled = {"normal_vs_optimized": su.paired_comparison(series("normal"), series("optimized"), "normal_vs_optimized")}
    su.holm(pooled)
    per_rep = {f"repetition_{k}": su.paired_comparison(series("normal", k), series("optimized", k),
                                                       f"repetition_{k}", seed=su.RANDOM_SEED + k)
               for k in range(1, REPETITIONS + 1)}
    su.holm(per_rep)

    report = {
        "experiment": "Django ORM N+1 vs select_related",
        "timestamp_utc": stamp,
        "configuration": {"runs": RUNS, "warmup": WARMUP, "repetitions": REPETITIONS,
                          "expected_products": EXPECTED_PRODUCTS, "random_seed": su.RANDOM_SEED,
                          "bootstrap_iterations": su.BOOTSTRAP_ITERATIONS, "alpha": su.ALPHA},
        "environment": su.environment_info(),
        "summary": summary,
        "pooled_comparison": pooled,
        "per_repetition": per_rep,
    }
    csv_path = su.save_csv(raw, "orm", stamp)
    json_path = su.save_json(report, "orm", stamp)

    c = pooled["normal_vs_optimized"]
    print("\n===== RESULT =====")
    print(f"normal    mean {summary['normal']['mean']:.1f} ms, queries {summary['normal']['queries_per_run']}")
    print(f"optimized mean {summary['optimized']['mean']:.1f} ms, queries {summary['optimized']['queries_per_run']}")
    print(f"speedup {c['speedup_mean']:.2f}x, reduction {c['reduction_pct']:.2f}%, p={c['p_value']:.3e}, r={c['effect_size_rank_biserial']:.3f}")
    print(f"CSV: {csv_path}\nJSON: {json_path}")
    return report


if __name__ == "__main__":
    run()
