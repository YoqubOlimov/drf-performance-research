
import random
import statistics
import time

from django.db import connection


RUNS = 30
WARMUP = 5

QUERY = """
    SELECT *
    FROM catalog_product
    WHERE category_id = %s
"""

CATEGORY_ID = 1


def execute_query(mode):
    with connection.cursor() as cursor:
        cursor.execute("DISCARD PLANS")

        if mode == "index":
            cursor.execute("SET enable_bitmapscan = on")
            cursor.execute("SET enable_indexscan = on")
        else:
            cursor.execute("SET enable_bitmapscan = off")
            cursor.execute("SET enable_indexscan = off")

        start = time.perf_counter()

        cursor.execute(QUERY, [CATEGORY_ID])
        rows = cursor.fetchall()

        elapsed = (time.perf_counter() - start) * 1000

        return {
            "time_ms": elapsed,
            "row_count": len(rows),
        }


def calculate_stats(results):
    times = [r["time_ms"] for r in results]

    return {
        "runs": len(times),
        "average_ms": round(statistics.mean(times), 4),
        "median_ms": round(statistics.median(times), 4),
        "min_ms": round(min(times), 4),
        "max_ms": round(max(times), 4),
        "stdev_ms": round(statistics.stdev(times), 4),
        "p95_ms": round(
            sorted(times)[int(0.95 * (len(times) - 1))],
            4
        ),
    }


def benchmark():
    modes = ["index", "sequential"]

    results = {
        "index": [],
        "sequential": [],
    }

    try:
        # Warm-up
        for mode in modes:
            for _ in range(WARMUP):
                execute_query(mode)

        # Randomized paired measurements
        for _ in range(RUNS):
            order = modes.copy()
            random.shuffle(order)

            for mode in order:
                result = execute_query(mode)

                if result["row_count"] != 94:
                    raise ValueError(
                        f"Expected 94 rows, "
                        f"got {result['row_count']}"
                    )

                results[mode].append(result)

        return {
            mode: calculate_stats(data)
            for mode, data in results.items()
        }

    finally:
        with connection.cursor() as cursor:
            cursor.execute("RESET enable_bitmapscan")
            cursor.execute("RESET enable_indexscan")


def run():
    print("\n===== POSTGRESQL INDEX BENCHMARK =====")

    result = benchmark()

    index = result["index"]
    sequential = result["sequential"]

    speedup = (
        sequential["average_ms"] / index["average_ms"]
    )

    improvement = (
        (sequential["average_ms"] - index["average_ms"])
        / sequential["average_ms"]
    ) * 100

    print("\nINDEX SCAN:")
    print(index)

    print("\nSEQUENTIAL SCAN:")
    print(sequential)

    print("\nCOMPARISON:")
    print(f"Speedup: {speedup:.2f}x")
    print(f"Time reduction: {improvement:.2f}%")


if __name__ == "__main__":
    run()
