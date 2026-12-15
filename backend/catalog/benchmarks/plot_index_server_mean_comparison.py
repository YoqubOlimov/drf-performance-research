
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results"
FIGURES_DIR = BASE_DIR / "figures"

EXPERIMENTS = {
    "Experiment 1": "index_server_analysis_20261120T145307Z.json",
    "Experiment 2": "index_server_analysis_20261120T151155Z.json",
}

METHODS = ["index", "bitmap", "sequential"]

LABELS = {
    "index": "Index Scan",
    "bitmap": "Bitmap Heap Scan",
    "sequential": "Sequential Scan",
}

COLORS = {
    "Experiment 1": "#2878B5",
    "Experiment 2": "#E07A35",
}

MARKERS = {
    "Experiment 1": "o",
    "Experiment 2": "s",
}


# ============================================================
# LOAD EXPERIMENT RESULTS
# ============================================================

def load_results():
    data = {}

    for experiment, filename in EXPERIMENTS.items():
        path = RESULTS_DIR / filename

        if not path.exists():
            raise FileNotFoundError(
                f"Result file not found: {path}"
            )

        with path.open("r", encoding="utf-8") as file:
            json_data = json.load(file)

        summary = json_data["summary"]

        data[experiment] = {
            method: summary[method]["average_execution_ms"]
            for method in METHODS
        }

    return data


# ============================================================
# CREATE MEAN EXECUTION TIME COMPARISON
# ============================================================

def create_figure():
    results = load_results()

    fig, ax = plt.subplots(figsize=(10, 6))

    y_positions = np.arange(len(METHODS))

    offsets = {
        "Experiment 1": -0.12,
        "Experiment 2": 0.12,
    }

    # Plot both experiments
    for experiment in EXPERIMENTS:

        values = [
            results[experiment][method]
            for method in METHODS
        ]

        positions = y_positions + offsets[experiment]

        ax.scatter(
            values,
            positions,
            label=experiment,
            color=COLORS[experiment],
            marker=MARKERS[experiment],
            s=100,
            zorder=3,
            edgecolors="black",
            linewidths=0.6,
        )

        # Add values next to points
        for value, position in zip(values, positions):
            ax.annotate(
                f"{value:.4f}",
                (value, position),
                xytext=(8, 0),
                textcoords="offset points",
                va="center",
                fontsize=9,
            )

    # Logarithmic X-axis
    ax.set_xscale("log")
    ax.set_xlim(0.018, 0.65)

    # Y-axis labels
    ax.set_yticks(y_positions)
    ax.set_yticklabels([
        LABELS[method]
        for method in METHODS
    ])

    # Axis titles
    ax.set_xlabel(
        "Mean Execution Time (ms)",
        fontsize=11,
    )

    ax.set_ylabel(
        "PostgreSQL Scan Strategy",
        fontsize=11,
    )

    # Main title
    ax.set_title(
        "Mean Execution Time Comparison Across Two Experiments",
        fontsize=13,
        pad=15,
    )

    # Grid
    ax.grid(
        axis="x",
        linestyle="--",
        alpha=0.35,
    )

    # Legend
    ax.legend(
        title="Experiment",
        frameon=False,
    )

    ax.invert_yaxis()

    # Figure caption
    fig.text(
        0.5,
        0.015,
        "90 measured runs per scan strategy in each experiment. "
        "X-axis uses a logarithmic scale. Lower values indicate "
        "better performance.",
        ha="center",
        fontsize=8,
    )

    # Layout
    fig.tight_layout(
        rect=[0, 0.09, 1, 1]
    )

    # Ensure output directory exists
    FIGURES_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Save figure without overwriting the original
    output = (
        FIGURES_DIR /
        "01_mean_execution_comparison_v2.png"
    )

    fig.savefig(
        output,
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(fig)

    print("\nFigure generated successfully!")
    print(f"Saved to: {output}")


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":
    create_figure()
