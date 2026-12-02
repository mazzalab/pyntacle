"""The Multilayer container: node alignment, weights, supra-adjacency."""
import igraph as ig
import numpy as np
import pytest

from pyntacle.multilayer.layers import Multilayer


def graph(names, edges, **eattrs):
    g = ig.Graph(n=len(names), edges=edges)
    g.vs["name"] = names
    for k, v in eattrs.items():
        g.es[k] = v
    return g


def test_union_of_nodes_and_presence():
    g1 = graph(["a", "b", "c"], [(0, 1), (1, 2)])
    g2 = graph(["c", "d"], [(0, 1)])
    ml = Multilayer.from_graphs([g1, g2], ["X", "Y"])
    assert ml.names == ["a", "b", "c", "d"]
    assert ml.present.tolist() == [[True, True, True, False], [False, False, True, True]]
    assert ml.missing() == {"X": 1, "Y": 2}
    assert ml.A[1][2, 3] == 1 and ml.A[1][3, 2] == 1 and ml.A[0][2, 3] == 0


def test_affinity_and_length_are_kept_apart():
    g1 = graph(["a", "b", "c"], [(0, 1), (1, 2)], weight=[0.5, 0.25], affinity=[2.0, 4.0])
    g2 = graph(["a", "c"], [(0, 1)])
    ml = Multilayer.from_graphs([g1, g2], ["X", "Y"])
    assert ml.A[0][0, 1] == 2.0 and ml.A[0][1, 2] == 4.0
    assert ml.lengths[0].tolist() == [0.5, 0.25]
    assert ml.weighted


def test_supra_blocks_and_coupling():
    g = graph(["a", "b"], [(0, 1)])
    ml = Multilayer.from_graphs([g, g, g], ["X", "Y", "Z"])
    S = ml.supra(0.7)
    assert S.shape == (6, 6)
    assert S[0, 1] == 1 and S[0, 2] == 0.7 and S[1, 5] == 0.7 and S[0, 3] == 0


def test_lmax_normalization():
    g1 = graph(["a", "b", "c"], [(0, 1), (1, 2), (0, 2)])   # triangle, lmax 2
    g2 = graph(["a", "b"], [(0, 1)])                          # lmax 1
    ml = Multilayer.from_graphs([g1, g2], ["X", "Y"])
    B = ml.blocks("lmax")
    assert np.linalg.eigvalsh(B[0])[-1] == pytest.approx(1)
    assert np.linalg.eigvalsh(B[1])[-1] == pytest.approx(1)


def test_layer_without_edges_is_refused():
    with pytest.raises(ValueError, match="no edges"):
        Multilayer.from_graphs([graph(["a", "b"], [(0, 1)]), graph(["a", "b"], [])], ["X", "Y"])


def test_duplicate_layer_names_refused():
    g = graph(["a", "b"], [(0, 1)])
    with pytest.raises(ValueError, match="distinct"):
        Multilayer.from_graphs([g, g], ["X", "X"])
