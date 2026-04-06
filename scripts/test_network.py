#!/usr/bin/env python3
"""Quick test: create the oversubscribed fat-tree, check connectivity and bandwidth."""
import sys
sys.path.insert(0, '/home/malikh/ANRG/bandwidth-measurement/src')

from topology.fat_tree import create_network, enable_stp
from mininet.log import setLogLevel
import time

setLogLevel('info')

print("=" * 60)
print("Testing oversubscribed fat-tree (4:1)")
print("=" * 60)

# Create network with 4:1 oversubscription
net = create_network(k=4, bw=100, oversubscription=4)
net.start()
enable_stp(net)

print("\n[1] Connectivity test (pingAll)...")
net.pingAll()

print("\n[2] Bandwidth tests...")
h1, h2, h5 = net.get('h1'), net.get('h2'), net.get('h5')

# Start iperf server on h2 and h5
h2.cmd('iperf -s -p 5001 &')
h5.cmd('iperf -s -p 5001 &')
time.sleep(1)

# Intra-edge test: h1 -> h2 (same edge switch, should be ~100 Mbps)
print("\n  Intra-edge (h1 -> h2, same edge switch):")
result = h1.cmd(f'iperf -c {h2.IP()} -p 5001 -t 5')
print(f"  {result.strip()}")

# Cross-pod test: h1 -> h5 (different pods, bottleneck at 25 Mbps edge-agg link)
print("\n  Cross-pod (h1 -> h5, different pods):")
result = h1.cmd(f'iperf -c {h5.IP()} -p 5001 -t 5')
print(f"  {result.strip()}")

print("\n[3] Cleanup...")
net.stop()
print("\nDone! Network is working.")
