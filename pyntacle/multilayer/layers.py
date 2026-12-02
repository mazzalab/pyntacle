"""The layers of a multilayer network, aligned on one set of node names.

Every layer is an undirected network on (a subset of) the same nodes, matched by
name. A node absent from a layer file is an isolated replica in that layer.
Strength-based measures (eigenvectors, Laplacians, modularity) read the
affinity of each edge; path-based measures read its length, as every other
Pyntacle command does (see utility.weight_views).
"""
import numpy as np
import igraph as ig


class Multilayer:
    """Layers on the same nodes.

    Attributes:
        names (list[str]): node names, in order of first appearance through the layers.
        layer_names (list[str]): one label per layer.
        n, L (int): number of nodes and of layers.
        A (list[np.ndarray]): n x n affinity matrix of each layer (1 per edge when unweighted).
        edges (list[np.ndarray]): (m_l, 2) node indices of the edges of each layer.
        lengths (list[np.ndarray]): (m_l,) edge lengths of each layer.
        present (np.ndarray): (L, n) True where the node is named in the layer file.
        weighted (bool): the layers carried weights.
    """

    def __init__(self, names, layer_names, edges, lengths, affinities, present, weighted=False):
        self.names = list(names)
        self.layer_names = list(layer_names)
        self.n = len(self.names)
        self.L = len(self.layer_names)
        self.edges = [np.asarray(e, dtype=np.int64).reshape(-1, 2) for e in edges]
        self.lengths = [np.asarray(w, dtype=np.float64) for w in lengths]
        self.present = np.asarray(present, dtype=bool)
        self.weighted = weighted
        self.A = []
        for e, a in zip(self.edges, affinities):
            M = np.zeros((self.n, self.n))
            M[e[:, 0], e[:, 1]] = a
            M[e[:, 1], e[:, 0]] = a
            np.fill_diagonal(M, 0.0)
            self.A.append(M)
        for name, e in zip(self.layer_names, self.edges):
            if len(e) == 0:
                raise ValueError(f"layer {name} has no edges: there is nothing to analyze")

    @classmethod
    def from_graphs(cls, graphs, layer_names):
        """Align igraph graphs (vertex attribute "name") on the union of their nodes."""
        if len(graphs) != len(layer_names):
            raise ValueError(f"{len(layer_names)} layer names for {len(graphs)} layers")
        if len(set(layer_names)) != len(layer_names):
            raise ValueError("layer names must be distinct: " + ", ".join(layer_names))
        index = {}
        for g in graphs:
            for v in g.vs["name"]:
                index.setdefault(str(v), len(index))
        names = list(index)
        present = np.zeros((len(graphs), len(names)), dtype=bool)
        edges, lengths, affinities = [], [], []
        weighted = False
        for l, g in enumerate(graphs):
            if g.is_directed():
                raise ValueError("multilayer analyzes undirected layers only")
            own = [index[str(v)] for v in g.vs["name"]]
            present[l, own] = True
            el = g.get_edgelist()
            e = np.array([[own[a], own[b]] for a, b in el if a != b], dtype=np.int64).reshape(-1, 2)
            keep = [i for i, (a, b) in enumerate(el) if a != b]
            attrs = g.es.attributes()
            w = np.array(g.es["weight"], dtype=float)[keep] if "weight" in attrs else np.ones(len(keep))
            if "affinity" in attrs:
                a = np.array(g.es["affinity"], dtype=float)[keep]
                weighted = True
            else:
                a = w.copy()
                weighted = weighted or ("weight" in attrs and not np.all(w == 1))
            edges.append(e)
            lengths.append(w)
            affinities.append(a)
        return cls(names, layer_names, edges, lengths, affinities, present, weighted)

    # ------------------------------------------------------------------
    def aggregate(self):
        """Sum of the layer affinities."""
        return sum(self.A)

    def aggregate_binary(self):
        """1 where at least one layer has the edge."""
        return (sum((M > 0).astype(float) for M in self.A) > 0).astype(float)

    def lmax(self):
        """Largest eigenvalue of each layer's affinity matrix."""
        return [float(np.linalg.eigvalsh(M)[-1]) for M in self.A]

    def blocks(self, normalize="none"):
        """Layer matrices as coupled: divided by their largest eigenvalue with normalize='lmax'."""
        if normalize == "lmax":
            return [M / lm if lm > 0 else M for M, lm in zip(self.A, self.lmax())]
        if normalize != "none":
            raise ValueError(f"unknown normalization {normalize!r}: use none or lmax")
        return list(self.A)

    def supra(self, omega, normalize="none"):
        """Supra-adjacency: layer blocks on the diagonal, omega between the replicas of a node."""
        n, L = self.n, self.L
        S = np.zeros((L * n, L * n))
        for l, M in enumerate(self.blocks(normalize)):
            S[l * n:(l + 1) * n, l * n:(l + 1) * n] = M
        S += np.kron(np.ones((L, L)) - np.eye(L), np.eye(n)) * omega
        return S

    def layer_graph(self, l, nodes=None):
        """Unweighted igraph structure of layer l (all n nodes, or the given indices)."""
        M = self.A[l] > 0
        if nodes is not None:
            M = M[np.ix_(nodes, nodes)]
        return ig.Graph.Adjacency(M.astype(int).tolist(), mode="undirected")

    def missing(self):
        """Number of nodes absent from each layer file."""
        return {name: int((~self.present[l]).sum()) for l, name in enumerate(self.layer_names)}
