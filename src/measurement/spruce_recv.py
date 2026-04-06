#!/usr/bin/env python3
"""Spruce receiver — run on destination host."""
import socket, struct, time, json, sys

HEADER_FMT = '!IIBd'
HEADER_SIZE = struct.calcsize(HEADER_FMT)

port = int(sys.argv[1]) if len(sys.argv) > 1 else 7777
max_packets = int(sys.argv[2]) if len(sys.argv) > 2 else 500
timeout = float(sys.argv[3]) if len(sys.argv) > 3 else 15.0

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
sock.bind(('0.0.0.0', port))
sock.settimeout(timeout)

records = []
try:
    while len(records) < max_packets:
        try:
            data, addr = sock.recvfrom(65535)
            recv_ts = time.time()
            if len(data) >= HEADER_SIZE:
                seq, pair_idx, probe_idx, send_ts = struct.unpack_from(HEADER_FMT, data)
                records.append([pair_idx, probe_idx, send_ts, recv_ts])
        except socket.timeout:
            break
except Exception:
    pass
finally:
    sock.close()

print(json.dumps(records))
