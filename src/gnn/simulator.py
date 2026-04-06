#!/usr/bin/env python3
"""
Synthetic bandwidth matrix generator using TCP fair-share model.

Given a fat-tree topology and random flow placements, computes the
available bandwidth between all host pairs analytically — no Mininet needed.
Optimized for fast batch generation using numeric link IDs and numpy.
"""

import numpy as np
from typing import List, Tuple


class FatTreeSimulator:
    """Simulate bandwidth on a fat-tree topology with oversubscription."""

    def __init__(self, k: int = 4, bw_host_edge: float = 100,
                 oversubscription: float = 4):
        self.k = k
        self.bw_host_edge = bw_host_edge
        self.bw_edge_agg = bw_host_edge / oversubscription
        self.bw_agg_core = bw_host_edge / oversubscription

        self.n_pods = k
        self.n_hosts_per_pod = (k // 2) ** 2
        self.n_hosts = self.n_pods * self.n_hosts_per_pod
        self.n_edge_per_pod = k // 2
        self.n_agg_per_pod = k // 2
        self.n_core = (k // 2) ** 2

        self._build_topology()
        self._precompute_paths()

    def _build_topology(self):
        """Build host-to-switch mappings and assign numeric link IDs."""
        k = self.k
        hosts_per_edge = k // 2
        n = self.n_hosts

        # Map each host to pod and edge switch
        self.host_pod = np.zeros(n, dtype=int)
        self.host_edge = np.zeros(n, dtype=int)  # edge index within pod

        for pod in range(self.n_pods):
            for edge_idx in range(self.n_edge_per_pod):
                for h in range(hosts_per_edge):
                    hid = pod * self.n_hosts_per_pod + edge_idx * hosts_per_edge + h
                    self.host_pod[hid] = pod
                    self.host_edge[hid] = edge_idx

        # Assign numeric link IDs and capacities
        # Layout: [host_up(0..n-1), host_down(0..n-1),
        #          edge_agg_up(pod,edge,agg), edge_agg_down(pod,edge,agg),
        #          agg_core_up(pod,agg,core), agg_core_down(pod,agg,core)]

        link_id = 0
        self.n_links = 0

        # Host up/down links
        self.host_up_base = 0  # link_id = host_up_base + host_id
        link_id += n
        self.host_down_base = link_id
        link_id += n

        # Edge-agg up/down: indexed by (pod, edge, agg)
        self.edge_agg_up_base = link_id
        n_edge_agg = self.n_pods * self.n_edge_per_pod * self.n_agg_per_pod
        link_id += n_edge_agg
        self.edge_agg_down_base = link_id
        link_id += n_edge_agg

        # Agg-core up/down: indexed by (pod, agg, core_offset)
        self.agg_core_up_base = link_id
        n_agg_core = self.n_pods * self.n_agg_per_pod * (k // 2)
        link_id += n_agg_core
        self.agg_core_down_base = link_id
        link_id += n_agg_core

        self.n_links = link_id

        # Build capacity array
        self.link_capacity = np.zeros(self.n_links)
        self.link_capacity[self.host_up_base:self.host_up_base + n] = self.bw_host_edge
        self.link_capacity[self.host_down_base:self.host_down_base + n] = self.bw_host_edge
        self.link_capacity[self.edge_agg_up_base:self.edge_agg_up_base + n_edge_agg] = self.bw_edge_agg
        self.link_capacity[self.edge_agg_down_base:self.edge_agg_down_base + n_edge_agg] = self.bw_edge_agg
        self.link_capacity[self.agg_core_up_base:self.agg_core_up_base + n_agg_core] = self.bw_agg_core
        self.link_capacity[self.agg_core_down_base:self.agg_core_down_base + n_agg_core] = self.bw_agg_core

    def _edge_agg_id(self, pod, edge, agg, up=True):
        idx = pod * (self.n_edge_per_pod * self.n_agg_per_pod) + edge * self.n_agg_per_pod + agg
        base = self.edge_agg_up_base if up else self.edge_agg_down_base
        return base + idx

    def _agg_core_id(self, pod, agg, core_offset, up=True):
        idx = pod * (self.n_agg_per_pod * (self.k // 2)) + agg * (self.k // 2) + core_offset
        base = self.agg_core_up_base if up else self.agg_core_down_base
        return base + idx

    def _precompute_paths(self):
        """Precompute path links for all host pairs as arrays of link IDs."""
        n = self.n_hosts
        # Max path length is 6 links (cross-pod). Use -1 as padding.
        self.path_links = np.full((n, n, 6), -1, dtype=int)
        self.path_lengths = np.zeros((n, n), dtype=int)

        for i in range(n):
            for j in range(n):
                if i == j:
                    continue
                links = self._get_path_links(i, j)
                self.path_lengths[i, j] = len(links)
                for k, lid in enumerate(links):
                    self.path_links[i, j, k] = lid

    def _get_path_links(self, src: int, dst: int) -> list:
        """Get numeric link IDs on path from src to dst."""
        src_pod = self.host_pod[src]
        src_edge = self.host_edge[src]
        dst_pod = self.host_pod[dst]
        dst_edge = self.host_edge[dst]

        links = []
        if src_pod == dst_pod and src_edge == dst_edge:
            links.append(self.host_up_base + src)
            links.append(self.host_down_base + dst)
        elif src_pod == dst_pod:
            agg = 0
            links.append(self.host_up_base + src)
            links.append(self._edge_agg_id(src_pod, src_edge, agg, up=True))
            links.append(self._edge_agg_id(src_pod, dst_edge, agg, up=False))
            links.append(self.host_down_base + dst)
        else:
            src_agg, dst_agg, core = 0, 0, 0
            links.append(self.host_up_base + src)
            links.append(self._edge_agg_id(src_pod, src_edge, src_agg, up=True))
            links.append(self._agg_core_id(src_pod, src_agg, core, up=True))
            links.append(self._agg_core_id(dst_pod, dst_agg, core, up=False))
            links.append(self._edge_agg_id(dst_pod, dst_edge, dst_agg, up=False))
            links.append(self.host_down_base + dst)
        return links

    def compute_bandwidth_matrix(self, flows: List[Tuple[int, int]]) -> np.ndarray:
        """
        Compute N×N available bandwidth matrix given background flows.
        """
        n = self.n_hosts

        # Count flows per link
        link_flow_count = np.zeros(self.n_links, dtype=int)
        for src, dst in flows:
            path_len = self.path_lengths[src, dst]
            for k in range(path_len):
                link_flow_count[self.path_links[src, dst, k]] += 1

        # For each host pair, available bw = min over path links of
        # capacity / (n_existing_flows + 1)
        bw_matrix = np.zeros((n, n))
        for i in range(n):
            for j in range(n):
                if i == j:
                    continue
                path_len = self.path_lengths[i, j]
                min_bw = float('inf')
                for k in range(path_len):
                    lid = self.path_links[i, j, k]
                    share = self.link_capacity[lid] / (link_flow_count[lid] + 1)
                    if share < min_bw:
                        min_bw = share
                bw_matrix[i, j] = min_bw

        return bw_matrix

    def generate_random_flows(self, num_flows: int, rng=None) -> List[Tuple[int, int]]:
        """Generate random src/dst flow pairs."""
        if rng is None:
            rng = np.random.default_rng()
        n = self.n_hosts
        flows = []
        for _ in range(num_flows):
            src = rng.integers(0, n)
            dst = rng.integers(0, n - 1)
            if dst >= src:
                dst += 1
            flows.append((int(src), int(dst)))
        return flows

    def generate_dataset(self, num_samples: int, flows_range: Tuple[int, int] = (10, 50),
                         seed: int = 42) -> list:
        """Generate dataset of synthetic bandwidth matrices."""
        rng = np.random.default_rng(seed)
        dataset = []
        for i in range(num_samples):
            num_flows = rng.integers(flows_range[0], flows_range[1] + 1)
            flows = self.generate_random_flows(int(num_flows), rng=rng)
            matrix = self.compute_bandwidth_matrix(flows)
            dataset.append({
                'flows': flows,
                'matrix': matrix,
                'num_flows': int(num_flows)
            })
            if (i + 1) % 500 == 0:
                print(f"  Generated {i + 1}/{num_samples} snapshots")
        return dataset


if __name__ == '__main__':
    sim = FatTreeSimulator(k=4, bw_host_edge=100, oversubscription=4)
    print(f"Hosts: {sim.n_hosts}, Links: {sim.n_links}")

    # No flows baseline
    m0 = sim.compute_bandwidth_matrix([])
    nz = m0[m0 > 0]
    print(f"\nNo flows: mean={np.mean(nz):.1f}, min={np.min(nz):.1f}, max={np.max(nz):.1f}")

    # 30 flows
    flows = sim.generate_random_flows(30, rng=np.random.default_rng(0))
    m30 = sim.compute_bandwidth_matrix(flows)
    nz = m30[m30 > 0]
    print(f"30 flows: mean={np.mean(nz):.1f}, std={np.std(nz):.1f}, "
          f"min={np.min(nz):.1f}, max={np.max(nz):.1f}")

    # Speed test
    import time
    t0 = time.time()
    dataset = sim.generate_dataset(500, flows_range=(10, 50))
    dt = time.time() - t0
    print(f"\n500 snapshots in {dt:.1f}s ({dt/500*1000:.1f} ms/snapshot)")
