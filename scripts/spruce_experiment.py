#!/usr/bin/env python3
"""
Spruce-based available bandwidth experiment.

For each snapshot (30 DCTCP flows):
  1. Sequential ground truth: measure all 240 pairs one at a time with Spruce
  2. Simultaneous measurement: measure all 240 pairs at once with Spruce
  3. Run matrix completion on the sequential ground truth
  4. Compare sequential vs simultaneous
"""
import sys, json, time, os, threading
import numpy as np

sys.path.insert(0, '/home/malikh/ANRG/bandwidth-measurement/src')

from topology.fat_tree import create_network, enable_stp
from traffic.traffic_generator import TrafficGenerator
from measurement.spruce import SpruceMeasurer, compute_available_bandwidth, SPRUCE_PORT
from matrix_completion.completion import (
    MatrixCompletion, evaluate_completion, simulate_sparse_sampling
)
from mininet.log import setLogLevel
from pathlib import Path
from datetime import datetime

setLogLevel('info')

# ── Config ──────────────────────────────────────────────
NUM_SNAPSHOTS = 5
NUM_FLOWS = 30
FLOW_DURATION = 600
STABILIZATION = 15
PROBE_SIZE = 1000
NUM_PROBE_PAIRS = 200
SAMPLE_FRACTIONS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
RANKS = [2, 4, 8]
NUM_COMPLETION_TRIALS = 5
OUTPUT_DIR = 'results/spruce_dctcp'

Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
Path(f'{OUTPUT_DIR}/data').mkdir(parents=True, exist_ok=True)

SCRIPT_DIR = '/home/malikh/ANRG/bandwidth-measurement/src/measurement'


def get_bottleneck_capacity(src_idx, dst_idx):
    """Get bottleneck capacity for a host pair in k=4 fat-tree."""
    src_pod = src_idx // 4
    dst_pod = dst_idx // 4
    src_edge = (src_idx % 4) // 2
    dst_edge = (dst_idx % 4) // 2
    if src_pod == dst_pod and src_edge == dst_edge:
        return 100.0
    return 25.0


def measure_pair_spruce(src_host, dst_host, capacity_mbps, port=SPRUCE_PORT):
    """Measure one pair with Spruce. Returns available bandwidth in Mbps."""
    dst_ip = dst_host.IP()
    result_file = f'/tmp/spruce_res_{dst_host.name}_{port}.json'

    # Clean up any previous result
    try:
        os.remove(result_file)
    except FileNotFoundError:
        pass

    max_packets = NUM_PROBE_PAIRS * 2 + 10

    # Start receiver in background
    dst_host.cmd(f'python3 {SCRIPT_DIR}/spruce_recv.py {port} {max_packets} 15 '
                 f'> {result_file} 2>/dev/null &')
    time.sleep(0.3)

    # Run sender (blocking)
    src_host.cmd(f'python3 {SCRIPT_DIR}/spruce_send.py {dst_ip} {port} '
                 f'{PROBE_SIZE} {capacity_mbps} {NUM_PROBE_PAIRS}')

    # Wait for receiver to finish
    for _ in range(30):
        time.sleep(0.5)
        if os.path.exists(result_file) and os.path.getsize(result_file) > 2:
            check = dst_host.cmd(f'pgrep -f "spruce_recv.py {port}"').strip()
            if not check:
                break
    time.sleep(0.3)

    # Read and parse
    try:
        with open(result_file, 'r') as f:
            records = json.loads(f.read().strip())
        result = compute_available_bandwidth(records, capacity_mbps, PROBE_SIZE)
        return result.get('available_bw_mbps', -1)
    except Exception:
        return -1


def measure_sequential(net):
    """Measure all 240 pairs sequentially with Spruce."""
    hosts = net.hosts
    n = len(hosts)
    matrix = np.zeros((n, n))
    total = n * (n - 1)
    count = 0

    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            count += 1
            cap = get_bottleneck_capacity(i, j)
            bw = measure_pair_spruce(hosts[i], hosts[j], cap)
            matrix[i, j] = max(0, bw) if bw >= 0 else 0

            if count % 20 == 0:
                print(f"    [{count}/{total}] {hosts[i].name}->{hosts[j].name}: {matrix[i,j]:.1f} Mbps")

    return matrix


def measure_simultaneous(net):
    """
    Measure all 240 pairs simultaneously with Spruce.

    Strategy: launch all receivers, then all senders, then collect results.
    Each pair uses a unique port to avoid conflicts.
    """
    hosts = net.hosts
    n = len(hosts)
    matrix = np.zeros((n, n))

    # Build pair list with unique ports
    pairs = []
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            port = 8000 + i * n + j
            pairs.append((i, j, port))

    total = len(pairs)
    print(f"    Launching {total} simultaneous Spruce measurements...")

    # Clean up old results
    for i, j, port in pairs:
        result_file = f'/tmp/spruce_res_{hosts[j].name}_{port}.json'
        try:
            os.remove(result_file)
        except FileNotFoundError:
            pass

    # Phase 1: Start ALL receivers
    for i, j, port in pairs:
        max_packets = NUM_PROBE_PAIRS * 2 + 10
        result_file = f'/tmp/spruce_res_{hosts[j].name}_{port}.json'
        hosts[j].cmd(f'python3 {SCRIPT_DIR}/spruce_recv.py {port} {max_packets} 30 '
                     f'> {result_file} 2>/dev/null &')

    time.sleep(2)  # Let all receivers start
    print(f"    All receivers started")

    # Phase 2: Start ALL senders (using popen for non-blocking)
    sender_procs = []
    for i, j, port in pairs:
        dst_ip = hosts[j].IP()
        cap = get_bottleneck_capacity(i, j)
        proc = hosts[i].popen(
            f'python3 {SCRIPT_DIR}/spruce_send.py {dst_ip} {port} '
            f'{PROBE_SIZE} {cap} {NUM_PROBE_PAIRS}',
            shell=True
        )
        sender_procs.append(proc)

    print(f"    All senders started, waiting for completion...")

    # Wait for all senders to complete
    for proc in sender_procs:
        try:
            proc.wait(timeout=30)
        except Exception:
            proc.kill()

    # Wait for receivers to timeout and write results
    print(f"    Senders done, waiting for receivers...")
    time.sleep(15)

    # Phase 3: Collect results
    success = 0
    for i, j, port in pairs:
        result_file = f'/tmp/spruce_res_{hosts[j].name}_{port}.json'
        try:
            with open(result_file, 'r') as f:
                records = json.loads(f.read().strip())
            cap = get_bottleneck_capacity(i, j)
            result = compute_available_bandwidth(records, cap, PROBE_SIZE)
            bw = result.get('available_bw_mbps', -1)
            matrix[i, j] = max(0, bw) if bw >= 0 else 0
            if bw >= 0:
                success += 1
        except Exception:
            matrix[i, j] = 0

    print(f"    Collected {success}/{total} successful measurements")

    # Kill any remaining receiver processes
    for host in hosts:
        host.cmd('pkill -f spruce_recv 2>/dev/null')

    return matrix


# ── Main Experiment ─────────────────────────────────────
print("=" * 60)
print("Spruce Available Bandwidth Experiment")
print(f"  {NUM_SNAPSHOTS} snapshots, {NUM_FLOWS} flows each")
print("=" * 60)

net = create_network(k=4, bw=100, oversubscription=4)
net.start()
enable_stp(net)

n_hosts = len(net.hosts)
traffic_gen = TrafficGenerator(net)
traffic_gen.start_iperf_servers_all()
time.sleep(2)

ground_truths = []
simultaneous_measurements = []

try:
    # ── Phase 1: Measure snapshots ──────────────────────
    for snap_idx in range(NUM_SNAPSHOTS):
        print(f"\n{'=' * 60}")
        print(f"Snapshot {snap_idx + 1}/{NUM_SNAPSHOTS}")
        print("=" * 60)

        # Start flows
        flows_info = traffic_gen.start_snapshot_flows(
            num_flows=NUM_FLOWS, duration=FLOW_DURATION, seed=snap_idx * 42
        )
        print(f"  Waiting {STABILIZATION}s for stabilization...")
        time.sleep(STABILIZATION)

        # Sequential ground truth
        print(f"\n  [A] Sequential Spruce ground truth (240 pairs)...")
        t0 = time.time()
        gt = measure_sequential(net)
        seq_time = time.time() - t0
        ground_truths.append(gt)

        gt_nonzero = gt[gt > 0]
        print(f"      Done in {seq_time:.0f}s")
        print(f"      Stats: mean={np.mean(gt_nonzero):.1f}, std={np.std(gt_nonzero):.1f}, "
              f"min={np.min(gt_nonzero):.1f}, max={np.max(gt_nonzero):.1f}")

        # Save ground truth
        gt_data = {
            'timestamp': datetime.now().isoformat(),
            'n_hosts': n_hosts,
            'matrix': gt.tolist(),
            'measurement_time_s': seq_time,
        }
        with open(f'{OUTPUT_DIR}/data/ground_truth_snap{snap_idx}.json', 'w') as f:
            json.dump(gt_data, f, indent=2)

        # Simultaneous measurement
        print(f"\n  [B] Simultaneous Spruce measurement (all 240 at once)...")
        t0 = time.time()
        sim = measure_simultaneous(net)
        sim_time = time.time() - t0
        simultaneous_measurements.append(sim)

        sim_nonzero = sim[sim > 0]
        if len(sim_nonzero) > 0:
            print(f"      Done in {sim_time:.0f}s")
            print(f"      Stats: mean={np.mean(sim_nonzero):.1f}, std={np.std(sim_nonzero):.1f}")

        # Save simultaneous
        sim_data = {
            'timestamp': datetime.now().isoformat(),
            'n_hosts': n_hosts,
            'matrix': sim.tolist(),
            'measurement_time_s': sim_time,
        }
        with open(f'{OUTPUT_DIR}/data/simultaneous_snap{snap_idx}.json', 'w') as f:
            json.dump(sim_data, f, indent=2)

        # Compare sequential vs simultaneous for this snapshot
        mask = (gt > 0) & (sim > 0) & ~np.eye(n_hosts, dtype=bool)
        if mask.sum() > 2:
            corr = np.corrcoef(gt[mask], sim[mask])[0, 1]
            rmse = np.sqrt(np.mean((gt[mask] - sim[mask]) ** 2))
            print(f"      Sequential vs Simultaneous: corr={corr:.3f}, RMSE={rmse:.1f}")

        # Stop flows
        traffic_gen.stop_static_flows()
        time.sleep(5)

    # ── Phase 2: Matrix completion ──────────────────────
    print(f"\n{'=' * 60}")
    print("Phase 2: Offline matrix completion on sequential ground truth")
    print("=" * 60)

    all_completion_results = {}

    for snap_idx, gt in enumerate(ground_truths):
        print(f"\n  --- Snapshot {snap_idx + 1} ---")
        for rank in RANKS:
            completer = MatrixCompletion(rank=rank)
            for frac in SAMPLE_FRACTIONS:
                for method in ['svd', 'nmf', 'als']:
                    trial_metrics = []
                    for trial in range(NUM_COMPLETION_TRIALS):
                        sparse, mask = simulate_sparse_sampling(gt, frac)
                        if method == 'svd':
                            completed = completer.complete_svd(sparse, mask)
                        elif method == 'nmf':
                            completed = completer.complete_nmf(sparse, mask)
                        else:
                            completed = completer.complete_alternating_least_squares(sparse, mask)
                        metrics = evaluate_completion(gt, completed, mask)
                        trial_metrics.append(metrics)

                    avg = {k: np.mean([t[k] for t in trial_metrics]) for k in trial_metrics[0]}
                    key = f"rank{rank}_{int(frac*100)}pct_{method}"
                    if key not in all_completion_results:
                        all_completion_results[key] = []
                    all_completion_results[key].append(avg)

    # Average over snapshots
    aggregated = {}
    for key, snapshot_results in all_completion_results.items():
        aggregated[key] = {
            metric: float(np.mean([s[metric] for s in snapshot_results]))
            for metric in snapshot_results[0]
        }
        # Parse method info
        parts = key.split('_')
        aggregated[key]['rank'] = int(parts[0].replace('rank', ''))
        aggregated[key]['fraction'] = int(parts[1].replace('pct', '')) / 100
        aggregated[key]['method'] = parts[2]

    # Find best per fraction
    print(f"\n{'Frac':>5}  {'Rank':>4} {'Method':>6}  {'RMSE':>8}  {'MAE':>8}  {'Corr':>8}")
    print("-" * 50)

    for frac in SAMPLE_FRACTIONS:
        pct = int(frac * 100)
        best_key = None
        best_corr = -1
        for key, val in aggregated.items():
            if val['fraction'] == frac and val.get('correlation', -1) > best_corr:
                best_corr = val['correlation']
                best_key = key
        if best_key:
            v = aggregated[best_key]
            print(f"{pct:>4}%  {v['rank']:>4} {v['method']:>6}  "
                  f"{v['rmse']:>8.2f}  {v['mae']:>8.2f}  {v['correlation']:>8.3f}")

    # ── Phase 3: Compare with simultaneous ──────────────
    print(f"\n{'=' * 60}")
    print("Phase 3: Simultaneous Spruce vs Sequential Ground Truth")
    print("=" * 60)

    for snap_idx in range(NUM_SNAPSHOTS):
        gt = ground_truths[snap_idx]
        sim = simultaneous_measurements[snap_idx]
        mask = (gt > 0) & (sim > 0) & ~np.eye(n_hosts, dtype=bool)
        if mask.sum() > 2:
            corr = np.corrcoef(gt[mask], sim[mask])[0, 1]
            rmse = np.sqrt(np.mean((gt[mask] - sim[mask]) ** 2))
            mae = np.mean(np.abs(gt[mask] - sim[mask]))
            print(f"  Snapshot {snap_idx+1}: corr={corr:.3f}, RMSE={rmse:.1f}, MAE={mae:.1f}, "
                  f"pairs={mask.sum()}")

    # Average
    all_gt = np.concatenate([gt[gt > 0] for gt in ground_truths])
    all_sim_vals = []
    all_gt_vals = []
    for snap_idx in range(NUM_SNAPSHOTS):
        gt = ground_truths[snap_idx]
        sim = simultaneous_measurements[snap_idx]
        mask = (gt > 0) & (sim > 0) & ~np.eye(n_hosts, dtype=bool)
        all_gt_vals.extend(gt[mask].tolist())
        all_sim_vals.extend(sim[mask].tolist())

    if len(all_gt_vals) > 2:
        overall_corr = np.corrcoef(all_gt_vals, all_sim_vals)[0, 1]
        overall_rmse = np.sqrt(np.mean((np.array(all_gt_vals) - np.array(all_sim_vals)) ** 2))
        print(f"\n  Overall: corr={overall_corr:.3f}, RMSE={overall_rmse:.1f}")

    # ── Save everything ─────────────────────────────────
    results = {
        'experiment_info': {
            'timestamp': datetime.now().isoformat(),
            'method': 'spruce',
            'num_snapshots': NUM_SNAPSHOTS,
            'num_flows': NUM_FLOWS,
            'probe_size': PROBE_SIZE,
            'num_probe_pairs': NUM_PROBE_PAIRS,
            'oversubscription': 4,
            'bw_host_edge': 100,
        },
        'ground_truth_stats': [
            {
                'mean': float(np.mean(gt[gt > 0])) if (gt > 0).any() else 0,
                'std': float(np.std(gt[gt > 0])) if (gt > 0).any() else 0,
                'min': float(np.min(gt[gt > 0])) if (gt > 0).any() else 0,
                'max': float(np.max(gt[gt > 0])) if (gt > 0).any() else 0,
                'nonzero_count': int((gt > 0).sum()),
            }
            for gt in ground_truths
        ],
        'completion_results': aggregated,
        'simultaneous_comparison': {
            'per_snapshot': [],
            'overall_correlation': float(overall_corr) if len(all_gt_vals) > 2 else None,
            'overall_rmse': float(overall_rmse) if len(all_gt_vals) > 2 else None,
        }
    }

    for snap_idx in range(NUM_SNAPSHOTS):
        gt = ground_truths[snap_idx]
        sim = simultaneous_measurements[snap_idx]
        mask = (gt > 0) & (sim > 0) & ~np.eye(n_hosts, dtype=bool)
        if mask.sum() > 2:
            results['simultaneous_comparison']['per_snapshot'].append({
                'correlation': float(np.corrcoef(gt[mask], sim[mask])[0, 1]),
                'rmse': float(np.sqrt(np.mean((gt[mask] - sim[mask]) ** 2))),
                'num_pairs': int(mask.sum()),
            })

    with open(f'{OUTPUT_DIR}/experiment_results.json', 'w') as f:
        json.dump(results, f, indent=2)
    print(f"\nResults saved to {OUTPUT_DIR}/experiment_results.json")

finally:
    print("\nStopping network...")
    net.stop()

print("\nExperiment complete!")
