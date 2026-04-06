#!/usr/bin/env python3
"""
GNN model for bandwidth prediction on fat-tree topologies.

Given partial bandwidth observations on a fat-tree graph, predicts
the full N×N bandwidth matrix.
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch_geometric.nn import GCNConv, GATConv
from torch_geometric.data import Data, Batch
import numpy as np
from typing import Tuple


class BandwidthGNN(nn.Module):
    """
    GNN that operates on the fat-tree topology graph.

    Architecture:
    1. Encode observed bandwidths as node features
    2. Message passing over topology (captures shared-link structure)
    3. Decode pairs of node embeddings into bandwidth predictions
    """

    def __init__(self, n_hosts: int = 16, hidden_dim: int = 64,
                 n_layers: int = 4, dropout: float = 0.1):
        super().__init__()
        self.n_hosts = n_hosts

        # Node feature encoder: each host has observed bandwidths to some peers
        # Input: n_hosts features (observed bw to each peer, 0 if unobserved)
        # + 1 feature for number of observed peers (density signal)
        input_dim = n_hosts + 1

        self.encoder = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
        )

        # GNN message passing layers
        self.convs = nn.ModuleList()
        for _ in range(n_layers):
            self.convs.append(GCNConv(hidden_dim, hidden_dim))

        self.norms = nn.ModuleList()
        for _ in range(n_layers):
            self.norms.append(nn.LayerNorm(hidden_dim))

        # Pair decoder: takes concatenated embeddings of two hosts -> bandwidth
        self.decoder = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Linear(hidden_dim // 2, 1),
        )

        self.dropout = dropout

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor,
                pairs: torch.Tensor) -> torch.Tensor:
        """
        Forward pass.

        Args:
            x: Node features [n_nodes, input_dim]
            edge_index: Graph edges [2, n_edges]
            pairs: Host pairs to predict [n_pairs, 2]

        Returns:
            Predicted bandwidths [n_pairs]
        """
        # Encode
        h = self.encoder(x)

        # Message passing with residual connections
        for conv, norm in zip(self.convs, self.norms):
            h_new = conv(h, edge_index)
            h_new = F.relu(h_new)
            h_new = F.dropout(h_new, p=self.dropout, training=self.training)
            h = norm(h + h_new)  # residual + layer norm

        # Decode pairs
        src_emb = h[pairs[:, 0]]
        dst_emb = h[pairs[:, 1]]
        pair_features = torch.cat([src_emb, dst_emb], dim=-1)
        predictions = self.decoder(pair_features).squeeze(-1)

        return predictions


def build_topology_graph(k: int = 4) -> torch.Tensor:
    """
    Build the fat-tree topology as a PyG edge_index.

    Only includes host nodes (not switches) with edges between hosts
    that share network proximity:
    - Same edge switch (1-hop): strong connection
    - Same pod (3-hop): medium connection
    - Cross-pod (5-hop): weak connection

    We use a fully connected host graph with edge weights encoding distance,
    since the GNN needs to propagate information between all host pairs.
    """
    n_hosts = k * (k // 2) ** 2  # 16 for k=4

    edges_src = []
    edges_dst = []

    # Connect all host pairs (the GNN needs full reachability)
    for i in range(n_hosts):
        for j in range(n_hosts):
            if i != j:
                edges_src.append(i)
                edges_dst.append(j)

    edge_index = torch.tensor([edges_src, edges_dst], dtype=torch.long)
    return edge_index


def matrix_to_node_features(bw_matrix: np.ndarray, mask: np.ndarray) -> torch.Tensor:
    """
    Convert a partially observed bandwidth matrix into node features.

    Each host gets a feature vector: [observed bw to h0, h1, ..., h15, n_observed]
    Unobserved entries are 0.

    Args:
        bw_matrix: N×N bandwidth matrix (0 for unobserved)
        mask: N×N boolean mask (True = observed)

    Returns:
        Node features tensor [N, N+1]
    """
    n = bw_matrix.shape[0]
    features = np.zeros((n, n + 1))

    for i in range(n):
        # Observed bandwidths from host i
        features[i, :n] = bw_matrix[i, :] * mask[i, :]
        # Number of observed peers
        features[i, n] = mask[i, :].sum()

    return torch.tensor(features, dtype=torch.float32)


def prepare_training_data(dataset: list, sample_fraction: float = 0.3,
                          edge_index: torch.Tensor = None):
    """
    Prepare training data from synthetic dataset.

    For each snapshot:
    1. Sample a fraction of entries as "observed"
    2. Build node features from observed entries
    3. Target = all unobserved entries

    Args:
        dataset: List of dicts with 'matrix' key (from simulator)
        sample_fraction: Fraction of entries to observe
        edge_index: Topology edge index

    Returns:
        List of (x, edge_index, pairs, targets) tuples
    """
    training_data = []

    for sample in dataset:
        matrix = sample['matrix']
        n = matrix.shape[0]

        # Random sparse sampling
        all_pairs = [(i, j) for i in range(n) for j in range(n) if i != j]
        n_observed = max(1, int(len(all_pairs) * sample_fraction))
        observed_idx = np.random.choice(len(all_pairs), size=n_observed, replace=False)

        mask = np.zeros((n, n), dtype=bool)
        for idx in observed_idx:
            i, j = all_pairs[idx]
            mask[i, j] = True

        sparse_matrix = matrix * mask

        # Node features
        x = matrix_to_node_features(sparse_matrix, mask)

        # Normalize features by max observed value
        max_val = sparse_matrix.max()
        if max_val > 0:
            x[:, :n] /= max_val

        # Unobserved pairs are the prediction targets
        unobs_pairs = []
        unobs_targets = []
        for i in range(n):
            for j in range(n):
                if i != j and not mask[i, j]:
                    unobs_pairs.append([i, j])
                    unobs_targets.append(matrix[i, j] / max_val if max_val > 0 else 0)

        if len(unobs_pairs) == 0:
            continue

        pairs = torch.tensor(unobs_pairs, dtype=torch.long)
        targets = torch.tensor(unobs_targets, dtype=torch.float32)

        training_data.append({
            'x': x,
            'edge_index': edge_index,
            'pairs': pairs,
            'targets': targets,
            'max_val': max_val,
        })

    return training_data


def train_model(model, train_data, val_data=None, epochs=100, lr=1e-3,
                weight_decay=1e-4, verbose=True):
    """
    Train the GNN model.

    Args:
        model: BandwidthGNN model
        train_data: List of training samples
        val_data: Optional validation samples
        epochs: Number of training epochs
        lr: Learning rate
        weight_decay: L2 regularization
        verbose: Print progress

    Returns:
        Training history dict
    """
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, patience=10, factor=0.5)

    history = {'train_loss': [], 'val_loss': []}

    for epoch in range(epochs):
        # Training
        model.train()
        total_loss = 0
        np.random.shuffle(train_data)

        for sample in train_data:
            optimizer.zero_grad()
            pred = model(sample['x'], sample['edge_index'], sample['pairs'])
            loss = F.mse_loss(pred, sample['targets'])
            loss.backward()
            optimizer.step()
            total_loss += loss.item()

        avg_train_loss = total_loss / len(train_data)
        history['train_loss'].append(avg_train_loss)

        # Validation
        if val_data:
            model.eval()
            val_loss = 0
            with torch.no_grad():
                for sample in val_data:
                    pred = model(sample['x'], sample['edge_index'], sample['pairs'])
                    val_loss += F.mse_loss(pred, sample['targets']).item()
            avg_val_loss = val_loss / len(val_data)
            history['val_loss'].append(avg_val_loss)
            scheduler.step(avg_val_loss)
        else:
            scheduler.step(avg_train_loss)

        if verbose and (epoch + 1) % 10 == 0:
            msg = f"Epoch {epoch+1:3d}: train_loss={avg_train_loss:.6f}"
            if val_data:
                msg += f", val_loss={avg_val_loss:.6f}"
            msg += f", lr={optimizer.param_groups[0]['lr']:.6f}"
            print(msg)

    return history


def predict_full_matrix(model, bw_matrix: np.ndarray, mask: np.ndarray,
                        edge_index: torch.Tensor) -> np.ndarray:
    """
    Predict the full bandwidth matrix from partial observations.

    Args:
        model: Trained BandwidthGNN
        bw_matrix: Partially observed matrix
        mask: Observation mask
        edge_index: Topology graph

    Returns:
        Completed N×N bandwidth matrix
    """
    model.eval()
    n = bw_matrix.shape[0]
    sparse_matrix = bw_matrix * mask

    x = matrix_to_node_features(sparse_matrix, mask)
    max_val = sparse_matrix.max()
    if max_val > 0:
        x[:, :n] /= max_val

    # Predict all pairs
    all_pairs = []
    for i in range(n):
        for j in range(n):
            if i != j:
                all_pairs.append([i, j])

    pairs = torch.tensor(all_pairs, dtype=torch.long)

    with torch.no_grad():
        predictions = model(x, edge_index, pairs)

    # Build full matrix
    completed = np.zeros((n, n))
    for idx, (i, j) in enumerate(all_pairs):
        if mask[i, j]:
            completed[i, j] = bw_matrix[i, j]
        else:
            completed[i, j] = max(0, predictions[idx].item() * max_val)

    return completed
