# Measurement Approach: Evolution and Design

## The Core Problem

We want to estimate the full N×N bandwidth matrix of a datacenter network by measuring only a fraction of host pairs. The key challenge: **how do we get a consistent ground truth to evaluate against?**

In a real network, bandwidth between hosts changes over time as traffic flows come and go. If we measure pair A at time 0 and pair B at time 60, they see different network conditions. Stacking these into one matrix pretends they're simultaneous — but they're not.

---

## Approach 1: Dynamic Traffic (Failed)

**What we did:** Started random background TCP flows that changed every 5 seconds (3 new flows per interval, each lasting 5-15 seconds). Measured all 240 pairs sequentially with iperf.

**Why it failed:** The congestion pattern shifted constantly during the ~14 minute measurement window. The ground truth matrix was inconsistent — early measurements saw different traffic than later ones. Sparse measurements taken after the ground truth saw yet another traffic state. Result: near-zero correlation between completed and ground truth matrices.

---

## Approach 2: Static Long-Running Flows (Partially Worked)

**What we did:** Started 8-12 fixed TCP flows that ran for 600 seconds (well past the measurement window). Measured all 240 pairs sequentially.

**Why it partially worked:** The traffic was stable throughout measurement, so the ground truth matrix was internally consistent. The sparse measurements (taken after ground truth) saw the same stable traffic.

**Problem 1 — Online vs Offline:** Even with static traffic, measuring sparse entries with new iperf runs gave different values than the ground truth (due to TCP dynamics, CPU scheduling, iperf warmup). Online completion had near-zero correlation. Offline completion (subsampling from the ground truth matrix) worked well.

**Problem 2 — Bimodal distribution:** The static TCP flows either fully saturated a link or didn't touch it, creating a binary bandwidth matrix (~0 Mbps or ~90 Mbps). This made the matrix essentially rank-2 (congested or free) with very little intermediate structure. While rank-2 ALS could reconstruct this, it's not representative of real datacenter traffic.

**Key finding:** The optimal rank for matrix completion corresponds to the number of distinct congestion tiers in the traffic pattern. Simple traffic (2 tiers) → rank 2. Complex traffic (4+ tiers) → rank 8.

---

## Approach 3: DCTCP Flow Distribution — Short Transfers (Failed)

**What we did:** Sampled 40 flow sizes from the DCTCP web search CDF (measured from Microsoft Bing's datacenter). Started each as an iperf transfer of that many bytes between random host pairs.

**Why it failed:** Most DCTCP flows are small (53% under 80KB, 97% under 10MB). They finished within seconds. By the time we started measuring the ground truth (~15 seconds in), most flows were already done. The resulting matrix was nearly uniform (~90 Mbps everywhere, std=13.5) — no congestion to reconstruct.

The deeper problem remained: even if flows were long enough, sequential measurement still produces a time-smeared matrix.

---

## Approach 4: Frozen Snapshots from Realistic Distributions (Current)

### Insight

We cannot avoid the fact that sequential iperf measurements take time. But we can create **stable network states that represent realistic traffic patterns** and measure them without time inconsistency.

### Method

1. **Sample a set of concurrent flows** from the DCTCP distribution — this determines which host pairs are communicating and how many flows share each link. The number of concurrent flows on a shared link determines the bandwidth each gets (via TCP fairness).

2. **Convert these to long-running static flows** — instead of transferring N bytes and finishing, each flow runs as a persistent TCP stream for the duration of the experiment. The flow placement (which src/dst pairs) comes from the DCTCP distribution; the duration is artificially stretched to maintain stable congestion.

3. **Measure the full ground truth** under this stable state — all 240 pairs measured with iperf, sequentially, without time inconsistency because the traffic pattern doesn't change.

4. **Run offline matrix completion** — subsample from the ground truth matrix and test whether SVD/NMF/ALS can recover the missing entries.

5. **Repeat for multiple snapshots** — each snapshot is a different random draw of concurrent flows from the DCTCP CDF. This gives us multiple bandwidth matrices with different congestion patterns, providing a more robust evaluation.

### Why This Works

- **Realistic flow placement:** The source-destination pairs and the number of flows per link are drawn from a real datacenter traffic distribution.
- **Consistent measurements:** Because flows are long-running, the network state is stable throughout the measurement window. No time-smearing.
- **Multiple congestion patterns:** Different random draws create different numbers of competing flows on each link, producing varied bandwidth tiers (not just bimodal).
- **Honest evaluation:** We acknowledge that we're evaluating matrix completion on consistent snapshots. The question we answer is: "given a stable network state, can we estimate the full bandwidth matrix from partial measurements?" This is the same question Zhang et al. (2009) and most network tomography papers answer.

### Generating Snapshots

For each snapshot:
1. Draw K flow source-destination pairs uniformly at random (K = number of concurrent flows, e.g., 20-40)
2. Each flow is a long-running TCP iperf between those hosts
3. Some links will have 0 competing flows (full bandwidth), some will have 1, 2, 3, or more (bandwidth shared via TCP fairness: ~100/N Mbps per flow on a shared 100 Mbps link)
4. This naturally creates a multi-tier bandwidth distribution

### Parameters

- **Number of concurrent flows per snapshot:** Controls congestion density. More flows = more contention = more bandwidth variation.
- **Number of snapshots:** More snapshots = more robust evaluation across different traffic patterns.
- **Flow placement distribution:** DCTCP web search (many small flows, some large) or data mining (very skewed, few huge flows) — different distributions create different congestion patterns.

---

## Summary of Approaches

| Approach | Traffic Type | Measurement | Ground Truth Consistent? | Result |
|----------|-------------|-------------|-------------------------|--------|
| 1. Dynamic | Random changing flows | Online iperf | No — traffic shifts during measurement | Failed |
| 2. Static fixed | 8-12 hardcoded long flows | Online + Offline | Yes (stable traffic) | Offline works, bimodal distribution |
| 3. DCTCP short | 40 CDF-sampled transfers | Online + Offline | No — flows finish before measurement | Failed |
| 4. Frozen snapshots | CDF-sampled long flows | Offline (subsample) | Yes (stable traffic) | Current approach |
