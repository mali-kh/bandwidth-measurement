#!/usr/bin/env python3
"""Generate comparison plots for the checkin report."""

import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pathlib import Path

RESULTS_DIR = Path("results")
OUTPUT_DIR = Path("results/comparison")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ---------- Plot 1: Accuracy vs Sparsity (main experiment, all methods) ----------

def plot_accuracy_vs_sparsity():
    """Best method comparison across sparsity levels for the oversubscribed topology."""
    with open(RESULTS_DIR / "dctcp_snapshot_oversub" / "experiment_results.json") as f:
        data = json.load(f)
    agg = data["aggregated"]

    fracs = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
    rank = 4  # middle rank

    methods = {"svd": ("SVD", "o-", "#1f77b4"),
               "nmf": ("NMF", "s-", "#ff7f0e"),
               "als": ("ALS", "^-", "#2ca02c")}

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    for method, (label, style, color) in methods.items():
        rmse_vals, corr_vals = [], []
        for frac in fracs:
            key = f"rank{rank}_{int(frac*100)}pct_{method}"
            rmse_vals.append(agg[key]["rmse"])
            corr_vals.append(agg[key]["correlation"])
        axes[0].plot([f*100 for f in fracs], rmse_vals, style, label=label, color=color, markersize=7)
        axes[1].plot([f*100 for f in fracs], corr_vals, style, label=label, color=color, markersize=7)

    axes[0].set_xlabel("Sampling Fraction (%)", fontsize=12)
    axes[0].set_ylabel("RMSE (Mbps)", fontsize=12)
    axes[0].set_title("Reconstruction Error vs Sampling Rate", fontsize=13)
    axes[0].legend(fontsize=11)
    axes[0].grid(True, alpha=0.3)

    axes[1].set_xlabel("Sampling Fraction (%)", fontsize=12)
    axes[1].set_ylabel("Correlation", fontsize=12)
    axes[1].set_title("Correlation with Ground Truth vs Sampling Rate", fontsize=13)
    axes[1].legend(fontsize=11)
    axes[1].grid(True, alpha=0.3)
    axes[1].set_ylim(0, 1.05)

    plt.suptitle("Fat-Tree k=4, 4:1 Oversubscription, 30 Concurrent Flows (rank=4)", fontsize=14, y=1.02)
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "accuracy_vs_sparsity.png", dpi=150, bbox_inches="tight")
    plt.savefig(OUTPUT_DIR / "accuracy_vs_sparsity.pdf", bbox_inches="tight")
    print("Saved accuracy_vs_sparsity")
    plt.close()


# ---------- Plot 2: Rank comparison ----------

def plot_rank_comparison():
    """Show effect of rank on ALS (best method)."""
    with open(RESULTS_DIR / "dctcp_snapshot_oversub" / "experiment_results.json") as f:
        data = json.load(f)
    agg = data["aggregated"]

    fracs = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
    ranks = [2, 4, 8]
    colors = ["#1f77b4", "#ff7f0e", "#2ca02c"]
    method = "als"

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    for rank, color in zip(ranks, colors):
        rmse_vals, corr_vals = [], []
        for frac in fracs:
            key = f"rank{rank}_{int(frac*100)}pct_{method}"
            rmse_vals.append(agg[key]["rmse"])
            corr_vals.append(agg[key]["correlation"])
        axes[0].plot([f*100 for f in fracs], rmse_vals, "o-", label=f"rank={rank}", color=color, markersize=7)
        axes[1].plot([f*100 for f in fracs], corr_vals, "o-", label=f"rank={rank}", color=color, markersize=7)

    axes[0].set_xlabel("Sampling Fraction (%)", fontsize=12)
    axes[0].set_ylabel("RMSE (Mbps)", fontsize=12)
    axes[0].set_title("ALS: Effect of Rank on RMSE", fontsize=13)
    axes[0].legend(fontsize=11)
    axes[0].grid(True, alpha=0.3)

    axes[1].set_xlabel("Sampling Fraction (%)", fontsize=12)
    axes[1].set_ylabel("Correlation", fontsize=12)
    axes[1].set_title("ALS: Effect of Rank on Correlation", fontsize=13)
    axes[1].legend(fontsize=11)
    axes[1].grid(True, alpha=0.3)
    axes[1].set_ylim(0, 1.05)

    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "rank_comparison.png", dpi=150, bbox_inches="tight")
    plt.savefig(OUTPUT_DIR / "rank_comparison.pdf", bbox_inches="tight")
    print("Saved rank_comparison")
    plt.close()


# ---------- Plot 3: Overhead reduction ----------

def plot_overhead():
    """Plot probe overhead reduction vs accuracy trade-off."""
    fracs = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
    n_hosts = 16
    full_probes = n_hosts * (n_hosts - 1)  # 240

    fig, ax = plt.subplots(figsize=(8, 5))

    with open(RESULTS_DIR / "dctcp_snapshot_oversub" / "experiment_results.json") as f:
        data = json.load(f)
    agg = data["aggregated"]

    probes = [int(f * full_probes) for f in fracs]
    reductions = [(1 - f) * 100 for f in fracs]
    corrs = [agg[f"rank4_{int(f*100)}pct_als"]["correlation"] for f in fracs]

    ax2 = ax.twinx()
    bars = ax.bar([f*100 for f in fracs], reductions, width=7, alpha=0.6, color="steelblue", label="Overhead Reduction")
    line = ax2.plot([f*100 for f in fracs], corrs, "o-", color="coral", linewidth=2, markersize=8, label="ALS Correlation")

    ax.set_xlabel("Sampling Fraction (%)", fontsize=12)
    ax.set_ylabel("Overhead Reduction (%)", fontsize=12, color="steelblue")
    ax2.set_ylabel("Correlation with Ground Truth", fontsize=12, color="coral")
    ax2.set_ylim(0, 1.05)
    ax.set_ylim(0, 100)

    # Combined legend
    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, labels1 + labels2, loc="center right", fontsize=11)

    ax.set_title("Accuracy-Overhead Trade-off (ALS, rank=4)", fontsize=13)
    ax.grid(True, alpha=0.2)

    # Annotate the sweet spot
    ax.annotate("Sweet spot:\n30% sampling\n70% overhead reduction\nr=0.69",
                xy=(30, 70), xytext=(50, 80),
                fontsize=10, ha="center",
                arrowprops=dict(arrowstyle="->", color="black"),
                bbox=dict(boxstyle="round,pad=0.3", facecolor="lightyellow"))

    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "overhead_tradeoff.png", dpi=150, bbox_inches="tight")
    plt.savefig(OUTPUT_DIR / "overhead_tradeoff.pdf", bbox_inches="tight")
    print("Saved overhead_tradeoff")
    plt.close()


# ---------- Plot 4: Cross-scenario comparison ----------

def plot_cross_scenario():
    """Compare best ALS results across different traffic scenarios."""
    scenarios = {
        "independent_flows": "Independent\nFlows",
        "competing_flows": "Competing\nFlows",
        "dctcp_websearch": "DCTCP\nWebSearch",
    }

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    for scenario_dir, label in scenarios.items():
        results_file = RESULTS_DIR / scenario_dir / "experiment_results.json"
        with open(results_file) as f:
            data = json.load(f)

        if "sparsity_results" in data:
            # Old format
            fracs, rmse_als, corr_als = [], [], []
            for key, vals in sorted(data["sparsity_results"].items(), key=lambda x: int(x[0].replace('%',''))):
                frac = int(key.replace('%', ''))
                fracs.append(frac)
                # Use ALS if available, else SVD
                if "als" in vals:
                    rmse_als.append(vals["als"]["rmse"])
                    corr_als.append(vals["als"]["correlation"])
                else:
                    rmse_als.append(vals["svd"]["rmse"])
                    corr_als.append(vals["svd"]["correlation"])
            axes[0].plot(fracs, rmse_als, "o-", label=label.replace('\n', ' '), markersize=6)
            axes[1].plot(fracs, corr_als, "o-", label=label.replace('\n', ' '), markersize=6)

    # Add oversubscribed snapshot (use rank=4 ALS)
    with open(RESULTS_DIR / "dctcp_snapshot_oversub" / "experiment_results.json") as f:
        data = json.load(f)
    agg = data["aggregated"]
    fracs_oversub = [10, 20, 30, 40, 50, 60, 70]
    rmse_oversub = [agg[f"rank4_{f}pct_als"]["rmse"] for f in fracs_oversub]
    corr_oversub = [agg[f"rank4_{f}pct_als"]["correlation"] for f in fracs_oversub]
    axes[0].plot(fracs_oversub, rmse_oversub, "o-", label="Oversub 4:1", markersize=6)
    axes[1].plot(fracs_oversub, corr_oversub, "o-", label="Oversub 4:1", markersize=6)

    for ax in axes:
        ax.set_xlabel("Sampling Fraction (%)", fontsize=12)
        ax.legend(fontsize=10)
        ax.grid(True, alpha=0.3)
    axes[0].set_ylabel("RMSE (Mbps)", fontsize=12)
    axes[0].set_title("RMSE Across Traffic Scenarios", fontsize=13)
    axes[1].set_ylabel("Correlation", fontsize=12)
    axes[1].set_title("Correlation Across Traffic Scenarios", fontsize=13)
    axes[1].set_ylim(0, 1.05)

    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "cross_scenario.png", dpi=150, bbox_inches="tight")
    plt.savefig(OUTPUT_DIR / "cross_scenario.pdf", bbox_inches="tight")
    print("Saved cross_scenario")
    plt.close()


# ---------- Plot 5: Method comparison bar chart at key sparsity levels ----------

def plot_method_bars():
    """Bar chart comparing methods at 20% and 50% sampling."""
    with open(RESULTS_DIR / "dctcp_snapshot_oversub" / "experiment_results.json") as f:
        data = json.load(f)
    agg = data["aggregated"]

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    target_fracs = [20, 50]
    rank = 4

    for ax, frac in zip(axes, target_fracs):
        methods_data = {}
        for method in ["svd", "nmf", "als"]:
            key = f"rank{rank}_{frac}pct_{method}"
            methods_data[method.upper()] = {
                "rmse": agg[key]["rmse"],
                "corr": agg[key]["correlation"]
            }

        names = list(methods_data.keys())
        rmses = [methods_data[n]["rmse"] for n in names]
        corrs = [methods_data[n]["corr"] for n in names]
        colors = ["#1f77b4", "#ff7f0e", "#2ca02c"][:len(names)]

        x = np.arange(len(names))
        width = 0.35

        bars1 = ax.bar(x - width/2, rmses, width, label="RMSE", color=colors, alpha=0.7)
        ax2 = ax.twinx()
        bars2 = ax2.bar(x + width/2, corrs, width, label="Correlation", color=colors, alpha=0.4, hatch="//")

        ax.set_ylabel("RMSE (Mbps)")
        ax2.set_ylabel("Correlation")
        ax2.set_ylim(0, 1.2)
        ax.set_xticks(x)
        ax.set_xticklabels(names, fontsize=11)
        ax.set_title(f"Method Comparison at {frac}% Sampling", fontsize=13)

        # Add value labels
        for bar, val in zip(bars1, rmses):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.5,
                   f"{val:.1f}", ha="center", va="bottom", fontsize=9)
        for bar, val in zip(bars2, corrs):
            ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02,
                    f"{val:.2f}", ha="center", va="bottom", fontsize=9)

    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "method_comparison_bars.png", dpi=150, bbox_inches="tight")
    plt.savefig(OUTPUT_DIR / "method_comparison_bars.pdf", bbox_inches="tight")
    print("Saved method_comparison_bars")
    plt.close()


if __name__ == "__main__":
    plot_accuracy_vs_sparsity()
    plot_rank_comparison()
    plot_overhead()
    plot_cross_scenario()
    plot_method_bars()
    print(f"\nAll plots saved to {OUTPUT_DIR}/")
