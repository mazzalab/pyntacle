"""Multilayer communities by the generalized modularity of Mucha et al. 2010
(Science 328:876, doi:10.1126/science.1184819), optimized by Louvain
(Blondel et al. 2008, J Stat Mech P10008, doi:10.1088/1742-5468/2008/10/P10008).

B = blockdiag(A_l - gamma k_l k_l^T / 2m_l) + omega between the replicas of a node;
Q = sum over replica pairs in the same community of B_ij / 2mu, with 2mu the total
strength of the supra-graph. The Louvain below works on the dense B, so the
number of replicas is capped at metrics.DENSE_LIMIT.
"""
import numpy as np
import pandas as pd

from pyntacle.multilayer.metrics import DENSE_LIMIT


def modularity_matrix(ml, omega, gamma=1.0, normalize="none"):
    n, L = ml.n, ml.L
    if L * n > DENSE_LIMIT:
        raise ValueError(f"multilayer communities work on dense matrices: {L} layers x {n} nodes "
                         f"= {L * n} replicas, above the limit of {DENSE_LIMIT}")
    B = np.zeros((L * n, L * n))
    twomu = 0.0
    for l, M in enumerate(ml.blocks(normalize)):
        k = M.sum(1)
        m2 = k.sum()
        block = M.copy()
        if m2 > 0:
            block -= gamma * np.outer(k, k) / m2
        B[l * n:(l + 1) * n, l * n:(l + 1) * n] = block
        twomu += m2
    C = np.kron(np.ones((L, L)) - np.eye(L), np.eye(n)) * omega
    return B + C, twomu + C.sum()


def louvain(B, seed):
    """Louvain on a modularity matrix: local moves, then aggregation, until nothing moves."""
    rng = np.random.default_rng(seed)
    memb = np.arange(B.shape[0])
    Bc = B.copy()
    while True:
        m = Bc.shape[0]
        lab = np.arange(m)
        S = Bc.copy()
        np.fill_diagonal(S, 0.0)
        moved = False
        improved = True
        while improved:
            improved = False
            for i in rng.permutation(m):
                tot = np.bincount(lab, weights=S[i], minlength=m)
                gain = tot - tot[lab[i]]
                gain[lab[i]] = 0.0
                j = int(np.argmax(gain))
                if gain[j] > 1e-12:
                    lab[i] = j
                    improved = moved = True
        if not moved:
            return memb
        _, lab = np.unique(lab, return_inverse=True)
        P = np.zeros((m, lab.max() + 1))
        P[np.arange(m), lab] = 1.0
        Bc = P.T @ Bc @ P
        memb = lab[memb]


def _relabel_by_size(memb):
    ids, counts = np.unique(memb, return_counts=True)
    order = ids[np.argsort(-counts, kind="stable")]
    new = {int(c): i + 1 for i, c in enumerate(order)}
    return np.array([new[int(c)] for c in memb])


def mucha(ml, omega, gamma=1.0, runs=20, seed=None, normalize="none"):
    """Best of `runs` Louvain runs. Communities are numbered from 1 by size."""
    B, twomu = modularity_matrix(ml, omega, gamma, normalize)
    base = 0 if seed is None else int(seed)
    best_q, best = -np.inf, None
    for r in range(runs):
        memb = louvain(B, base + r)
        same = memb[:, None] == memb[None, :]
        q = float((B * same).sum() / twomu) if twomu > 0 else 0.0
        if q > best_q + 1e-12:
            best_q, best = q, memb
    memb = _relabel_by_size(best).reshape(ml.L, ml.n)
    coherent = (memb == memb[0]).all(0)
    return {"membership": memb, "Q": best_q, "n_communities": int(len(np.unique(memb))),
            "coherent": coherent}


def omega_scan(ml, grid, gamma=1.0, runs=20, seed=None, normalize="none"):
    rows = []
    for om in grid:
        r = mucha(ml, om, gamma, runs, seed, normalize)
        rows.append({"Omega": float(om), "Communities": r["n_communities"],
                     "Coherent nodes": float(r["coherent"].mean()), "Q": r["Q"]})
    return pd.DataFrame(rows)
