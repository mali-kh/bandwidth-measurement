# Fat-Tree Topology (k=4)

## Overview

- **16 hosts**, **20 switches** (4 core + 8 aggregation + 8 edge)
- **4 pods**, each with 4 hosts, 2 edge switches, 2 aggregation switches
- **Oversubscription: 4:1** at edge layer (modeled after Jupiter Evolving, SIGCOMM 2022)
- Link bandwidths: **Host↔Edge: 100 Mbps**, **Edge↔Agg: 25 Mbps**, **Agg↔Core: 25 Mbps**
- All links: **1ms delay**

## Topology Diagram

```
                            CORE LAYER
                    ┌────┐ ┌────┐ ┌────┐ ┌────┐
                    │ c1 │ │ c2 │ │ c3 │ │ c4 │
                    └─┬┬─┘ └─┬┬─┘ └─┬┬─┘ └─┬┬─┘
                      ││     ││     ││     ││
         ┌────────────┘│     │└─────┼┼─────┼┼────────────┐
         │┌────────────┘     │      ││     │└───────────┐│
         ││  ┌───────────────┘      ││     └──────────┐ ││
         ││  │┌─────────────────────┘│               ┌┘ ││
         ││  ││  ┌───────────────────┘               │  ││
         ││  ││  │                                   │  ││
    ─────┼┼──┼┼──┼───────────────────────────────────┼──┼┼─────
         ││  ││  │                                   │  ││
                          AGGREGATION LAYER
    ┌────┐┌────┐    ┌────┐┌────┐    ┌────┐┌────┐    ┌────┐┌────┐
    │a11 ││a12 │    │a21 ││a22 │    │a31 ││a32 │    │a41 ││a42 │
    └┬──┬┘└┬──┬┘    └┬──┬┘└┬──┬┘    └┬──┬┘└┬──┬┘    └┬──┬┘└┬──┬┘
     │╲╱│  │╲╱│      │╲╱│  │╲╱│      │╲╱│  │╲╱│      │╲╱│  │╲╱│
     │╱╲│  │╱╲│      │╱╲│  │╱╲│      │╱╲│  │╱╲│      │╱╲│  │╱╲│
    ┌┴──┴┐┌┴──┴┐    ┌┴──┴┐┌┴──┴┐    ┌┴──┴┐┌┴──┴┐    ┌┴──┴┐┌┴──┴┐
    │e11 ││e12 │    │e21 ││e22 │    │e31 ││e32 │    │e41 ││e42 │
    └┬──┬┘└┬──┬┘    └┬──┬┘└┬──┬┘    └┬──┬┘└┬──┬┘    └┬──┬┘└┬──┬┘
     │  │  │  │      │  │  │  │      │  │  │  │      │  │  │  │
                            EDGE LAYER
     │  │  │  │      │  │  │  │      │  │  │  │      │  │  │  │
    h1  h2 h3 h4    h5 h6 h7 h8    h9 h10 h11 h12  h13 h14 h15 h16

    ╰────POD 0────╯  ╰────POD 1────╯  ╰────POD 2─────╯  ╰────POD 3─────╯
```

## Connections

### Core ↔ Aggregation
Each aggregation switch connects to 2 core switches:

| Aggregation | Core Switches |
|-------------|---------------|
| a11         | c1, c2        |
| a12         | c3, c4        |
| a21         | c1, c2        |
| a22         | c3, c4        |
| a31         | c1, c2        |
| a32         | c3, c4        |
| a41         | c1, c2        |
| a42         | c3, c4        |

### Aggregation ↔ Edge (full mesh within each pod)
| Pod | Connections              |
|-----|--------------------------|
| 0   | e11↔a11, e11↔a12, e12↔a11, e12↔a12 |
| 1   | e21↔a21, e21↔a22, e22↔a21, e22↔a22 |
| 2   | e31↔a31, e31↔a32, e32↔a31, e32↔a32 |
| 3   | e41↔a41, e41↔a42, e42↔a41, e42↔a42 |

### Edge ↔ Hosts (2 hosts per edge switch)
| Edge Switch | Hosts    |
|-------------|----------|
| e11         | h1, h2   |
| e12         | h3, h4   |
| e21         | h5, h6   |
| e22         | h7, h8   |
| e31         | h9, h10  |
| e32         | h11, h12 |
| e41         | h13, h14 |
| e42         | h15, h16 |

## Static Traffic Flows

| Flow | Source | Dest | Type      |
|------|--------|------|-----------|
| 1    | h1     | h5   | Cross-pod (0→1) |
| 2    | h2     | h6   | Cross-pod (0→1) |
| 3    | h3     | h7   | Cross-pod (0→1) |
| 4    | h5     | h9   | Cross-pod (1→2) |
| 5    | h9     | h13  | Cross-pod (2→3) |
| 6    | h1     | h2   | Intra-pod 0     |
| 7    | h10    | h11  | Intra-pod 2     |
| 8    | h13    | h16  | Intra-pod 3     |

All flows are TCP (saturating — each grabs as much bandwidth as possible on its path).

## Path Examples

**Intra-pod (same edge switch):** h1 → e11 → h2 (1 hop)

**Intra-pod (different edge switch):** h1 → e11 → a11 → e12 → h3 (3 hops)

**Cross-pod:** h1 → e11 → a11 → c1 → a21 → e21 → h5 (5 hops)

## Note on STP

STP (Spanning Tree Protocol) is enabled on all switches to prevent broadcast storms from the redundant paths. This means some links are blocked, reducing the effective topology to a tree. The multi-path redundancy of the fat-tree is not utilized in this configuration.
