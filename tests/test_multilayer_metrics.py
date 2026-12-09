"""Multilayer descriptors, versatility, communities and percolation on networks
whose answer is known by hand."""
import math

import igraph as ig
import numpy as np
import pytest

from pyntacle.multilayer.layers import Multilayer
from pyntacle.multilayer import metrics as M
from pyntacle.multilayer.communities import mucha, omega_scan


def ml_of(edge_lists, n, names=None):
    graphs = []
    for e in edge_lists:
        g = ig.Graph(n=n, edges=e)
        g.vs["name"] = [str(i) for i in range(n)]
        graphs.append(g)
    return Multilayer.from_graphs(graphs, names or [f"L{i + 1}" for i in range(len(edge_lists))])


KITE = [(0, 1), (0, 2), (1, 2), (2, 3), (3, 4), (4, 5), (3, 5), (5, 6)]


def test_identical_layers_versatility_is_the_layer_eigenvector():
    ml = ml_of([KITE, KITE, KITE], 7)
    eig = M.versatility(ml, 1.0)["eigenvector"]
    single = M.max_norm(M.leading_eigvec(ml.A[0])[0])
    np.testing.assert_allclose(eig, single, atol=1e-10)
    dom = M.layer_dominance(ml, eig)
    assert all(dom[name] > 0.99 for name in ml.layer_names)


def test_spearman_ranks_rounding_noise_as_ties():
    # two equivalent nodes, whose entries differ in the last bits in opposite directions
    x = [0.6038845042180981, 0.6038845042180974, 0.8915428197273181, 1.0]
    y = [0.6038845042180973, 0.6038845042180975, 0.8915428197273174, 1.0]
    assert M.spearman(x, y) == pytest.approx(1.0)
    assert M.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)


CYCLE = [(0, 6), (6, 1), (1, 5), (5, 2), (2, 4), (4, 3), (3, 0)]


def test_lambda2_is_L_omega_below_the_transition():
    # holds for connected layers (Radicchi & Arenas 2013)
    ml = ml_of([KITE, CYCLE], 7)
    assert M.lambda2(ml, 0.01) == pytest.approx(2 * 0.01, rel=1e-8)


def test_omega_star_of_identical_layers():
    # two identical layers: lambda2 = min(2 omega, lambda2(layer)), so omega* = lambda2(layer) / 2
    ml = ml_of([KITE, KITE], 7)
    lam = M.algebraic_connectivity(M.laplacian(ml.A[0]))
    assert M.omega_star(ml) == pytest.approx(lam / 2, rel=1e-4)
    assert M.lambda2_mean(ml) == pytest.approx(lam)


TWO_TRIANGLES = [(0, 1), (1, 2), (0, 2), (3, 4), (4, 5), (3, 5)]


def test_omega_star_is_not_defined_when_a_node_has_no_edge_in_a_layer():
    # node 6 has no edge in L2: its replica there stays apart, lambda2 stays below
    # L * omega for every omega and there is no structural transition
    ml = ml_of([KITE, KITE[:-1]], 7)
    assert M.lambda2(ml, 0.01) < 2 * 0.01 * (1 - 1e-3)
    assert M.layer_components(ml) == {"L1": 1, "L2": 2}
    assert math.isnan(M.omega_star(ml))


def test_omega_star_is_not_defined_when_a_layer_has_two_components():
    ml = ml_of([TWO_TRIANGLES + [(2, 3)], TWO_TRIANGLES], 6)
    assert M.layer_components(ml) == {"L1": 1, "L2": 2}
    assert math.isnan(M.omega_star(ml))


def test_participation_is_one_with_equal_degrees():
    ml = ml_of([KITE, KITE], 7)
    df, _ = M.node_table(ml, 1.0)
    np.testing.assert_allclose(df["Participation"], 1.0)
    assert (df["Shared neighbors"] == df["Degree L1"]).all()


def test_participation_is_zero_in_one_layer():
    ml = ml_of([[(0, 1), (1, 2)], [(1, 2)]], 3)
    df, _ = M.node_table(ml, 1.0)
    assert df.loc[0, "Participation"] == 0.0


def test_two_triangles_are_two_coherent_communities():
    two = [(0, 1), (1, 2), (0, 2), (3, 4), (4, 5), (3, 5), (2, 3)]
    ml = ml_of([two, two], 6)
    r = mucha(ml, 1.0, runs=5, seed=1)
    assert r["n_communities"] == 2
    assert r["coherent"].all()
    assert set(r["membership"][0, :3]) != set(r["membership"][0, 3:])


def test_omega_scan_rows():
    two = [(0, 1), (1, 2), (0, 2), (3, 4), (4, 5), (3, 5), (2, 3)]
    df = omega_scan(ml_of([two, two], 6), [0.1, 1.0], runs=3, seed=0)
    assert list(df["Omega"]) == [0.1, 1.0] and (df["Communities"] >= 1).all()


def test_largest_viable_cluster_hand_case():
    # layer 1 path 0-1-2-3, layer 2 edges 0-1 and 2-3: connected in both only within {0,1} or {2,3}
    ml = ml_of([[(0, 1), (1, 2), (2, 3)], [(0, 1), (2, 3)]], 4)
    assert M.largest_viable_cluster(ml, np.arange(4)) == 2
    curve = M.removal_curve(ml, [0, 1, 2, 3])
    assert curve["LVC"][0] == 0.5 and curve["L1"][0] == 1.0 and curve["Aggregate"][0] == 1.0


def test_percolation_reproducible():
    ml = ml_of([KITE, [(0, 6), (1, 5), (2, 4), (3, 6), (0, 3), (4, 5)]], 7)
    v = M.versatility(ml, 1.0)["eigenvector"]
    a = M.percolation(ml, v, runs=4, seed=3)
    b = M.percolation(ml, v, runs=4, seed=3)
    assert a["curves"]["Random"]["LVC"] == b["curves"]["Random"]["LVC"]
    assert list(a["fc"]["Order"]) == ["Eigenvector versatility", "Overlapping degree", "Aggregate degree", "Random"]


def test_describe_tables():
    ml = ml_of([KITE, [(0, 6), (1, 5), (2, 4), (3, 6), (0, 3)]], 7)
    lt = M.layer_table(ml)
    assert list(lt["Edges"]) == [8, 5]
    pt = M.pair_table(ml)
    assert pt.loc[0, "Shared edges"] == 0 and pt.loc[0, "Edge Jaccard"] == 0
    red = M.reducibility(ml)
    assert len(red["q"]) == 2 and red["q"][-1] == pytest.approx(0)


def test_lmax_normalization_balances_dominance():
    # a dense layer would dominate the eigenvector; normalized, both count
    dense = [(i, j) for i in range(7) for j in range(i + 1, 7) if (i + j) % 3]
    ml = ml_of([dense, KITE], 7)
    raw = M.versatility(ml, 0.01)["eigenvector"]
    np.testing.assert_allclose(raw, M.max_norm(M.leading_eigvec(ml.A[0])[0]), atol=1e-2)
    norm = M.versatility(ml, 0.01, "lmax")["eigenvector"]
    assert not np.allclose(norm, raw, atol=1e-2)
