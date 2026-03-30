#!/usr/bin/env python3
"""
Fat-tree (k=4) topology for Mininet.

Topology structure:
- k = 4 (configurable)
- 4 pods, each with 2 edge switches + 2 aggregation switches
- 4 core switches
- 16 hosts total (4 hosts per pod)
- 20 switches total

Pod structure:
  - Edge switches connect to hosts and aggregation switches
  - Aggregation switches connect to edge switches and core switches
"""

from mininet.topo import Topo
from mininet.net import Mininet
from mininet.node import OVSSwitch, Controller
from mininet.cli import CLI
from mininet.log import setLogLevel, info
from mininet.link import TCLink
import argparse


class FatTreeTopo(Topo):
    """Fat-tree topology with k pods."""

    def __init__(self, k=4, bw=1000, **opts):
        """
        Initialize fat-tree topology.

        Args:
            k: Number of pods (must be even). Default is 4.
            bw: Link bandwidth in Mbps. Default is 1000 (1Gbps).
        """
        super().__init__(**opts)

        if k % 2 != 0:
            raise ValueError("k must be even")

        self.k = k
        self.bw = bw

        # Storage for switch/host references
        self.core_switches = []
        self.agg_switches = []   # [pod][switch]
        self.edge_switches = []  # [pod][switch]
        self.hosts = []          # [pod][host]

        self._build_topology()

    def _build_topology(self):
        """Build the fat-tree topology."""
        k = self.k
        num_pods = k
        num_core = (k // 2) ** 2
        num_agg_per_pod = k // 2
        num_edge_per_pod = k // 2
        num_hosts_per_edge = k // 2

        info(f"*** Building fat-tree topology with k={k}\n")
        info(f"    Pods: {num_pods}\n")
        info(f"    Core switches: {num_core}\n")
        info(f"    Switches per pod: {num_agg_per_pod + num_edge_per_pod}\n")
        info(f"    Hosts per pod: {num_edge_per_pod * num_hosts_per_edge}\n")
        info(f"    Total hosts: {num_pods * num_edge_per_pod * num_hosts_per_edge}\n")

        link_opts = dict(bw=self.bw, delay='1ms')

        # Create core switches
        for i in range(num_core):
            sw = self.addSwitch(f'c{i+1}', dpid=self._make_dpid('c', i+1))
            self.core_switches.append(sw)

        # Create pods
        for pod in range(num_pods):
            pod_agg = []
            pod_edge = []
            pod_hosts = []

            # Create aggregation switches for this pod
            for i in range(num_agg_per_pod):
                sw = self.addSwitch(
                    f'a{pod+1}{i+1}',
                    dpid=self._make_dpid('a', pod+1, i+1)
                )
                pod_agg.append(sw)

            # Create edge switches for this pod
            for i in range(num_edge_per_pod):
                sw = self.addSwitch(
                    f'e{pod+1}{i+1}',
                    dpid=self._make_dpid('e', pod+1, i+1)
                )
                pod_edge.append(sw)

            # Create hosts for this pod
            for edge_idx in range(num_edge_per_pod):
                for host_idx in range(num_hosts_per_edge):
                    host_num = pod * (num_edge_per_pod * num_hosts_per_edge) + \
                               edge_idx * num_hosts_per_edge + host_idx + 1
                    h = self.addHost(
                        f'h{host_num}',
                        ip=f'10.{pod}.{edge_idx}.{host_idx+1}/24'
                    )
                    pod_hosts.append(h)

                    # Connect host to edge switch
                    self.addLink(h, pod_edge[edge_idx], **link_opts)

            # Connect edge switches to aggregation switches (full mesh within pod)
            for edge_sw in pod_edge:
                for agg_sw in pod_agg:
                    self.addLink(edge_sw, agg_sw, **link_opts)

            # Connect aggregation switches to core switches
            for agg_idx, agg_sw in enumerate(pod_agg):
                # Each agg switch connects to k/2 core switches
                for core_idx in range(k // 2):
                    core_sw_idx = agg_idx * (k // 2) + core_idx
                    self.addLink(agg_sw, self.core_switches[core_sw_idx], **link_opts)

            self.agg_switches.append(pod_agg)
            self.edge_switches.append(pod_edge)
            self.hosts.append(pod_hosts)

    def _make_dpid(self, switch_type, *indices):
        """Create a unique DPID for a switch."""
        type_map = {'c': 1, 'a': 2, 'e': 3}
        dpid = type_map.get(switch_type, 0)
        for idx in indices:
            dpid = dpid * 100 + idx
        return str(dpid).zfill(16)


def create_network(k=4, bw=1000):
    """Create and return a Mininet network with fat-tree topology."""
    topo = FatTreeTopo(k=k, bw=bw)
    net = Mininet(
        topo=topo,
        switch=OVSSwitch,
        controller=Controller,
        link=TCLink,
        autoSetMacs=True
    )
    return net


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
    parser = argparse.ArgumentParser(description='Fat-tree topology for Mininet')
    parser.add_argument('-k', type=int, default=4, help='Fat-tree k parameter (default: 4)')
    parser.add_argument('--bw', type=int, default=1000, help='Link bandwidth in Mbps (default: 1000)')
    parser.add_argument('--test', action='store_true', help='Run connectivity test')
    parser.add_argument('--cli', action='store_true', help='Start Mininet CLI')
    args = parser.parse_args()

    setLogLevel('info')

    info(f"*** Creating fat-tree topology (k={args.k}, bw={args.bw}Mbps)\n")
    net = create_network(k=args.k, bw=args.bw)

    info("*** Starting network\n")
    net.start()

    if args.test:
        test_connectivity(net)

    if args.cli:
        info("*** Starting CLI\n")
        CLI(net)

    info("*** Stopping network\n")
    net.stop()


if __name__ == '__main__':
    main()
