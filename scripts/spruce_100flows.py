#!/usr/bin/env python3
"""
Spruce experiment: 100 stable flows on Jupiter-like Clos topology.
1. Start 100 random long-running TCP flows
2. Measure all 992 pairs sequentially with Spruce (ground truth)
3. Run matrix completion at various sampling rates
"""
import sys, json, time, os, random
import numpy as np

sys.path.insert(0, '/home/malikh/ANRG/bandwidth-measurement/src')

from topology.fat_tree import create_network, enable_stp
from traffic.traffic_generator import TrafficGenerator
from measurement.spruce import SpruceMeasurer, compute_available_bandwidth
from matrix_completion.completion import (
    MatrixCompletion, evaluate_completion, simulate_sparse_sampling
)
from mininet.log import setLogLevel
from pathlib import Path
from datetime import datetime

setLogLevel('info')

# ── Config ──────────────────────────────────────────────
NUM_FLOWS = 100
FLOW_DURATION = 5400  # 90 min, well beyond measurement time
STABILIZATION = 20
PROBE_SIZE = 1000
NUM_PROBE_PAIRS = 200
SAMPLE_FRACTIONS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
RANKS = [2, 4, 8, 16]
NUM_COMPLETION_TRIALS = 5
SEED = 42
OUTPUT_DIR = 'results/spruce_100flows'
SCRIPT_DIR = '/home/malikh/ANRG/bandwidth-measurement/src/measurement'

Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)
Path(f'{OUTPUT_DIR}/data').mkdir(parents=True, exist_ok=True)


def get_bottleneck_capacity(src_idx, dst_idx, n_hosts=32, hosts_per_tor=4):
    """Bottleneck capacity for a pair in our Clos topology."""
    src_tor = src_idx // hosts_per_tor
    dst_tor = dst_idx // hosts_per_tor
    if src_tor == dst_tor:
        return 10.0  # Same ToR: bottleneck is host link (10 Mbps)
    else:
        return 10.0  # Different ToR: still bottleneck at host-ToR (10 Mbps)
    # In our topology, host link (10) is always <= ToR-agg (10) <= agg-spine (40)
    # So host link is always the bottleneck for a single flow


def measure_pair_spruce(src_host, dst_host, capacity_mbps, port=7777):
    """Measure one pair with Spruce."""
    dst_ip = dst_host.IP()
    result_file = f'/tmp/spruce_res_{dst_host.name}_{port}.json'

    try:
        os.remove(result_file)
    except FileNotFoundError:
        pass

    max_packets = NUM_PROBE_PAIRS * 2 + 10

    dst_host.cmd(f'python3 {SCRIPT_DIR}/spruce_recv.py {port} {max_packets} 15 '
                 f'> {result_file} 2>/dev/null &')
    time.sleep(0.3)

    src_host.cmd(f'python3 {SCRIPT_DIR}/spruce_send.py {dst_ip} {port} '
                 f'{PROBE_SIZE} {capacity_mbps} {NUM_PROBE_PAIRS}')

    for _ in range(30):
        time.sleep(0.5)
        if os.path.exists(result_file) and os.path.getsize(result_file) > 2:
            check = dst_host.cmd(f'pgrep -f "spruce_recv.py {port}"').strip()
            if not check:
                break
    time.sleep(0.3)

    try:
        with open(result_file, 'r') as f:
            records = json.loads(f.read().strip())
        result = compute_available_bandwidth(records, capacity_mbps, PROBE_SIZE)
        return result.get('available_bw_mbps', -1)
    except Exception:
        return -1


# ── Main ────────────────────────────────────────────────
print("=" * 60)
print("Spruce Experiment: 100 Flows on Jupiter-like Clos")
print("=" * 60)

net = create_network()
net.start()
enable_stp(net, wait=35)

hosts = net.hosts
n = len(hosts)
total_pairs = n * (n - 1)
print(f"  {n} hosts, {total_pairs} directed pairs to measure")

# Start iperf servers on all hosts for traffic generation
traffic_gen = TrafficGenerator(net)
traffic_gen.start_iperf_servers_all()
time.sleep(2)

try:
    # ── Generate 100 random flows ───────────────────────
    print(f"\nStarting {NUM_FLOWS} random flows (seed={SEED})...")
    random.seed(SEED)

    flows = []
    for _ in range(NUM_FLOWS):
        src = random.randint(0, n - 1)
        dst = random.randint(0, n - 2)
        if dst >= src:
            dst += 1
        flows.append((src, dst))

    # Start flows
    flow_procs = []
    for src_idx, dst_idx in flows:
        src_host = hosts[src_idx]
        dst_host = hosts[dst_idx]
        port = 6001 + dst_idx
        dst_ip = dst_host.IP()
        proc = src_host.popen(f'iperf -c {dst_ip} -t {FLOW_DURATION} -p {port}', shell=True)
        flow_procs.append(proc)

    print(f"  Started {len(flow_procs)} flows")

    # Flow stats
    flow_matrix = np.zeros((n, n), dtype=int)
    for s, d in flows:
        flow_matrix[s, d] += 1
    print(f"  Unique pairs with flows: {(flow_matrix > 0).sum()}")
    print(f"  Max flows on one pair: {flow_matrix.max()}")
    print(f"  Hosts with outgoing flows: {(flow_matrix.sum(axis=1) > 0).sum()}/{n}")
    print(f"  Hosts with incoming flows: {(flow_matrix.sum(axis=0) > 0).sum()}/{n}")

    # Save flow info
    with open(f'{OUTPUT_DIR}/data/flows.json', 'w') as f:
        json.dump({
            'flows': flows,
            'flow_matrix': flow_matrix.tolist(),
            'seed': SEED,
            'num_flows': NUM_FLOWS,
        }, f, indent=2)

    print(f"\n  Waiting {STABILIZATION}s for flows to stabilize...")
    time.sleep(STABILIZATION)

    # ── Sequential Spruce ground truth ──────────────────
    print(f"\nMeasuring ground truth: {total_pairs} pairs sequentially with Spruce...")
    t0 = time.time()

    gt_matrix = np.zeros((n, n))
    count = 0

    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            count += 1
            cap = get_bottleneck_capacity(i, j)
            bw = measure_pair_spruce(hosts[i], hosts[j], cap)
            gt_matrix[i, j] = max(0, bw) if bw >= 0 else 0

            if count % 50 == 0:
                elapsed = time.time() - t0
                rate = count / elapsed
                remaining = (total_pairs - count) / rate
                print(f"  [{count}/{total_pairs}] {hosts[i].name}->{hosts[j].name}: "
                      f"{gt_matrix[i,j]:.1f} Mbps  "
                      f"({elapsed/60:.0f}m elapsed, ~{remaining/60:.0f}m remaining)")

    measure_time = time.time() - t0
    print(f"\n  Ground truth complete in {measure_time/60:.1f} minutes")

    gt_nonzero = gt_matrix[gt_matrix > 0]
    if len(gt_nonzero) > 0:
        print(f"  Stats: mean={np.mean(gt_nonzero):.2f}, std={np.std(gt_nonzero):.2f}, "
              f"min={np.min(gt_nonzero):.2f}, max={np.max(gt_nonzero):.2f}")
        print(f"  Nonzero entries: {len(gt_nonzero)}/{total_pairs}")
        print(f"  Zero entries: {total_pairs - len(gt_nonzero)}/{total_pairs}")

    # Save ground truth
    gt_data = {
        'timestamp': datetime.now().isoformat(),
        'n_hosts': n,
        'matrix': gt_matrix.tolist(),
        'measurement_time_s': measure_time,
        'num_flows': NUM_FLOWS,
        'flow_seed': SEED,
    }
    with open(f'{OUTPUT_DIR}/data/ground_truth.json', 'w') as f:
        json.dump(gt_data, f, indent=2)
    print(f"  Saved to {OUTPUT_DIR}/data/ground_truth.json")

    # ── Matrix completion ───────────────────────────────
    print(f"\n{'=' * 60}")
    print("Matrix Completion Evaluation")
    print("=" * 60)

    results = {}
    for rank in RANKS:
        completer = MatrixCompletion(rank=rank)
        for frac in SAMPLE_FRACTIONS:
            for method in ['svd', 'nmf', 'als']:
                trial_metrics = []
                for trial in range(NUM_COMPLETION_TRIALS):
                    if frac >= 1.0:
                        mask = np.ones_like(gt_matrix, dtype=bool)
                        np.fill_diagonal(mask, False)
                        sparse = gt_matrix.copy()
                    else:
                        sparse, mask = simulate_sparse_sampling(gt_matrix, frac)

                    if method == 'svd':
                        completed = completer.complete_svd(sparse, mask)
                    elif method == 'nmf':
                        completed = completer.complete_nmf(sparse, mask)
                    else:
                        completed = completer.complete_alternating_least_squares(sparse, mask)

                    if frac >= 1.0:
                        m = evaluate_completion(gt_matrix, completed, mask=None)
                    else:
                        m = evaluate_completion(gt_matrix, completed, mask)
                    trial_metrics.append(m)

                avg = {k: float(np.mean([t[k] for t in trial_metrics])) for k in trial_metrics[0]}
                key = f"rank{rank}_{int(frac*100)}pct_{method}"
                results[key] = avg
                results[key]['rank'] = rank
                results[key]['fraction'] = frac
                results[key]['method'] = method

    # Print best per fraction
    print(f"\n{'Frac':>5}  {'Rank':>4} {'Method':>6}  {'RMSE':>8}  {'MAE':>8}  {'Corr':>8}")
    print("-" * 50)

    for frac in SAMPLE_FRACTIONS:
        pct = int(frac * 100)
        best_key = None
        best_corr = -2
        for key, val in results.items():
            if val['fraction'] == frac and val.get('correlation', -2) > best_corr:
                best_corr = val['correlation']
                best_key = key
        if best_key:
            v = results[best_key]
            print(f"{pct:>4}%  {v['rank']:>4} {v['method']:>6}  "
                  f"{v['rmse']:>8.2f}  {v['mae']:>8.2f}  {v['correlation']:>8.3f}")

    # ── Save everything ─────────────────────────────────
    final_results = {
        'experiment_info': {
            'timestamp': datetime.now().isoformat(),
            'topology': 'clos_8tor_4agg_4spine',
            'host_to_tor_bw': 10,
            'tor_to_agg_bw': 10,
            'agg_to_spine_bw': 40,
            'n_hosts': n,
            'num_flows': NUM_FLOWS,
            'flow_seed': SEED,
            'measurement_time_s': measure_time,
            'probe_size': PROBE_SIZE,
            'num_probe_pairs': NUM_PROBE_PAIRS,
        },
        'ground_truth_stats': {
            'mean': float(np.mean(gt_nonzero)) if len(gt_nonzero) > 0 else 0,
            'std': float(np.std(gt_nonzero)) if len(gt_nonzero) > 0 else 0,
            'min': float(np.min(gt_nonzero)) if len(gt_nonzero) > 0 else 0,
            'max': float(np.max(gt_nonzero)) if len(gt_nonzero) > 0 else 0,
            'nonzero': int(len(gt_nonzero)),
            'total': total_pairs,
        },
        'completion_results': results,
    }

    with open(f'{OUTPUT_DIR}/experiment_results.json', 'w') as f:
        json.dump(final_results, f, indent=2)
    print(f"\nAll results saved to {OUTPUT_DIR}/experiment_results.json")

    # Stop flows
    for proc in flow_procs:
        try:
            proc.terminate()
        except:
            pass

finally:
    print("\nStopping network...")
    net.stop()

print("\nExperiment complete!")
