"""Key players on the multilayer distance: engines agree, ties are all reported."""
import igraph as ig
import numpy as np
import pytest

from pyntacle.multilayer.layers import Multilayer
from pyntacle.multilayer.keyplayer import finder, info, per_layer_df


def ml_of(edge_lists, n):
    graphs = []
    for e in edge_lists:
        g = ig.Graph(n=n, edges=e)
        g.vs["name"] = [f"n{i}" for i in range(n)]
        graphs.append(g)
    return Multilayer.from_graphs(graphs, [f"L{i + 1}" for i in range(len(edge_lists))])


def random_ml(seed, n=14, L=3, p=0.25):
    rng = np.random.default_rng(seed)
    return ml_of([[(i, j) for i in range(n) for j in range(i + 1, n) if rng.random() < p] for _ in range(L)], n)


@pytest.mark.parametrize("seed", range(3))
def test_bruteforce_engines_agree(seed):
    ml = random_ml(seed)
    a = finder(ml, 2, "brute_force", 1.0, "cython", 2)
    b = finder(ml, 2, "brute_force", 1.0, "python")
    assert a["score"] == pytest.approx(b["score"])
    assert a["n_optimal"] == b["n_optimal"]
    assert sorted(a["sets"]) == sorted(b["sets"])


def test_greedy_finds_the_two_centres_of_a_star_of_stars():
    # centres 0 and 1, each with 4 leaves, joined to each other; same in both layers
    e = [(0, 1)] + [(0, i) for i in range(2, 6)] + [(1, i) for i in range(6, 10)]
    r = finder(ml_of([e, e], 10), 2, "greedy", 1.0, "cython", 1, seed=0)
    assert sorted(r["sets"][0]) == ["n0", "n1"]


def test_ties_are_counted():
    cyc = [(0, 1), (1, 2), (2, 3), (3, 0)]
    r = finder(ml_of([cyc, cyc], 4), 1)
    assert r["n_optimal"] == 4 and len(r["sets"]) == 4


def test_greedy_engines_agree_and_reproducible():
    ml = random_ml(5)
    a = finder(ml, 3, "greedy", 1.0, "cython", 1, seed=4)
    b = finder(ml, 3, "greedy", 1.0, "python", seed=4)
    assert a["sets"] == b["sets"]
    assert a["score"] == pytest.approx(b["score"])
    assert finder(ml, 3, "greedy", 1.0, "cython", 1, seed=4) == a


def test_info_and_per_layer():
    ml = random_ml(2)
    best = finder(ml, 2)
    assert info(ml, best["sets"][0]) == pytest.approx(best["score"])
    per = per_layer_df(ml, best["sets"][0])
    assert set(per) == {"L1", "L2", "L3", "Aggregate"}
    assert all(len(v) == 2 for v in per.values())


def test_k_too_large_and_unknown_nodes():
    ml = random_ml(1, n=5)
    with pytest.raises(ValueError, match="between 1 and 3"):
        finder(ml, 4)
    with pytest.raises(ValueError, match="not in any layer"):
        info(ml, ["zz"])
