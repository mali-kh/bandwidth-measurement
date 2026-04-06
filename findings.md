# Research Findings

## Finding 1: Optimal Rank Corresponds to Traffic Pattern Complexity

### Observation

The optimal rank parameter for matrix completion directly corresponds to the number of distinct bandwidth tiers created by the traffic pattern:

- **Independent flows** (8 non-competing TCP flows): Creates a bimodal bandwidth distribution — paths are either congested (~0-5 Mbps) or free (~90+ Mbps). **Rank 2** achieves the best results (correlation 0.964 at 70% sampling).

- **Competing flows** (12 TCP flows sharing edge uplinks and core paths): Creates a multi-tier distribution — paths experience different levels of contention (~0-5, ~20-30, ~50, ~90+ Mbps). **Rank 8** achieves the best results (correlation 0.869 at 70% sampling).

### Results

**Independent flows — ALS rank=2 (offline, 5 trials avg):**

| Sampling | RMSE  | MAE   | Correlation | Median Error |
|----------|-------|-------|-------------|--------------|
| 10%      | 56.84 | 41.26 | 0.266       | 31.76        |
| 20%      | 47.21 | 32.00 | 0.449       | 16.82        |
| 30%      | 61.41 | 30.59 | 0.568       | 4.59         |
| 40%      | 62.79 | 19.53 | 0.573       | 2.83         |
| 50%      | 74.69 | 20.23 | 0.693       | 2.39         |
| 60%      | 72.47 | 18.53 | 0.739       | 3.24         |
| 70%      | 11.54 | 4.95  | 0.964       | 2.14         |

**Competing flows — ALS rank=8 (offline, 5 trials avg):**

| Sampling | RMSE  | MAE   | Correlation | Median Error |
|----------|-------|-------|-------------|--------------|
| 10%      | 40.06 | 32.69 | 0.474       | 29.64        |
| 20%      | 35.35 | 29.29 | 0.604       | 28.53        |
| 30%      | 33.11 | 27.90 | 0.671       | 28.80        |
| 40%      | 32.33 | 27.03 | 0.697       | 26.76        |
| 50%      | 28.98 | 18.08 | 0.798       | 6.58         |
| 60%      | 27.07 | 17.43 | 0.823       | 9.57         |
| 70%      | 23.34 | 14.24 | 0.869       | 5.90         |

**DCTCP Frozen Snapshots — Best results per sampling rate (averaged over 5 snapshots):**

| Sampling | Rank | Method | RMSE | MAE | Correlation |
|----------|------|--------|------|-----|-------------|
| 10% | 8 | SVD | 36.29 | 29.49 | 0.568 |
| 20% | 8 | SVD | 31.54 | 25.97 | 0.707 |
| 30% | 8 | SVD | 29.16 | 24.32 | 0.778 |
| 40% | 8 | ALS | 28.67 | 17.36 | 0.811 |
| 50% | 8 | ALS | 25.23 | 14.98 | 0.847 |
| 60% | 8 | ALS | 25.28 | 15.38 | 0.844 |
| 70% | 8 | ALS | 23.94 | 14.19 | 0.854 |

This scenario uses 30 concurrent TCP flows drawn randomly between hosts, creating multi-level contention and a realistic bandwidth distribution. The frozen snapshot approach ensures measurement consistency.

### Implication

The rank parameter is not a fixed hyperparameter — it should be chosen based on the complexity of the underlying traffic. In practice, this could be done by:
1. Trying multiple ranks and selecting via cross-validation error on held-out entries
2. Examining the singular value decay of the observed entries
3. Estimating from topology knowledge (number of distinct path classes ~ rank)

---

## Related Work

### Low-Rank Structure of Network Traffic Matrices

**Lakhina et al. (2004)** — "Structural Analysis of Network Traffic Flows," ACM SIGMETRICS. First systematic PCA analysis of origin-destination flow matrices from two backbone networks (Abilene, Sprint-Europe). Found that traffic matrices have an intrinsic dimension of 5-10 eigenflows, classified into deterministic (diurnal), spike, and noise components. Establishes the foundational result that network traffic matrices are inherently low-rank.

**Tune & Roughan (2013)** — "Internet Traffic Matrices: A Primer," ACM SIGCOMM eBook. Comprehensive survey establishing that traffic matrices have low effective rank due to gravity-model behavior: traffic between two points is roughly proportional to the product of their total traffic volumes. This gravity-model structure produces a rank-1 dominant component, with deviations adding a few more dimensions.

### Matrix Completion for Network Measurement

**Zhang et al. (2009)** — "Spatio-Temporal Compressive Sensing and Internet Traffic Matrices," ACM SIGCOMM. Proposed Sparsity Regularized Matrix Factorization (SRMF), leveraging low-rank and spatio-temporal structure of real traffic matrices. Demonstrated that up to 98% of traffic matrix entries can be missing and still be recovered accurately. Validated on real Abilene and GEANT data.

**INT-MC (2025)** — "INT-MC: Low-Overhead In-Band Network-Wide Telemetry Based on Matrix Completion," ACM SIGMETRICS/POMACS. Most recent work: models link metadata as a matrix, uses matrix completion to selectively measure certain links and infer the rest. Achieves only 16% of the measurement overhead of full telemetry while maintaining nearly identical accuracy.

**Wang et al. (2015)** — "Sequential and Adaptive Sampling for Matrix Completion in Network Monitoring Systems," IEEE INFOCOM. Proposes adaptive sampling that adjusts the number of measurements per period because the rank of the measurement matrix is not known a priori and may vary over time. Rather than fixing the sampling ratio, the scheme adaptively adds more samples when needed.

**Low-Rank Traffic Matrix Completion with Marginal Information (2022)** — Journal of Computational and Applied Mathematics. Incorporates marginal information (row/column sums from SNMP counters) as constraints alongside low-rank matrix completion. This cheap auxiliary data significantly improves completion accuracy. Tested on Abilene and GEANT datasets.

### Rank Selection and Network Distance Prediction

**Liao et al. (2013)** — "DMFSGD: A Decentralized Matrix Factorization Algorithm for Network Distance Prediction," IEEE/ACM Transactions on Networking. Tested rank values 3, 10, and 100. Adopted rank=10 as default. Found performance peaked at rank <= 10 for sparse datasets, with larger ranks causing overfitting. Key finding: optimal rank depends on sparsity of measurements, not just inherent matrix structure.

**Mao & Saul (2004)** — "Modeling Distances in Large-Scale Networks by Matrix Factorization," ACM IMC. Applied SVD and NMF to network distance matrices. Demonstrated that network distance matrices are inherently low-rank because of correlations from shared routing paths and topology.

**Dabek et al. (2004)** — "Vivaldi: A Decentralized Network Coordinate System," ACM SIGCOMM. Found that a 2-5 dimensional coordinate embedding captures Internet latency structure with 11% median relative error. Implies the Internet latency space has effective dimension of roughly 2-5.

**Zhu & Liu et al. (2016)** — "Network Latency Estimation for Personal Devices: A Matrix Completion Approach," IEEE. Uses Schatten-p norm minimization for latency matrix completion. Highlights that rank is not static — it changes with network conditions. Schatten-p methods are more robust to rank mis-specification than fixed-rank SVD.

### NMF for Network Tomography

**Network Tomography by NNMF (2010)** — IEEE. Applied NMF to network tomography, inferring internal network characteristics from end-to-end measurements. NMF naturally accommodates non-negativity of network metrics and eliminates the need for a known routing matrix.

**Structured NMF for Traffic Flow Estimation (2021)** — Computer Networks/Elsevier. Imposes spatial and temporal constraints on NMF to capture traffic flow features in large cloud networks. Exploits spatial correlation (nodes in the same topology group have correlated traffic) and temporal continuity.

**Chen et al. (2011)** — "Phoenix: A Weight-Based Network Coordinate System Using Matrix Factorization," IEEE TNSM. Uses NMF for network coordinate computation. Introduces a weight mechanism to reduce error propagation, well-suited for network bandwidth estimation due to non-negativity constraint.

### Theoretical Foundations

**Candes & Recht (2009)** — "Exact Matrix Completion via Convex Optimization," Foundations of Computational Mathematics. The foundational theoretical result: an n x n matrix of rank r can be exactly recovered from O(n * r * log(n)) randomly sampled entries via nuclear norm minimization, provided the matrix satisfies an incoherence condition. For n=16, r=5: ~222 samples needed out of 240 total. For n=100, r=5: ~2300 out of 9900 (~23%). The required sampling ratio decreases as network size grows.
