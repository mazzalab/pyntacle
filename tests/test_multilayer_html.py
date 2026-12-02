"""HTML page of `pyntacle multilayer`: one self-contained file per subcommand."""
import json
import re

import igraph as ig
import numpy as np
import pandas as pd
import pytest

from pyntacle.multilayer.layers import Multilayer
from pyntacle.multilayer.report_html import write_html, _json, MAX_DRAWN


def tiny(names=("a", "b", "c", "d")):
    gs = []
    for e in ([(0, 1), (1, 2), (2, 3)], [(0, 2), (1, 3), (0, 3)]):
        g = ig.Graph(n=4, edges=e)
        g.vs["name"] = list(names)
        gs.append(g)
    return Multilayer.from_graphs(gs, ["L1", "L2"])


def base(ml):
    return {"layers": ml.layer_names, "files": ["l1.tsv", "l2.tsv"], "n": ml.n, "omega": 1.0,
            "omega_star": 0.4, "c": 1.0, "normalize": "none", "weights": "unweighted",
            "missing": ml.missing(), "layer_table": pd.DataFrame({"Layer": ["L1", "L2"], "x": [1, 2], "y": [1, 2],
                                                                 "Edges": [3, 3]}),
            "layout": [[0, 0], [1, 0], [0, 1], [1, 1]], "edges": [e.tolist() for e in ml.edges]}


def data_of(path):
    html = open(path, encoding="utf-8").read()
    return html, json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S).group(1))


def test_versatility_page(tmp_path):
    ml = tiny()
    p = dict(base(ml), nodes=pd.DataFrame({"Node": ml.names, "Eigenvector versatility": [1, .5, .5, np.nan]}),
             dominance={"L1": 0.95, "L2": 0.1, "Aggregate": 0.5})
    out = write_html("versatility", p, ml, str(tmp_path / "v.html"))
    html, d = data_of(out)
    assert "Multilayer Versatility Report" in html and "data:image/png;base64" in html
    assert d["sub"] == "versatility" and d["nodes"]["rows"][3][1] is None   # NaN -> null
    assert "https://" not in html.split("<script")[0] or "fonts" not in html  # no external assets


def test_script_close_in_names_is_escaped():
    s = _json({"names": ["</script><b>x"]})
    assert "</script>" not in s and json.loads(s)["names"] == ["</script><b>x"]


@pytest.mark.parametrize("sub", ["describe", "keyplayer", "communities", "percolation"])
def test_other_pages(tmp_path, sub):
    ml = tiny()
    p = base(ml)
    if sub == "describe":
        p.update(pairs=pd.DataFrame({"Layer A": ["L1"], "Layer B": ["L2"]}),
                 reducibility=pd.DataFrame({"Layers": [2, 1], "q": [0.1, 0.0]}),
                 curve=pd.DataFrame({"Omega": [0.1, 1], "Lambda2": [0.2, 1.0], "L x omega": [0.2, 2]}),
                 lambda2_mean=1.2)
    elif sub == "keyplayer":
        p.update(sets=pd.DataFrame({"SetID": [1], "Key-players": ["a,b"], "dF_c": [0.5]}),
                 per_layer=pd.DataFrame({"SetID": [1], "Network": ["L1"], "dF before": [.2], "dF after": [.5]}),
                 mode="brute_force")
    elif sub == "communities":
        p.update(communities=pd.DataFrame({"Node": ml.names, "Community L1": [1, 1, 2, 2],
                                           "Community L2": [1, 1, 2, 2], "Coherent": [True] * 4}), Q=0.3, scan=None)
    else:
        p.update(fc=pd.DataFrame({"Order": ["Random"], "fc LVC": [0.5]}),
                 curves={"Random": {"L1": [1, .5, .2, 0, 0], "LVC": [1, .5, 0, 0, 0]}}, orders={})
    html, d = data_of(write_html(sub, p, ml, str(tmp_path / f"{sub}.html")))
    assert d["sub"] == sub and d["names"] == ml.names


def test_large_network_drops_the_drawing(tmp_path, monkeypatch):
    import pyntacle.multilayer.report_html as R
    monkeypatch.setattr(R, "MAX_DRAWN", 3)
    ml = tiny()
    p = dict(base(ml), nodes=pd.DataFrame({"Node": ml.names, "Eigenvector versatility": [1, .5, .5, .2]}),
             dominance={"L1": 0.5, "L2": 0.1, "Aggregate": 0.5})
    _, d = data_of(R.write_html("versatility", p, ml, str(tmp_path / "v.html")))
    assert "layout" not in d and "edges" not in d
