#!/usr/bin/env python3
"""
Spruce verification tests:
  1. No traffic — should measure close to link capacity
  2. One flow — verify Spruce against iperf
  3. DCTCP scenario, sequential — one pair at a time (like ground truth)
  4. DCTCP scenario, parallel — all pairs simultaneously
"""
import sys, json, time
import numpy as np

sys.path.insert(0, '/home/malikh/ANRG/bandwidth-measurement/src')

from topology.fat_tree import create_network, enable_stp
from traffic.traffic_generator import TrafficGenerator, apply_netem
from measurement.spruce import SpruceMeasurer
from mininet.log import setLogLevel

setLogLevel('info')

# ────────────────────────────────────────────────────────
# Create network
# ────────────────────────────────────────────────────────
print("=" * 60)
print("Creating oversubscribed fat-tree (4:1)")
print("=" * 60)
net = create_network(k=4, bw=100, oversubscription=4)
net.start()
enable_stp(net)

spruce = SpruceMeasurer(net, probe_size=1000, num_pairs=200)

try:
    # ────────────────────────────────────────────────────
    # TEST 1: No traffic
    # ────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("TEST 1: No traffic — Spruce should measure ~capacity")
    print("=" * 60)

    test_pairs = [
        ('h1', 'h2', 'same-edge'),
        ('h1', 'h3', 'same-pod'),
        ('h1', 'h5', 'cross-pod'),
        ('h1', 'h9', 'cross-pod'),
        ('h5', 'h6', 'same-edge'),
        ('h3', 'h7', 'cross-pod'),
    ]

    print(f"\n{'Pair':<10} {'Type':<12} {'Spruce':>10} {'Expected':>10}")
    print("-" * 50)

    for src_name, dst_name, path_type in test_pairs:
        src = net.get(src_name)
        dst = net.get(dst_name)
        result = spruce.measure_pair(src, dst)
        expected = result['capacity_mbps']
        measured = result['available_bw_mbps']
        print(f"{src_name}->{dst_name:<5} {path_type:<12} {measured:>8.1f}  {expected:>8.1f}")

    # ────────────────────────────────────────────────────
    # TEST 2: One flow — verify against iperf
    # ────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("TEST 2: One flow (h1->h5) — compare Spruce vs iperf")
    print("=" * 60)

    h1 = net.get('h1')
    h5 = net.get('h5')
    h2 = net.get('h2')

    # Start iperf server on h5
    h5.cmd('iperf -s -p 5001 &')
    time.sleep(1)

    # Start a background flow h1->h5
    print("\n  Starting background TCP flow: h1 -> h5")
    h1.cmd(f'iperf -c {h5.IP()} -p 5001 -t 60 &')
    time.sleep(5)  # Let TCP stabilize

    # Measure with Spruce on various paths
    measure_pairs = [
        ('h1', 'h5', 'same path as flow'),
        ('h2', 'h5', 'shares dst + edge uplink'),
        ('h1', 'h9', 'shares src edge uplink'),
        ('h3', 'h7', 'shares core link'),
        ('h5', 'h6', 'same edge, no shared uplink'),
        ('h9', 'h10', 'different pod, no sharing'),
    ]

    # Also measure with iperf for comparison
    print(f"\n{'Pair':<10} {'Note':<28} {'Spruce':>8} {'iperf':>8}")
    print("-" * 62)

    for src_name, dst_name, note in measure_pairs:
        src = net.get(src_name)
        dst = net.get(dst_name)

        # Spruce measurement
        spruce_result = spruce.measure_pair(src, dst)
        spruce_bw = spruce_result['available_bw_mbps']

        # iperf measurement (short, 3s)
        dst.cmd('iperf -s -p 5002 &')
        time.sleep(0.5)
        iperf_out = src.cmd(f'iperf -c {dst.IP()} -p 5002 -t 3')
        dst.cmd('kill %iperf 2>/dev/null')

        # Parse iperf bandwidth
        iperf_bw = 0
        for line in iperf_out.split('\n'):
            if 'Mbits/sec' in line and 'connected' not in line:
                parts = line.split()
                for k, p in enumerate(parts):
                    if 'Mbits/sec' in p:
                        try:
                            iperf_bw = float(parts[k - 1])
                        except (ValueError, IndexError):
                            pass
                        break

        print(f"{src_name}->{dst_name:<5} {note:<28} {spruce_bw:>6.1f}  {iperf_bw:>6.1f}")

    # Stop background flow
    h1.cmd('kill %iperf 2>/dev/null')
    h5.cmd('kill %iperf 2>/dev/null')
    time.sleep(2)

    # Kill all iperf
    for host in net.hosts:
        host.cmd('killall iperf 2>/dev/null')
    time.sleep(1)

    # ────────────────────────────────────────────────────
    # TEST 3: DCTCP scenario — sequential (one pair at a time)
    # ────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("TEST 3: DCTCP scenario — sequential Spruce measurement")
    print("=" * 60)

    # Start iperf servers for traffic gen
    traffic_gen = TrafficGenerator(net)
    traffic_gen.start_iperf_servers_all()
    time.sleep(1)

    # Start 30 snapshot flows (same seed as our ground truth)
    print("  Starting 30 snapshot flows (seed=0)...")
    flows_info = traffic_gen.start_snapshot_flows(num_flows=30, duration=600, seed=0)
    time.sleep(15)  # Stabilize
    print("  Flows stabilized. Measuring with Spruce (sequential)...")

    # Measure a subset of pairs to keep it reasonable (~20 pairs)
    sample_pairs = [
        (0, 1), (0, 2), (0, 4), (0, 8), (0, 12),   # h1 to various
        (1, 5), (2, 6), (3, 7), (4, 8),              # cross-pod
        (5, 6), (9, 10), (13, 14),                     # same-edge
        (1, 3), (5, 7), (9, 11), (13, 15),            # same-pod diff-edge
        (4, 12), (8, 0), (12, 4), (7, 15),            # more cross-pod
    ]

    # Load ground truth for comparison
    with open('results/dctcp_snapshot_oversub/data/ground_truth_snap0.json') as f:
        gt_data = json.load(f)
    gt_matrix = np.array(gt_data['matrix'])

    print(f"\n{'Pair':<10} {'Spruce':>8} {'GT(iperf)':>10} {'Diff':>8}")
    print("-" * 42)

    spruce_vals = []
    gt_vals = []

    for i, j in sample_pairs:
        src = net.hosts[i]
        dst = net.hosts[j]
        result = spruce.measure_pair(src, dst)
        s_bw = result['available_bw_mbps']
        g_bw = gt_matrix[i, j]

        spruce_vals.append(s_bw)
        gt_vals.append(g_bw)

        diff = s_bw - g_bw
        print(f"h{i+1}->h{j+1:<4} {s_bw:>6.1f}  {g_bw:>8.1f}  {diff:>+7.1f}")

    spruce_arr = np.array(spruce_vals)
    gt_arr = np.array(gt_vals)
    corr = np.corrcoef(spruce_arr, gt_arr)[0, 1] if len(spruce_arr) > 1 else 0
    rmse = np.sqrt(np.mean((spruce_arr - gt_arr) ** 2))
    mae = np.mean(np.abs(spruce_arr - gt_arr))

    print(f"\n  Sequential Spruce vs Ground Truth:")
    print(f"    Correlation: {corr:.3f}")
    print(f"    RMSE: {rmse:.1f} Mbps")
    print(f"    MAE:  {mae:.1f} Mbps")

    # ────────────────────────────────────────────────────
    # TEST 4: DCTCP scenario — parallel (simultaneous measurement)
    # ────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("TEST 4: DCTCP scenario — parallel Spruce measurement")
    print("=" * 60)
    print("  Measuring same pairs simultaneously...")

    import threading

    parallel_results = {}

    def measure_pair_thread(i, j):
        src = net.hosts[i]
        dst = net.hosts[j]
        # Use different ports to avoid conflicts
        port = SPRUCE_PORT + j * 16 + i
        measurer = SpruceMeasurer(net, probe_size=1000, num_pairs=200, port=port)
        result = measurer.measure_pair(src, dst)
        parallel_results[(i, j)] = result.get('available_bw_mbps', 0)

    from measurement.spruce import SPRUCE_PORT

    threads = []
    for i, j in sample_pairs:
        t = threading.Thread(target=measure_pair_thread, args=(i, j))
        threads.append(t)

    # Start all threads
    for t in threads:
        t.start()

    # Wait for all to complete
    for t in threads:
        t.join(timeout=60)

    print(f"\n{'Pair':<10} {'Sequential':>10} {'Parallel':>10} {'GT(iperf)':>10} {'Seq-Par':>8}")
    print("-" * 55)

    par_vals = []
    for idx, (i, j) in enumerate(sample_pairs):
        seq_bw = spruce_vals[idx]
        par_bw = parallel_results.get((i, j), 0)
        g_bw = gt_matrix[i, j]
        par_vals.append(par_bw)
        diff = seq_bw - par_bw
        print(f"h{i+1}->h{j+1:<4} {seq_bw:>8.1f}  {par_bw:>8.1f}  {g_bw:>8.1f}  {diff:>+7.1f}")

    par_arr = np.array(par_vals)
    corr_par = np.corrcoef(par_arr, gt_arr)[0, 1] if len(par_arr) > 1 else 0
    rmse_par = np.sqrt(np.mean((par_arr - gt_arr) ** 2))
    corr_seq_par = np.corrcoef(spruce_arr, par_arr)[0, 1] if len(par_arr) > 1 else 0

    print(f"\n  Parallel Spruce vs Ground Truth:")
    print(f"    Correlation: {corr_par:.3f}")
    print(f"    RMSE: {rmse_par:.1f} Mbps")
    print(f"\n  Sequential vs Parallel Spruce:")
    print(f"    Correlation: {corr_seq_par:.3f}")
    print(f"    RMSE: {np.sqrt(np.mean((spruce_arr - par_arr)**2)):.1f} Mbps")

    # Stop flows
    traffic_gen.stop_static_flows()

    # ────────────────────────────────────────────────────
    # Save results
    # ────────────────────────────────────────────────────
    results = {
        'test3_sequential': {
            'pairs': [(i, j) for i, j in sample_pairs],
            'spruce_bw': spruce_vals,
            'ground_truth_bw': gt_vals,
            'correlation': corr,
            'rmse': rmse,
            'mae': mae,
        },
        'test4_parallel': {
            'pairs': [(i, j) for i, j in sample_pairs],
            'spruce_bw': par_vals,
            'ground_truth_bw': gt_vals,
            'correlation': corr_par,
            'rmse': rmse_par,
            'seq_vs_par_correlation': corr_seq_par,
        }
    }

    with open('results/dctcp_snapshot_oversub/spruce_results.json', 'w') as f:
        json.dump(results, f, indent=2, default=float)
    print("\nResults saved to results/dctcp_snapshot_oversub/spruce_results.json")

finally:
    print("\nStopping network...")
    net.stop()

print("\nAll tests complete!")
