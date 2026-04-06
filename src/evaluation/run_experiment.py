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
    global create_network, FatTreeTopo, enable_stp, TrafficGenerator, apply_netem, load_scenario, BandwidthProbe
    from topology.fat_tree import create_network, FatTreeTopo, enable_stp
    from traffic.traffic_generator import TrafficGenerator, apply_netem, load_scenario
    from measurement.bandwidth_probe import BandwidthProbe


def run_mininet_experiment(
    k: int = 4,
    bw: int = 100,
    oversubscription: float = 4,
    sample_fractions: list = [0.1, 0.2, 0.3],
    measurement_duration: int = 2,
    enable_traffic: bool = True,
    traffic_mode: str = "dynamic",
    scenario_path: str = None,
    output_dir: str = "results"
):
    """
    Run the full experiment in Mininet.

    Args:
        k: Fat-tree k parameter
        bw: Host-to-edge link bandwidth in Mbps
        sample_fractions: Sparsity levels to test
        measurement_duration: Duration per bandwidth measurement
        enable_traffic: Whether to generate background traffic
        output_dir: Directory for results
    """
    # Import Mininet modules
    import_mininet_modules()
    from mininet.log import setLogLevel
    setLogLevel('info')

    # Load scenario if provided
    scenario = None
    if scenario_path:
        scenario = load_scenario(scenario_path)
        output_path = Path(output_dir) / scenario['name']
        traffic_mode = "static"
        enable_traffic = True
    else:
        output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("Sparse Bandwidth Estimation Experiment")
    print("=" * 60)

    # Create network
    print(f"\n[1/6] Creating fat-tree topology (k={k}, oversubscription={oversubscription}:1)...")
    net = create_network(k=k, bw=bw, oversubscription=oversubscription)
    net.start()
    enable_stp(net)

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
        netem_delay = scenario.get('netem_delay', '2ms') if scenario else '2ms'
        print(f"\n[3/6] Applying network emulation (delay={netem_delay})...")
        apply_netem(net, delay=netem_delay)

        # Start background traffic
        if enable_traffic:
            if scenario and scenario.get('traffic_type') == 'dctcp_cdf':
                print("\n[4/6] Starting DCTCP-distribution traffic...")
                traffic_gen.start_dctcp_flows(scenario)
                stabilization = scenario.get('stabilization_s', 15)
                time.sleep(stabilization)
            elif traffic_mode == "static":
                print("\n[4/6] Starting static background traffic...")
                traffic_gen.start_static_flows(scenario=scenario, duration=600)
                stabilization = scenario.get('stabilization_s', 10) if scenario else 10
                time.sleep(stabilization)
            else:
                print("\n[4/6] Starting dynamic background traffic...")
                traffic_gen.start_continuous_traffic(
                    flows_per_interval=3,
                    interval=5.0,
                    bandwidth_range=(10, 50),
                    duration_range=(5, 15)
                )
                time.sleep(5)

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
                'scenario': scenario['name'] if scenario else 'custom',
                'scenario_description': scenario.get('description', '') if scenario else '',
                'k': k,
                'n_hosts': n_hosts,
                'bw_mbps': bw,
                'oversubscription': oversubscription,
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

            # Complete using ALS
            completed_als = completer.complete_alternating_least_squares(sparse_matrix, mask)

            # Evaluate
            metrics_svd = evaluate_completion(ground_truth, completed_svd, mask)
            metrics_nmf = evaluate_completion(ground_truth, completed_nmf, mask)
            metrics_als = evaluate_completion(ground_truth, completed_als, mask)

            # Compute overhead
            num_measurements = int(np.sum(mask))
            full_measurements = n_hosts * (n_hosts - 1)
            overhead = probe.compute_overhead(num_measurements)

            results['sparsity_results'][f'{int(frac*100)}%'] = {
                'sample_fraction': frac,
                'num_measurements': num_measurements,
                'sparse_measurement_time_s': sparse_measurement_time,
                'overhead': overhead,
                'svd': {k_: float(v) for k_, v in metrics_svd.items()},
                'nmf': {k_: float(v) for k_, v in metrics_nmf.items()},
                'als': {k_: float(v) for k_, v in metrics_als.items()}
            }

            print(f"      SVD  RMSE: {metrics_svd['rmse']:.2f}, MAE: {metrics_svd['mae']:.2f}, Corr: {metrics_svd['correlation']:.3f}")
            print(f"      NMF  RMSE: {metrics_nmf['rmse']:.2f}, MAE: {metrics_nmf['mae']:.2f}, Corr: {metrics_nmf['correlation']:.3f}")
            print(f"      ALS  RMSE: {metrics_als['rmse']:.2f}, MAE: {metrics_als['mae']:.2f}, Corr: {metrics_als['correlation']:.3f}")
            print(f"      Overhead reduction: {overhead['overhead_reduction']*100:.1f}%")

        # Save results
        results_file = output_path / "experiment_results.json"
        with open(results_file, 'w') as f:
            json.dump(results, f, indent=2)
        print(f"\nResults saved to {results_file}")

        # Stop traffic
        if enable_traffic:
            if scenario and scenario.get('traffic_type') == 'dctcp_cdf':
                traffic_gen.stop_static_flows()
            elif traffic_mode == "static":
                traffic_gen.stop_static_flows()
            else:
                traffic_gen.stop_continuous_traffic()

    finally:
        print("\nStopping network...")
        probe.stop_iperf_servers()
        net.stop()

    return results


def run_snapshot_experiment(
    scenario_path: str,
    k: int = 4,
    bw: int = 100,
    oversubscription: float = 4,
    sample_fractions: list = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7],
    measurement_duration: int = 2,
    ranks: list = [2, 4, 8],
    num_completion_trials: int = 5,
    output_dir: str = "results"
):
    """
    Run the frozen snapshot experiment.

    For each snapshot:
    1. Start long-running flows (random src/dst pairs)
    2. Measure full ground truth matrix
    3. Stop flows
    For all snapshots, run offline completion at various sparsity levels.

    Args:
        scenario_path: Path to snapshot scenario JSON config
        k: Fat-tree k parameter
        bw: Host-to-edge link bandwidth in Mbps
        sample_fractions: Sparsity levels to test
        measurement_duration: Duration per iperf measurement
        ranks: Rank values to test for completion
        num_completion_trials: Random trials per sparsity level
        output_dir: Directory for results
    """
    import_mininet_modules()
    from mininet.log import setLogLevel
    setLogLevel('info')

    scenario = load_scenario(scenario_path)
    num_snapshots = scenario.get('num_snapshots', 5)
    num_flows = scenario.get('num_concurrent_flows', 30)
    stabilization = scenario.get('stabilization_s', 15)
    netem_delay = scenario.get('netem_delay', '1ms')
    flow_duration = scenario.get('flow_duration_s', 600)

    output_path = Path(output_dir) / scenario['name']
    output_path.mkdir(parents=True, exist_ok=True)
    (output_path / "data").mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print(f"Frozen Snapshot Experiment: {scenario['name']}")
    print(f"  {num_snapshots} snapshots, {num_flows} flows each")
    print("=" * 60)

    # Phase 1: Measure ground truth for each snapshot
    print(f"\n[Phase 1] Creating network and measuring {num_snapshots} snapshots...")
    net = create_network(k=k, bw=bw, oversubscription=oversubscription)
    net.start()
    enable_stp(net)

    n_hosts = len(net.hosts)
    probe = BandwidthProbe(net, output_dir=str(output_path / "data"))
    traffic_gen = TrafficGenerator(net)

    probe.start_iperf_servers()
    traffic_gen.start_iperf_servers_all()
    time.sleep(2)

    apply_netem(net, delay=netem_delay)

    ground_truths = []

    try:
        for snap_idx in range(num_snapshots):
            print(f"\n  --- Snapshot {snap_idx + 1}/{num_snapshots} ---")

            # Start flows for this snapshot
            flows_info = traffic_gen.start_snapshot_flows(
                num_flows=num_flows,
                duration=flow_duration,
                seed=snap_idx * 42
            )
            time.sleep(stabilization)

            # Measure ground truth
            print(f"      Measuring ground truth...")
            gt = probe.measure_full_matrix(duration=measurement_duration)
            ground_truths.append(gt)

            # Save ground truth
            probe.save_matrix(gt, f"ground_truth_snap{snap_idx}.json")

            gt_nonzero = gt[gt > 0]
            print(f"      Stats: mean={np.mean(gt_nonzero):.1f}, std={np.std(gt_nonzero):.1f}, "
                  f"min={np.min(gt_nonzero):.1f}, max={np.max(gt_nonzero):.1f}")

            # Stop flows before next snapshot
            traffic_gen.stop_static_flows()
            time.sleep(5)

    finally:
        print("\nStopping network...")
        probe.stop_iperf_servers()
        net.stop()

    # Phase 2: Offline completion on all snapshots
    print(f"\n[Phase 2] Running offline completion...")

    all_results = {
        'experiment_info': {
            'timestamp': datetime.now().isoformat(),
            'scenario': scenario['name'],
            'scenario_description': scenario.get('description', ''),
            'k': k,
            'n_hosts': n_hosts,
            'bw_mbps': bw,
            'oversubscription': oversubscription,
            'num_snapshots': num_snapshots,
            'num_concurrent_flows': num_flows,
            'num_completion_trials': num_completion_trials,
            'ranks_tested': ranks,
            'sample_fractions': sample_fractions
        },
        'snapshots': []
    }

    for snap_idx, gt in enumerate(ground_truths):
        print(f"\n  --- Completion for Snapshot {snap_idx + 1} ---")

        gt_nonzero = gt[gt > 0]
        snap_result = {
            'snapshot_idx': snap_idx,
            'ground_truth_stats': {
                'mean': float(np.mean(gt_nonzero)),
                'std': float(np.std(gt_nonzero)),
                'min': float(np.min(gt_nonzero)),
                'max': float(np.max(gt_nonzero))
            },
            'completion_results': {}
        }

        for rank in ranks:
            completer = MatrixCompletion(rank=rank, max_iter=200, tol=1e-5)

            for frac in sample_fractions:
                key = f"rank{rank}_{int(frac*100)}pct"
                trial_metrics = {'svd': [], 'nmf': [], 'als': []}

                for trial in range(num_completion_trials):
                    np.random.seed(snap_idx * 1000 + trial * 100 + int(frac * 100))
                    sparse, mask = simulate_sparse_sampling(gt, frac)

                    c_svd = completer.complete_svd(sparse, mask)
                    c_nmf = completer.complete_nmf(sparse, mask)
                    c_als = completer.complete_alternating_least_squares(sparse, mask)

                    for method, completed in [('svd', c_svd), ('nmf', c_nmf), ('als', c_als)]:
                        m = evaluate_completion(gt, completed, mask)
                        trial_metrics[method].append(
                            {k_: float(v) for k_, v in m.items()}
                        )

                entry = {'fraction': frac, 'rank': rank}
                for method in ['svd', 'nmf', 'als']:
                    entry[method] = {
                        'rmse': float(np.nanmean([t['rmse'] for t in trial_metrics[method]])),
                        'mae': float(np.nanmean([t['mae'] for t in trial_metrics[method]])),
                        'correlation': float(np.nanmean([t['correlation'] for t in trial_metrics[method]])),
                        'median_error': float(np.nanmean([t['median_error'] for t in trial_metrics[method]]))
                    }
                snap_result['completion_results'][key] = entry

        all_results['snapshots'].append(snap_result)

    # Aggregate across snapshots
    print(f"\n[Phase 3] Aggregating results across snapshots...")
    agg = {}
    for rank in ranks:
        for frac in sample_fractions:
            key = f"rank{rank}_{int(frac*100)}pct"
            for method in ['svd', 'nmf', 'als']:
                agg_key = f"{key}_{method}"
                vals = [s['completion_results'][key][method] for s in all_results['snapshots']]
                agg[agg_key] = {
                    'fraction': frac,
                    'rank': rank,
                    'method': method,
                    'rmse': float(np.mean([v['rmse'] for v in vals])),
                    'mae': float(np.mean([v['mae'] for v in vals])),
                    'correlation': float(np.nanmean([v['correlation'] for v in vals])),
                    'median_error': float(np.mean([v['median_error'] for v in vals]))
                }
    all_results['aggregated'] = agg

    # Print summary
    print(f"\n{'Frac':>5} {'Rank':>5} {'Method':>6} {'RMSE':>8} {'MAE':>8} {'Corr':>8}")
    print("-" * 48)
    for rank in ranks:
        for frac in sample_fractions:
            best_corr = -99
            best_line = ""
            for method in ['svd', 'nmf', 'als']:
                agg_key = f"rank{rank}_{int(frac*100)}pct_{method}"
                r = agg[agg_key]
                line = f"{frac*100:>4.0f}% {rank:>5} {method:>6} {r['rmse']:>8.2f} {r['mae']:>8.2f} {r['correlation']:>8.3f}"
                if r['correlation'] > best_corr:
                    best_corr = r['correlation']
                    best_line = line
            print(best_line)

    # Save results
    results_file = output_path / "experiment_results.json"
    with open(results_file, 'w') as f:
        json.dump(all_results, f, indent=2)
    print(f"\nResults saved to {results_file}")

    return all_results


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
        '--mode', choices=['mininet', 'simulation', 'snapshot'], default='simulation',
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
        help='Host-to-edge link bandwidth in Mbps (default: 100)'
    )
    parser.add_argument(
        '--oversubscription', type=float, default=4,
        help='Edge oversubscription ratio (default: 4 for 4:1, matching Jupiter Evolving)'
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
        '--traffic-mode', choices=['static', 'dynamic'], default='static',
        help='Traffic mode: static (fixed flows) or dynamic (random changing flows)'
    )
    parser.add_argument(
        '--scenario', type=str, default=None,
        help='Path to scenario JSON config file (overrides --traffic-mode)'
    )
    parser.add_argument(
        '--output', type=str, default='results',
        help='Output directory (default: results)'
    )

    args = parser.parse_args()

    if args.mode == 'snapshot':
        if not args.scenario:
            print("Error: --scenario is required for snapshot mode")
            sys.exit(1)
        run_snapshot_experiment(
            scenario_path=args.scenario,
            k=args.k,
            bw=args.bw,
            oversubscription=args.oversubscription,
            sample_fractions=args.fractions,
            output_dir=args.output
        )
    elif args.mode == 'mininet':
        run_mininet_experiment(
            k=args.k,
            bw=args.bw,
            oversubscription=args.oversubscription,
            sample_fractions=args.fractions,
            enable_traffic=not args.no_traffic,
            traffic_mode=args.traffic_mode,
            scenario_path=args.scenario,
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
