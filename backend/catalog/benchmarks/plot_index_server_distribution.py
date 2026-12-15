
import csv
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results"
FIGURES_DIR = BASE_DIR / "figures"

EXPERIMENTS = {
    "Experiment 1": "index_server_raw_20261120T145307Z.csv",
    "Experiment 2": "index_server_raw_20261120T151155Z.csv",
}

METHODS = ["index", "bitmap", "sequential"]

LABELS = {
    "index": "Index Scan",
    "bitmap": "Bitmap Heap Scan",
    "sequential": "Sequential Scan",
}

COLORS = {
    "index": "#2878B5",
    "bitmap": "#E0A13A",
    "sequential": "#39876A",
}

EXPECTED_RUNS = 90


# ============================================================
# LOAD RAW CSV DATA
# ============================================================

def load_experiment(filename):
    path = RESULTS_DIR / filename

    if not path.exists():
        raise FileNotFoundError(
            f"CSV file not found: {path}"
        )

    data = {method: [] for method in METHODS}

    with path.open("r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)

        required_columns = {
            "repetition",
            "run",
            "mode",
            "execution_ms",
        }

        if not required_columns.issubset(reader.fieldnames or []):
            raise ValueError(
                f"Missing required CSV columns in {filename}"
            )

        for row in reader:
            mode = row["mode"].strip().lower()

            if mode not in METHODS:
                raise ValueError(
                    f"Unexpected scan mode: {mode}"
                )

            execution_time = float(row["execution_ms"])

            if execution_time <= 0:
                raise ValueError(
                    f"Non-positive execution time: {execution_time}"
                )

            data[mode].append(execution_time)

    for method in METHODS:
        if len(data[method]) != EXPECTED_RUNS:
            raise ValueError(
                f"{filename}: {method} has "
                f"{len(data[method])} runs; "
                f"expected {EXPECTED_RUNS}"
            )

    return data


# ============================================================
# LOAD BOTH EXPERIMENTS
# ============================================================

def load_all_results():
    results = {}

    for experiment, filename in EXPERIMENTS.items():
        results[experiment] = load_experiment(filename)

    return results


# ============================================================
# CREATE EXECUTION TIME DISTRIBUTION FIGURE
# ============================================================

def create_figure():
    results = load_all_results()

    fig, ax = plt.subplots(figsize=(12, 7))

    positions = []
    box_data = []
    box_colors = []
    tick_labels = []

    current_position = 1

    # Prepare six boxplots:
    # 3 scan strategies × 2 independent experiments

    for experiment in EXPERIMENTS:
        for method in METHODS:
            values = results[experiment][method]

            box_data.append(values)
            positions.append(current_position)
            box_colors.append(COLORS[method])

            experiment_number = (
                "Exp. 1"
                if experiment == "Experiment 1"
                else "Exp. 2"
            )

            tick_labels.append(
                f"{experiment_number}\n{LABELS[method]}"
            )

            current_position += 1

        # Gap between experiments
        current_position += 0.7

    # Draw boxplots
    boxplot = ax.boxplot(
        box_data,
        positions=positions,
        widths=0.55,
        patch_artist=True,
        showfliers=True,
        whis=1.5,
        medianprops={
            "color": "black",
            "linewidth": 1.8,
        },
        whiskerprops={
            "color": "#444444",
            "linewidth": 1.2,
        },
        capprops={
            "color": "#444444",
            "linewidth": 1.2,
        },
        flierprops={
            "marker": "o",
            "markerfacecolor": "#D9534F",
            "markeredgecolor": "#8C2D2D",
            "markersize": 4,
            "alpha": 0.65,
        },
    )

    # Color each scan strategy consistently
    for patch, color in zip(
        boxplot["boxes"],
        box_colors,
    ):
        patch.set_facecolor(color)
        patch.set_alpha(0.75)
        patch.set_edgecolor("#333333")
        patch.set_linewidth(1.1)

    # Logarithmic Y-axis
    ax.set_yscale("log")

    # Axis labels
    ax.set_xticks(positions)
    ax.set_xticklabels(
        tick_labels,
        fontsize=9,
    )

    ax.set_ylabel(
        "Execution Time (ms, logarithmic scale)",
        fontsize=11,
    )

    ax.set_xlabel(
        "Experiment and Scan Strategy",
        fontsize=11,
    )

    # Title
    ax.set_title(
        "Execution Time Distribution Across Two Experiments",
        fontsize=14,
        pad=18,
    )

    # Separate experiment groups
    separator_position = 4.35

    ax.axvline(
        separator_position,
        color="#888888",
        linestyle="--",
        linewidth=1,
        alpha=0.6,
    )

    # Grid
    ax.grid(
        axis="y",
        linestyle="--",
        alpha=0.3,
    )

    ax.set_axisbelow(True)

    # Legend for scan strategies
    legend_handles = [
        Patch(
            facecolor=COLORS[method],
            edgecolor="#333333",
            alpha=0.75,
            label=LABELS[method],
        )
        for method in METHODS
    ]

    ax.legend(
        handles=legend_handles,
        title="Scan Strategy",
        frameon=False,
        loc="upper left",
    )

    # Figure caption
    fig.text(
        0.5,
        0.015,
        "Each boxplot represents 90 measured runs. "
        "Boxes show the interquartile range (IQR), "
        "center lines indicate medians, and whiskers "
        "extend to 1.5 × IQR. Outliers are displayed. "
        "Experiments are independent.",
        ha="center",
        fontsize=8,
    )

    # Layout
    fig.tight_layout(
        rect=[0, 0.09, 1, 1]
    )

    # Save figure
    FIGURES_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output = (
        FIGURES_DIR /
        "02_execution_time_distribution_v2.png"
    )

    fig.savefig(
        output,
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(fig)

    print("\nExecution time distribution generated successfully!")

    print(f"Output: {output}")

    print("\nValidated observations:")

    for experiment in EXPERIMENTS:
        for method in METHODS:
            print(
                f"{experiment} | "
                f"{LABELS[method]}: "
                f"{len(results[experiment][method])} runs"
            )




if __name__ == "__main__":
    create_figure()
