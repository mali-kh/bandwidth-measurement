#!/usr/bin/env python3
"""
Active bandwidth measurement using iperf.

Measures available bandwidth between host pairs and constructs
the N×N bandwidth matrix.
"""

import time
import json
import numpy as np
from typing import List, Tuple, Dict, Optional
from datetime import datetime
import threading
from pathlib import Path


class BandwidthProbe:
    """Active bandwidth measurement between hosts."""

    def __init__(self, net, output_dir: str = "data"):
        """
        Initialize bandwidth probe.

        Args:
            net: Mininet network object
            output_dir: Directory to store measurement results
        """
        self.net = net
        self.hosts = net.hosts
        self.n_hosts = len(self.hosts)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Host name to index mapping
        self.host_idx = {h.name: i for i, h in enumerate(self.hosts)}

    def start_iperf_servers(self, base_port: int = 5001):
        """Start iperf servers on all hosts."""
        for i, host in enumerate(self.hosts):
            port = base_port + i
            host.cmd(f'iperf -s -p {port} &')
        time.sleep(1)

    def stop_iperf_servers(self):
        """Stop all iperf servers."""
        for host in self.hosts:
            host.cmd('killall iperf 2>/dev/null')

    def measure_bandwidth(
        self,
        src_host,
        dst_host,
        duration: int = 2,
        base_port: int = 5001
    ) -> float:
        """
        Measure bandwidth between two hosts using iperf.

        Args:
            src_host: Source host
            dst_host: Destination host
            duration: Measurement duration in seconds
            base_port: Base port for iperf servers

        Returns:
            Measured bandwidth in Mbps
        """
        dst_idx = self.host_idx[dst_host.name]
        port = base_port + dst_idx
        dst_ip = dst_host.IP()

        # Run iperf client and parse output
        cmd = f'iperf -c {dst_ip} -p {port} -t {duration} -f m'
        output = src_host.cmd(cmd)

        # Parse bandwidth from output
        bandwidth = self._parse_iperf_output(output)
        return bandwidth

    def _parse_iperf_output(self, output: str) -> float:
        """Parse iperf output to extract bandwidth in Mbps."""
        try:
            # Look for the line with bandwidth result
            lines = output.strip().split('\n')
            for line in lines:
                if 'Mbits/sec' in line or 'Gbits/sec' in line:
                    parts = line.split()
                    for i, part in enumerate(parts):
                        if 'bits/sec' in part:
                            value = float(parts[i-1])
                            if 'Gbits' in part:
                                value *= 1000
                            return value
            return 0.0
        except (ValueError, IndexError):
            return 0.0

    def measure_full_matrix(
        self,
        duration: int = 2,
        parallel: bool = False
    ) -> np.ndarray:
        """
        Measure full N×N bandwidth matrix.

        Args:
            duration: Measurement duration per pair (seconds)
            parallel: Whether to run measurements in parallel

        Returns:
            N×N numpy array with bandwidth values in Mbps
        """
        n = self.n_hosts
        matrix = np.zeros((n, n))

        total_measurements = n * (n - 1)
        completed = 0

        print(f"Measuring full {n}×{n} matrix ({total_measurements} measurements)...")

        if parallel:
            matrix = self._measure_parallel(duration)
        else:
            for i, src in enumerate(self.hosts):
                for j, dst in enumerate(self.hosts):
                    if i != j:
                        bw = self.measure_bandwidth(src, dst, duration=duration)
                        matrix[i, j] = bw
                        completed += 1
                        if completed % 10 == 0:
                            print(f"  Progress: {completed}/{total_measurements}")

        print(f"Full matrix measurement complete.")
        return matrix

    def _measure_parallel(self, duration: int = 2) -> np.ndarray:
        """Measure bandwidth matrix with parallel measurements."""
        n = self.n_hosts
        matrix = np.zeros((n, n))
        lock = threading.Lock()

        def measure_pair(i, j):
            bw = self.measure_bandwidth(
                self.hosts[i], self.hosts[j], duration=duration
            )
            with lock:
                matrix[i, j] = bw

        threads = []
        for i in range(n):
            for j in range(n):
                if i != j:
                    t = threading.Thread(target=measure_pair, args=(i, j))
                    threads.append(t)

        # Run in batches to avoid overwhelming the network
        batch_size = 4
        for batch_start in range(0, len(threads), batch_size):
            batch = threads[batch_start:batch_start + batch_size]
            for t in batch:
                t.start()
            for t in batch:
                t.join()

        return matrix

    def measure_sparse(
        self,
        sample_fraction: float = 0.2,
        duration: int = 2
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Measure a sparse subset of the bandwidth matrix.

        Args:
            sample_fraction: Fraction of entries to sample (0.0-1.0)
            duration: Measurement duration per pair

        Returns:
            Tuple of (sparse_matrix, mask) where mask indicates measured entries
        """
        n = self.n_hosts
        total_entries = n * (n - 1)
        num_samples = max(1, int(total_entries * sample_fraction))

        # Generate random sample indices (excluding diagonal)
        all_pairs = [(i, j) for i in range(n) for j in range(n) if i != j]
        sampled_pairs = np.random.choice(
            len(all_pairs), size=num_samples, replace=False
        )

        sparse_matrix = np.zeros((n, n))
        mask = np.zeros((n, n), dtype=bool)

        print(f"Measuring sparse matrix ({num_samples}/{total_entries} entries, "
              f"{sample_fraction*100:.1f}%)...")

        for idx, pair_idx in enumerate(sampled_pairs):
            i, j = all_pairs[pair_idx]
            bw = self.measure_bandwidth(
                self.hosts[i], self.hosts[j], duration=duration
            )
            sparse_matrix[i, j] = bw
            mask[i, j] = True

            if (idx + 1) % 10 == 0:
                print(f"  Progress: {idx+1}/{num_samples}")

        print(f"Sparse measurement complete.")
        return sparse_matrix, mask

    def measure_specific_pairs(
        self,
        pairs: List[Tuple[int, int]],
        duration: int = 2
    ) -> Dict[Tuple[int, int], float]:
        """
        Measure bandwidth for specific host pairs.

        Args:
            pairs: List of (src_idx, dst_idx) tuples
            duration: Measurement duration per pair

        Returns:
            Dictionary mapping pairs to bandwidth values
        """
        results = {}
        for i, j in pairs:
            bw = self.measure_bandwidth(
                self.hosts[i], self.hosts[j], duration=duration
            )
            results[(i, j)] = bw
        return results

    def save_matrix(
        self,
        matrix: np.ndarray,
        filename: str,
        mask: Optional[np.ndarray] = None
    ):
        """Save bandwidth matrix to file."""
        filepath = self.output_dir / filename
        data = {
            'timestamp': datetime.now().isoformat(),
            'n_hosts': self.n_hosts,
            'host_names': [h.name for h in self.hosts],
            'matrix': matrix.tolist()
        }
        if mask is not None:
            data['mask'] = mask.tolist()

        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)
        print(f"Saved matrix to {filepath}")

    def load_matrix(self, filename: str) -> Tuple[np.ndarray, Optional[np.ndarray]]:
        """Load bandwidth matrix from file."""
        filepath = self.output_dir / filename
        with open(filepath, 'r') as f:
            data = json.load(f)

        matrix = np.array(data['matrix'])
        mask = np.array(data['mask']) if 'mask' in data else None
        return matrix, mask

    def compute_overhead(
        self,
        num_measurements: int,
        bytes_per_measurement: int = 2_000_000,  # ~2MB for 2-second iperf
        duration_per_measurement: float = 2.0
    ) -> Dict[str, float]:
        """
        Compute measurement overhead.

        Args:
            num_measurements: Number of measurements taken
            bytes_per_measurement: Estimated bytes transferred per measurement
            duration_per_measurement: Time per measurement in seconds

        Returns:
            Dictionary with overhead metrics
        """
        n = self.n_hosts
        full_mesh_measurements = n * (n - 1)

        return {
            'num_measurements': num_measurements,
            'full_mesh_measurements': full_mesh_measurements,
            'measurement_ratio': num_measurements / full_mesh_measurements,
            'estimated_bytes': num_measurements * bytes_per_measurement,
            'estimated_time_s': num_measurements * duration_per_measurement,
            'overhead_reduction': 1 - (num_measurements / full_mesh_measurements)
        }


def get_host_pair_indices(net) -> List[Tuple[int, int]]:
    """Get all unique directed host pairs."""
    n = len(net.hosts)
    return [(i, j) for i in range(n) for j in range(n) if i != j]


if __name__ == '__main__':
    print("Bandwidth probe module loaded.")
    print("Use with Mininet network:")
    print("  probe = BandwidthProbe(net)")
    print("  probe.start_iperf_servers()")
    print("  matrix = probe.measure_full_matrix()")
    print("  sparse, mask = probe.measure_sparse(sample_fraction=0.2)")
