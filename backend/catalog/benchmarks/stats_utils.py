"""
Shared statistical utilities for all benchmark experiments.

All paired comparisons use:
  * Wilcoxon signed-rank test (two-sided) on paired differences,
  * 95% percentile bootstrap CI for the mean paired difference,
  * matched-pairs rank-biserial correlation as effect size,
  * Holm-Bonferroni correction across the comparisons of one experiment.
"""

import csv
import json
import math
import random
import statistics
from datetime import datetime, timezone
from pathlib import Path

from scipy import stats

RESULTS_DIR = Path(__file__).resolve().parent / "results"

BOOTSTRAP_ITERATIONS = 10000
RANDOM_SEED = 42
ALPHA = 0.05


def timestamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def percentile(values, p):
    """Nearest-rank percentile, p in [0, 1]."""
    ordered = sorted(values)
    index = max(0, math.ceil(p * len(ordered)) - 1)
    return ordered[index]


def describe(values):
    return {
        "n": len(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "stdev": statistics.stdev(values) if len(values) > 1 else 0.0,
        "min": min(values),
        "max": max(values),
        "p95": percentile(values, 0.95),
        "p99": percentile(values, 0.99),
    }


def bootstrap_mean_ci(values, seed=RANDOM_SEED, iterations=BOOTSTRAP_ITERATIONS):
    rng = random.Random(seed)
    n = len(values)
    means = [statistics.fmean(rng.choices(values, k=n)) for _ in range(iterations)]
    return {
        "lower_95": percentile(means, 0.025),
        "upper_95": percentile(means, 0.975),
        "method": "Percentile bootstrap",
        "iterations": iterations,
    }


def rank_biserial(differences):
    nonzero = [d for d in differences if not math.isclose(d, 0.0, abs_tol=1e-12)]
    if not nonzero:
        return 0.0
    ranks = stats.rankdata([abs(d) for d in nonzero])
    pos = sum(r for d, r in zip(nonzero, ranks) if d > 0)
    neg = sum(r for d, r in zip(nonzero, ranks) if d < 0)
    return (pos - neg) / (pos + neg)


def effect_label(effect):
    m = abs(effect)
    if m < 0.1:
        return "Negligible"
    if m < 0.3:
        return "Small"
    if m < 0.5:
        return "Medium"
    return "Large"


def paired_comparison(baseline, treatment, name, seed=RANDOM_SEED):
    """
    baseline, treatment: equally long lists of paired measurements.
    Positive difference (baseline - treatment) means treatment is faster.
    """
    if len(baseline) != len(treatment) or len(baseline) < 2:
        raise ValueError("Paired samples must have equal length >= 2")

    diffs = [b - t for b, t in zip(baseline, treatment)]

    if all(math.isclose(d, 0.0, abs_tol=1e-12) for d in diffs):
        w_stat, p_value = 0.0, 1.0
    else:
        res = stats.wilcoxon(diffs, alternative="two-sided", zero_method="wilcox", method="auto")
        w_stat, p_value = float(res.statistic), float(res.pvalue)

    effect = rank_biserial(diffs)
    b_mean = statistics.mean(baseline)
    t_mean = statistics.mean(treatment)

    return {
        "comparison": name,
        "paired_runs": len(diffs),
        "baseline_mean": b_mean,
        "treatment_mean": t_mean,
        "speedup_mean": b_mean / t_mean if t_mean else None,
        "speedup_median": statistics.median(baseline) / statistics.median(treatment)
        if statistics.median(treatment) else None,
        "reduction_pct": (b_mean - t_mean) / b_mean * 100 if b_mean else None,
        "mean_difference": statistics.mean(diffs),
        "median_difference": statistics.median(diffs),
        "difference_ci_95": bootstrap_mean_ci(diffs, seed=seed),
        "wilcoxon_statistic": w_stat,
        "p_value": p_value,
        "effect_size_rank_biserial": effect,
        "effect_interpretation": effect_label(effect),
    }


def holm(comparisons, alpha=ALPHA):
    """Holm-Bonferroni step-down correction, in place. p-values are not rounded."""
    items = sorted(comparisons.items(), key=lambda kv: kv[1]["p_value"])
    m = len(items)
    running_max = 0.0
    still_rejecting = True
    for rank, (name, res) in enumerate(items):
        k = m - rank
        adjusted = max(running_max, min(1.0, k * res["p_value"]))
        running_max = adjusted
        significant = still_rejecting and res["p_value"] <= alpha / k
        if not significant:
            still_rejecting = False
        res.update({
            "p_value_holm_adjusted": adjusted,
            "holm_threshold": alpha / k,
            "holm_rank": rank + 1,
            "significant_after_holm": significant,
        })
    return comparisons


def save_csv(rows, prefix, stamp):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{prefix}_raw_{stamp}.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return path


def save_json(report, prefix, stamp):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"{prefix}_analysis_{stamp}.json"
    with path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    return path


def environment_info():
    import platform
    import django
    import rest_framework
    from django.db import connection

    with connection.cursor() as c:
        c.execute("SELECT version()")
        pg = c.fetchone()[0]
    return {
        "python": platform.python_version(),
        "django": django.get_version(),
        "drf": rest_framework.VERSION,
        "postgresql": pg,
        "platform": platform.platform(),
        "machine": platform.machine(),
    }


def prepare():
    """Disable DEBUG query logging so that it does not distort timings."""
    from django.conf import settings
    settings.DEBUG = False
