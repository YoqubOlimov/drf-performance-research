"""
Experiments 3 and 4: end-to-end DRF API response time.

Modes (same JSON response, 10 000 products):
  normal    - N+1 queries (lazy category access in the serializer)
  optimized - select_related('category'), 1 query
  cached    - optimized + serialized data cached in Redis (warm cache hit)

Each request goes through the full Django/DRF stack in-process (URL routing,
view, ORM, serializer, JSON renderer) via rest_framework.test.APIClient.

Run:
    python manage.py shell -c "from catalog.benchmarks.run_api_benchmark import run; run()"
"""

import hashlib
import random
import time

from django.core.cache import cache
from django.db import connection
from rest_framework.test import APIClient

from catalog.benchmarks import stats_utils as su
from catalog.views import PRODUCTS_CACHE_KEY

RUNS = 30
WARMUP = 5
REPETITIONS = 3
EXPECTED_ITEMS = 10000
URLS = {"normal": "/api/normal/", "optimized": "/api/optimized/", "cached": "/api/cached/"}
MODES = tuple(URLS)


def request(client, mode):
    queries = 0

    def counter(execute_, sql, params, many, context):
        nonlocal queries
        queries += 1
        return execute_(sql, params, many, context)

    start = time.perf_counter()
    with connection.execute_wrapper(counter):
        response = client.get(URLS[mode])
        body = response.content
    elapsed_ms = (time.perf_counter() - start) * 1000

    if response.status_code != 200:
        raise AssertionError(f"{mode}: HTTP {response.status_code}")

    return {
        "time_ms": elapsed_ms,
        "queries": queries,
        "bytes": len(body),
        "digest": hashlib.sha256(body).hexdigest(),
    }


def run():
    su.prepare()
    stamp = su.timestamp()
    client = APIClient()
    rng = random.Random(su.RANDOM_SEED)

    print("\n===== EXPERIMENTS 3-4: DRF API (normal / optimized / Redis cached) =====")
    cache.delete(PRODUCTS_CACHE_KEY)
    cold = request(client, "cached")  # first call fills the cache
    print(f"cold cache miss: {cold['time_ms']:.1f} ms, {cold['queries']} queries")

    import json
    if len(json.loads(client.get(URLS["optimized"]).content)) != EXPECTED_ITEMS:
        raise AssertionError("Unexpected number of items")

    raw = []
    for rep in range(1, REPETITIONS + 1):
        for mode in MODES:
            for _ in range(WARMUP):
                request(client, mode)
        for run_no in range(1, RUNS + 1):
            order = list(MODES)
            rng.shuffle(order)
            res = {m: request(client, m) for m in order}
            digests = {res[m]["digest"] for m in MODES}
            if len(digests) != 1:
                raise AssertionError(f"Responses differ at rep {rep} run {run_no}")
            for m in MODES:
                raw.append({"repetition": rep, "run": run_no, "mode": m,
                            "time_ms": round(res[m]["time_ms"], 4),
                            "queries": res[m]["queries"], "bytes": res[m]["bytes"]})
            print(f"rep {rep} run {run_no:02d}: " + " | ".join(
                f"{m}={res[m]['time_ms']:.1f} ms ({res[m]['queries']} q)" for m in MODES))

    def series(mode):
        return [r["time_ms"] for r in raw if r["mode"] == mode]

    summary = {m: {**su.describe(series(m)),
                   "mean_ci_95": su.bootstrap_mean_ci(series(m)),
                   "queries_per_request": sorted({r["queries"] for r in raw if r["mode"] == m}),
                   "response_bytes": sorted({r["bytes"] for r in raw if r["mode"] == m})}
               for m in MODES}
    summary["cached"]["cold_miss_ms"] = cold["time_ms"]
    summary["cached"]["cold_miss_queries"] = cold["queries"]

    comparisons = {
        "normal_vs_optimized": su.paired_comparison(series("normal"), series("optimized"), "normal_vs_optimized"),
        "optimized_vs_cached": su.paired_comparison(series("optimized"), series("cached"), "optimized_vs_cached"),
        "normal_vs_cached": su.paired_comparison(series("normal"), series("cached"), "normal_vs_cached"),
    }
    su.holm(comparisons)

    report = {
        "experiment": "DRF API end-to-end: N+1 vs select_related vs Redis cache",
        "timestamp_utc": stamp,
        "configuration": {"runs": RUNS, "warmup": WARMUP, "repetitions": REPETITIONS,
                          "items_per_response": EXPECTED_ITEMS, "random_seed": su.RANDOM_SEED,
                          "bootstrap_iterations": su.BOOTSTRAP_ITERATIONS, "alpha": su.ALPHA,
                          "client": "rest_framework.test.APIClient (in-process)",
                          "cache": "django-redis, cache-aside, serialized data"},
        "environment": su.environment_info(),
        "summary": summary,
        "comparisons": comparisons,
    }
    csv_path = su.save_csv(raw, "api", stamp)
    json_path = su.save_json(report, "api", stamp)

    print("\n===== RESULT =====")
    for m in MODES:
        s = summary[m]
        print(f"{m:10s} mean {s['mean']:.1f} ms  median {s['median']:.1f}  p95 {s['p95']:.1f}  queries {s['queries_per_request']}")
    for k, c in comparisons.items():
        print(f"{k}: speedup {c['speedup_mean']:.2f}x, p={c['p_value']:.3e}, holm_sig={c['significant_after_holm']}, r={c['effect_size_rank_biserial']:.3f}")
    print(f"CSV: {csv_path}\nJSON: {json_path}")
    return report


if __name__ == "__main__":
    run()
