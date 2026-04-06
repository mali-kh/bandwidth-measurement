#!/usr/bin/env python3
"""
Train GNN on synthetic data and evaluate on real Mininet ground truth.
"""
import sys, json
import numpy as np
import torch

sys.path.insert(0, '/home/malikh/ANRG/bandwidth-measurement/src')

from gnn.simulator import FatTreeSimulator
from gnn.model import (
    BandwidthGNN, build_topology_graph, prepare_training_data,
    train_model, predict_full_matrix, matrix_to_node_features
)
from matrix_completion.completion import evaluate_completion, simulate_sparse_sampling

# ── Config ──────────────────────────────────────────────
N_TRAIN = 2000
N_VAL = 200
FLOWS_RANGE = (5, 50)
SAMPLE_FRACTIONS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]
EPOCHS = 150
HIDDEN_DIM = 64
N_LAYERS = 4
LR = 1e-3
SEED = 42

np.random.seed(SEED)
torch.manual_seed(SEED)

# ── Step 1: Generate synthetic training data ────────────
print("=" * 60)
print("Step 1: Generating synthetic training data")
print("=" * 60)

sim = FatTreeSimulator(k=4, bw_host_edge=100, oversubscription=4)
print(f"  Generating {N_TRAIN} training + {N_VAL} validation snapshots...")
train_dataset = sim.generate_dataset(N_TRAIN, flows_range=FLOWS_RANGE, seed=SEED)
val_dataset = sim.generate_dataset(N_VAL, flows_range=FLOWS_RANGE, seed=SEED + 10000)

# Quick stats
train_means = [np.mean(d['matrix'][d['matrix'] > 0]) for d in train_dataset]
print(f"  Training data: mean bw={np.mean(train_means):.1f} Mbps, "
      f"range=[{np.min(train_means):.1f}, {np.max(train_means):.1f}]")

# ── Step 2: Build graph and prepare data ────────────────
print(f"\n{'=' * 60}")
print("Step 2: Preparing training data")
print("=" * 60)

edge_index = build_topology_graph(k=4)
print(f"  Topology graph: {edge_index.shape[1]} edges")

# Prepare training data at multiple sampling fractions
# (mix of fractions so the model generalizes)
all_train_data = []
for frac in [0.1, 0.2, 0.3, 0.4, 0.5]:
    data = prepare_training_data(train_dataset[:N_TRAIN//5], frac, edge_index)
    all_train_data.extend(data)
print(f"  Training samples: {len(all_train_data)}")

all_val_data = []
for frac in [0.1, 0.2, 0.3, 0.4, 0.5]:
    data = prepare_training_data(val_dataset[:N_VAL//5], frac, edge_index)
    all_val_data.extend(data)
print(f"  Validation samples: {len(all_val_data)}")

# ── Step 3: Train GNN ──────────────────────────────────
print(f"\n{'=' * 60}")
print("Step 3: Training GNN")
print("=" * 60)

model = BandwidthGNN(n_hosts=16, hidden_dim=HIDDEN_DIM, n_layers=N_LAYERS)
n_params = sum(p.numel() for p in model.parameters())
print(f"  Model: {n_params:,} parameters")

history = train_model(
    model, all_train_data, all_val_data,
    epochs=EPOCHS, lr=LR, verbose=True
)

# ── Step 4: Evaluate on real Mininet ground truth ───────
print(f"\n{'=' * 60}")
print("Step 4: Evaluating on real Mininet ground truth")
print("=" * 60)

# Load real ground truth
with open('results/dctcp_snapshot_oversub/data/ground_truth_snap0.json') as f:
    gt_data = json.load(f)
gt_matrix = np.array(gt_data['matrix'])
n = gt_matrix.shape[0]
print(f"  Ground truth: mean={np.mean(gt_matrix[gt_matrix>0]):.1f}, "
      f"std={np.std(gt_matrix[gt_matrix>0]):.1f}")

# Evaluate at each sampling fraction
print(f"\n{'Frac':>5}  {'RMSE':>8}  {'MAE':>8}  {'Corr':>8}  {'MedErr':>8}")
print("-" * 50)

results = {}
for frac in SAMPLE_FRACTIONS:
    # Average over 5 random trials
    trial_metrics = []
    for trial in range(5):
        sparse, mask = simulate_sparse_sampling(gt_matrix, frac)
        completed = predict_full_matrix(model, gt_matrix, mask, edge_index)
        metrics = evaluate_completion(gt_matrix, completed, mask)
        trial_metrics.append(metrics)

    avg = {k: np.mean([t[k] for t in trial_metrics]) for k in trial_metrics[0]}
    results[f"gnn_{int(frac*100)}pct"] = {
        'fraction': frac, 'method': 'gnn',
        'rmse': avg['rmse'], 'mae': avg['mae'],
        'correlation': avg['correlation'], 'median_error': avg['median_error']
    }
    print(f"{frac*100:>4.0f}%  {avg['rmse']:>8.2f}  {avg['mae']:>8.2f}  "
          f"{avg['correlation']:>8.3f}  {avg['median_error']:>8.2f}")

# ── Step 5: Compare with matrix completion ──────────────
print(f"\n{'=' * 60}")
print("Step 5: Comparison with best matrix completion (rank-8 ALS)")
print("=" * 60)

# Load existing MC results
with open('results/dctcp_snapshot_oversub/experiment_results.json') as f:
    mc_results = json.load(f)

print(f"\n{'Frac':>5}  {'MC RMSE':>8}  {'MC Corr':>8}  {'GNN RMSE':>8}  {'GNN Corr':>8}  {'Winner':>8}")
print("-" * 62)

for frac in SAMPLE_FRACTIONS:
    pct = int(frac * 100)
    mc_key = f"rank8_{pct}pct_als"
    mc = mc_results['aggregated'].get(mc_key, {})
    gnn = results[f"gnn_{pct}pct"]

    mc_rmse = mc.get('rmse', float('nan'))
    mc_corr = mc.get('correlation', float('nan'))

    winner = "GNN" if gnn['correlation'] > mc_corr else "MC"
    print(f"{pct:>4}%  {mc_rmse:>8.2f}  {mc_corr:>8.3f}  "
          f"{gnn['rmse']:>8.2f}  {gnn['correlation']:>8.3f}  {winner:>8}")

# Save results
output = {
    'model_config': {
        'hidden_dim': HIDDEN_DIM, 'n_layers': N_LAYERS,
        'n_train': N_TRAIN, 'n_val': N_VAL,
        'flows_range': list(FLOWS_RANGE), 'epochs': EPOCHS
    },
    'gnn_results': results,
    'training_history': {
        'final_train_loss': history['train_loss'][-1],
        'final_val_loss': history['val_loss'][-1] if history['val_loss'] else None
    }
}

with open('results/dctcp_snapshot_oversub/gnn_results.json', 'w') as f:
    json.dump(output, f, indent=2)
print(f"\nResults saved to results/dctcp_snapshot_oversub/gnn_results.json")
