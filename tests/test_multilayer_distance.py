"""Physical distances d_c of a multilayer network: compiled kernel against the
Python reference, and hand-checked toy cases."""
import itertools
import math

import numpy as np
import pytest

from pyntacle.multilayer.distance import (supra_edges, distances_py, df_sets_py, df_from_matrix)
from pyntacle._ext.multilayer_metrics import ml_distances, ml_df_sets, ml_df_bruteforce

# layer 1: path 0-1-2-3; layer 2: the single edge 0-3
TOY_EDGES = [np.array([[0, 1], [1, 2], [2, 3]]), np.array([[0, 3]])]
TOY_LEN = [np.ones(3), np.ones(1)]


def kernel(c, edges=TOY_EDGES, lengths=TOY_LEN, n=4):
    e, w, L = supra_edges(edges, lengths, n, c)
    return ml_distances(e, w, n, L, 1)


def test_toy_switch_cost_one():
    D = kernel(1.0)
    assert D[0, 3] == 1.0          # the layer-2 edge
    assert D[1, 3] == 2.0          # 1-2-3 in layer 1 (via 0 and layer 2 costs 1+1+1)
    assert D[0, 0] == 0.0


def test_toy_switch_cost_inf_is_min_over_layers():
    D = kernel(math.inf)
    assert D[0, 3] == 1.0
    assert D[1, 3] == 2.0
    assert D[2, 0] == 2.0


def test_toy_switch_cost_zero_is_union():
    D = kernel(0.0)
    assert D[1, 3] == 2.0
    assert D[0, 3] == 1.0


def test_switch_cost_counts():
    # layer 1: 0-1, layer 2: 1-2: 0 reaches 2 only by changing layer at 1
    edges = [np.array([[0, 1]]), np.array([[1, 2]])]
    lengths = [np.ones(1), np.ones(1)]
    assert kernel(0.5, edges, lengths, 3)[0, 2] == 2.5
    assert math.isinf(kernel(math.inf, edges, lengths, 3)[0, 2])


def random_layers(seed, n=30, L=3, p=0.12, weighted=False):
    rng = np.random.default_rng(seed)
    E, W = [], []
    for _ in range(L):
        pairs = [(i, j) for i, j in itertools.combinations(range(n), 2) if rng.random() < p]
        E.append(np.array(pairs).reshape(-1, 2))
        W.append(rng.uniform(0.2, 3.0, len(pairs)) if weighted else np.ones(len(pairs)))
    return E, W


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("c", [0.0, 0.5, 1.0, math.inf])
def test_kernel_matches_python(seed, c):
    E, W = random_layers(seed, weighted=seed % 2 == 1)
    e, w, L = supra_edges(E, W, 30, c)
    np.testing.assert_allclose(ml_distances(e, w, 30, L, 2), distances_py(e, w, 30, L))


@pytest.mark.parametrize("seed", range(3))
def test_df_sets_match(seed):
    E, W = random_layers(seed, n=20)
    e, w, L = supra_edges(E, W, 20, 1.0)
    sets = np.array([[0, 1], [3, 7], [5, 19]], dtype=np.int32)
    np.testing.assert_allclose(ml_df_sets(e, w, 20, L, sets, 2), df_sets_py(e, w, 20, L, sets))


def test_df_disconnected_is_finite():
    # c = inf and two layers that never meet: unreachable pairs add nothing
    E = [np.array([[0, 1]]), np.array([[2, 3]])]
    e, w, L = supra_edges(E, [np.ones(1), np.ones(1)], 4, math.inf)
    score = ml_df_sets(e, w, 4, L, np.zeros((1, 0), dtype=np.int32), 1)[0]
    assert score == pytest.approx(1 - 4 / 12)


def test_bruteforce_reports_every_tie():
    # a 4-cycle in both layers: every single node is equally important
    cyc = np.array([[0, 1], [1, 2], [2, 3], [3, 0]])
    e, w, L = supra_edges([cyc, cyc], [np.ones(4), np.ones(4)], 4, 1.0)
    sets, n_opt, best = ml_df_bruteforce(e, w, 4, L, 1, 4, 2, 100)
    assert n_opt == 4 and sorted(sets) == [[0], [1], [2], [3]]
    # the score is the dF of a 3-node path
    assert best == pytest.approx(df_from_matrix(np.array([[0, 1, 2], [1, 0, 1], [2, 1, 0]], float)))


def test_bruteforce_matches_exhaustive_python():
    E, W = random_layers(11, n=12, p=0.25)
    e, w, L = supra_edges(E, W, 12, 1.0)
    combos = np.array(list(itertools.combinations(range(12), 2)), dtype=np.int32)
    ref = df_sets_py(e, w, 12, L, combos)
    sets, n_opt, best = ml_df_bruteforce(e, w, 12, L, 2, len(combos), 3, 100)
    assert best == pytest.approx(ref.max())
    expected = [list(c) for c, s in zip(combos.tolist(), ref) if abs(s - ref.max()) <= 1e-9]
    assert n_opt == len(expected) and sorted(sets) == sorted(expected)


def test_bruteforce_caps_the_list_but_counts_all():
    cyc = np.array([[i, (i + 1) % 8] for i in range(8)])
    e, w, L = supra_edges([cyc, cyc], [np.ones(8), np.ones(8)], 8, 1.0)
    sets, n_opt, _ = ml_df_bruteforce(e, w, 8, L, 1, 8, 2, 3)
    assert n_opt == 8 and len(sets) == 3
