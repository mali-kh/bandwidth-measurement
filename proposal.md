# Sparse Bandwidth Estimation for Network-Aware DAG Scheduling

**Course:** CSCI 656
**Date:** Feb. 9, 2026
**Student:** Mohammadali Khodabandehlou
**Instructor:** Prof. Ramesh Govindan

---

## 1. Abstract

This project addresses the scalability challenge of network-aware task scheduling in distributed systems. Accurate scheduling requires real-time knowledge of available bandwidth between nodes, but traditional active measurement techniques scale poorly, with monitoring traffic itself congesting the network due to O(N²) complexity. I propose a Multi-Dimensional Sparsity Framework that exploits application, spatial, topological, and temporal patterns to estimate the full network state using minimal active probes. The system will be implemented and evaluated in a Mininet environment [1] to demonstrate significant overhead reduction while maintaining scheduling accuracy.

## 2. Problem Statement

In Data Center Networks and Edge Cluster Networks, task scheduling decisions for Directed Acyclic Graphs (DAGs) are highly dependent on the available bandwidth between nodes to minimize data transfer time. To make optimal decisions, the scheduler needs an up-to-date N × N bandwidth matrix. Active measurement tools (e.g., pathload, packet trains) [2] are accurate but intrusive. In a cluster of size N, a full mesh scan requires N(N−1) measurements. As N grows, the monitoring overhead grows quadratically (O(N²)), consuming the very bandwidth it seeks to measure. This quadratic scaling means the measurement process itself can congest the network it seeks to monitor.

The objective of this project is to explore whether we can estimate "good enough" network bandwidth information with high accuracy and low overhead, without requiring full-mesh active probing. In addition to sparse active probing, the project will investigate whether lightweight kernel-level signals (e.g., queue occupancy, packet drops, retransmissions), potentially collected via eBPF [6], can provide a stable, minimally invasive metric that helps select the best link (or best node placement) among a small set of candidates.

## 3. Proposed Methods

Instead of brute-force scanning, this project develops a bandwidth inference framework that exploits sparsity across multiple dimensions, with the goal of obtaining decision-quality network state while sharply reducing measurement overhead. The key idea is to avoid treating the network as a fully unknown N × N matrix that must be actively measured end-to-end, and instead concentrate measurement and inference on the small fraction of links that are relevant to imminent scheduling decisions, while using statistical and systems signals to infer the rest.

### 3.1 Multi-Dimensional Sparsity

#### 3.1.1 Application Sparsity (Task-Aware Sensing)

The framework adopts a task-centric view of measurement. In a data center, multiple DAGs may execute concurrently, each with tasks at various stages of completion. For each pending task across these active DAGs, deployment constraints and resource availability typically restrict feasible placements to a limited subset of nodes, implying that only a small subgraph of candidate source–destination links can affect the next scheduling decision. Rather than continuously monitoring the full cluster, the scheduler maintains and probes only this working set of candidate links for the immediate decision window, and treats unrelated links as out of scope until they become relevant. This focuses the measurement budget on the part of the network that directly impacts makespan and placement quality.

#### 3.1.2 Spatial Sparsity (Matrix Completion)

To generalize beyond the measured working set, the framework leverages the empirical structure of data-center and clustered network performance. Bandwidth matrices often exhibit correlations induced by topology and shared bottlenecks (e.g., nodes within the same rack or switch group), which can be captured by low-rank structure. We therefore sample a small fraction of links and apply matrix completion via factorization methods (e.g., SVD or NMF) [3, 4] to reconstruct missing entries, effectively interpolating unmeasured bandwidth values from observed patterns. This enables a global estimate that scales with sparse measurements rather than full mesh probing.

### 3.2 Non-Intrusive Inference (eBPF-Based Passive Signals)

In addition to active probing, the framework explores whether lightweight kernel-level networking signals can provide a low-overhead proxy for path quality that reduces the need for intrusive measurements. Since Mininet runs hosts as network namespaces on a standard Linux kernel, eBPF programs can be attached to monitor congestion-related signals such as queue buildup, packet drops, retransmissions, and RTT inflation over short windows. While these signals do not directly output available bandwidth, they can serve as a stable ranking cue for choosing the best path or node placement among a small set of candidates.

Importantly, these passive signals reflect end-to-end path quality rather than individual link quality. To infer per-link conditions from path-level observations, the framework will correlate measurements across multiple paths sharing common links: if several paths traversing a particular link exhibit degraded scores while paths avoiding that link remain healthy, the link can be identified as a likely bottleneck. This tomographic approach, combined with knowledge of the network topology, enables approximate disaggregation of path-level signals into link-level estimates.

The scheduler aggregates these signals into a path-quality score and uses it as the default decision signal, triggering active probes (e.g., packet-train or pathload-style measurements) [2] only when passive scores are ambiguous, unstable, or indicate a regime change. This hybrid approach aims to keep most decisions near-passive while using active probing selectively for calibration and disambiguation.

## 4. Implementation Plan

The project will be implemented in Mininet [1] to provide a reproducible environment with controllable ground truth. We will emulate a standard data center topology, such as a fat-tree (Clos) or leaf-spine architecture, with uniform link capacities representative of typical deployments. To model time-varying available bandwidth and create realistic asymmetries, a background traffic generator will inject synthetic cross-traffic flows using NetEm [5] that induce congestion and fluctuations on selected links, producing shifting bottlenecks and variable delays over time. This approach keeps the topology realistic while achieving bandwidth and latency variability through traffic dynamics rather than artificial link configuration.

On top of this emulated mesh, we will deploy lightweight measurement agents on hosts that can execute just-in-time active probes (e.g., packet-train/pathload-style measurements) [2] when requested, and optionally collect passive kernel-level congestion signals via eBPF [6] (e.g., queue buildup, drops, retransmissions, RTT inflation) over short windows.

A centralized controller will ingest DAG workloads, maintain the current candidate working set of links implied by the next scheduling decisions, and run the inference pipeline that combines sparse active measurements, matrix-completion-based reconstruction [3], and passive signal scoring to estimate decision-relevant link quality.

Finally, the scheduler will map tasks to nodes using these estimates and execute the workflows in Mininet, while logging probe overhead, inferred matrices/scores, and scheduling outcomes for evaluation.

## 5. Related Work

[TODO: Add related work section discussing prior approaches to solving similar problems, such as network tomography techniques, bandwidth estimation methods, and sparse sensing in networked systems.]

## 6. References

1. B. Lantz, B. Heller, and N. McKeown, "A Network in a Laptop: Rapid Prototyping for Software-Defined Networks," in *Proc. HotNets-IX*, 2010.
2. M. Jain and C. Dovrolis, "Pathload: A Measurement Tool for End-to-End Available Bandwidth," in *Proc. Passive and Active Measurement (PAM)*, 2002.
3. E. J. Candès and B. Recht, "Exact Matrix Completion via Convex Optimization," *Foundations of Computational Mathematics*, vol. 9, pp. 717–772, 2009.
4. D. D. Lee and H. S. Seung, "Learning the Parts of Objects by Non-Negative Matrix Factorization," *Nature*, vol. 401, no. 6755, pp. 788–791, 1999.
5. S. Hemminger, *Network Emulation with NetEm*, Linux Foundation / iproute2 documentation (manual page tc-netem(8)).
6. B. Gregg, *BPF Performance Tools: Linux System and Application Observability*, Addison-Wesley Professional, 2019.

