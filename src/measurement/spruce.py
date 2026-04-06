#!/usr/bin/env python3
"""
Spruce: Spread PaiR Unused Capacity Estimate

Implementation of the probe-gap available bandwidth estimation tool
from Strauss, Katabi, Kaashoek (IMC 2003).

Method:
  1. Send probe pairs (UDP packets) with input gap = L/C
     where L = probe size, C = bottleneck link capacity
  2. Measure output gap at receiver
  3. Available bandwidth = C * (1 - (gout - gin) / gin)
"""

import socket
import struct
import time
import threading
import numpy as np
from typing import Tuple, Optional


# Packet format: [seq_num (4B), pair_idx (4B), probe_idx (1B), send_ts (8B)]
HEADER_FMT = '!IIBd'
HEADER_SIZE = struct.calcsize(HEADER_FMT)
SPRUCE_PORT = 7777


def spruce_receiver(bind_ip: str = '0.0.0.0', port: int = SPRUCE_PORT,
                    timeout: float = 30.0, max_pairs: int = 500) -> list:
    """
    Spruce receiver: listen for probe pairs and record arrival times.

    Returns:
        List of (pair_idx, probe_idx, send_ts, recv_ts) tuples.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((bind_ip, port))
    sock.settimeout(timeout)

    records = []
    try:
        while len(records) < max_pairs * 2:
            try:
                data, addr = sock.recvfrom(65535)
                recv_ts = time.time()
                if len(data) >= HEADER_SIZE:
                    seq, pair_idx, probe_idx, send_ts = struct.unpack_from(HEADER_FMT, data)
                    records.append((pair_idx, probe_idx, send_ts, recv_ts))
            except socket.timeout:
                break
    finally:
        sock.close()

    return records


def spruce_sender(dst_ip: str, port: int = SPRUCE_PORT,
                  probe_size: int = 1000, capacity_mbps: float = 100.0,
                  num_pairs: int = 100, gap_multiplier: float = 1.0) -> dict:
    """
    Spruce sender: send probe pairs with controlled spacing.

    Args:
        dst_ip: Destination IP address.
        port: Destination port.
        probe_size: Size of each probe packet in bytes.
        capacity_mbps: Estimated bottleneck link capacity in Mbps.
        num_pairs: Number of probe pairs to send.
        gap_multiplier: Multiplier for input gap (1.0 = standard Spruce).

    Returns:
        Dict with sender-side info (input_gap, num_pairs, etc.)
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    # Input gap: time to transmit one probe at bottleneck capacity
    # gin = L (bits) / C (bits/sec)
    capacity_bps = capacity_mbps * 1e6
    gin = (probe_size * 8) / capacity_bps * gap_multiplier

    # Pad payload to reach probe_size
    payload_pad = b'\x00' * max(0, probe_size - HEADER_SIZE)

    for pair_idx in range(num_pairs):
        for probe_idx in range(2):
            send_ts = time.time()
            header = struct.pack(HEADER_FMT, pair_idx * 2 + probe_idx,
                                 pair_idx, probe_idx, send_ts)
            packet = header + payload_pad
            sock.sendto(packet, (dst_ip, port))

            if probe_idx == 0:
                # Wait for input gap between first and second probe
                target = send_ts + gin
                while time.time() < target:
                    pass  # Busy-wait for precision

        # Small gap between pairs to avoid overwhelming the network
        time.sleep(0.002)

    sock.close()

    return {
        'input_gap_s': gin,
        'num_pairs': num_pairs,
        'probe_size': probe_size,
        'capacity_mbps': capacity_mbps,
    }


def compute_available_bandwidth(records: list, capacity_mbps: float,
                                probe_size: int = 1000,
                                trim_pct: float = 10) -> dict:
    """
    Compute available bandwidth from receiver records.

    Args:
        records: List of (pair_idx, probe_idx, send_ts, recv_ts).
        capacity_mbps: Bottleneck capacity in Mbps.
        probe_size: Probe packet size in bytes.
        trim_pct: Trim percentage for robust averaging.

    Returns:
        Dict with available_bw_mbps, stats, etc.
    """
    # Group by pair_idx
    pairs = {}
    for pair_idx, probe_idx, send_ts, recv_ts in records:
        if pair_idx not in pairs:
            pairs[pair_idx] = {}
        pairs[pair_idx][probe_idx] = recv_ts

    # Compute output gaps for complete pairs
    output_gaps = []
    for pair_idx in sorted(pairs.keys()):
        if 0 in pairs[pair_idx] and 1 in pairs[pair_idx]:
            gout = pairs[pair_idx][1] - pairs[pair_idx][0]
            if gout > 0:
                output_gaps.append(gout)

    if not output_gaps:
        return {'available_bw_mbps': 0, 'error': 'No valid probe pairs received'}

    output_gaps = np.array(output_gaps)

    # Input gap
    capacity_bps = capacity_mbps * 1e6
    gin = (probe_size * 8) / capacity_bps

    # Trim outliers (top and bottom trim_pct%)
    if len(output_gaps) > 10:
        lo = np.percentile(output_gaps, trim_pct)
        hi = np.percentile(output_gaps, 100 - trim_pct)
        trimmed = output_gaps[(output_gaps >= lo) & (output_gaps <= hi)]
        if len(trimmed) > 0:
            output_gaps = trimmed

    # Spruce formula: A = C * (1 - (gout - gin) / gin)
    mean_gout = np.mean(output_gaps)
    median_gout = np.median(output_gaps)

    abw_mean = capacity_mbps * (1 - (mean_gout - gin) / gin)
    abw_median = capacity_mbps * (1 - (median_gout - gin) / gin)

    # Clamp to [0, capacity]
    abw_mean = max(0, min(capacity_mbps, abw_mean))
    abw_median = max(0, min(capacity_mbps, abw_median))

    return {
        'available_bw_mbps': abw_median,
        'available_bw_mean_mbps': abw_mean,
        'input_gap_us': gin * 1e6,
        'output_gap_mean_us': mean_gout * 1e6,
        'output_gap_median_us': median_gout * 1e6,
        'output_gap_std_us': np.std(output_gaps) * 1e6,
        'num_valid_pairs': len(output_gaps),
        'capacity_mbps': capacity_mbps,
    }


class SpruceMeasurer:
    """
    Run Spruce measurements between Mininet hosts.

    Handles starting receiver/sender on hosts and collecting results.
    """

    def __init__(self, net, probe_size: int = 1000, num_pairs: int = 100,
                 port: int = SPRUCE_PORT):
        self.net = net
        self.probe_size = probe_size
        self.num_pairs = num_pairs
        self.port = port

    def get_bottleneck_capacity(self, src_host, dst_host) -> float:
        """Estimate bottleneck capacity based on topology position."""
        src_name = src_host.name
        dst_name = dst_host.name
        src_idx = int(src_name[1:]) - 1
        dst_idx = int(dst_name[1:]) - 1

        # k=4 fat-tree: 4 hosts per pod, 2 per edge switch
        src_pod = src_idx // 4
        dst_pod = dst_idx // 4
        src_edge = (src_idx % 4) // 2
        dst_edge = (dst_idx % 4) // 2

        if src_pod == dst_pod and src_edge == dst_edge:
            return 100.0  # Same edge switch
        else:
            return 25.0   # Cross edge-agg link is bottleneck

    def measure_pair(self, src_host, dst_host, capacity_mbps: float = None) -> dict:
        """
        Measure available bandwidth between two hosts using Spruce.

        Uses standalone sender/receiver scripts for reliability in Mininet.
        """
        import json

        if capacity_mbps is None:
            capacity_mbps = self.get_bottleneck_capacity(src_host, dst_host)

        dst_ip = dst_host.IP()
        result_file = f'/tmp/spruce_result_{dst_host.name}_{self.port}.json'
        script_dir = '/home/malikh/ANRG/bandwidth-measurement/src/measurement'
        max_packets = self.num_pairs * 2 + 10

        # Start receiver in background
        dst_host.cmd(f'python3 {script_dir}/spruce_recv.py {self.port} {max_packets} 15 '
                     f'> {result_file} 2>/dev/null &')
        time.sleep(0.3)

        # Run sender (blocking)
        src_host.cmd(f'python3 {script_dir}/spruce_send.py {dst_ip} {self.port} '
                     f'{self.probe_size} {capacity_mbps} {self.num_pairs}')

        # Wait for receiver to finish writing
        import os
        for _ in range(30):
            time.sleep(0.5)
            if os.path.exists(result_file) and os.path.getsize(result_file) > 2:
                # Check if receiver process is done
                check = dst_host.cmd(f'pgrep -f "spruce_recv.py {self.port}"').strip()
                if not check:
                    break
        time.sleep(0.3)

        # Read results directly from filesystem (shared between host namespaces)
        result_str = ''
        try:
            with open(result_file, 'r') as f:
                result_str = f.read().strip()
        except (FileNotFoundError, IOError):
            pass

        try:
            records = json.loads(result_str)
        except (json.JSONDecodeError, ValueError):
            return {
                'available_bw_mbps': -1,
                'error': f'Failed to parse: {result_str[:200]}',
                'capacity_mbps': capacity_mbps,
            }

        # Compute available bandwidth
        result = compute_available_bandwidth(
            records, capacity_mbps, self.probe_size
        )
        result['src'] = src_host.name
        result['dst'] = dst_host.name
        return result

    def measure_all_pairs(self, hosts=None, sequential=True) -> np.ndarray:
        """
        Measure available bandwidth for all host pairs.

        Args:
            hosts: List of hosts (default: all).
            sequential: If True, measure one pair at a time.

        Returns:
            N×N bandwidth matrix.
        """
        if hosts is None:
            hosts = self.net.hosts

        n = len(hosts)
        bw_matrix = np.zeros((n, n))
        total = n * (n - 1)
        count = 0

        for i, src in enumerate(hosts):
            for j, dst in enumerate(hosts):
                if i == j:
                    continue
                count += 1
                result = self.measure_pair(src, dst)
                bw_matrix[i, j] = max(0, result.get('available_bw_mbps', 0))
                if count % 10 == 0 or count <= 5:
                    print(f"  [{count}/{total}] {src.name}->{dst.name}: "
                          f"{bw_matrix[i,j]:.1f} Mbps "
                          f"(cap={result.get('capacity_mbps', '?')})")

        return bw_matrix

    def measure_all_pairs_parallel(self, hosts=None, batch_size=8) -> np.ndarray:
        """
        Measure all pairs with concurrent measurements.

        Runs batch_size measurements simultaneously.
        """
        if hosts is None:
            hosts = self.net.hosts

        n = len(hosts)
        bw_matrix = np.zeros((n, n))

        # Build list of all pairs
        all_pairs = [(i, j) for i in range(n) for j in range(n) if i != j]
        total = len(all_pairs)

        for batch_start in range(0, total, batch_size):
            batch = all_pairs[batch_start:batch_start + batch_size]
            threads = []
            results = {}

            def measure_one(i, j):
                r = self.measure_pair(hosts[i], hosts[j])
                results[(i, j)] = max(0, r.get('available_bw_mbps', 0))

            for i, j in batch:
                t = threading.Thread(target=measure_one, args=(i, j))
                threads.append(t)
                t.start()

            for t in threads:
                t.join(timeout=30)

            for (i, j), bw in results.items():
                bw_matrix[i, j] = bw

            done = min(batch_start + batch_size, total)
            print(f"  Progress: {done}/{total}")

        return bw_matrix


# For standalone use
import time
