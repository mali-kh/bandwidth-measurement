#!/usr/bin/env python3
"""Spruce sender — run on source host."""
import socket, struct, time, sys

HEADER_FMT = '!IIBd'
HEADER_SIZE = struct.calcsize(HEADER_FMT)

dst_ip = sys.argv[1]
port = int(sys.argv[2]) if len(sys.argv) > 2 else 7777
probe_size = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
capacity_mbps = float(sys.argv[4]) if len(sys.argv) > 4 else 100.0
num_pairs = int(sys.argv[5]) if len(sys.argv) > 5 else 200

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
gin = (probe_size * 8) / (capacity_mbps * 1e6)
payload_pad = b'\x00' * max(0, probe_size - HEADER_SIZE)

time.sleep(0.5)  # Let receiver start

for pair_idx in range(num_pairs):
    for probe_idx in range(2):
        send_ts = time.time()
        header = struct.pack(HEADER_FMT, pair_idx * 2 + probe_idx,
                             pair_idx, probe_idx, send_ts)
        packet = header + payload_pad
        sock.sendto(packet, (dst_ip, port))
        if probe_idx == 0:
            target = send_ts + gin
            while time.time() < target:
                pass
    time.sleep(0.002)

sock.close()
