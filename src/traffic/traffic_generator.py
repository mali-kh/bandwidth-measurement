#!/usr/bin/env python3
"""
Background traffic generator for creating congestion in the network.

Uses iperf to generate UDP flows between random host pairs to create
realistic bandwidth variability and congestion patterns.
"""

import random
import time
import subprocess
import threading
from typing import List, Tuple, Optional
import json
from datetime import datetime


def load_scenario(scenario_path):
    """Load a scenario config from a JSON file."""
    with open(scenario_path) as f:
        return json.load(f)


class TrafficGenerator:
    """Generate background traffic flows to create congestion."""

    def __init__(self, net, output_dir: str = "data"):
        """
        Initialize traffic generator.

        Args:
            net: Mininet network object
            output_dir: Directory to store traffic logs
        """
        self.net = net
        self.hosts = net.hosts
        self.output_dir = output_dir
        self.active_flows = []
        self.running = False
        self._lock = threading.Lock()

    def start_iperf_server(self, host, port: int = 6001):
        """Start TCP iperf server on a host for traffic generation."""
        cmd = f'iperf -s -p {port} &'
        host.cmd(cmd)

    def start_iperf_servers_all(self, base_port: int = 6001):
        """Start TCP iperf servers on all hosts (separate ports from probe)."""
        for i, host in enumerate(self.hosts):
            self.start_iperf_server(host, port=base_port + i)
        time.sleep(1)  # Wait for servers to start

    def stop_iperf_servers_all(self):
        """Stop all iperf servers."""
        for host in self.hosts:
            host.cmd('killall iperf 2>/dev/null')

    def generate_flow(
        self,
        src_host,
        dst_host,
        bandwidth: str = "10M",
        duration: int = 10,
        port: int = 6001
    ) -> subprocess.Popen:
        """
        Generate a single TCP flow between two hosts.

        Args:
            src_host: Source host
            dst_host: Destination host
            bandwidth: Target bandwidth (ignored for TCP, kept for API compat)
            duration: Flow duration in seconds
            port: Destination port

        Returns:
            Popen object for the flow
        """
        dst_ip = dst_host.IP()
        cmd = f'iperf -c {dst_ip} -t {duration} -p {port}'
        return src_host.popen(cmd, shell=True)

    def start_static_flows(self, scenario=None, duration=600, base_port=6001):
        """
        Start fixed, long-running flows that create stable congestion.

        Args:
            scenario: Scenario dict (from load_scenario) or None for default.
            duration: How long the flows last (seconds). Should exceed experiment time.
            base_port: Base port for iperf servers.
        """
        hosts = self.hosts
        n = len(hosts)

        if scenario is not None:
            flows = [(f['src'], f['dst']) for f in scenario['flows']]
            duration = scenario.get('flow_duration_s', duration)
        else:
            flows = [
                (0, 4), (1, 5), (2, 6), (4, 8), (8, 12),
                (0, 1), (9, 10), (12, 15)
            ]

        self._static_flows = []
        for src_idx, dst_idx in flows:
            if src_idx >= n or dst_idx >= n:
                continue
            port = base_port + dst_idx
            proc = self.generate_flow(
                hosts[src_idx], hosts[dst_idx],
                duration=duration,
                port=port
            )
            self._static_flows.append(proc)

        print(f"      Started {len(self._static_flows)} static flows")

    def start_dctcp_flows(self, scenario, base_port=6001):
        """
        Start flows sampled from a DCTCP-style flow size CDF.

        Generates multiple concurrent TCP flows between random host pairs,
        with flow sizes drawn from the empirical distribution. Each flow
        transfers a fixed number of bytes using iperf -n.

        Args:
            scenario: Scenario dict containing flow_size_cdf and num_flows.
            base_port: Base port for iperf servers.
        """
        hosts = self.hosts
        n = len(hosts)
        cdf = scenario['flow_size_cdf']
        num_flows = scenario.get('num_flows', 40)

        # Build CDF arrays for interpolation
        cdf_bytes = [p['bytes'] for p in cdf]
        cdf_probs = [p['cdf'] for p in cdf]

        self._static_flows = []

        for _ in range(num_flows):
            # Sample flow size from CDF via inverse transform
            u = random.random()
            # Linear interpolation
            for k in range(len(cdf_probs) - 1):
                if cdf_probs[k] <= u <= cdf_probs[k + 1]:
                    frac = (u - cdf_probs[k]) / (cdf_probs[k + 1] - cdf_probs[k] + 1e-12)
                    flow_bytes = int(cdf_bytes[k] + frac * (cdf_bytes[k + 1] - cdf_bytes[k]))
                    break
            else:
                flow_bytes = cdf_bytes[-1]

            # Skip tiny flows (iperf needs at least a few KB)
            if flow_bytes < 10000:
                flow_bytes = 10000

            # Pick random src/dst pair
            src_idx = random.randint(0, n - 1)
            dst_idx = random.randint(0, n - 2)
            if dst_idx >= src_idx:
                dst_idx += 1

            port = base_port + dst_idx
            dst_ip = hosts[dst_idx].IP()

            # Use iperf -n (transfer N bytes) for size-based flows
            # Run for a long time but the flow ends when bytes are transferred
            cmd = f'iperf -c {dst_ip} -p {port} -n {flow_bytes}'
            proc = hosts[src_idx].popen(cmd, shell=True)
            self._static_flows.append(proc)

        print(f"      Started {len(self._static_flows)} DCTCP-distribution flows")

    def start_snapshot_flows(self, num_flows=30, duration=600, base_port=6001, seed=None):
        """
        Start a frozen snapshot of concurrent flows.

        Draws random src/dst pairs to simulate a realistic instant of
        datacenter traffic, then runs each as a long-lived TCP flow.
        The number of flows sharing each link determines the bandwidth
        split via TCP fairness.

        Args:
            num_flows: Number of concurrent flows in this snapshot.
            duration: How long each flow runs (seconds).
            base_port: Base port for iperf servers.
            seed: Random seed for reproducibility.
        """
        if seed is not None:
            random.seed(seed)

        hosts = self.hosts
        n = len(hosts)

        self._static_flows = []
        self._snapshot_flows_info = []

        for _ in range(num_flows):
            src_idx = random.randint(0, n - 1)
            dst_idx = random.randint(0, n - 2)
            if dst_idx >= src_idx:
                dst_idx += 1

            port = base_port + dst_idx
            proc = self.generate_flow(
                hosts[src_idx], hosts[dst_idx],
                duration=duration,
                port=port
            )
            self._static_flows.append(proc)
            self._snapshot_flows_info.append((src_idx, dst_idx))

        print(f"      Started {len(self._static_flows)} snapshot flows (seed={seed})")
        return self._snapshot_flows_info

    def stop_static_flows(self):
        """Stop all static flows."""
        if hasattr(self, '_static_flows'):
            for proc in self._static_flows:
                try:
                    proc.terminate()
                except:
                    pass
            self._static_flows = []

    def generate_random_flows(
        self,
        num_flows: int = 5,
        bandwidth_range: Tuple[int, int] = (10, 100),
        duration_range: Tuple[int, int] = (5, 20),
        base_port: int = 6001
    ) -> List[Tuple]:
        """
        Generate random background flows.

        Args:
            num_flows: Number of concurrent flows
            bandwidth_range: (min, max) bandwidth in Mbps
            duration_range: (min, max) duration in seconds
            base_port: Base port number

        Returns:
            List of (src, dst, bandwidth, duration) tuples
        """
        flows = []
        hosts = list(self.hosts)

        for _ in range(num_flows):
            if len(hosts) < 2:
                break

            src = random.choice(hosts)
            dst = random.choice([h for h in hosts if h != src])
            bandwidth = random.randint(*bandwidth_range)
            duration = random.randint(*duration_range)

            # Find dst host index for port
            dst_idx = self.hosts.index(dst)
            port = base_port + dst_idx

            proc = self.generate_flow(
                src, dst,
                bandwidth=f"{bandwidth}M",
                duration=duration,
                port=port
            )

            flow_info = {
                'src': src.name,
                'dst': dst.name,
                'bandwidth_mbps': bandwidth,
                'duration_s': duration,
                'start_time': datetime.now().isoformat(),
                'process': proc
            }
            flows.append(flow_info)

            with self._lock:
                self.active_flows.append(flow_info)

        return flows

    def continuous_traffic(
        self,
        flows_per_interval: int = 3,
        interval: float = 5.0,
        bandwidth_range: Tuple[int, int] = (10, 100),
        duration_range: Tuple[int, int] = (5, 15)
    ):
        """
        Continuously generate background traffic.

        Args:
            flows_per_interval: Number of new flows to start each interval
            interval: Time between starting new flows (seconds)
            bandwidth_range: (min, max) bandwidth in Mbps
            duration_range: (min, max) duration in seconds
        """
        self.running = True
        while self.running:
            self.generate_random_flows(
                num_flows=flows_per_interval,
                bandwidth_range=bandwidth_range,
                duration_range=duration_range
            )
            time.sleep(interval)

            # Clean up finished flows
            with self._lock:
                self.active_flows = [
                    f for f in self.active_flows
                    if f['process'].poll() is None
                ]

    def start_continuous_traffic(self, **kwargs):
        """Start continuous traffic in a background thread."""
        self.traffic_thread = threading.Thread(
            target=self.continuous_traffic,
            kwargs=kwargs,
            daemon=True
        )
        self.traffic_thread.start()

    def stop_continuous_traffic(self):
        """Stop continuous traffic generation."""
        self.running = False
        if hasattr(self, 'traffic_thread'):
            self.traffic_thread.join(timeout=5)

        # Kill all active flows
        with self._lock:
            for flow in self.active_flows:
                try:
                    flow['process'].terminate()
                except:
                    pass
            self.active_flows = []

    def get_active_flow_count(self) -> int:
        """Get number of currently active flows."""
        with self._lock:
            return len(self.active_flows)

    def get_flow_summary(self) -> dict:
        """Get summary of current traffic state."""
        with self._lock:
            return {
                'active_flows': len(self.active_flows),
                'flows': [
                    {
                        'src': f['src'],
                        'dst': f['dst'],
                        'bandwidth_mbps': f['bandwidth_mbps'],
                        'duration_s': f['duration_s']
                    }
                    for f in self.active_flows
                ]
            }


def apply_netem(net, links: Optional[List] = None, delay: str = "5ms", loss: float = 0):
    """
    Apply NetEm settings to links for delay and loss emulation.

    Args:
        net: Mininet network
        links: List of links to apply to (None = all links)
        delay: Delay to add (e.g., "5ms", "10ms")
        loss: Packet loss percentage (0-100)
    """
    if links is None:
        links = net.links

    for link in links:
        intf1, intf2 = link.intf1, link.intf2

        # Apply to both directions
        for intf in [intf1, intf2]:
            cmd = f'tc qdisc add dev {intf} root netem delay {delay}'
            if loss > 0:
                cmd += f' loss {loss}%'
            subprocess.run(cmd.split(), capture_output=True)


def vary_link_conditions(net, variation_interval: float = 10.0):
    """
    Periodically vary link conditions to simulate changing network state.

    Args:
        net: Mininet network
        variation_interval: Seconds between condition changes
    """
    delays = ["1ms", "5ms", "10ms", "20ms", "50ms"]

    while True:
        # Pick random links to modify
        links = random.sample(net.links, k=min(3, len(net.links)))
        delay = random.choice(delays)

        for link in links:
            for intf in [link.intf1, link.intf2]:
                # Clear existing qdisc and apply new one
                subprocess.run(
                    f'tc qdisc del dev {intf} root'.split(),
                    capture_output=True
                )
                subprocess.run(
                    f'tc qdisc add dev {intf} root netem delay {delay}'.split(),
                    capture_output=True
                )

        time.sleep(variation_interval)


if __name__ == '__main__':
    # Test traffic generator (requires running Mininet network)
    print("Traffic generator module loaded.")
    print("Use with Mininet network:")
    print("  tg = TrafficGenerator(net)")
    print("  tg.start_iperf_servers_all()")
    print("  tg.start_continuous_traffic()")
