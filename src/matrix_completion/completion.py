#!/usr/bin/env python3
"""
Matrix completion algorithms for bandwidth estimation.

Implements SVD-based and NMF-based matrix completion to reconstruct
the full N×N bandwidth matrix from sparse measurements.
"""

import numpy as np
from typing import Tuple, Optional
from scipy.linalg import svd
from sklearn.decomposition import NMF
import warnings


class MatrixCompletion:
    """Matrix completion for bandwidth estimation."""

    def __init__(self, rank: int = 5, max_iter: int = 100, tol: float = 1e-4):
        """
        Initialize matrix completion.

        Args:
            rank: Target rank for low-rank approximation
            max_iter: Maximum iterations for iterative methods
            tol: Convergence tolerance
        """
        self.rank = rank
        self.max_iter = max_iter
        self.tol = tol

    def complete_svd(
        self,
        sparse_matrix: np.ndarray,
        mask: np.ndarray
    ) -> np.ndarray:
        """
        Complete matrix using iterative SVD (soft-impute).

        Args:
            sparse_matrix: Matrix with observed entries (zeros elsewhere)
            mask: Boolean mask indicating observed entries

        Returns:
            Completed matrix
        """
        n = sparse_matrix.shape[0]
        diag = np.eye(n, dtype=bool)
        X = sparse_matrix.copy()

        # Initialize missing entries with row/column means
        X = self._initialize_missing(X, mask)

        prev_X = X.copy()

        for iteration in range(self.max_iter):
            # SVD decomposition
            U, s, Vt = svd(X, full_matrices=False)

            # Keep only top-k singular values
            k = min(self.rank, len(s))
            s_truncated = np.zeros_like(s)
            s_truncated[:k] = s[:k]

            # Reconstruct low-rank approximation
            X_lowrank = U @ np.diag(s_truncated) @ Vt

            # Restore observed values and zero diagonal
            X = np.where(mask, sparse_matrix, X_lowrank)
            X[diag] = 0

            # Check convergence on unobserved entries only
            unobs = ~mask & ~diag
            diff = np.linalg.norm((X - prev_X)[unobs])
            rel_diff = diff / (np.linalg.norm(X[unobs]) + 1e-10)
            if rel_diff < self.tol:
                print(f"SVD converged after {iteration + 1} iterations")
                break
            prev_X = X.copy()

        return X

    def complete_nmf(
        self,
        sparse_matrix: np.ndarray,
        mask: np.ndarray
    ) -> np.ndarray:
        """
        Complete matrix using Non-negative Matrix Factorization.

        NMF is appropriate for bandwidth matrices since values are non-negative.

        Args:
            sparse_matrix: Matrix with observed entries (zeros elsewhere)
            mask: Boolean mask indicating observed entries

        Returns:
            Completed matrix
        """
        n = sparse_matrix.shape[0]
        diag = np.eye(n, dtype=bool)
        X = sparse_matrix.copy()

        # Initialize missing entries
        X = self._initialize_missing(X, mask)

        # Ensure non-negative
        X = np.maximum(X, 0)

        prev_X = X.copy()

        for iteration in range(self.max_iter):
            # Apply NMF
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                model = NMF(
                    n_components=self.rank,
                    init='random',
                    random_state=42,
                    max_iter=200
                )
                W = model.fit_transform(X)
                H = model.components_

            # Reconstruct
            X_lowrank = W @ H

            # Restore observed values and zero diagonal
            X = np.where(mask, sparse_matrix, X_lowrank)
            X = np.maximum(X, 0)
            X[diag] = 0

            # Check convergence on unobserved entries only
            unobs = ~mask & ~diag
            diff = np.linalg.norm((X - prev_X)[unobs])
            rel_diff = diff / (np.linalg.norm(X[unobs]) + 1e-10)
            if rel_diff < self.tol:
                print(f"NMF converged after {iteration + 1} iterations")
                break
            prev_X = X.copy()

        return X

    def complete_alternating_least_squares(
        self,
        sparse_matrix: np.ndarray,
        mask: np.ndarray,
        regularization: float = 0.1
    ) -> np.ndarray:
        """
        Complete matrix using Alternating Least Squares.

        Args:
            sparse_matrix: Matrix with observed entries
            mask: Boolean mask indicating observed entries
            regularization: L2 regularization parameter

        Returns:
            Completed matrix
        """
        n = sparse_matrix.shape[0]
        k = self.rank

        # Initialize factor matrices randomly
        np.random.seed(42)
        U = np.random.rand(n, k)
        V = np.random.rand(n, k)

        reg_matrix = regularization * np.eye(k)

        for iteration in range(self.max_iter):
            # Update U (fix V)
            for i in range(n):
                observed_j = np.where(mask[i, :])[0]
                if len(observed_j) > 0:
                    V_obs = V[observed_j, :]
                    ratings_obs = sparse_matrix[i, observed_j]
                    U[i, :] = np.linalg.solve(
                        V_obs.T @ V_obs + reg_matrix,
                        V_obs.T @ ratings_obs
                    )

            # Update V (fix U)
            for j in range(n):
                observed_i = np.where(mask[:, j])[0]
                if len(observed_i) > 0:
                    U_obs = U[observed_i, :]
                    ratings_obs = sparse_matrix[observed_i, j]
                    V[j, :] = np.linalg.solve(
                        U_obs.T @ U_obs + reg_matrix,
                        U_obs.T @ ratings_obs
                    )

        # Reconstruct matrix
        completed = U @ V.T
        completed = np.maximum(completed, 0)  # Ensure non-negative

        return completed

    def _initialize_missing(
        self,
        matrix: np.ndarray,
        mask: np.ndarray
    ) -> np.ndarray:
        """Initialize missing entries with mean values."""
        X = matrix.copy()
        n = X.shape[0]

        # Exclude diagonal from calculations
        diag = np.eye(n, dtype=bool)
        obs_mask = mask & ~diag

        global_mean = np.mean(X[obs_mask]) if np.any(obs_mask) else 0

        # Compute row and column means from observed entries (excluding diagonal)
        row_means = np.full(n, global_mean)
        col_means = np.full(n, global_mean)

        for i in range(n):
            observed = X[i, obs_mask[i, :]]
            if len(observed) > 0:
                row_means[i] = np.mean(observed)

        for j in range(n):
            observed = X[obs_mask[:, j], j]
            if len(observed) > 0:
                col_means[j] = np.mean(observed)

        # Fill missing entries (excluding diagonal) with average of row and column means
        for i in range(n):
            for j in range(n):
                if i == j:
                    X[i, j] = 0  # Diagonal is always 0
                elif not mask[i, j]:
                    X[i, j] = (row_means[i] + col_means[j]) / 2

        return X


def evaluate_completion(
    true_matrix: np.ndarray,
    estimated_matrix: np.ndarray,
    mask: Optional[np.ndarray] = None
) -> dict:
    """
    Evaluate matrix completion accuracy.

    Args:
        true_matrix: Ground truth bandwidth matrix
        estimated_matrix: Estimated/completed matrix
        mask: If provided, only evaluate on unobserved entries

    Returns:
        Dictionary with evaluation metrics
    """
    n = true_matrix.shape[0]
    diag = np.eye(n, dtype=bool)

    if mask is not None:
        # Evaluate only on unobserved, non-diagonal entries
        eval_mask = ~mask & ~diag
    else:
        # Evaluate on all non-diagonal entries
        eval_mask = ~diag

    true_vals = true_matrix[eval_mask]
    est_vals = estimated_matrix[eval_mask]

    # Compute metrics
    errors = est_vals - true_vals
    abs_errors = np.abs(errors)

    # Avoid division by zero
    nonzero_true = true_vals != 0
    relative_errors = np.zeros_like(errors)
    relative_errors[nonzero_true] = abs_errors[nonzero_true] / true_vals[nonzero_true]

    metrics = {
        'rmse': np.sqrt(np.mean(errors ** 2)),
        'mae': np.mean(abs_errors),
        'mape': np.mean(relative_errors[nonzero_true]) * 100 if np.any(nonzero_true) else 0,
        'max_error': np.max(abs_errors),
        'median_error': np.median(abs_errors),
        'p90_error': np.percentile(abs_errors, 90),
        'p95_error': np.percentile(abs_errors, 95),
        'correlation': np.corrcoef(true_vals, est_vals)[0, 1] if len(true_vals) > 1 else 0
    }

    return metrics


def simulate_sparse_sampling(
    full_matrix: np.ndarray,
    sample_fraction: float
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Simulate sparse sampling from a full matrix.

    Args:
        full_matrix: Complete N×N matrix
        sample_fraction: Fraction of entries to sample

    Returns:
        Tuple of (sparse_matrix, mask)
    """
    n = full_matrix.shape[0]
    total_entries = n * (n - 1)  # Exclude diagonal
    num_samples = max(1, int(total_entries * sample_fraction))

    # Generate mask (excluding diagonal)
    mask = np.zeros((n, n), dtype=bool)
    all_pairs = [(i, j) for i in range(n) for j in range(n) if i != j]
    sampled_idx = np.random.choice(len(all_pairs), size=num_samples, replace=False)

    for idx in sampled_idx:
        i, j = all_pairs[idx]
        mask[i, j] = True

    sparse_matrix = np.where(mask, full_matrix, 0)

    return sparse_matrix, mask


def run_completion_experiment(
    full_matrix: np.ndarray,
    sample_fractions: list = [0.1, 0.2, 0.3, 0.4, 0.5],
    methods: list = ['svd', 'nmf', 'als'],
    rank: int = 5,
    num_trials: int = 3
) -> dict:
    """
    Run matrix completion experiments at different sparsity levels.

    Args:
        full_matrix: Ground truth matrix
        sample_fractions: List of sampling fractions to test
        methods: Completion methods to compare
        rank: Rank parameter for completion
        num_trials: Number of random trials per configuration

    Returns:
        Dictionary with results for each method and sparsity level
    """
    results = {method: {frac: [] for frac in sample_fractions} for method in methods}
    completer = MatrixCompletion(rank=rank)

    for frac in sample_fractions:
        print(f"\n=== Testing sparsity {frac*100:.0f}% ===")

        for trial in range(num_trials):
            # Generate sparse sample
            sparse_matrix, mask = simulate_sparse_sampling(full_matrix, frac)

            for method in methods:
                # Complete matrix
                if method == 'svd':
                    completed = completer.complete_svd(sparse_matrix, mask)
                elif method == 'nmf':
                    completed = completer.complete_nmf(sparse_matrix, mask)
                elif method == 'als':
                    completed = completer.complete_alternating_least_squares(
                        sparse_matrix, mask
                    )
                else:
                    raise ValueError(f"Unknown method: {method}")

                # Evaluate
                metrics = evaluate_completion(full_matrix, completed, mask)
                results[method][frac].append(metrics)

    # Aggregate results
    aggregated = {}
    for method in methods:
        aggregated[method] = {}
        for frac in sample_fractions:
            trials = results[method][frac]
            aggregated[method][frac] = {
                metric: {
                    'mean': np.mean([t[metric] for t in trials]),
                    'std': np.std([t[metric] for t in trials])
                }
                for metric in trials[0].keys()
            }

    return aggregated


if __name__ == '__main__':
    # Demo with synthetic data
    print("Matrix completion module loaded.")
    print("\nRunning demo with synthetic data...")

    # Create synthetic bandwidth matrix with low-rank structure
    np.random.seed(42)
    n = 16
    rank = 3

    # Generate low-rank matrix (simulating clustered topology)
    U = np.random.rand(n, rank) * 100
    V = np.random.rand(n, rank) * 100
    true_matrix = U @ V.T
    np.fill_diagonal(true_matrix, 0)  # No self-bandwidth

    print(f"Generated {n}×{n} synthetic bandwidth matrix")

    # Test completion
    sample_fractions = [0.1, 0.2, 0.3]
    results = run_completion_experiment(
        true_matrix,
        sample_fractions=sample_fractions,
        methods=['svd', 'nmf'],
        rank=5,
        num_trials=3
    )

    print("\n=== Results ===")
    for method in ['svd', 'nmf']:
        print(f"\n{method.upper()}:")
        for frac in sample_fractions:
            rmse = results[method][frac]['rmse']
            print(f"  {frac*100:.0f}%: RMSE = {rmse['mean']:.2f} ± {rmse['std']:.2f}")
