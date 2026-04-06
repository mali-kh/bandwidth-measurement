# Public Datacenter Traffic Datasets

## Tier 1: Traffic Data + Topology Information

### 1. Benson et al. — University of Wisconsin (IMC 2010)
- **Paper:** "Network Traffic Characteristics of Data Centers in the Wild" (IMC 2010)
- **Contains:** SNMP polling data, packet-level traces from 10 production datacenters (university, enterprise, cloud). Includes ToR-level and aggregation-level traffic matrices.
- **Topology:** Yes — three topology types characterized: 3-tier tree, fat-tree, VL2.
- **Scale:** 10 datacenters, thousands of hosts.
- **Download:** http://pages.cs.wisc.edu/~tbenson/IMC10_Data.html
- **Year:** 2010
- **Pros:** Real traffic + real topology. Best publicly available dataset for intra-DC traffic matrices.
- **Cons:** From 2010. May require some processing to extract rack-to-rack matrices.

### 2. Facebook Fabric (SIGCOMM 2015)
- **Paper:** "Inside the Social Network's (Datacenter) Network" by Roy et al. (SIGCOMM 2015)
- **Contains:** Rack-to-rack traffic matrix characterizations, traffic demand patterns across Facebook's fabric network.
- **Topology:** Yes — Facebook's fabric topology (Clos/fat-tree variant) described in detail.
- **Scale:** Multiple clusters, tens of thousands of servers.
- **Download:** No raw traces released. Paper provides statistical distributions and aggregate traffic matrix summaries detailed enough to generate synthetic-but-realistic traffic.
- **Year:** 2015

### 3. Microsoft VL2 (SIGCOMM 2009)
- **Paper:** "VL2: A Scalable and Flexible Data Center Network" (SIGCOMM 2009)
- **Contains:** Server-to-server traffic matrices from a production Microsoft datacenter.
- **Topology:** Yes — VL2 (Clos-based) topology fully described.
- **Scale:** ~1,500 servers across 3 datacenters.
- **Download:** Summary data available in paper. Topology fully reproducible.
- **Year:** 2009

### 4. DCTCP / pFabric Flow Size Distributions (SIGCOMM 2010/2013)
- **Papers:** "Data Center TCP" (SIGCOMM 2010), "pFabric" (SIGCOMM 2013)
- **Contains:** Empirically measured flow size CDFs from real Microsoft datacenter traffic. Two workloads: web search and data mining.
- **Topology:** Fat-tree assumed in evaluations.
- **Download:** Flow size distributions (CDFs) published in the papers. Widely reproduced in simulators.
- **Year:** 2010/2013
- **Pros:** De facto standard for generating realistic DC traffic in Mininet/ns-3. Easy to implement. Widely accepted in papers.
- **Cons:** Not a traffic matrix — a flow size distribution. You generate flows from the CDF, not replay a trace.

---

## Tier 2: Compute/Scheduling Traces (No Network Traffic)

### 5. Google Cluster Trace (Borg 2019)
- **Source:** https://github.com/google/cluster-data
- **Contains:** Job scheduling traces, resource usage (CPU, memory) for ~12,500 machines over 31 days.
- **Topology:** No network topology. Machine placement info allows inference of rack-level structure.
- **Download:** Publicly available via Google BigQuery.
- **Year:** 2019
- **Limitation:** Compute workload traces only. No network traffic matrices.

### 6. Alibaba Cluster Trace (2018)
- **Source:** https://github.com/alibaba/clusterdata
- **Contains:** Job scheduling, machine events, container events, batch workloads from production datacenter.
- **Topology:** No network topology or traffic data.
- **Scale:** ~4,000 machines over 8 days.
- **Download:** Publicly available on GitHub.
- **Year:** 2018
- **Limitation:** Compute/scheduling traces only.

### 7. Azure Public Dataset (Microsoft 2019)
- **Source:** https://github.com/Azure/AzurePublicDataset
- **Contains:** VM workload traces (sizes, lifetimes, resource utilization).
- **Topology:** No network topology or traffic data.
- **Scale:** Millions of VMs.
- **Download:** Publicly available on GitHub.
- **Year:** 2019
- **Limitation:** VM lifecycle data only.

---

## Tier 3: Backbone/Internet Traces (Not Datacenter)

### 8. Abilene / GEANT Traffic Matrices
- **Contains:** Origin-destination traffic matrices from research backbone networks.
- **Topology:** Yes — backbone network topologies (11 nodes for Abilene, 23 for GEANT).
- **Download:** Available via SNDlib (http://sndlib.zib.de/) and various research pages.
- **Year:** 2004-2008
- **Relevance:** These are the datasets used in Zhang et al. (2009) SRMF paper. Good for validating matrix completion methods but NOT datacenter traffic.

### 9. CAIDA Passive Traces
- **Source:** https://www.caida.org/catalog/datasets/
- **Contains:** Packet header traces from backbone links.
- **Topology:** No datacenter topology.
- **Relevance:** Internet backbone, not datacenter.

### 10. MAWI Working Group Archive
- **Source:** http://mawi.wide.ad.jp/mawi/
- **Contains:** Daily 15-minute packet traces from a trans-Pacific backbone link.
- **Topology:** Single link capture point.
- **Relevance:** Internet backbone, not datacenter.

---

## Tier 4: Mininet-Ready Tools and Generators

### 11. Ripl / Riplpox
- **Source:** https://github.com/brandonheller/ripl and https://github.com/brandonheller/riplpox
- **Contains:** Ready-to-use Mininet fat-tree topology with configurable traffic generation and POX controller.
- **Topology:** Fat-tree (k=4, 8, etc.) directly in Mininet.
- **Relevance:** Built specifically for Mininet fat-tree experiments.

### 12. Htsim / NDP Traffic Generator
- **Source:** https://github.com/nets-cs-pub-ro/NDP
- **Paper:** "Re-architecting datacenter networks" (SIGCOMM 2017)
- **Contains:** Traffic generators producing realistic DC traffic patterns on fat-tree topologies.
- **Topology:** Fat-tree, included in code.

---

## Summary: What's Actually Usable

| Dataset | Real Traffic? | Topology? | Downloadable? | Effort to Use |
|---------|--------------|-----------|---------------|---------------|
| Benson/Wisconsin (IMC 2010) | Yes | Yes | Yes | Medium |
| Facebook Fabric (2015) | Summary only | Yes | Paper only | Medium-High |
| Microsoft VL2 (2009) | Yes | Yes | Partial | Medium |
| DCTCP flow CDFs (2010) | Derived from real | Fat-tree | In paper | Low |
| Abilene/GEANT | Yes (backbone) | Yes | Yes | Low |
| Google Borg (2019) | No (compute) | No | Yes | High |
| Ripl/Riplpox | Synthetic | Yes | Yes | Low |
