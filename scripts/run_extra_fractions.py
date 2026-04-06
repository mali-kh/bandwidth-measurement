#!/usr/bin/env python3
"""Run completion at 80%, 90%, 100% on existing ground truth."""
import sys, json
import numpy as np
sys.path.insert(0, '/home/malikh/ANRG/bandwidth-measurement/src')

from matrix_completion.completion import (
    MatrixCompletion, evaluate_completion, simulate_sparse_sampling
)

# Load ground truth
with open('results/dctcp_snapshot_oversub/data/ground_truth_snap0.json') as f:
    data = json.load(f)

gt = np.array(data['matrix'])
n = gt.shape[0]
print(f"Ground truth: {n}x{n}, mean={np.mean(gt[gt>0]):.1f}, std={np.std(gt[gt>0]):.1f}")

fractions = [0.8, 0.9, 1.0]
ranks = [2, 4, 8]
methods = ['svd', 'nmf', 'als']
num_trials = 5

print(f"\n{'Frac':>5}  {'Rank':>4} {'Method':>6}  {'RMSE':>8}  {'MAE':>8}  {'Corr':>8}  {'MedErr':>8}")
print("-" * 60)

results = {}
for rank in ranks:
    completer = MatrixCompletion(rank=rank)
    for frac in fractions:
        for method in methods:
            trial_metrics = []
            for trial in range(num_trials):
                if frac >= 1.0:
                    # 100% sampling: use full matrix, mask everything as observed
                    mask = np.ones((n, n), dtype=bool)
                    np.fill_diagonal(mask, False)
                    sparse = gt.copy()
                else:
                    sparse, mask = simulate_sparse_sampling(gt, frac)

                if method == 'svd':
                    completed = completer.complete_svd(sparse, mask)
                elif method == 'nmf':
                    completed = completer.complete_nmf(sparse, mask)
                elif method == 'als':
                    completed = completer.complete_alternating_least_squares(sparse, mask)

                if frac >= 1.0:
                    # At 100%, evaluate on ALL entries (no unobserved ones)
                    metrics = evaluate_completion(gt, completed, mask=None)
                else:
                    metrics = evaluate_completion(gt, completed, mask)
                trial_metrics.append(metrics)

            avg = {k: np.mean([t[k] for t in trial_metrics]) for k in trial_metrics[0]}
            key = f"rank{rank}_{int(frac*100)}pct_{method}"
            results[key] = {
                'fraction': frac, 'rank': rank, 'method': method,
                'rmse': avg['rmse'], 'mae': avg['mae'],
                'correlation': avg['correlation'], 'median_error': avg['median_error']
            }
            print(f"{frac*100:>4.0f}%  {rank:>4} {method:>6}  {avg['rmse']:>8.2f}  {avg['mae']:>8.2f}  {avg['correlation']:>8.3f}  {avg['median_error']:>8.2f}")

# Save results
with open('results/dctcp_snapshot_oversub/extra_fractions.json', 'w') as f:
    json.dump(results, f, indent=2)
print(f"\nSaved to results/dctcp_snapshot_oversub/extra_fractions.json")
