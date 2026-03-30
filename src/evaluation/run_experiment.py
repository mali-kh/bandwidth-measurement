#!/usr/bin/env python3
"""
Main experiment runner for sparse bandwidth estimation.

Orchestrates the full experiment pipeline:
1. Set up Mininet topology
2. Generate background traffic
3. Measure ground truth (full matrix)
4. Measure sparse samples
5. Run matrix completion
6. Evaluate and plot results
"""

import sys
import os
import json
import time
import argparse
import numpy as np
from pathlib import Path
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from matrix_completion.completion import (
    MatrixCompletion,
    evaluate_completion,
    simulate_sparse_sampling,
    run_completion_experiment
)

# Mininet imports are deferred to avoid requiring Mininet for simulation mode
def import_mininet_modules():
    """Import Mininet-dependent modules."""
    global create_network, FatTreeTopo, TrafficGenerator, apply_netem, BandwidthProbe
    from topology.fat_tree import create_network, FatTreeTopo
    from traffic.traffic_generator import TrafficGenerator, apply_netem
    from measurement.bandwidth_probe import BandwidthProbe


def run_mininet_experiment(
    k: int = 4,
    bw: int = 100,
    sample_fractions: list = [0.1, 0.2, 0.3],
    measurement_duration: int = 2,
    enable_traffic: bool = True,
    output_dir: str = "results"
):
    """
    Run the full experiment in Mininet.

    Args:
        k: Fat-tree k parameter
        bw: Link bandwidth in Mbps
        sample_fractions: Sparsity levels to test
        measurement_duration: Duration per bandwidth measurement
        enable_traffic: Whether to generate background traffic
        output_dir: Directory for results
    """
    # Import Mininet modules
    import_mininet_modules()
    from mininet.log import setLogLevel
    setLogLevel('info')

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("Sparse Bandwidth Estimation Experiment")
    print("=" * 60)

    # Create network
    print(f"\n[1/6] Creating fat-tree topology (k={k})...")
    net = create_network(k=k, bw=bw)
    net.start()

    n_hosts = len(net.hosts)
    print(f"      Network created with {n_hosts} hosts")

    try:
        # Initialize components
        probe = BandwidthProbe(net, output_dir=str(output_path / "data"))
        traffic_gen = TrafficGenerator(net)

        # Start iperf servers
        print("\n[2/6] Starting measurement servers...")
        probe.start_iperf_servers()
        traffic_gen.start_iperf_servers_all()
        time.sleep(2)

        # Apply NetEm for realistic delays
        print("\n[3/6] Applying network emulation...")
        apply_netem(net, delay="2ms")

        # Start background traffic
        if enable_traffic:
            print("\n[4/6] Starting background traffic...")
            traffic_gen.start_continuous_traffic(
                flows_per_interval=3,
                interval=5.0,
                bandwidth_range=(10, 50),
                duration_range=(5, 15)
            )
            time.sleep(5)  # Let traffic stabilize

        # Measure ground truth (full matrix)
        print("\n[5/6] Measuring ground truth (full matrix)...")
        start_time = time.time()
        ground_truth = probe.measure_full_matrix(duration=measurement_duration)
        full_measurement_time = time.time() - start_time

        probe.save_matrix(ground_truth, "ground_truth.json")
        print(f"      Full matrix measurement took {full_measurement_time:.1f}s")

        # Measure sparse samples and complete
        print("\n[6/6] Running sparse sampling experiments...")
        results = {
            'experiment_info': {
                'timestamp': datetime.now().isoformat(),
                'k': k,
                'n_hosts': n_hosts,
                'bw_mbps': bw,
                'measurement_duration': measurement_duration,
                'enable_traffic': enable_traffic
            },
            'ground_truth_stats': {
                'mean': float(np.mean(ground_truth[ground_truth > 0])),
                'std': float(np.std(ground_truth[ground_truth > 0])),
                'min': float(np.min(ground_truth[ground_truth > 0])),
                'max': float(np.max(ground_truth))
            },
            'full_measurement_time_s': full_measurement_time,
            'sparsity_results': {}
        }

        completer = MatrixCompletion(rank=min(5, n_hosts // 2))

        for frac in sample_fractions:
            print(f"\n   Testing {frac*100:.0f}% sampling...")

            # Measure sparse
            start_time = time.time()
            sparse_matrix, mask = probe.measure_sparse(
                sample_fraction=frac,
                duration=measurement_duration
            )
            sparse_measurement_time = time.time() - start_time

            probe.save_matrix(
                sparse_matrix,
                f"sparse_{int(frac*100)}.json",
                mask=mask
            )

            # Complete using SVD
            completed_svd = completer.complete_svd(sparse_matrix, mask)

            # Complete using NMF
            completed_nmf = completer.complete_nmf(sparse_matrix, mask)

            # Evaluate
            metrics_svd = evaluate_completion(ground_truth, completed_svd, mask)
            metrics_nmf = evaluate_completion(ground_truth, completed_nmf, mask)

            # Compute overhead
            num_measurements = int(np.sum(mask))
            full_measurements = n_hosts * (n_hosts - 1)
            overhead = probe.compute_overhead(num_measurements)

            results['sparsity_results'][f'{int(frac*100)}%'] = {
                'sample_fraction': frac,
                'num_measurements': num_measurements,
                'sparse_measurement_time_s': sparse_measurement_time,
                'overhead': overhead,
                'svd': {k: float(v) for k, v in metrics_svd.items()},
                'nmf': {k: float(v) for k, v in metrics_nmf.items()}
            }

            print(f"      SVD RMSE: {metrics_svd['rmse']:.2f}, MAE: {metrics_svd['mae']:.2f}")
            print(f"      NMF RMSE: {metrics_nmf['rmse']:.2f}, MAE: {metrics_nmf['mae']:.2f}")
            print(f"      Overhead reduction: {overhead['overhead_reduction']*100:.1f}%")

        # Save results
        results_file = output_path / "experiment_results.json"
        with open(results_file, 'w') as f:
            json.dump(results, f, indent=2)
        print(f"\nResults saved to {results_file}")

        # Stop traffic
        if enable_traffic:
            traffic_gen.stop_continuous_traffic()

    finally:
        print("\nStopping network...")
        probe.stop_iperf_servers()
        net.stop()

    return results


def run_simulation_experiment(
    n: int = 16,
    sample_fractions: list = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3],
    methods: list = ['svd', 'nmf'],
    num_trials: int = 5,
    output_dir: str = "results"
):
    """
    Run simulation experiment without Mininet (for testing/development).

    Uses synthetic bandwidth matrices that mimic real network properties.

    Args:
        n: Matrix size (number of hosts)
        sample_fractions: Sparsity levels to test
        methods: Completion methods
        num_trials: Random trials per configuration
        output_dir: Directory for results
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("Sparse Bandwidth Estimation - Simulation Experiment")
    print("=" * 60)

    # Generate synthetic bandwidth matrix with realistic properties
    print(f"\nGenerating {n}×{n} synthetic bandwidth matrix...")
    np.random.seed(42)

    # Simulate clustered topology (low-rank structure)
    # Nodes in same "rack" have similar bandwidth patterns
    num_racks = 4
    hosts_per_rack = n // num_racks

    # Base bandwidth matrix
    base_matrix = np.zeros((n, n))

    # Intra-rack bandwidth (high)
    for rack in range(num_racks):
        start = rack * hosts_per_rack
        end = start + hosts_per_rack
        base_matrix[start:end, start:end] = np.random.uniform(800, 1000, (hosts_per_rack, hosts_per_rack))

    # Inter-rack bandwidth (lower, varies by rack distance)
    for rack1 in range(num_racks):
        for rack2 in range(num_racks):
            if rack1 != rack2:
                start1, end1 = rack1 * hosts_per_rack, (rack1 + 1) * hosts_per_rack
                start2, end2 = rack2 * hosts_per_rack, (rack2 + 1) * hosts_per_rack
                distance = abs(rack1 - rack2)
                bw = np.random.uniform(200 / distance, 400 / distance, (hosts_per_rack, hosts_per_rack))
                base_matrix[start1:end1, start2:end2] = bw

    # Zero diagonal
    np.fill_diagonal(base_matrix, 0)

    print(f"   Matrix stats: mean={np.mean(base_matrix[base_matrix>0]):.1f}, "
          f"std={np.std(base_matrix[base_matrix>0]):.1f}")

    # Run completion experiments
    print("\nRunning completion experiments...")
    results = run_completion_experiment(
        base_matrix,
        sample_fractions=sample_fractions,
        methods=methods,
        rank=min(8, n // 2),
        num_trials=num_trials
    )

    # Format and save results
    output_results = {
        'experiment_info': {
            'timestamp': datetime.now().isoformat(),
            'type': 'simulation',
            'n_hosts': n,
            'num_racks': num_racks,
            'num_trials': num_trials
        },
        'matrix_stats': {
            'mean': float(np.mean(base_matrix[base_matrix > 0])),
            'std': float(np.std(base_matrix[base_matrix > 0]))
        },
        'results': {}
    }

    print("\n" + "=" * 60)
    print("Results Summary")
    print("=" * 60)

    for method in methods:
        output_results['results'][method] = {}
        print(f"\n{method.upper()}:")
        print("-" * 40)
        print(f"{'Sparsity':<12} {'RMSE':<15} {'MAE':<15} {'MAPE %':<12}")
        print("-" * 40)

        for frac in sample_fractions:
            r = results[method][frac]
            print(f"{frac*100:>6.0f}%      "
                  f"{r['rmse']['mean']:>6.2f} ± {r['rmse']['std']:>5.2f}  "
                  f"{r['mae']['mean']:>6.2f} ± {r['mae']['std']:>5.2f}  "
                  f"{r['mape']['mean']:>5.1f}%")

            output_results['results'][method][f'{int(frac*100)}%'] = {
                'rmse_mean': r['rmse']['mean'],
                'rmse_std': r['rmse']['std'],
                'mae_mean': r['mae']['mean'],
                'mae_std': r['mae']['std'],
                'mape_mean': r['mape']['mean'],
                'correlation_mean': r['correlation']['mean']
            }

    # Save results
    results_file = output_path / "simulation_results.json"
    with open(results_file, 'w') as f:
        json.dump(output_results, f, indent=2)
    print(f"\nResults saved to {results_file}")

    return output_results


def main():
    parser = argparse.ArgumentParser(
        description='Run sparse bandwidth estimation experiments'
    )
    parser.add_argument(
        '--mode', choices=['mininet', 'simulation'], default='simulation',
        help='Experiment mode (default: simulation)'
    )
    parser.add_argument(
        '-k', type=int, default=4,
        help='Fat-tree k parameter (default: 4)'
    )
    parser.add_argument(
        '-n', type=int, default=16,
        help='Number of hosts for simulation (default: 16)'
    )
    parser.add_argument(
        '--bw', type=int, default=100,
        help='Link bandwidth in Mbps (default: 100)'
    )
    parser.add_argument(
        '--fractions', type=float, nargs='+',
        default=[0.1, 0.2, 0.3],
        help='Sample fractions to test (default: 0.1 0.2 0.3)'
    )
    parser.add_argument(
        '--trials', type=int, default=5,
        help='Number of trials for simulation (default: 5)'
    )
    parser.add_argument(
        '--no-traffic', action='store_true',
        help='Disable background traffic in Mininet mode'
    )
    parser.add_argument(
        '--output', type=str, default='results',
        help='Output directory (default: results)'
    )

    args = parser.parse_args()

    if args.mode == 'mininet':
        run_mininet_experiment(
            k=args.k,
            bw=args.bw,
            sample_fractions=args.fractions,
            enable_traffic=not args.no_traffic,
            output_dir=args.output
        )
    else:
        run_simulation_experiment(
            n=args.n,
            sample_fractions=args.fractions,
            num_trials=args.trials,
            output_dir=args.output
        )


if __name__ == '__main__':
    main()
