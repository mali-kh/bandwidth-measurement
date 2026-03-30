# Sparse Bandwidth Estimation for Network-Aware DAG Scheduling

CSCI 656 Project - Mohammadali Khodabandehlou

## Overview

This project implements a Multi-Dimensional Sparsity Framework for estimating network bandwidth with reduced measurement overhead. Instead of measuring all O(N²) host pairs, we sample a small fraction and use matrix completion to reconstruct the full bandwidth matrix.

## Project Structure

```
cs656-project/
├── src/
│   ├── topology/          # Mininet fat-tree topology
│   ├── traffic/           # Background traffic generation
│   ├── measurement/       # Active bandwidth probing
│   ├── matrix_completion/ # SVD/NMF completion algorithms
│   └── evaluation/        # Experiment runners and plotting
├── data/                  # Measurement data
├── results/               # Experiment results and plots
├── proposal.md            # Project proposal
├── plan.md                # Implementation plan
└── requirements.txt       # Python dependencies
```

## Installation

```bash
# Install Python dependencies
pip install -r requirements.txt

# For Mininet experiments, install Mininet separately
# See: http://mininet.org/download/
```

## Usage

### Simulation Mode (no Mininet required)

Quick test with synthetic data:

```bash
cd src/evaluation
python run_experiment.py --mode simulation -n 16 --fractions 0.1 0.2 0.3 --trials 5
```

### Mininet Mode (requires Mininet + root)

```bash
sudo python src/evaluation/run_experiment.py --mode mininet -k 4 --fractions 0.1 0.2 0.3
```

### Generate Plots

```bash
python src/evaluation/plot_results.py results/simulation_results.json
```

## Components

### Fat-Tree Topology (`src/topology/fat_tree.py`)
- Configurable k-ary fat-tree topology for Mininet
- Default: k=4 (16 hosts, 20 switches)

### Traffic Generator (`src/traffic/traffic_generator.py`)
- Background UDP traffic using iperf
- NetEm integration for delay/loss emulation

### Bandwidth Probe (`src/measurement/bandwidth_probe.py`)
- Active bandwidth measurement using iperf
- Full matrix and sparse sampling modes

### Matrix Completion (`src/matrix_completion/completion.py`)
- SVD-based iterative completion (soft-impute)
- NMF-based completion
- Alternating Least Squares (ALS)

## Evaluation Metrics

- **RMSE**: Root Mean Square Error
- **MAE**: Mean Absolute Error
- **MAPE**: Mean Absolute Percentage Error
- **Overhead Reduction**: Percentage reduction in measurements vs full mesh
