#!/bin/bash
# Script to run Mininet experiments in Docker

set -e

echo "Building Mininet Docker image..."
docker-compose build

echo "Starting Mininet container..."
docker-compose run --rm mininet bash -c "
    echo '=== Running Mininet Experiment ==='
    python3 src/evaluation/run_experiment.py --mode mininet -k 4 --fractions 0.1 0.2 0.3
"

echo "Results saved to results/"
