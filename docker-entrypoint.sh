#!/bin/bash

# Start Open vSwitch
service openvswitch-switch start

# Wait for OVS to be ready
sleep 2

# Execute the command passed to docker run
exec "$@"
