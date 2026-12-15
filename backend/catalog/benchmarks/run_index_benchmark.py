
import math
import random
import statistics
import time

from django.db import connection


RUNS = 30
WARMUP = 5

CATEGORY_ID = 1

QUERY = """
    SELECT *
    FROM catalog_product
    WHERE category_id = %s
"""

MODES = {
    "index": {
        "enable_seqscan": "off",
        "enable_indexscan": "on",
        "enable_indexonlyscan": "off",
        "enable_bitmapscan": "off",
        "expected": "Index Scan",
    },
    "bitmap": {
        "enable_seqscan": "off",
        "enable_indexscan": "off",
        "enable_indexonlyscan": "off",
        "enable_bitmapscan": "on",
        "expected": "Bitmap Heap Scan",
    },
    "sequential": {
        "enable_seqscan": "on",
        "enable_indexscan": "off",
        "enable_indexonlyscan": "off",
        "enable_bitmapscan": "off",
        "expected": "Seq Scan",
    },
}


def configure_mode(cursor, mode):
    settings = MODES[mode]

    for setting in (
        "enable_seqscan",
        "enable_indexscan",
        "enable_indexonlyscan",
        "enable_bitmapscan",
    ):
        value = settings[setting]
        cursor.execute(f"SET {setting} = {value}")


def execute_query(mode):
    with connection.cursor() as cursor:
        configure_mode(cursor, mode)

        start = time.perf_counter()

        cursor.execute(QUERY, [CATEGORY_ID])
        rows = cursor.fetchall()

        elapsed = (time.perf_counter() - start) * 1000

        return {
            "time_ms": elapsed,
            "row_count": len(rows),
        }


def verify_execution_plans():
    print("\n===== EXECUTION PLAN VERIFICATION =====")

    for mode, settings in MODES.items():
        with connection.cursor() as cursor:
            configure_mode(cursor, mode)

            cursor.execute(
                "EXPLAIN (FORMAT TEXT) "
                + QUERY,
                [CATEGORY_ID],
            )

            plan = "\n".join(row[0] for row in cursor.fetchall())

            print(f"\n{mode.upper()}:")
            print(plan)

            if settings["expected"] not in plan:
                raise RuntimeError(
                    f"Expected {settings['expected']} "
                    f"for {mode}, but got:\n{plan}"
                )


def percentile(values, p):
    ordered = sorted(values)
    index = max(0, math.ceil(p * len(ordered)) - 1)
    return ordered[index]


def calculate_stats(results):
    times = [item["time_ms"] for item in results]

    return {
        "runs": len(times),
        "average_ms": round(statistics.mean(times), 4),
        "median_ms": round(statistics.median(times), 4),
        "min_ms": round(min(times), 4),
        "max_ms": round(max(times), 4),
        "stdev_ms": round(statistics.stdev(times), 4),
        "p95_ms": round(percentile(times, 0.95), 4),
        "p99_ms": round(percentile(times, 0.99), 4),
    }


def benchmark():
    modes = list(MODES.keys())

    results = {
        mode: []
        for mode in modes
    }

    expected_rows = None

    try:
        verify_execution_plans()

        # Warm-up
        for mode in modes:
            for _ in range(WARMUP):
                execute_query(mode)

        # Randomized paired measurements
        for run in range(RUNS):
            order = modes.copy()
            random.shuffle(order)

            for mode in order:
                result = execute_query(mode)

                if expected_rows is None:
                    expected_rows = result["row_count"]

                if result["row_count"] != expected_rows:
                    raise ValueError(
                        f"Inconsistent row count: "
                        f"{mode} returned {result['row_count']}, "
                        f"expected {expected_rows}"
                    )

                results[mode].append(result)

        return {
            mode: calculate_stats(data)
            for mode, data in results.items()
        }

    finally:
        with connection.cursor() as cursor:
            for setting in (
                "enable_seqscan",
                "enable_indexscan",
                "enable_indexonlyscan",
                "enable_bitmapscan",
            ):
                cursor.execute(f"RESET {setting}")


def run():
    print("\n===== POSTGRESQL INDEX BENCHMARK =====")
    print(f"Warm-up runs: {WARMUP}")
    print(f"Measured runs per mode: {RUNS}")

    result = benchmark()

    print("\n===== BENCHMARK RESULTS =====")

    for mode, stats in result.items():
        print(f"\n{mode.upper()}:")
        for key, value in stats.items():
            print(f"{key}: {value}")

    print("\n===== PERFORMANCE COMPARISON =====")

    baseline = result["sequential"]["average_ms"]

    for mode in ("index", "bitmap"):
        current = result[mode]["average_ms"]

        speedup = baseline / current
        reduction = (baseline - current) / baseline * 100

        print(f"\n{mode.upper()} vs SEQUENTIAL:")
        print(f"Speedup: {speedup:.2f}x")
        print(f"Time reduction: {reduction:.2f}%")


if __name__ == "__main__":
    run()
