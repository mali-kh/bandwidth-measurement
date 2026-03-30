# Implementation Plan: Sparse Bandwidth Estimation for Network-Aware DAG Scheduling

## Overview

The project is split into two phases:
- **Checkin (5 days):** Sparse active probing + matrix completion
- **Final (1 month):** Passive inference + scheduler + full evaluation

---

## Phase 1: Checkin - Sparse Active Probing + Matrix Completion

### Goal
Demonstrate that sparse active measurements combined with matrix completion can accurately estimate the full N×N bandwidth matrix with significantly reduced overhead.

### Components
1. Mininet fat-tree topology + NetEm traffic generation
2. Active bandwidth probing (iperf/packet-train)
3. Matrix completion (SVD/NMF) for spatial sparsity
4. Evaluation: sparse sampling accuracy vs full-mesh overhead

### Deliverable
System that estimates full bandwidth matrix from ~10-20% active probes, with accuracy and overhead measurements.

### Day-by-Day Schedule

#### Day 1 - Mininet Topology Setup
- [ ] Install/configure Mininet
- [ ] Implement fat-tree topology (k=4: 16 hosts, 20 switches)
- [ ] Verify connectivity between all host pairs
- [ ] Basic sanity tests (ping, iperf between hosts)

#### Day 2 - Traffic Generation + Ground Truth
- [ ] Set up NetEm on links for delay/bandwidth variation
- [ ] Create background traffic generator (iperf UDP flows)
- [ ] Build script to measure full N×N bandwidth matrix (ground truth)
- [ ] Store measurements with timestamps

#### Day 3 - Sparse Sampling + Matrix Completion
- [ ] Implement sparse sampling strategy (random 10-20% of links)
- [ ] Implement matrix completion using SVD
- [ ] (Optional) Try NMF as alternative
- [ ] Test reconstruction on static network state

#### Day 4 - Integration + Experiments
- [ ] Run experiments at different sparsity levels (5%, 10%, 20%, 30%)
- [ ] Measure reconstruction error (RMSE, MAE) vs ground truth
- [ ] Measure probe overhead (bytes/time) at each sparsity level
- [ ] Test under different congestion scenarios

#### Day 5 - Results + Checkin Report
- [ ] Generate plots: accuracy vs sparsity, overhead vs sparsity
- [ ] Document setup, methodology, results
- [ ] Note limitations and plan for final phase

---

## Phase 2: Final - Passive Inference + Scheduler + Full Evaluation

### Goal
Complete the hybrid system with eBPF-based passive signals, task-aware scheduling, and comprehensive evaluation demonstrating overhead reduction while maintaining scheduling accuracy.

### Components
1. eBPF-based passive signal collection
2. Path-to-link tomography
3. Application sparsity: task-aware measurement
4. Centralized scheduler integrating active + passive signals
5. Full comparative evaluation
6. Related work section + final report

### Deliverable
Complete hybrid system with evaluation showing overhead reduction while maintaining scheduling accuracy.

### Weekly Schedule

#### Week 1 - eBPF Passive Signal Collection
- [ ] Set up eBPF development environment
- [ ] Implement eBPF programs to collect:
  - RTT measurements
  - Retransmission counts
  - Packet drops
  - Queue occupancy (if available)
- [ ] Aggregate signals into path-quality scores
- [ ] Validate eBPF data collection in Mininet

#### Week 2 - Path-to-Link Tomography + Integration
- [ ] Implement tomographic inference (correlate path signals to identify link bottlenecks)
- [ ] Integrate passive signals with active probing system
- [ ] Implement hybrid decision logic:
  - Use passive scores by default
  - Trigger active probes when passive scores are ambiguous
- [ ] Test hybrid system accuracy

#### Week 3 - Application Sparsity + Scheduler
- [ ] Create DAG workload generator (synthetic task graphs)
- [ ] Implement task-aware measurement:
  - Track candidate nodes for each pending task
  - Only probe relevant source-destination links
- [ ] Build centralized controller:
  - Ingest DAG workloads
  - Maintain working set of candidate links
  - Run inference pipeline
  - Make scheduling decisions
- [ ] Execute DAG workflows in Mininet

#### Week 4 - Full Evaluation + Final Report
- [ ] Run comprehensive experiments comparing:
  - Full-mesh active probing (baseline)
  - Sparse active + matrix completion (Phase 1)
  - Passive-only (eBPF signals)
  - Hybrid (passive + selective active)
  - Task-aware (application sparsity)
- [ ] Metrics to measure:
  - Probe overhead (bytes, number of probes)
  - Estimation accuracy (RMSE vs ground truth)
  - Scheduling quality (makespan, task completion time)
- [ ] Test under varying:
  - Network sizes
  - Congestion levels
  - DAG complexity
- [ ] Write related work section
- [ ] Complete final report with all results and analysis

---

## Directory Structure (Proposed)

```
cs656-project/
├── proposal.md
├── plan.md
├── src/
│   ├── topology/          # Mininet topology scripts
│   ├── traffic/           # Traffic generation
│   ├── measurement/       # Active probing
│   ├── matrix_completion/ # SVD/NMF implementation
│   ├── ebpf/              # eBPF programs (Phase 2)
│   ├── scheduler/         # Controller + scheduler (Phase 2)
│   └── evaluation/        # Experiment scripts + plotting
├── data/                  # Measurement data
├── results/               # Plots and results
└── reports/
    ├── checkin/
    └── final/
```

---

## Key Metrics

### Overhead Metrics
- Number of active probes required
- Bytes transmitted for measurement
- Time to obtain network state estimate

### Accuracy Metrics
- RMSE between estimated and true bandwidth matrix
- MAE (Mean Absolute Error)
- Relative error at different percentiles

### Scheduling Metrics (Phase 2)
- DAG makespan (total completion time)
- Task placement quality
- Scheduling decision latency
