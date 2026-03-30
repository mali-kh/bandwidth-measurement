#!/usr/bin/env python3
"""
Visualization for sparse bandwidth estimation experiments.

Generates plots for:
- Accuracy vs sparsity
- Overhead reduction
- Matrix heatmaps
"""

import json
import argparse
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path


def plot_accuracy_vs_sparsity(results: dict, output_dir: str = "results"):
    """Plot RMSE and MAE vs sampling fraction."""
    output_path = Path(output_dir)

    if 'results' in results:
        # Simulation results format
        methods = list(results['results'].keys())
        sparsities = []
        for key in results['results'][methods[0]].keys():
            sparsities.append(int(key.replace('%', '')))
        sparsities = sorted(sparsities)

        fig, axes = plt.subplots(1, 2, figsize=(12, 5))

        for method in methods:
            rmse_vals = []
            rmse_stds = []
            mae_vals = []
            mae_stds = []

            for s in sparsities:
                key = f'{s}%'
                rmse_vals.append(results['results'][method][key]['rmse_mean'])
                rmse_stds.append(results['results'][method][key]['rmse_std'])
                mae_vals.append(results['results'][method][key]['mae_mean'])
                mae_stds.append(results['results'][method][key]['mae_std'])

            axes[0].errorbar(sparsities, rmse_vals, yerr=rmse_stds,
                           marker='o', label=method.upper(), capsize=5)
            axes[1].errorbar(sparsities, mae_vals, yerr=mae_stds,
                           marker='s', label=method.upper(), capsize=5)

    else:
        # Mininet results format
        sparsities = []
        rmse_svd = []
        rmse_nmf = []
        mae_svd = []
        mae_nmf = []

        for key, data in results['sparsity_results'].items():
            sparsities.append(int(key.replace('%', '')))
            rmse_svd.append(data['svd']['rmse'])
            rmse_nmf.append(data['nmf']['rmse'])
            mae_svd.append(data['svd']['mae'])
            mae_nmf.append(data['nmf']['mae'])

        # Sort by sparsity
        sorted_idx = np.argsort(sparsities)
        sparsities = [sparsities[i] for i in sorted_idx]
        rmse_svd = [rmse_svd[i] for i in sorted_idx]
        rmse_nmf = [rmse_nmf[i] for i in sorted_idx]
        mae_svd = [mae_svd[i] for i in sorted_idx]
        mae_nmf = [mae_nmf[i] for i in sorted_idx]

        fig, axes = plt.subplots(1, 2, figsize=(12, 5))

        axes[0].plot(sparsities, rmse_svd, 'o-', label='SVD')
        axes[0].plot(sparsities, rmse_nmf, 's-', label='NMF')
        axes[1].plot(sparsities, mae_svd, 'o-', label='SVD')
        axes[1].plot(sparsities, mae_nmf, 's-', label='NMF')

    axes[0].set_xlabel('Sampling Fraction (%)')
    axes[0].set_ylabel('RMSE (Mbps)')
    axes[0].set_title('Reconstruction Error vs Sparsity')
    axes[0].legend()
    axes[0].grid(True, alpha=0.3)

    axes[1].set_xlabel('Sampling Fraction (%)')
    axes[1].set_ylabel('MAE (Mbps)')
    axes[1].set_title('Mean Absolute Error vs Sparsity')
    axes[1].legend()
    axes[1].grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_path / 'accuracy_vs_sparsity.png', dpi=150)
    plt.savefig(output_path / 'accuracy_vs_sparsity.pdf')
    print(f"Saved accuracy plot to {output_path / 'accuracy_vs_sparsity.png'}")
    plt.close()


def plot_overhead_reduction(results: dict, output_dir: str = "results"):
    """Plot measurement overhead reduction."""
    output_path = Path(output_dir)

    if 'sparsity_results' not in results:
        print("Overhead data not available in simulation results")
        return

    sparsities = []
    overhead_reduction = []
    measurement_time = []

    full_time = results.get('full_measurement_time_s', 0)

    for key, data in results['sparsity_results'].items():
        sparsities.append(int(key.replace('%', '')))
        overhead_reduction.append(data['overhead']['overhead_reduction'] * 100)
        measurement_time.append(data['sparse_measurement_time_s'])

    # Sort by sparsity
    sorted_idx = np.argsort(sparsities)
    sparsities = [sparsities[i] for i in sorted_idx]
    overhead_reduction = [overhead_reduction[i] for i in sorted_idx]
    measurement_time = [measurement_time[i] for i in sorted_idx]

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    # Overhead reduction
    axes[0].bar(range(len(sparsities)), overhead_reduction, color='steelblue')
    axes[0].set_xticks(range(len(sparsities)))
    axes[0].set_xticklabels([f'{s}%' for s in sparsities])
    axes[0].set_xlabel('Sampling Fraction')
    axes[0].set_ylabel('Overhead Reduction (%)')
    axes[0].set_title('Measurement Overhead Reduction')
    axes[0].set_ylim(0, 100)

    for i, v in enumerate(overhead_reduction):
        axes[0].text(i, v + 2, f'{v:.1f}%', ha='center')

    # Measurement time comparison
    measurement_time.insert(0, full_time)
    labels = ['Full Mesh'] + [f'{s}%' for s in sparsities]
    colors = ['coral'] + ['steelblue'] * len(sparsities)

    axes[1].bar(range(len(labels)), measurement_time, color=colors)
    axes[1].set_xticks(range(len(labels)))
    axes[1].set_xticklabels(labels)
    axes[1].set_xlabel('Sampling Method')
    axes[1].set_ylabel('Measurement Time (s)')
    axes[1].set_title('Measurement Time Comparison')

    plt.tight_layout()
    plt.savefig(output_path / 'overhead_reduction.png', dpi=150)
    plt.savefig(output_path / 'overhead_reduction.pdf')
    print(f"Saved overhead plot to {output_path / 'overhead_reduction.png'}")
    plt.close()


def plot_matrix_heatmap(
    matrix: np.ndarray,
    title: str,
    output_path: Path,
    filename: str
):
    """Plot bandwidth matrix as heatmap."""
    fig, ax = plt.subplots(figsize=(8, 6))

    im = ax.imshow(matrix, cmap='YlOrRd', aspect='equal')
    ax.set_title(title)
    ax.set_xlabel('Destination Host')
    ax.set_ylabel('Source Host')

    cbar = plt.colorbar(im, ax=ax, label='Bandwidth (Mbps)')

    plt.tight_layout()
    plt.savefig(output_path / f'{filename}.png', dpi=150)
    plt.close()


def plot_comparison_heatmaps(
    ground_truth: np.ndarray,
    sparse: np.ndarray,
    completed: np.ndarray,
    mask: np.ndarray,
    output_dir: str = "results",
    prefix: str = ""
):
    """Plot side-by-side comparison of matrices."""
    output_path = Path(output_dir)

    fig, axes = plt.subplots(1, 4, figsize=(16, 4))

    vmin = 0
    vmax = np.max(ground_truth)

    # Ground truth
    im0 = axes[0].imshow(ground_truth, cmap='YlOrRd', vmin=vmin, vmax=vmax)
    axes[0].set_title('Ground Truth')

    # Sparse observations
    sparse_viz = np.where(mask, sparse, np.nan)
    im1 = axes[1].imshow(sparse_viz, cmap='YlOrRd', vmin=vmin, vmax=vmax)
    axes[1].set_title(f'Sparse ({np.sum(mask)} samples)')

    # Completed
    im2 = axes[2].imshow(completed, cmap='YlOrRd', vmin=vmin, vmax=vmax)
    axes[2].set_title('Completed')

    # Error
    error = np.abs(ground_truth - completed)
    im3 = axes[3].imshow(error, cmap='Reds')
    axes[3].set_title('Absolute Error')

    for ax in axes:
        ax.set_xlabel('Destination')
        ax.set_ylabel('Source')

    plt.colorbar(im0, ax=axes[0], label='Mbps', shrink=0.8)
    plt.colorbar(im1, ax=axes[1], label='Mbps', shrink=0.8)
    plt.colorbar(im2, ax=axes[2], label='Mbps', shrink=0.8)
    plt.colorbar(im3, ax=axes[3], label='Error', shrink=0.8)

    plt.tight_layout()
    filename = f'{prefix}matrix_comparison.png' if prefix else 'matrix_comparison.png'
    plt.savefig(output_path / filename, dpi=150)
    print(f"Saved comparison plot to {output_path / filename}")
    plt.close()


def plot_error_distribution(
    ground_truth: np.ndarray,
    completed: np.ndarray,
    mask: np.ndarray,
    output_dir: str = "results"
):
    """Plot distribution of reconstruction errors."""
    output_path = Path(output_dir)

    # Compute errors on unobserved entries
    eval_mask = ~mask
    np.fill_diagonal(eval_mask, False)

    errors = (completed - ground_truth)[eval_mask]
    abs_errors = np.abs(errors)

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    # Histogram of errors
    axes[0].hist(errors, bins=30, edgecolor='black', alpha=0.7)
    axes[0].axvline(x=0, color='r', linestyle='--', label='Zero error')
    axes[0].set_xlabel('Error (Mbps)')
    axes[0].set_ylabel('Frequency')
    axes[0].set_title('Distribution of Reconstruction Errors')
    axes[0].legend()

    # CDF of absolute errors
    sorted_errors = np.sort(abs_errors)
    cdf = np.arange(1, len(sorted_errors) + 1) / len(sorted_errors)
    axes[1].plot(sorted_errors, cdf)
    axes[1].set_xlabel('Absolute Error (Mbps)')
    axes[1].set_ylabel('CDF')
    axes[1].set_title('CDF of Absolute Errors')
    axes[1].grid(True, alpha=0.3)

    # Add percentile markers
    for p in [50, 90, 95]:
        val = np.percentile(abs_errors, p)
        axes[1].axhline(y=p/100, color='gray', linestyle=':', alpha=0.5)
        axes[1].axvline(x=val, color='gray', linestyle=':', alpha=0.5)
        axes[1].annotate(f'P{p}: {val:.1f}', xy=(val, p/100),
                        xytext=(val + 5, p/100 - 0.05))

    plt.tight_layout()
    plt.savefig(output_path / 'error_distribution.png', dpi=150)
    print(f"Saved error distribution to {output_path / 'error_distribution.png'}")
    plt.close()


def generate_all_plots(results_file: str, output_dir: str = None):
    """Generate all plots from results file."""
    results_path = Path(results_file)

    if output_dir is None:
        output_dir = results_path.parent

    with open(results_path, 'r') as f:
        results = json.load(f)

    print(f"Generating plots from {results_file}...")

    # Accuracy vs sparsity
    plot_accuracy_vs_sparsity(results, output_dir)

    # Overhead reduction (Mininet only)
    if 'sparsity_results' in results:
        plot_overhead_reduction(results, output_dir)

    print("Done!")


def main():
    parser = argparse.ArgumentParser(description='Generate experiment plots')
    parser.add_argument(
        'results_file',
        help='Path to results JSON file'
    )
    parser.add_argument(
        '--output', '-o', type=str, default=None,
        help='Output directory (default: same as results file)'
    )

    args = parser.parse_args()
    generate_all_plots(args.results_file, args.output)


if __name__ == '__main__':
    main()
