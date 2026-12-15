
import csv
import json
import math
import random
import statistics

from datetime import datetime, timezone
from pathlib import Path

from django.db import connection
from scipy import stats


# ============================================================
# CONFIGURATION
# ============================================================

RUNS = 30
WARMUP = 5
REPETITIONS = 3

BOOTSTRAP_ITERATIONS = 10000
RANDOM_SEED = 42

CATEGORY_ID = 1
EXPECTED_ROWS = 94

SIGNIFICANCE_LEVEL = 0.05

QUERY = """
    SELECT *
    FROM catalog_product
    WHERE category_id = %s
"""


# ============================================================
# BENCHMARK MODES
# ============================================================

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


OUTPUT_DIR = Path(__file__).resolve().parent / "results"


# ============================================================
# DATABASE CONFIGURATION
# ============================================================

def configure_mode(cursor, mode):
    settings = MODES[mode]

    for name in (
        "enable_seqscan",
        "enable_indexscan",
        "enable_indexonlyscan",
        "enable_bitmapscan",
    ):
        cursor.execute(
            f"SET {name} = {settings[name]}"
        )


# ============================================================
# QUERY EXECUTION
# ============================================================

def execute_query(mode):
    with connection.cursor() as cursor:

        configure_mode(cursor, mode)

        cursor.execute(
            """
            EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
            """ + QUERY,
            [CATEGORY_ID],
        )

        data = cursor.fetchone()[0]

        if isinstance(data, str):
            data = json.loads(data)

        report = data[0]
        plan = report["Plan"]

        return {
            "execution_ms": report["Execution Time"],
            "planning_ms": report["Planning Time"],
            "rows": plan["Actual Rows"],
            "shared_hit": plan.get("Shared Hit Blocks", 0),
            "shared_read": plan.get("Shared Read Blocks", 0),
            "node": plan["Node Type"],
        }


# ============================================================
# STATISTICAL UTILITIES
# ============================================================

def percentile(values, p):
    ordered = sorted(values)

    index = max(
        0,
        math.ceil(p * len(ordered)) - 1
    )

    return ordered[index]


def calculate_stats(results):

    execution = [
        r["execution_ms"]
        for r in results
    ]

    planning = [
        r["planning_ms"]
        for r in results
    ]

    hits = [
        r["shared_hit"]
        for r in results
    ]

    reads = [
        r["shared_read"]
        for r in results
    ]

    return {
        "runs": len(execution),

        "average_execution_ms": round(
            statistics.mean(execution), 4
        ),

        "median_execution_ms": round(
            statistics.median(execution), 4
        ),

        "min_execution_ms": round(
            min(execution), 4
        ),

        "max_execution_ms": round(
            max(execution), 4
        ),

        "stdev_execution_ms": round(
            statistics.stdev(execution), 4
        ),

        "p95_execution_ms": round(
            percentile(execution, 0.95), 4
        ),

        "p99_execution_ms": round(
            percentile(execution, 0.99), 4
        ),

        "average_planning_ms": round(
            statistics.mean(planning), 4
        ),

        "average_shared_hit": round(
            statistics.mean(hits), 2
        ),

        "average_shared_read": round(
            statistics.mean(reads), 2
        ),
    }


# ============================================================
# BOOTSTRAP CONFIDENCE INTERVAL
# ============================================================

def bootstrap_ci(differences):
    """
    95% percentile bootstrap confidence interval
    for paired mean difference.
    """

    rng = random.Random(RANDOM_SEED)

    n = len(differences)

    bootstrap_means = []

    for _ in range(BOOTSTRAP_ITERATIONS):

        sample = [
            rng.choice(differences)
            for _ in range(n)
        ]

        bootstrap_means.append(
            statistics.mean(sample)
        )

    return {
        "lower_95": round(
            percentile(bootstrap_means, 0.025), 4
        ),

        "upper_95": round(
            percentile(bootstrap_means, 0.975), 4
        ),

        "method": "Percentile bootstrap",

        "iterations": BOOTSTRAP_ITERATIONS,
    }


# ============================================================
# EFFECT SIZE
# ============================================================

def rank_biserial_effect(differences):
    """
    Matched-pairs rank-biserial correlation.
    """

    nonzero = [
        d for d in differences
        if not math.isclose(
            d,
            0.0,
            abs_tol=1e-12
        )
    ]

    if not nonzero:
        return 0.0

    ranks = stats.rankdata(
        [abs(d) for d in nonzero]
    )

    positive_rank_sum = sum(
        rank
        for d, rank in zip(nonzero, ranks)
        if d > 0
    )

    negative_rank_sum = sum(
        rank
        for d, rank in zip(nonzero, ranks)
        if d < 0
    )

    total = (
        positive_rank_sum
        + negative_rank_sum
    )

    return round(
        (
            positive_rank_sum
            - negative_rank_sum
        ) / total,
        4,
    )


def effect_interpretation(effect):

    magnitude = abs(effect)

    if magnitude < 0.1:
        return "Negligible"

    elif magnitude < 0.3:
        return "Small"

    elif magnitude < 0.5:
        return "Medium"

    return "Large"


# ============================================================
# PAIRED STATISTICAL ANALYSIS
# ============================================================

def analyze_pair(raw_results, first, second):
    """
    Positive difference means second mode is faster.
    """

    first_map = {
        (r["repetition"], r["run"]): r["execution_ms"]
        for r in raw_results[first]
    }

    second_map = {
        (r["repetition"], r["run"]): r["execution_ms"]
        for r in raw_results[second]
    }

    if first_map.keys() != second_map.keys():
        raise ValueError(
            "Paired measurement keys do not match"
        )

    differences = [
        first_map[key] - second_map[key]
        for key in sorted(first_map)
    ]

    if len(differences) < 2:
        raise ValueError(
            "Not enough paired observations"
        )

    if all(
        math.isclose(d, 0.0, abs_tol=1e-12)
        for d in differences
    ):
        wilcoxon_statistic = 0.0
        p_value = 1.0

    else:
        wilcoxon = stats.wilcoxon(
            differences,
            alternative="two-sided",
            zero_method="wilcox",
            method="auto",
        )

        wilcoxon_statistic = float(
            wilcoxon.statistic
        )

        p_value = float(
            wilcoxon.pvalue
        )

    effect = rank_biserial_effect(
        differences
    )

    return {
        "comparison": f"{first}_vs_{second}",

        "paired_runs": len(differences),

        "mean_difference_ms": round(
            statistics.mean(differences), 4
        ),

        "median_difference_ms": round(
            statistics.median(differences), 4
        ),

        "wilcoxon_statistic": wilcoxon_statistic,

        "p_value": p_value,

        "significant_before_correction_at_0_05": (
            p_value < SIGNIFICANCE_LEVEL
        ),

        "confidence_interval": bootstrap_ci(
            differences
        ),

        "effect_size_rank_biserial": effect,

        "effect_interpretation": effect_interpretation(
            effect
        ),

        "positive_difference_means": (
            f"{second} is faster"
        ),
    }


# ============================================================
# HOLM-BONFERRONI CORRECTION
# ============================================================

def apply_holm_correction(
    comparisons,
    alpha=SIGNIFICANCE_LEVEL
):
    """
    Holm-Bonferroni correction.

    Controls family-wise error rate (FWER).
    """

    items = [
        (name, result["p_value"])
        for name, result in comparisons.items()
    ]

    items.sort(
        key=lambda item: item[1]
    )

    m = len(items)

    previous_adjusted = 0.0
    rejected = True

    for rank, (name, p_value) in enumerate(items):

        multiplier = m - rank

        adjusted_p = min(
            1.0,
            multiplier * p_value
        )

        adjusted_p = max(
            previous_adjusted,
            adjusted_p
        )

        previous_adjusted = adjusted_p

        holm_threshold = (
            alpha / multiplier
        )

        significant = (
            rejected
            and p_value <= holm_threshold
        )

        if not significant:
            rejected = False

        comparisons[name].update({

            "p_value_holm_adjusted": adjusted_p,

            "significant_after_holm": significant,

            "holm_rank": rank + 1,

            "holm_threshold": round(
                holm_threshold, 8
            ),
        })

    return comparisons


# ============================================================
# BENCHMARK EXECUTION
# ============================================================

def benchmark():

    modes = list(MODES.keys())

    results = {
        mode: []
        for mode in modes
    }

    try:

        for repetition in range(
            1,
            REPETITIONS + 1
        ):

            print(
                f"\n===== REPETITION {repetition} ====="
            )

            # Warm-up
            for mode in modes:

                for _ in range(WARMUP):
                    execute_query(mode)

            # Randomized paired measurements
            for run_number in range(
                1,
                RUNS + 1
            ):

                order = modes.copy()

                random.shuffle(order)

                for mode in order:

                    result = execute_query(mode)

                    expected = MODES[mode]["expected"]

                    if result["node"] != expected:

                        raise RuntimeError(
                            f"{mode}: expected {expected}, "
                            f"got {result['node']}"
                        )

                    if result["rows"] != EXPECTED_ROWS:

                        raise ValueError(
                            f"Expected {EXPECTED_ROWS} rows, "
                            f"got {result['rows']}"
                        )

                    results[mode].append({

                        "repetition": repetition,

                        "run": run_number,

                        **result,
                    })

        return results

    finally:

        with connection.cursor() as cursor:

            for name in (
                "enable_seqscan",
                "enable_indexscan",
                "enable_indexonlyscan",
                "enable_bitmapscan",
            ):

                cursor.execute(
                    f"RESET {name}"
                )


# ============================================================
# CSV EXPORT
# ============================================================

def save_csv(raw_results, timestamp):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    path = OUTPUT_DIR / (
        f"index_server_raw_{timestamp}.csv"
    )

    fields = [
        "repetition",
        "run",
        "mode",
        "execution_ms",
        "planning_ms",
        "rows",
        "shared_hit",
        "shared_read",
        "node",
    ]

    with path.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()

        for mode, measurements in raw_results.items():

            for item in measurements:

                writer.writerow({
                    "mode": mode,
                    **item,
                })

    return path


# ============================================================
# JSON EXPORT
# ============================================================

def save_json(data, timestamp):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    path = OUTPUT_DIR / (
        f"index_server_analysis_{timestamp}.json"
    )

    with path.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )

    return path


# ============================================================
# MAIN RUN FUNCTION
# ============================================================

def run():

    timestamp = datetime.now(
        timezone.utc
    ).strftime(
        "%Y%m%dT%H%M%SZ"
    )

    print(
        "\n===== POSTGRESQL SERVER-SIDE INDEX BENCHMARK ====="
    )

    print(f"Repetitions: {REPETITIONS}")

    print(f"Runs per repetition: {RUNS}")

    print(f"Warm-up per repetition: {WARMUP}")

    print(
        "Total paired measurements per mode: "
        f"{RUNS * REPETITIONS}"
    )

    # Execute benchmark
    raw_results = benchmark()

    # Descriptive statistics
    summary = {
        mode: calculate_stats(data)
        for mode, data in raw_results.items()
    }

    # Pairwise statistical comparisons
    comparisons = {

        "index_vs_sequential": analyze_pair(
            raw_results,
            "sequential",
            "index",
        ),

        "bitmap_vs_sequential": analyze_pair(
            raw_results,
            "sequential",
            "bitmap",
        ),

        "index_vs_bitmap": analyze_pair(
            raw_results,
            "bitmap",
            "index",
        ),
    }

    # Apply Holm correction
    comparisons = apply_holm_correction(
        comparisons,
        alpha=SIGNIFICANCE_LEVEL,
    )

    # Print descriptive statistics
    for mode, result in summary.items():

        print(
            f"\n===== {mode.upper()} ====="
        )

        for key, value in result.items():

            print(
                f"{key}: {value}"
            )

    # Print statistical analysis
    print(
        "\n===== STATISTICAL ANALYSIS ====="
    )

    for name, result in comparisons.items():

        print(
            f"\n{name.upper()}"
        )

        print(
            f"Paired runs: {result['paired_runs']}"
        )

        print(
            f"Mean difference: "
            f"{result['mean_difference_ms']} ms"
        )

        print(
            f"Median difference: "
            f"{result['median_difference_ms']} ms"
        )

        print(
            f"Wilcoxon statistic: "
            f"{result['wilcoxon_statistic']}"
        )

        print(
            f"Raw p-value: "
            f"{result['p_value']}"
        )

        print(
            f"Significant before correction: "
            f"{result['significant_before_correction_at_0_05']}"
        )

        print(
            f"Holm adjusted p-value: "
            f"{result['p_value_holm_adjusted']}"
        )

        print(
            f"Holm threshold: "
            f"{result['holm_threshold']}"
        )

        print(
            f"Significant after Holm: "
            f"{result['significant_after_holm']}"
        )

        print(
            f"95% CI: "
            f"{result['confidence_interval']}"
        )

        print(
            f"Effect size: "
            f"{result['effect_size_rank_biserial']}"
        )

        print(
            f"Effect interpretation: "
            f"{result['effect_interpretation']}"
        )

    # Performance comparison
    baseline = (
        summary["sequential"]["average_execution_ms"]
    )

    print(
        "\n===== PERFORMANCE COMPARISON ====="
    )

    for mode in ("index", "bitmap"):

        current = (
            summary[mode]["average_execution_ms"]
        )

        print(
            f"\n{mode.upper()} vs SEQUENTIAL:"
        )

        print(
            f"Speedup: {baseline / current:.2f}x"
        )

        print(
            f"Time reduction: "
            f"{(baseline - current) / baseline * 100:.2f}%"
        )

    # Build JSON report
    report = {

        "metadata": {

            "timestamp_utc": timestamp,

            "category_id": CATEGORY_ID,

            "expected_rows": EXPECTED_ROWS,

            "repetitions": REPETITIONS,

            "runs_per_repetition": RUNS,

            "paired_runs_per_mode": (
                RUNS * REPETITIONS
            ),

            "warmup_per_repetition": WARMUP,

            "bootstrap_iterations": (
                BOOTSTRAP_ITERATIONS
            ),

            "random_seed": RANDOM_SEED,

            "confidence_level": 0.95,

            "significance_level": (
                SIGNIFICANCE_LEVEL
            ),

            "multiple_testing_correction": (
                "Holm-Bonferroni"
            ),

            "number_of_comparisons": len(
                comparisons
            ),
        },

        "summary": summary,

        "statistical_analysis": comparisons,

        "raw_results": raw_results,
    }

    # Save results
    csv_path = save_csv(
        raw_results,
        timestamp
    )

    json_path = save_json(
        report,
        timestamp
    )

    print(
        "\n===== FILES SAVED ====="
    )

    print(
        f"CSV: {csv_path}"
    )

    print(
        f"JSON: {json_path}"
    )

    print(
        "\n===== BENCHMARK COMPLETED ====="
    )


if __name__ == "__main__":
    run()
