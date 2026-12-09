"""Describe a multilayer network: its layers, how they relate, how strongly to couple
them, which nodes are central across them and how the whole breaks apart.

References
- Supra-adjacency, categorical coupling: De Domenico et al. 2013, Phys Rev X 3:041022,
  doi:10.1103/PhysRevX.3.041022.
- Versatility: De Domenico et al. 2015, Nat Commun 6:6868, doi:10.1038/ncomms7868.
- Structural reducibility: De Domenico et al. 2015, Nat Commun 6:6864, doi:10.1038/ncomms7864.
- Structural transition omega*: Radicchi & Arenas 2013, Nat Phys 9:717, doi:10.1038/nphys2761.
- Participation coefficient across layers: Battiston et al. 2014, Phys Rev E 89:032804,
  doi:10.1103/PhysRevE.89.032804.
- Largest viable cluster: Baxter et al. 2012, Phys Rev Lett 109:248701,
  doi:10.1103/PhysRevLett.109.248701.
"""
import itertools
import math

import igraph as ig
import numpy as np
import pandas as pd

# above this many replicas the spectral routines switch to sparse eigensolvers
DENSE_LIMIT = 6000


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def _ranks(v):
    """Average ranks, with values equal up to rounding noise (10 significant digits of the
    largest absolute value) ranked as ties: structurally equivalent nodes get eigenvector
    entries that differ only in the last bits, in a direction that depends on the linear
    algebra library, and would otherwise be ordered at random."""
    v = np.asarray(v, dtype=float)
    scale = np.nanmax(np.abs(v)) if v.size else 0.0
    if np.isfinite(scale) and scale > 0:
        v = np.round(v / scale, 10)
    return pd.Series(v).rank().to_numpy()


def spearman(x, y):
    """Spearman correlation (average ranks, ties up to rounding noise); nan when either side
    is constant."""
    rx = _ranks(x)
    ry = _ranks(y)
    if rx.std() == 0 or ry.std() == 0:
        return float("nan")
    return float(np.corrcoef(rx, ry)[0, 1])


def pearson(x, y):
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.std() == 0 or y.std() == 0:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def laplacian(M):
    return np.diag(M.sum(1)) - M


def _sparse(S):
    import scipy.sparse as sp
    return sp.csr_matrix(S)


def leading_eigvec(S):
    """Leading eigenvector of a symmetric non-negative matrix, made non-negative."""
    if S.shape[0] <= DENSE_LIMIT:
        w, v = np.linalg.eigh(S)
        x, lam = v[:, -1], w[-1]
    else:
        from scipy.sparse.linalg import eigsh
        w, v = eigsh(_sparse(S), k=1, which="LA")
        x, lam = v[:, 0], w[0]
    return np.abs(x), float(lam)


def algebraic_connectivity(Lap):
    """Second smallest eigenvalue of a Laplacian."""
    if Lap.shape[0] <= DENSE_LIMIT:
        try:   # the two smallest eigenvalues only: much cheaper than the whole spectrum
            from scipy.linalg import eigh
            return float(eigh(Lap, eigvals_only=True, subset_by_index=[0, 1])[1])
        except ImportError:
            return float(np.sort(np.linalg.eigvalsh(Lap))[1])
    from scipy.sparse.linalg import eigsh
    w = eigsh(_sparse(Lap), k=2, sigma=-1e-6, which="LM", return_eigenvectors=False)
    return float(np.sort(w)[1])


def max_norm(x):
    m = np.max(x)
    return x / m if m > 0 else x


def vn_entropy(M):
    """Von Neumann entropy of the density matrix L / tr(L) (De Domenico et al. 2015)."""
    Lap = laplacian(M)
    tr = np.trace(Lap)
    if tr <= 0:
        return 0.0
    ev = np.linalg.eigvalsh(Lap / tr)
    ev = ev[ev > 1e-12]
    return float(-(ev * np.log(ev)).sum())


def weighted_graph(ml, l, nodes=None):
    """igraph of layer l with edge lengths in es["weight"], on all nodes or the given ones."""
    e, w = ml.edges[l], ml.lengths[l]
    if nodes is None:
        g = ig.Graph(n=ml.n, edges=e.tolist())
        g.es["weight"] = w.tolist()
        return g
    pos = {v: i for i, v in enumerate(nodes)}
    keep = [i for i, (a, b) in enumerate(e.tolist()) if a in pos and b in pos]
    g = ig.Graph(n=len(nodes), edges=[(pos[e[i, 0]], pos[e[i, 1]]) for i in keep])
    g.es["weight"] = w[keep].tolist()
    return g


def _lengths(g):
    w = g.es["weight"] if g.ecount() else []
    return None if all(x == 1 for x in w) else w


# ---------------------------------------------------------------------------
# describe
# ---------------------------------------------------------------------------

def layer_table(ml):
    rows = []
    lmax = ml.lmax()
    for l, name in enumerate(ml.layer_names):
        g = weighted_graph(ml, l)
        lw = _lengths(g)
        present = int(ml.present[l].sum())
        active = int((ml.A[l].sum(1) > 0).sum())
        rows.append({
            "Layer": name,
            "Nodes present": present,
            "Nodes with edges": active,
            "Edges": g.ecount(),
            "Density": 2 * g.ecount() / (ml.n * (ml.n - 1)) if ml.n > 1 else 0.0,
            "Mean degree": 2 * g.ecount() / ml.n,
            "Components (nodes with edges)": len([c for c in g.connected_components() if len(c) > 1]),
            "Diameter": g.diameter(directed=False, weights=lw),
            "Average path length": g.average_path_length(directed=False, weights=lw),
            "Transitivity": g.transitivity_undirected(),
            "Von Neumann entropy": vn_entropy(ml.A[l]),
            "Largest eigenvalue": lmax[l],
        })
    return pd.DataFrame(rows)


def _edge_set(M):
    return set(zip(*np.nonzero(np.triu(M > 0, 1))))


def pair_table(ml):
    """Edge overlap, degree correlation, spectral distance and distance correlation of each pair."""
    E = [_edge_set(M) for M in ml.A]
    k = [M.sum(1) for M in ml.A]
    rho = [laplacian(M) / max(np.trace(laplacian(M)), 1e-300) for M in ml.A]
    H = [vn_entropy(M) for M in ml.A]
    D = []
    for l in range(ml.L):
        g = weighted_graph(ml, l)
        D.append(np.array(g.distances(weights=_lengths(g)), dtype=float))
    iu = np.triu_indices(ml.n, 1)
    rows = []
    for i, j in itertools.combinations(range(ml.L), 2):
        union = E[i] | E[j]
        ev = np.linalg.eigvalsh((rho[i] + rho[j]) / 2)
        ev = ev[ev > 1e-12]
        jsd = max(0.0, float(-(ev * np.log(ev)).sum()) - (H[i] + H[j]) / 2)
        di, dj = D[i][iu], D[j][iu]
        both = np.isfinite(di) & np.isfinite(dj)
        rows.append({
            "Layer A": ml.layer_names[i], "Layer B": ml.layer_names[j],
            "Shared edges": len(E[i] & E[j]),
            "Edge Jaccard": len(E[i] & E[j]) / len(union) if union else float("nan"),
            "Degree Pearson": pearson(k[i], k[j]),
            "Degree Spearman": spearman(k[i], k[j]),
            "Sqrt JSD": math.sqrt(jsd),
            "Distance Spearman": spearman(di[both], dj[both]) if both.sum() > 2 else float("nan"),
        })
    return pd.DataFrame(rows)


def reducibility(ml):
    """Quality q of merging layers, following the hierarchical clustering on sqrt(JSD).

    q(m) = 1 - mean entropy of the m layers left / entropy of the aggregate;
    the list starts with the L layers as given and ends with one layer (q = 0)."""
    L = ml.L
    H_agg = vn_entropy(ml.aggregate())
    mats = {i: ml.A[i] for i in range(L)}
    members = {i: [ml.layer_names[i]] for i in range(L)}
    ent = {i: vn_entropy(M) for i, M in mats.items()}
    q = [1 - np.mean(list(ent.values())) / H_agg if H_agg > 0 else 0.0]
    merges = []
    nxt = L
    while len(mats) > 1:
        best = None
        for a, b in itertools.combinations(sorted(mats), 2):
            ra = laplacian(mats[a]) / np.trace(laplacian(mats[a]))
            rb = laplacian(mats[b]) / np.trace(laplacian(mats[b]))
            ev = np.linalg.eigvalsh((ra + rb) / 2)
            ev = ev[ev > 1e-12]
            d = math.sqrt(max(0.0, float(-(ev * np.log(ev)).sum()) - (ent[a] + ent[b]) / 2))
            if best is None or d < best[0]:
                best = (d, a, b)
        d, a, b = best
        mats[nxt] = mats.pop(a) + mats.pop(b)
        members[nxt] = members.pop(a) + members.pop(b)
        ent.pop(a), ent.pop(b)
        ent[nxt] = vn_entropy(mats[nxt])
        q.append(1 - np.mean(list(ent.values())) / H_agg if H_agg > 0 else 0.0)
        merges.append({"Merged": "+".join(members[nxt]), "Sqrt JSD": d})
        nxt += 1
    q = [float(x) for x in q]
    return {"q": q, "merges": merges, "aggregate_entropy": H_agg,
            "best_layers": L - int(np.argmax(q))}


def lambda2(ml, omega, normalize="none"):
    return algebraic_connectivity(laplacian(ml.supra(omega, normalize)))


def lambda2_curve(ml, grid, normalize="none"):
    return [(float(o), lambda2(ml, o, normalize)) for o in grid]


def lambda2_mean(ml, normalize="none"):
    """Algebraic connectivity of the mean layer Laplacian: the limit of lambda2 for large omega."""
    return algebraic_connectivity(sum(laplacian(M) for M in ml.blocks(normalize)) / ml.L)


def layer_components(ml):
    """Connected components of each layer over all the nodes. A node without edges in a
    layer, absent from its file included, is a component of its own there."""
    return {name: len(ig.Graph(n=ml.n, edges=ml.edges[l].tolist()).connected_components())
            for l, name in enumerate(ml.layer_names)}


def omega_star(ml, normalize="none", lo=1e-4, hi=1e3, iters=30):
    """Coupling at which lambda2 of the supra-Laplacian stops equalling L * omega
    (Radicchi & Arenas 2013). Bisection on log omega: 30 halvings of 7 decades
    leave a relative uncertainty below 2e-8.

    The transition exists only when every layer is connected. A piece cut off in
    one layer (a node without edges there included) keeps lambda2 below L * omega
    for every omega, so omega* is then not defined and NaN is returned."""
    if any(k > 1 for k in layer_components(ml).values()):
        return float("nan")
    on_line = lambda o: abs(lambda2(ml, o, normalize) - ml.L * o) <= 1e-7 * ml.L * o
    if not on_line(lo):
        return lo
    if on_line(hi):
        return hi
    for _ in range(iters):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if on_line(mid) else (lo, mid)
    return float(hi)


# ---------------------------------------------------------------------------
# versatility and node table
# ---------------------------------------------------------------------------

def versatility(ml, omega, normalize="none", alpha=0.85, katz_damping=0.99):
    """Eigenvector, Katz and PageRank versatility (De Domenico et al. 2015).

    Each is computed on the supra-adjacency, summed over the replicas of every
    node and divided by its maximum."""
    n, L = ml.n, ml.L
    S = ml.supra(omega, normalize)
    x, lam = leading_eigvec(S)
    eig = x.reshape(L, n).sum(0)
    N = L * n
    if lam > 0:
        katz = np.linalg.solve(np.eye(N) - (katz_damping / lam) * S, np.ones(N)).reshape(L, n).sum(0)
    else:
        katz = np.ones(n)
    out = S.sum(1)
    P = np.divide(S, out[:, None], out=np.zeros_like(S), where=out[:, None] > 0)
    dangling = out == 0
    pr = np.full(N, 1.0 / N)
    for _ in range(1000):
        new = alpha * (pr @ P + pr[dangling].sum() / N) + (1 - alpha) / N
        if np.abs(new - pr).sum() < 1e-12:
            pr = new
            break
        pr = new
    pr = pr.reshape(L, n).sum(0)
    return {"eigenvector": max_norm(eig), "katz": max_norm(katz), "pagerank": max_norm(pr)}


def layer_dominance(ml, eig, normalize="none"):
    """Spearman of eigenvector versatility with each layer's eigenvector and the aggregate's."""
    out = {}
    for name, M in zip(ml.layer_names, ml.blocks(normalize)):
        out[name] = spearman(eig, leading_eigvec(M)[0])
    out["Aggregate"] = spearman(eig, leading_eigvec(sum(ml.blocks(normalize)))[0])
    return out


def node_table(ml, omega, normalize="none", D=None, omega_s=None):
    """One row per node: layer degrees, overlapping degree, participation, versatility, closeness."""
    K = np.stack([(M > 0).sum(1) for M in ml.A], 1).astype(float)
    o = K.sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        part = np.where(o > 0, ml.L / (ml.L - 1) * (1 - ((K / o[:, None]) ** 2).sum(1)), 0.0)
    vers = versatility(ml, omega, normalize)
    df = pd.DataFrame({"Node": ml.names})
    for l, name in enumerate(ml.layer_names):
        df[f"Degree {name}"] = K[:, l].astype(int)
    if ml.weighted:
        for l, name in enumerate(ml.layer_names):
            df[f"Strength {name}"] = ml.A[l].sum(1)
    df["Overlapping degree"] = o.astype(int)
    df["Participation"] = part
    df["Multiplexity"] = (K > 0).sum(1) / ml.L
    df["Eigenvector versatility"] = vers["eigenvector"]
    df["Katz versatility"] = vers["katz"]
    df["PageRank versatility"] = vers["pagerank"]
    if omega_s is not None:
        df["Eigenvector versatility at omega*"] = versatility(ml, omega_s, normalize)["eigenvector"]
    if D is not None:
        with np.errstate(divide="ignore"):
            inv = np.where(np.isfinite(D) & (D > 0), 1.0 / D, 0.0)
        np.fill_diagonal(inv, 0.0)
        df["Harmonic closeness"] = inv.sum(1) / (ml.n - 1)
    shared = sum((M > 0).astype(int) for M in ml.A) >= 2
    df["Shared neighbors"] = shared.sum(1)
    return df, vers


# ---------------------------------------------------------------------------
# percolation
# ---------------------------------------------------------------------------

def _largest(g):
    return max(g.connected_components().sizes()) if g.vcount() else 0


def largest_viable_cluster(ml, keep):
    """Size of the largest set of nodes connected to each other in every layer at once."""
    S = np.asarray(keep)
    while len(S):
        inter = None
        for l in range(ml.L):
            g = ml.layer_graph(l, S)
            cc = g.connected_components()
            big = set(S[np.asarray(cc.membership) == int(np.argmax(cc.sizes()))].tolist())
            inter = big if inter is None else inter & big
        new = np.array(sorted(inter), dtype=int)
        if len(new) == len(S):
            return len(S)
        S = new
    return 0


def removal_curve(ml, order):
    """Largest component of every layer, of the aggregate and the LVC, as nodes are removed in `order`."""
    n = ml.n
    agg = ml.aggregate_binary()
    out = {name: [] for name in ml.layer_names}
    out["Aggregate"], out["LVC"] = [], []
    alive = np.ones(n, dtype=bool)
    for t in range(n + 1):
        if t:
            alive[order[t - 1]] = False
        keep = np.flatnonzero(alive)
        for l, name in enumerate(ml.layer_names):
            out[name].append(_largest(ml.layer_graph(l, keep)) / n)
        sub = agg[np.ix_(keep, keep)]
        out["Aggregate"].append(_largest(ig.Graph.Adjacency(sub.astype(int).tolist(), mode="undirected")) / n
                                if len(keep) else 0.0)
        out["LVC"].append(largest_viable_cluster(ml, keep) / n)
    return out


def critical_fraction(curve, n):
    """First removed fraction at which the cluster holds less than half of the surviving nodes."""
    surv = (n - np.arange(n + 1)) / n
    hit = np.flatnonzero(np.asarray(curve) < 0.5 * surv)
    return float(hit[0] / n) if len(hit) else float("nan")


def percolation(ml, versatility_scores, runs=50, seed=None):
    """Removal by versatility, overlapping degree, aggregate degree and at random."""
    n = ml.n
    od = sum((M > 0).sum(1) for M in ml.A)
    aggdeg = ml.aggregate_binary().sum(1)
    orders = {
        "Eigenvector versatility": list(np.argsort(-np.asarray(versatility_scores), kind="stable")),
        "Overlapping degree": list(np.argsort(-od, kind="stable")),
        "Aggregate degree": list(np.argsort(-aggdeg, kind="stable")),
    }
    curves = {name: removal_curve(ml, order) for name, order in orders.items()}
    rng = np.random.default_rng(seed)
    rand = [removal_curve(ml, list(rng.permutation(n))) for _ in range(runs)]
    curves["Random"] = {key: list(np.mean([r[key] for r in rand], axis=0)) for key in rand[0]}
    rows = [{"Order": name, "fc LVC": critical_fraction(c["LVC"], n),
             "fc Aggregate": critical_fraction(c["Aggregate"], n),
             **{f"fc {lname}": critical_fraction(c[lname], n) for lname in ml.layer_names}}
            for name, c in curves.items()]
    return {"curves": curves, "orders": {k: [int(x) for x in v] for k, v in orders.items()},
            "fc": pd.DataFrame(rows)}
