"""Physical-node distance d_c of a multilayer network, and the key-player dF on it.

Replica l of node i is vertex l*n + i of the supra-graph. Two physical nodes are
as far apart as the shortest path between any replica of one and any replica of
the other, where an edge inside layer l has its length and moving from a
replica to another replica of the same node costs c (the switch cost):

- c = inf forbids changing layer: d is the minimum over the layers of the
  layer distances;
- c = 0 makes the replicas one vertex: d is the distance on the union of the
  layers (computed on a one-layer supra-graph, since the compiled CSR drops
  zero-length edges).

The compiled kernel (pyntacle._ext.multilayer_metrics) and the reference below
compute the same numbers; tests/test_multilayer_distance.py keeps them equal.
"""
import heapq
import itertools
import math

import numpy as np


def supra_edges(layer_edges, layer_lengths, n, c):
    """Edge list (int32, M x 2), lengths (float64) and number of layers of the supra-graph.

    The returned layer count is 1 when c == 0 (the layers are merged)."""
    L = len(layer_edges)
    if c == 0:
        edges = np.concatenate([np.asarray(e, dtype=np.int64).reshape(-1, 2) for e in layer_edges])
        lengths = np.concatenate([np.asarray(w, dtype=np.float64) for w in layer_lengths])
        return edges.astype(np.int32), lengths, 1
    parts, weights = [], []
    for l, (e, w) in enumerate(zip(layer_edges, layer_lengths)):
        parts.append(np.asarray(e, dtype=np.int64).reshape(-1, 2) + l * n)
        weights.append(np.asarray(w, dtype=np.float64))
    if not math.isinf(c):
        nodes = np.arange(n)
        for a, b in itertools.combinations(range(L), 2):
            parts.append(np.column_stack([a * n + nodes, b * n + nodes]))
            weights.append(np.full(n, float(c)))
    return np.concatenate(parts).astype(np.int32), np.concatenate(weights), L


# ---------------------------------------------------------------------------
# pure-Python reference (--engine python)
# ---------------------------------------------------------------------------

def _adjacency(edges, w, N):
    adj = [[] for _ in range(N)]
    for (i, j), x in zip(np.asarray(edges).tolist(), np.asarray(w).tolist()):
        if x == 0:
            continue
        adj[i].append((j, x))
        if i != j:
            adj[j].append((i, x))
    return adj


def _row(adj, src, n, L, removed):
    row = [math.inf] * n
    if removed[src]:
        return row
    dist = {}
    heap = []
    for l in range(L):
        dist[l * n + src] = 0.0
        heap.append((0.0, l * n + src))
    heapq.heapify(heap)
    done = set()
    while heap:
        d, v = heapq.heappop(heap)
        if v in done:
            continue
        done.add(v)
        if d < row[v % n]:
            row[v % n] = d
        for u, x in adj[v]:
            if removed[u % n] or u in done:
                continue
            nd = d + x
            if nd < dist.get(u, math.inf):
                dist[u] = nd
                heapq.heappush(heap, (nd, u))
    return row


def distances_py(edges, w, n, L):
    """(n, n) physical distances, the Python way."""
    adj = _adjacency(edges, w, L * n)
    removed = [False] * n
    return np.array([_row(adj, p, n, L, removed) for p in range(n)], dtype=float)


def df_from_matrix(D, keep=None):
    """Distance fragmentation of the nodes `keep` (default all) of a distance matrix."""
    if keep is not None:
        D = D[np.ix_(keep, keep)]
    m = D.shape[0]
    if m < 2:
        return 0.0
    with np.errstate(divide="ignore"):
        inv = np.where(np.isfinite(D) & (D > 0), 1.0 / D, 0.0)
    np.fill_diagonal(inv, 0.0)
    return float(1.0 - inv.sum() / (m * (m - 1)))


def df_sets_py(edges, w, n, L, sets):
    """dF after removing each node set (rows of `sets`), the Python way."""
    adj = _adjacency(edges, w, L * n)
    out = []
    for s in np.asarray(sets).reshape(len(sets), -1).tolist():
        removed = [False] * n
        for v in s:
            removed[v] = True
        keep = [p for p in range(n) if not removed[p]]
        D = np.array([_row(adj, p, n, L, removed) for p in keep], dtype=float)[:, keep]
        out.append(df_from_matrix(D))
    return np.array(out, dtype=float)


# ---------------------------------------------------------------------------
# engine switch
# ---------------------------------------------------------------------------

def physical_distances(ml, c, engine="cython", nprocs=1):
    """(n, n) d_c for a Multilayer."""
    edges, w, L = supra_edges(ml.edges, ml.lengths, ml.n, c)
    if engine == "python":
        return distances_py(edges, w, ml.n, L)
    from pyntacle._ext.multilayer_metrics import ml_distances
    return ml_distances(edges, w, ml.n, L, int(nprocs))


def df_of_sets(ml, sets, c, engine="cython", nprocs=1):
    """dF_c after removing each row of `sets` (node indices)."""
    sets = np.asarray(sets, dtype=np.int32).reshape(len(sets), -1)
    edges, w, L = supra_edges(ml.edges, ml.lengths, ml.n, c)
    if engine == "python":
        return df_sets_py(edges, w, ml.n, L, sets)
    from pyntacle._ext.multilayer_metrics import ml_df_sets
    return ml_df_sets(edges, w, ml.n, L, np.ascontiguousarray(sets), int(nprocs))
