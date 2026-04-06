#!/usr/bin/env python3
"""
Jupiter-like 3-tier Clos topology for Mininet.

Modeled after Google's Jupiter fabric with realistic link hierarchy:
  - Host ↔ ToR:         10 Mbps (scaled)
  - ToR ↔ Aggregation:  10 Mbps
  - Aggregation ↔ Spine: 40 Mbps

Default structure:
  - 8 ToR switches, 4 hosts each (32 hosts total)
  - 4 aggregation switches
  - 4 spine switches
  - Each ToR connects to all 4 aggregation switches
  - Each aggregation switch connects to all 4 spine switches
"""

from mininet.topo import Topo
from mininet.net import Mininet
from mininet.node import OVSBridge
from mininet.cli import CLI
from mininet.log import setLogLevel, info
from mininet.link import TCLink
import argparse


class ClosTopo(Topo):
    """3-tier Clos topology with Jupiter-like link hierarchy."""

    def __init__(self, n_tors=8, hosts_per_tor=4, n_aggs=4, n_spines=4,
                 host_to_tor_bw=10, tor_to_agg_bw=10, agg_to_spine_bw=40,
                 delay='1ms', **opts):
        """
        Args:
            n_tors: Number of ToR (edge) switches.
            hosts_per_tor: Number of hosts per ToR switch.
            n_aggs: Number of aggregation switches.
            n_spines: Number of spine switches.
            host_to_tor_bw: Host ↔ ToR link bandwidth in Mbps.
            tor_to_agg_bw: ToR ↔ Aggregation link bandwidth in Mbps.
            agg_to_spine_bw: Aggregation ↔ Spine link bandwidth in Mbps.
            delay: Link delay (applied to all links).
        """
        super().__init__(**opts)

        self.n_tors = n_tors
        self.hosts_per_tor = hosts_per_tor
        self.n_aggs = n_aggs
        self.n_spines = n_spines
        self.host_to_tor_bw = host_to_tor_bw
        self.tor_to_agg_bw = tor_to_agg_bw
        self.agg_to_spine_bw = agg_to_spine_bw
        self.delay = delay

        self.spine_switches = []
        self.agg_switches = []
        self.tor_switches = []
        self.all_hosts = []  # [tor_idx][host_idx]

        self._build_topology()

    def _build_topology(self):
        n_hosts = self.n_tors * self.hosts_per_tor

        info(f"*** Building Clos topology\n")
        info(f"    Spine switches: {self.n_spines}\n")
        info(f"    Aggregation switches: {self.n_aggs}\n")
        info(f"    ToR switches: {self.n_tors}\n")
        info(f"    Hosts per ToR: {self.hosts_per_tor}\n")
        info(f"    Total hosts: {n_hosts}\n")
        info(f"    Link BW: host-tor={self.host_to_tor_bw}Mbps, "
             f"tor-agg={self.tor_to_agg_bw}Mbps, "
             f"agg-spine={self.agg_to_spine_bw}Mbps\n")

        host_tor_opts = dict(bw=self.host_to_tor_bw, delay=self.delay)
        tor_agg_opts = dict(bw=self.tor_to_agg_bw, delay=self.delay)
        agg_spine_opts = dict(bw=self.agg_to_spine_bw, delay=self.delay)

        # Create spine switches
        for i in range(self.n_spines):
            sw = self.addSwitch(f's{i+1}', dpid=str(100 + i + 1).zfill(16))
            self.spine_switches.append(sw)

        # Create aggregation switches
        for i in range(self.n_aggs):
            sw = self.addSwitch(f'a{i+1}', dpid=str(200 + i + 1).zfill(16))
            self.agg_switches.append(sw)

        # Create ToR switches and hosts
        host_num = 1
        for t in range(self.n_tors):
            tor = self.addSwitch(f't{t+1}', dpid=str(300 + t + 1).zfill(16))
            self.tor_switches.append(tor)

            tor_hosts = []
            for h in range(self.hosts_per_tor):
                host = self.addHost(f'h{host_num}', ip=f'10.0.0.{host_num}/8')
                tor_hosts.append(host)
                self.addLink(host, tor, **host_tor_opts)
                host_num += 1
            self.all_hosts.append(tor_hosts)

        # Connect every ToR to every aggregation switch
        for tor in self.tor_switches:
            for agg in self.agg_switches:
                self.addLink(tor, agg, **tor_agg_opts)

        # Connect every aggregation switch to every spine switch
        for agg in self.agg_switches:
            for spine in self.spine_switches:
                self.addLink(agg, spine, **agg_spine_opts)


def create_network(n_tors=8, hosts_per_tor=4, n_aggs=4, n_spines=4,
                   host_to_tor_bw=10, tor_to_agg_bw=10, agg_to_spine_bw=40,
                   delay='1ms', **kwargs):
    """Create and return a Mininet network with Clos topology."""
    topo = ClosTopo(
        n_tors=n_tors, hosts_per_tor=hosts_per_tor,
        n_aggs=n_aggs, n_spines=n_spines,
        host_to_tor_bw=host_to_tor_bw, tor_to_agg_bw=tor_to_agg_bw,
        agg_to_spine_bw=agg_to_spine_bw, delay=delay,
    )
    net = Mininet(
        topo=topo,
        switch=OVSBridge,
        controller=None,
        link=TCLink,
        autoSetMacs=True,
    )
    return net


def enable_stp(net, wait=30):
    """Enable STP on all switches and wait for convergence."""
    import subprocess, time
    for switch in net.switches:
        subprocess.run(
            ['ovs-vsctl', 'set', 'bridge', switch.name, 'stp_enable=true'],
            capture_output=True,
        )
    print(f"      STP enabled, waiting {wait}s for convergence...")
    time.sleep(wait)


def test_connectivity(net):
    """Test connectivity between all hosts."""
    info("*** Testing connectivity\n")
    net.pingAll()


def get_host_pairs(net):
    """Get all unique host pairs for measurement."""
    hosts = net.hosts
    pairs = []
    for i, h1 in enumerate(hosts):
        for h2 in hosts[i+1:]:
            pairs.append((h1, h2))
    return pairs


def main():
    parser = argparse.ArgumentParser(description='Jupiter-like Clos topology for Mininet')
    parser.add_argument('--n-tors', type=int, default=8, help='Number of ToR switches (default: 8)')
    parser.add_argument('--hosts-per-tor', type=int, default=4, help='Hosts per ToR (default: 4)')
    parser.add_argument('--n-aggs', type=int, default=4, help='Number of aggregation switches (default: 4)')
    parser.add_argument('--n-spines', type=int, default=4, help='Number of spine switches (default: 4)')
    parser.add_argument('--host-bw', type=int, default=10, help='Host-ToR bandwidth in Mbps (default: 10)')
    parser.add_argument('--tor-bw', type=int, default=10, help='ToR-Agg bandwidth in Mbps (default: 10)')
    parser.add_argument('--spine-bw', type=int, default=40, help='Agg-Spine bandwidth in Mbps (default: 40)')
    parser.add_argument('--test', action='store_true', help='Run connectivity test')
    parser.add_argument('--cli', action='store_true', help='Start Mininet CLI')
    args = parser.parse_args()

    setLogLevel('info')

    net = create_network(
        n_tors=args.n_tors, hosts_per_tor=args.hosts_per_tor,
        n_aggs=args.n_aggs, n_spines=args.n_spines,
        host_to_tor_bw=args.host_bw, tor_to_agg_bw=args.tor_bw,
        agg_to_spine_bw=args.spine_bw,
    )

    info("*** Starting network\n")
    net.start()

    enable_stp(net)

    if args.test:
        test_connectivity(net)

    if args.cli:
        info("*** Starting CLI\n")
        CLI(net)

    info("*** Stopping network\n")
    net.stop()


if __name__ == '__main__':
    main()
