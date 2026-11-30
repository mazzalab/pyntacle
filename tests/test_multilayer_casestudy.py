"""The multilayer case study of the paper: 51 TCGA COAD patients, layers of
variants (V), expression (R) and microbiome (M).

Runs only with PYNTACLE_ARTICLE_DIR pointing to the article folder:

    PYNTACLE_ARTICLE_DIR=/path/to/article_pynta pytest tests/test_multilayer_casestudy.py -v
"""
import math
import os

import igraph as ig
import pandas as pd
import pytest

from pyntacle.multilayer.layers import Multilayer
from pyntacle.multilayer import metrics as M
from pyntacle.multilayer.keyplayer import finder

ART = os.environ.get("PYNTACLE_ARTICLE_DIR", "")
RES = os.path.join(ART, "multilayer_51", "results")
pytestmark = pytest.mark.skipif(not os.path.isdir(RES),
                                reason="case-study test: set PYNTACLE_ARTICLE_DIR")


@pytest.fixture(scope="module")
def ml():
    graphs = []
    for layer in "VRM":
        e = pd.read_csv(os.path.join(RES, f"layer_{layer}.tsv"), sep="\t")
        graphs.append(ig.Graph.TupleList(zip(e.N1, e.N2)))
    return Multilayer.from_graphs(graphs, ["V", "R", "M"])


def test_size(ml):
    assert ml.n == 51 and [len(e) for e in ml.edges] == [168, 173, 200]


def test_omega_star(ml):
    assert M.omega_star(ml) == pytest.approx(0.3687, abs=1e-3)


@pytest.mark.parametrize("c", [0.0, 1.0, math.inf])
def test_best_pair(ml, c):
    r = finder(ml, 2, "brute_force", c, "cython", 2)
    assert sorted(r["sets"][0]) == ["TCGA-A6-2684", "TCGA-AA-A00N"]


def test_versatility_follows_the_microbiome(ml):
    v = M.versatility(ml, 1.0)["eigenvector"]
    dom = M.layer_dominance(ml, v)
    assert dom["M"] > 0.9 and dom["V"] < 0.5 and dom["R"] < 0.5
