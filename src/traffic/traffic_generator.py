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

    def start_iperf_server(self, host, port: int = 5001):
        """Start iperf server on a host."""
        cmd = f'iperf -s -u -p {port} &'
        host.cmd(cmd)

    def start_iperf_servers_all(self, base_port: int = 5001):
        """Start iperf servers on all hosts."""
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
        port: int = 5001
    ) -> subprocess.Popen:
        """
        Generate a single UDP flow between two hosts.

        Args:
            src_host: Source host
            dst_host: Destination host
            bandwidth: Target bandwidth (e.g., "10M", "100M")
            duration: Flow duration in seconds
            port: Destination port

        Returns:
            Popen object for the flow
        """
        dst_ip = dst_host.IP()
        cmd = f'iperf -c {dst_ip} -u -b {bandwidth} -t {duration} -p {port}'
        return src_host.popen(cmd, shell=True)

    def generate_random_flows(
        self,
        num_flows: int = 5,
        bandwidth_range: Tuple[int, int] = (10, 100),
        duration_range: Tuple[int, int] = (5, 20),
        base_port: int = 5001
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
