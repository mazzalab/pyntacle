"""Key players of a multilayer network: the node set whose removal most increases the
distance fragmentation dF (Borgatti 2006, Comput Math Organ Theory 12:21,
doi:10.1007/s10588-006-7084-x) computed on the physical distance d_c.

Removing a node removes all of its replicas. The score of a set is the dF of the
nodes left; the finder maximises it.
"""
import itertools
import math

import numpy as np

from pyntacle.multilayer.distance import supra_edges, df_of_sets, df_sets_py, df_from_matrix
from pyntacle.multilayer.metrics import weighted_graph, _lengths


def finder(ml, k, algorithm="brute_force", c=1.0, engine="cython", nprocs=1, max_ties=100, seed=None):
    """Best set(s) of k nodes.

    Returns dict(sets=list of name lists, n_optimal=int, score=float). Greedy adds,
    one at a time, the node that raises dF the most; ties are broken at random
    (reproducible with seed) and greedy reports one set."""
    n = ml.n
    if not 1 <= k <= n - 2:
        raise ValueError(f"-k must be between 1 and {n - 2} here: the set must leave at least 2 of the {n} nodes")
    if algorithm == "brute_force":
        comb_num = math.comb(n, k)
        if engine == "python":
            combos = np.array(list(itertools.combinations(range(n), k)), dtype=np.int32)
            edges, w, L = supra_edges(ml.edges, ml.lengths, n, c)
            scores = df_sets_py(edges, w, n, L, combos)
            best = float(scores.max())
            hit = [combos[i].tolist() for i in np.flatnonzero(np.abs(scores - best) <= 1e-9 * max(1.0, abs(best)))]
            sets, n_opt = hit[:max_ties], len(hit)
        else:
            from pyntacle._ext.multilayer_metrics import ml_df_bruteforce
            edges, w, L = supra_edges(ml.edges, ml.lengths, n, c)
            sets, n_opt, best = ml_df_bruteforce(edges, w, n, L, k, comb_num, int(nprocs), int(max_ties))
        return {"sets": [[ml.names[i] for i in s] for s in sets], "n_optimal": int(n_opt), "score": float(best)}
    if algorithm != "greedy":
        raise ValueError(f"unknown algorithm {algorithm!r}: use brute_force or greedy")
    rng = np.random.default_rng(seed)
    chosen = []
    score = float("nan")
    for _ in range(k):
        cand = [v for v in range(n) if v not in chosen]
        rows = np.array([chosen + [v] for v in cand], dtype=np.int32)
        scores = df_of_sets(ml, rows, c, engine, nprocs)
        top = np.flatnonzero(np.abs(scores - scores.max()) <= 1e-9 * max(1.0, abs(scores.max())))
        pick = int(top[rng.integers(len(top))]) if len(top) > 1 else int(top[0])
        chosen.append(cand[pick])
        score = float(scores[pick])
    return {"sets": [[ml.names[i] for i in chosen]], "n_optimal": 1, "score": score}


def info(ml, nodes, c=1.0, engine="cython", nprocs=1):
    """dF_c after removing the named nodes."""
    idx = node_indices(ml, nodes)
    return float(df_of_sets(ml, [idx], c, engine, nprocs)[0])


def node_indices(ml, nodes):
    pos = {v: i for i, v in enumerate(ml.names)}
    unknown = [v for v in nodes if v not in pos]
    if unknown:
        raise ValueError("nodes not in any layer: " + ", ".join(unknown))
    if len(nodes) > ml.n - 2:
        raise ValueError(f"the node set must leave at least 2 of the {ml.n} nodes outside it")
    return [pos[v] for v in nodes]


def per_layer_df(ml, nodes, engine="cython", nprocs=1):
    """dF of each layer and of the aggregate (union of edges, shortest length), before and after removal."""
    idx = set(node_indices(ml, nodes))
    keep = [i for i in range(ml.n) if i not in idx]
    out = {}
    for l, name in enumerate(ml.layer_names):
        before = weighted_graph(ml, l)
        after = weighted_graph(ml, l, keep)
        out[name] = (df_from_matrix(np.array(before.distances(weights=_lengths(before)), float)),
                     df_from_matrix(np.array(after.distances(weights=_lengths(after)), float)))
    # the aggregate is the supra-graph with free layer changes (c = 0)
    out["Aggregate"] = (float(df_of_sets(ml, np.zeros((1, 0), dtype=np.int32), 0.0, engine, nprocs)[0]),
                        float(df_of_sets(ml, [sorted(idx)], 0.0, engine, nprocs)[0]))
    return out
