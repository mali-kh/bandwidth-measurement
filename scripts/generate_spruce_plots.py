#!/usr/bin/env python3
"""Generate plots for SPRUCE 32-host experiment results."""

import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pathlib import Path

RESULTS_DIR = Path("results")
OUTPUT_DIR = Path("results/comparison")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

with open(RESULTS_DIR / "spruce_100flows" / "experiment_results.json") as f:
    data = json.load(f)

cr = data["completion_results"]

# --- Plot 1: SPRUCE accuracy vs sparsity (all methods, rank=2) ---
def plot_spruce_accuracy():
    fracs = [10, 20, 30, 40, 50, 60, 70, 80, 90]
    rank = 2

    methods = {"svd": ("SVD", "o-", "#1f77b4"),
               "nmf": ("NMF", "s-", "#ff7f0e"),
               "als": ("ALS", "^-", "#2ca02c")}

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    for method, (label, style, color) in methods.items():
        rmse_vals, corr_vals = [], []
        for frac in fracs:
            key = f"rank{rank}_{frac}pct_{method}"
            rmse_vals.append(cr[key]["rmse"])
            corr_vals.append(cr[key]["correlation"])
        axes[0].plot(fracs, rmse_vals, style, label=label, color=color, markersize=7)
        axes[1].plot(fracs, corr_vals, style, label=label, color=color, markersize=7)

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

    plt.suptitle("SPRUCE: 32-Host Clos Topology, 100 Concurrent Flows (rank=2)", fontsize=14, y=1.02)
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "spruce_accuracy_vs_sparsity.png", dpi=150, bbox_inches="tight")
    plt.savefig(OUTPUT_DIR / "spruce_accuracy_vs_sparsity.pdf", bbox_inches="tight")
    print("Saved spruce_accuracy_vs_sparsity")
    plt.close()


# --- Plot 2: SPRUCE overhead tradeoff ---
def plot_spruce_overhead():
    fracs = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
    n_hosts = 32
    full_probes = n_hosts * (n_hosts - 1)  # 992

    fig, ax = plt.subplots(figsize=(8, 5))

    reductions = [(1 - f) * 100 for f in fracs]
    corrs = [cr[f"rank2_{int(f*100)}pct_als"]["correlation"] for f in fracs]

    ax2 = ax.twinx()
    ax.bar([f*100 for f in fracs], reductions, width=7, alpha=0.6, color="steelblue", label="Overhead Reduction")
    ax2.plot([f*100 for f in fracs], corrs, "o-", color="coral", linewidth=2, markersize=8, label="ALS Correlation")

    ax.set_xlabel("Sampling Fraction (%)", fontsize=12)
    ax.set_ylabel("Overhead Reduction (%)", fontsize=12, color="steelblue")
    ax2.set_ylabel("Correlation with Ground Truth", fontsize=12, color="coral")
    ax2.set_ylim(0, 1.05)
    ax.set_ylim(0, 100)

    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, labels1 + labels2, loc="center right", fontsize=11)

    ax.set_title("SPRUCE: Accuracy/Overhead Trade-off (ALS, rank=2, 32 hosts)", fontsize=13)
    ax.grid(True, alpha=0.2)

    ax.annotate("20% sampling\n80% reduction\nr=0.90",
                xy=(20, 80), xytext=(42, 85),
                fontsize=10, ha="center",
                arrowprops=dict(arrowstyle="->", color="black"),
                bbox=dict(boxstyle="round,pad=0.3", facecolor="lightyellow"))

    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "spruce_overhead_tradeoff.png", dpi=150, bbox_inches="tight")
    plt.savefig(OUTPUT_DIR / "spruce_overhead_tradeoff.pdf", bbox_inches="tight")
    print("Saved spruce_overhead_tradeoff")
    plt.close()


# --- Plot 3: iperf vs SPRUCE comparison ---
def plot_iperf_vs_spruce():
    # iperf (dctcp_snapshot_oversub, rank=4 ALS)
    with open(RESULTS_DIR / "dctcp_snapshot_oversub" / "experiment_results.json") as f:
        iperf_data = json.load(f)
    iperf_agg = iperf_data["aggregated"]

    fracs = [10, 20, 30, 40, 50, 60, 70]

    iperf_corr = [iperf_agg[f"rank4_{f}pct_als"]["correlation"] for f in fracs]
    spruce_corr = [cr[f"rank2_{f}pct_als"]["correlation"] for f in fracs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(fracs, iperf_corr, "o-", color="#d62728", linewidth=2, markersize=8, label="iperf (16 hosts, intrusive)")
    ax.plot(fracs, spruce_corr, "^-", color="#2ca02c", linewidth=2, markersize=8, label="SPRUCE (32 hosts, non-intrusive)")

    ax.set_xlabel("Sampling Fraction (%)", fontsize=12)
    ax.set_ylabel("ALS Correlation with Ground Truth", fontsize=12)
    ax.set_title("Intrusive (iperf) vs Non-Intrusive (SPRUCE) Measurement", fontsize=13)
    ax.legend(fontsize=11)
    ax.grid(True, alpha=0.3)
    ax.set_ylim(0, 1.05)

    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "iperf_vs_spruce.png", dpi=150, bbox_inches="tight")
    plt.savefig(OUTPUT_DIR / "iperf_vs_spruce.pdf", bbox_inches="tight")
    print("Saved iperf_vs_spruce")
    plt.close()


if __name__ == "__main__":
    plot_spruce_accuracy()
    plot_spruce_overhead()
    plot_iperf_vs_spruce()
    print(f"\nAll SPRUCE plots saved to {OUTPUT_DIR}/")
