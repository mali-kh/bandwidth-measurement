# Linux Server Setup Guide

## Current Project Status

### What's Done (Checkin Phase 1)
- [x] Fat-tree topology implementation (`src/topology/fat_tree.py`)
- [x] Traffic generator with iperf + NetEm (`src/traffic/traffic_generator.py`)
- [x] Active bandwidth probing (`src/measurement/bandwidth_probe.py`)
- [x] Matrix completion - SVD, NMF, ALS (`src/matrix_completion/completion.py`)
- [x] Experiment runner - simulation mode working (`src/evaluation/run_experiment.py`)
- [x] Plotting utilities (`src/evaluation/plot_results.py`)
- [x] Simulation test completed (results in `results/simulation_results.json`)

### What's Left for Checkin
- [ ] Run experiments in Mininet (on Linux)
- [ ] Tune matrix completion parameters (current RMSE is high)
- [ ] Generate final plots with Mininet data
- [ ] Write checkin report

### What's Left for Final
- [ ] eBPF passive signal collection
- [ ] Path-to-link tomography
- [ ] DAG scheduler with application sparsity
- [ ] Full comparative evaluation
- [ ] Related work section
- [ ] Final report

---

## Quick Start on Linux Server

### 1. Clone the Repository

```bash
git clone git@github.com:mali-kh/bandwidth-measurement.git
cd bandwidth-measurement
```

### 2. Install Dependencies

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install -y mininet openvswitch-switch python3-pip iperf iperf3

# Install Python packages
pip3 install -r requirements.txt
```

### 3. Test Mininet Works

```bash
sudo mn --test pingall
```

### 4. Run Simulation Experiment (no root needed)

```bash
python3 src/evaluation/run_experiment.py --mode simulation -n 16 --fractions 0.1 0.2 0.3 --trials 5
```

### 5. Run Mininet Experiment (requires root)

```bash
sudo python3 src/evaluation/run_experiment.py --mode mininet -k 4 --fractions 0.1 0.2 0.3
```

### 6. Generate Plots

```bash
python3 src/evaluation/plot_results.py results/experiment_results.json
# or for simulation results:
python3 src/evaluation/plot_results.py results/simulation_results.json
```

---

## Project Structure

```
bandwidth-measurement/
├── src/
│   ├── topology/
│   │   └── fat_tree.py          # Mininet fat-tree topology (k=4 → 16 hosts)
│   ├── traffic/
│   │   └── traffic_generator.py # Background traffic + NetEm delays
│   ├── measurement/
│   │   └── bandwidth_probe.py   # iperf-based bandwidth measurement
│   ├── matrix_completion/
│   │   └── completion.py        # SVD/NMF/ALS matrix completion
│   └── evaluation/
│       ├── run_experiment.py    # Main experiment runner
│       └── plot_results.py      # Visualization
├── results/                     # Experiment outputs
├── data/                        # Measurement data
├── proposal.md                  # Project proposal
├── plan.md                      # Implementation plan with checklist
├── requirements.txt             # Python dependencies
└── README.md                    # Project overview
```

---

## Key Commands Reference

### Topology Only (Interactive)
```bash
sudo python3 src/topology/fat_tree.py -k 4 --cli
# This opens Mininet CLI where you can run: pingall, iperf h1 h2, etc.
```

### Full Experiment with Custom Parameters
```bash
sudo python3 src/evaluation/run_experiment.py \
    --mode mininet \
    -k 4 \
    --bw 100 \
    --fractions 0.05 0.1 0.15 0.2 0.25 0.3 \
    --output results
```

### Simulation with More Hosts
```bash
python3 src/evaluation/run_experiment.py \
    --mode simulation \
    -n 32 \
    --fractions 0.1 0.2 0.3 \
    --trials 10
```

---

## Known Issues & TODOs

### High Reconstruction Error
The current simulation shows ~90% MAPE. This needs tuning:
- Increase rank parameter in `MatrixCompletion` (try rank=8 or higher)
- The synthetic matrix may need stronger low-rank structure
- Try running with real Mininet data - real networks often have better structure

### To Tune Matrix Completion
Edit `src/evaluation/run_experiment.py` line ~115:
```python
completer = MatrixCompletion(rank=min(8, n_hosts // 2))  # Increase rank
```

Or edit `src/matrix_completion/completion.py` to adjust:
- `max_iter` (default 100)
- `tol` (default 1e-4)

---

## Expected Outputs

After running Mininet experiments, you should have:

```
results/
├── experiment_results.json    # Main results with metrics
├── ground_truth.json          # Full N×N bandwidth matrix
├── sparse_10.json             # 10% sampled matrix
├── sparse_20.json             # 20% sampled matrix
├── sparse_30.json             # 30% sampled matrix
├── accuracy_vs_sparsity.png   # RMSE/MAE vs sparsity plot
└── overhead_reduction.png     # Overhead comparison plot
```

---

## Checkin Deliverables

For your checkin, you need:
1. **Working demo**: Run the Mininet experiment successfully
2. **Results**: accuracy_vs_sparsity plot showing RMSE at different sparsity levels
3. **Overhead numbers**: Show measurement reduction (e.g., "20% sampling = 80% overhead reduction")
4. **Brief report**: Document setup, methodology, results, limitations

Good luck!
