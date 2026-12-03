"""TOPOSCORE (pyntacle omics metagenomics --method toposcore --signature FILE).

Pyntacle scores samples with a published signature. Each step is checked
against its definition in Derosa et al. 2024 (Cell 187:3373-3389) or against
the library that implements the statistic; the scoring is checked end to end
on abundances with two planted species-interacting groups, scored with their
true signature, and a survival outcome that depends on them.
"""
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")
pytest.importorskip("statsmodels")

from pyntacle.omics.metagenomics import toposcore as tp
from pyntacle.omics.provenance import Provenance

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
MAIN = os.path.join(ROOT, "pyntacle", "main.py")
LINEAGE = "k__Bacteria|p__Firmicutes|c__C|o__O|f__F|g__G|s__"
AKK = "k__Bacteria|p__Verrucomicrobia|c__V|o__V|f__V|g__Akkermansia|s__Akkermansia_muciniphila"


def planted(n=240, seed=0):
    """Taxa x samples (%), and the outcome: half of the samples are dysbiotic,
    where the 8 Risk taxa are present and the 8 Prot taxa absent (85% / 10%),
    and they die sooner; 10 Noise taxa and Akkermansia are unrelated."""
    rng = np.random.default_rng(seed)
    dys = rng.random(n) < 0.5
    rows = {}
    for name, where in (("Risk", dys), ("Prot", ~dys)):
        for i in range(8):
            on = (where & (rng.random(n) < 0.85)) | (~where & (rng.random(n) < 0.10))
            rows["{}_{}".format(name, i)] = np.where(on, rng.lognormal(0, 1, n), 0)
    for i in range(10):
        rows["Noise_{}".format(i)] = np.where(rng.random(n) < 0.5, rng.lognormal(0, 1, n), 0)
    rows["Akkermansia_muciniphila"] = np.where(rng.random(n) < 0.6, rng.lognormal(0, 1, n), 0)
    ids = ["p{}".format(i) for i in range(n)]
    X = pd.DataFrame(rows, index=ids).T
    X = X / X.sum() * 100
    t, c = rng.exponential(np.where(dys, 8, 30)), rng.uniform(5, 60, n)
    meta = pd.DataFrame({"os": np.minimum(t, c), "dead": (t <= c).astype(int),
                         "resp": np.where(dys, "NR", "R"), "age": rng.normal(60, 9, n)}, index=ids)
    return X, meta


def survival(meta, landmark=12.0):
    return tp.Outcome("survival", time=meta["os"], event=meta["dead"] == 1, landmark=landmark)


# ---------------------------------------------------------------- steps
def test_taxon_names_match_across_conventions():
    feats = ["s__Akkermansia_muciniphila", "s__Bacteroides_caccae", "g__Blautia"]
    found = tp.match_taxa(["Akkermansia muciniphila", "s__Bacteroides_caccae", "Alistipes senegalensis"], feats)
    assert found == {"Akkermansia muciniphila": "s__Akkermansia_muciniphila",
                     "s__Bacteroides_caccae": "s__Bacteroides_caccae"}


def test_s_score_is_the_paper_formula():
    sig = pd.Series(["SIG1", "SIG1", "SIG2", "SIG2", "SIG2"], index=["r1", "r2", "p1", "p2", "p3"])
    rel = pd.DataFrame({"r1": [1, 1, 0], "r2": [1, 0, 0], "p1": [0, 1, 1], "p2": [0, 1, 1],
                        "p3": [0, 0, 1]}, index=["all_sig1", "mixed", "all_sig2"], dtype=float)
    s = tp.s_score(rel, sig)
    assert s["S"].tolist() == pytest.approx([0.0, (2 / 3 - 1 / 2 + 1) / 2, 1.0])
    # a signature taxon missing from the table counts as absent
    assert tp.s_score(rel.drop(columns="p3"), sig)["S"]["all_sig2"] == pytest.approx((2 / 3 + 1) / 2)


def test_classify_zones_and_akkermansia_rule():
    scores = pd.DataFrame({"S": [0.4, 0.6, 0.6, 0.6, 0.6, 0.9]})
    akk = pd.Series([3.0, 0.0, 2.0, 4.799, 4.8, 0.0])
    zone, cls = tp.classify(scores, (0.5351, 0.7911), akk)
    assert zone.tolist() == ["SIG1", "gray", "gray", "gray", "gray", "SIG2"]
    assert cls.tolist() == ["SIG1+", "SIG1+", "SIG2+", "SIG2+", "SIG1+", "SIG2+"]
    assert tp.classify(scores, (0.5351, 0.7911))[1].tolist()[1] == "gray"


def test_auc_is_the_roc_area_of_s():
    from sklearn.metrics import roc_auc_score
    rng = np.random.default_rng(1)
    y = pd.Series(rng.integers(0, 2, 60).astype(float))
    S = pd.Series(rng.random(60) - 0.3 * y)
    assert tp.auc(S, y) == pytest.approx(roc_auc_score(y, -S))


# ---------------------------------------------------------------- scoring
TRUE_SIGNATURE = pd.Series(["SIG1"] * 8 + ["SIG2"] * 8,
                           index=[f"Risk_{i}" for i in range(8)] + [f"Prot_{i}" for i in range(8)])


def test_score_uses_the_paper_cutoffs_by_default():
    X, meta = planted()
    prov = Provenance("metagenomics")
    sc = tp.score(X, TRUE_SIGNATURE, prov=prov, outcome=survival(meta))["scores"]
    rec = {v["name"]: v for v in prov.values}
    assert rec["cutoffs"]["value"] == "0.5351,0.7911" and rec["cutoffs"]["kind"] == "default"
    assert sc["S"].between(0, 1).all() and set(sc["toposcore"]) <= {"SIG1+", "SIG2+"}
    assert tp.auc(sc["S"], sc["endpoint"]) > 0.65 and rec["auc_S"]["value"] > 0.65


def test_score_with_given_cutoffs_records_them_as_user():
    X, meta = planted()
    prov = Provenance("metagenomics")
    sc = tp.score(X, TRUE_SIGNATURE, (0.4, 0.6), prov=prov, user_set=frozenset({"cutoffs"}))["scores"]
    rec = {v["name"]: v for v in prov.values}
    assert rec["cutoffs"]["value"] == "0.4000,0.6000" and rec["cutoffs"]["kind"] == "user"
    assert "endpoint" not in sc.columns                       # no outcome: scores only


def test_cooccurrence_is_fisher_on_presence_with_bonferroni():
    # brute force: every pair, Fisher's exact test, -log10(p) x sign(ad - bc), Bonferroni over the pairs
    from scipy.stats import fisher_exact
    rng = np.random.default_rng(5)
    base = rng.random(60) < 0.5
    P = pd.DataFrame({"a": base, "b": base ^ (rng.random(60) < 0.1), "c": ~base ^ (rng.random(60) < 0.1),
                      "d": rng.random(60) < 0.5})
    edges, m, floored = tp.cooccurrence(P, alpha=0.05)
    assert m == 6 and floored == 0
    expected = {}
    for i, x in enumerate(P.columns):
        for y in P.columns[i + 1:]:
            a = int((P[x] & P[y]).sum()); b = int(P[x].sum()) - a; c = int(P[y].sum()) - a; d = 60 - a - b - c
            pv = fisher_exact([[a, b], [c, d]])[1]
            if pv * 6 <= 0.05 and a * d != b * c:
                expected[(x, y)] = (-np.log10(pv) * np.sign(a * d - b * c), a)
    got = {(s_, t_): (sc, n) for s_, t_, sc, n in zip(edges["source"], edges["target"], edges["score"],
                                                      edges["n_copresent"])}
    assert got.keys() == expected.keys() and {("a", "b"), ("a", "c"), ("b", "c")} <= set(got)
    for k in got:
        assert got[k][0] == pytest.approx(expected[k][0]) and got[k][1] == expected[k][1]
    assert got[("a", "b")][0] > 0 and got[("a", "c")][0] < 0          # co-occurrence, co-exclusion


def test_signature_network_separates_the_planted_groups():
    # planted: the Risk taxa appear together, the Prot taxa together, and the two groups exclude each other
    X, _ = planted()
    prov = Provenance("metagenomics")
    edges, nodes, summary = tp.score(X, TRUE_SIGNATURE, prov=prov)["network"]
    assert set(nodes.index) == set(TRUE_SIGNATURE.index)               # Noise and Akkermansia are not nodes
    assert (nodes["signature"] == TRUE_SIGNATURE.reindex(nodes.index)).all()
    for k in ("SIG1-SIG1", "SIG2-SIG2"):
        assert summary.loc[k, "edges"] > 0 and summary.loc[k, "cooccurrence"] == summary.loc[k, "edges"]
    assert summary.loc["SIG1-SIG2", "edges"] > 0
    assert summary.loc["SIG1-SIG2", "coexclusion"] == summary.loc["SIG1-SIG2", "edges"]
    assert summary["edges"].sum() == len(edges)
    rec = {v["name"]: v for v in prov.values}
    assert rec["edge_alpha"]["value"] == 0.05 and rec["edge_alpha"]["kind"] == "default"
    assert rec["n_tests"]["value"] == 16 * 15 // 2 and rec["n_taxa"]["value"] == 16
    assert "network" not in tp.score(X, TRUE_SIGNATURE, prov=Provenance("metagenomics"), network=False)


def test_signature_network_leaves_out_undetected_taxa():
    sig = pd.Series(["SIG1", "SIG1", "SIG2", "SIG2"], index=["r1", "r2", "p1", "p2"])
    rel = pd.DataFrame({"r1": [1, 1, 0, 0], "r2": [1, 1, 0, 0], "p1": [0, 0, 1, 1], "p2": [0, 0, 0, 0],
                        "x": [1, 1, 1, 1]}, index=list("wxyz"), dtype=float)
    prov = Provenance("metagenomics")
    edges, nodes, _ = tp.signature_network(rel, sig, prov, alpha=1.0)
    assert list(nodes.index) == ["r1", "r2", "p1"] and nodes["n_present"].tolist() == [2, 2, 2]
    assert any("detected in no sample" in w for w in prov.warnings)
    prov = Provenance("metagenomics")
    assert tp.signature_network(rel[["r1", "x"]], sig, prov) is None
    assert any("at least 2 signature taxa" in w for w in prov.warnings)


def test_figure_tells_drawn_from_detected_taxa(tmp_path):
    nodes = pd.DataFrame({"signature": ["SIG1", "SIG1", "SIG1", "SIG2"]}, index=["r1", "r2", "r3", "p1"])
    edges = pd.DataFrame({"source": ["r1", "r1"], "target": ["r2", "p1"], "score": [2.0, -3.0]})
    assert tp.legend_labels(edges, nodes) == ["SIG1: 2 drawn / 3 present", "SIG2: 1 drawn / 1 present",
                                              "co-occurrence: 1 edge", "co-exclusion: 1 edge"]
    edges.attrs.update(n_samples=10, alpha=0.05)
    out = tp.draw_network(edges, nodes, str(tmp_path / "net"))
    assert sorted(out) == ["figure_png", "figure_svg"] and all(os.path.getsize(p) > 0 for p in out.values())


def test_network_layout_is_reproducible():
    """igraph's layout draws from Python's random module: the same edges, in
    any order (e.g. read back from the edge list), must give the same
    positions whatever its state, and the state is left as found."""
    import random
    names = ["t{}".format(i) for i in range(12)]
    pairs = [(names[i], names[(i + k) % 12]) for i in range(12) for k in (1, 3)]
    edges = pd.DataFrame({"source": [a for a, _ in pairs], "target": [b for _, b in pairs],
                          "score": [2.0 if k % 3 else -2.0 for k in range(len(pairs))]})
    random.seed(1)
    n1, xy1 = tp.network_layout(edges)
    after = random.random()
    random.seed(2)
    n2, xy2 = tp.network_layout(edges)
    assert n1 == n2 == sorted(names) and np.array_equal(xy1, xy2)
    random.seed(1)
    assert random.random() == after
    shuffled = edges.sample(frac=1, random_state=3).rename(columns={"source": "target", "target": "source"})
    assert np.array_equal(tp.network_layout(shuffled)[1], xy1)


def test_the_module_builds_no_signature():
    for name in ("build", "screen", "dichotomise", "ward_clusters", "assign_signatures", "youden"):
        assert not hasattr(tp, name), name


# ---------------------------------------------------------------- command line
def _files(tmp_path):
    X, meta = planted()
    X.index = [AKK if i.startswith("Akkermansia") else LINEAGE + i for i in X.index]
    X.index.name = "clade_name"
    X.to_csv(tmp_path / "ab.tsv", sep="\t")
    meta.to_csv(tmp_path / "meta.tsv", sep="\t")
    TRUE_SIGNATURE.rename("signature").to_csv(tmp_path / "sig.tsv", sep="\t", index_label="taxon")


def _run(*args):
    return subprocess.run([sys.executable, MAIN, "omics", "metagenomics", "--method", "toposcore"] + list(args),
                          capture_output=True, text=True)


def test_cli_scores_with_the_signature(tmp_path):
    _files(tmp_path)
    ab, sig, out = str(tmp_path / "ab.tsv"), str(tmp_path / "sig.tsv"), tmp_path / "out"
    r = _run("-i", ab, "--signature", sig, "--rank", "species", "-o", str(out))
    assert r.returncode == 0, r.stderr + r.stdout
    assert sorted(os.listdir(out)) == ["ab_report.json", "ab_report.tsv", "ab_toposcore_cooccurrence.graphml",
                                       "ab_toposcore_cooccurrence.png", "ab_toposcore_cooccurrence.svg",
                                       "ab_toposcore_cooccurrence.tsv", "ab_toposcore_cooccurrence_summary.tsv",
                                       "ab_toposcore_scores.tsv"]
    report = pd.read_csv(out / "ab_report.tsv", sep="\t").set_index("name")
    assert report.loc["cutoffs", "value"] == "0.5351,0.7911" and report.loc["cutoffs", "kind"] == "default"
    sc = pd.read_csv(out / "ab_toposcore_scores.tsv", sep="\t", index_col=0)
    assert len(sc) == 240 and set(sc["toposcore"]) <= {"SIG1+", "SIG2+"}


@pytest.mark.parametrize("outcome", [["--time", "os", "--event", "dead"], ["--group-col", "resp", "--groups", "NR,R"]])
def test_cli_adds_the_auc_of_s_with_an_outcome(tmp_path, outcome):
    _files(tmp_path)
    out = tmp_path / "out"
    r = _run("-i", str(tmp_path / "ab.tsv"), "--signature", str(tmp_path / "sig.tsv"), "-m", str(tmp_path / "meta.tsv"),
             *outcome, "--rank", "species", "-o", str(out))
    assert r.returncode == 0, r.stderr + r.stdout
    report = pd.read_csv(out / "ab_report.tsv", sep="\t").set_index("name")
    assert float(report.loc["auc_S", "value"]) > 0.65
    assert "endpoint" in pd.read_csv(out / "ab_toposcore_scores.tsv", sep="\t", index_col=0).columns


def test_glasso_is_unchanged_by_the_new_method(tmp_path):
    _files(tmp_path)
    r = subprocess.run([sys.executable, MAIN, "omics", "metagenomics", "-i", str(tmp_path / "ab.tsv"),
                        "-m", str(tmp_path / "meta.tsv"), "--group-col", "resp", "--rank", "species",
                        "--n-sub", "5", "-o", str(tmp_path / "g")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    report = pd.read_csv(tmp_path / "g" / "ab_report.tsv", sep="\t").set_index("name")
    assert report.loc["prevalence", "kind"] == "data-driven"           # still 'auto'
    assert (tmp_path / "g" / "ab_nr.tsv").exists()


@pytest.mark.parametrize("extra,message", [
    ([], "needs --signature FILE"),
    (["-m", "META", "--time", "os"], "--signature FILE"),
    (["--signature", "SIG", "-m", "META", "--time", "os"], "--time and --event go together"),
    (["--signature", "SIG", "-m", "META", "--time", "os", "--event", "dead", "--group-col", "resp",
      "--groups", "NR,R"], "two different outcomes"),
    (["--signature", "SIG", "-m", "META", "--group-col", "resp"], "--groups UNFAVORABLE,FAVORABLE"),
    (["--signature", "SIG", "-m", "META", "--group-col", "resp", "--groups", "NR,R", "--landmark", "6"],
     "--landmark needs --time"),
    (["--signature", "SIG", "--n-sub", "5"], "only applies to --method glasso"),
    (["--signature", "SIG", "--seed", "1"], "only applies to --method glasso"),
    (["--signature", "SIG", "--prevalence", "auto"], "--prevalence only applies to --method glasso"),
    (["--signature", "SIG", "--prevalence", "0.2"], "--prevalence only applies to --method glasso"),
    (["--signature", "SIG", "--knn", "4"], "unrecognized arguments: --knn"),
    (["--signature", "SIG", "--edge-alpha", "0"], "a number in (0, 1]"),
    (["--signature", "SIG", "-m", "META", "--covariates", "age"], "only applies to the networks"),
    (["--signature", "SIG", "--save-stages"], "only applies to the networks"),
    (["--signature", "SIG", "--cutoffs", "0.7,1.2"], "0 <= LOW <= HIGH <= 1"),
    (["--signature", "SIG", "--hr-band", "0.8,1.25"], "unrecognized arguments: --hr-band"),
    (["--signature", "SIG", "-m", "META", "--time", "os", "--event", "resp"], "must be 1/0 or True/False"),
    (["--signature", "SIG", "-m", "META", "--group-col", "resp", "--groups", "NR,CR"],
     "--groups not found in column 'resp': CR"),
])
def test_cli_refuses_wrong_options(tmp_path, extra, message):
    _files(tmp_path)
    sub = {"META": str(tmp_path / "meta.tsv"), "SIG": str(tmp_path / "sig.tsv")}
    r = _run("-i", str(tmp_path / "ab.tsv"), "--rank", "species", "-o", str(tmp_path / "o"),
             *[sub.get(a, a) for a in extra])
    assert r.returncode != 0 and message in (r.stderr + r.stdout), r.stderr + r.stdout


def test_cli_cooccurrence_network_carries_the_signature(tmp_path):
    import igraph as ig
    _files(tmp_path)
    out = tmp_path / "out"
    r = _run("-i", str(tmp_path / "ab.tsv"), "--signature", str(tmp_path / "sig.tsv"), "--rank", "species",
             "--edge-alpha", "1", "-o", str(out))
    assert r.returncode == 0, r.stderr + r.stdout
    g = ig.Graph.Read_GraphML(str(out / "ab_toposcore_cooccurrence.graphml"))
    sig = {tp.taxon_key(k): v for k, v in TRUE_SIGNATURE.items()}
    assert g.vcount() == 16
    assert dict(zip(g.vs["name"], g.vs["signature"])) == {n: sig[tp.taxon_key(n)] for n in g.vs["name"]}
    report = pd.read_csv(out / "ab_report.tsv", sep="\t").set_index("name")
    assert report.loc["edge_alpha", "kind"] == "user"
    net = pd.read_csv(out / "ab_toposcore_cooccurrence.tsv", sep="\t")
    assert list(net.columns) == ["N1", "N2", "Weight"] and (net["Weight"] != 0).all()
    summary = pd.read_csv(out / "ab_toposcore_cooccurrence_summary.tsv", sep="\t", index_col=0)
    assert list(summary.index) == ["SIG1-SIG1", "SIG2-SIG2", "SIG1-SIG2"] and summary["edges"].sum() == len(net)


def test_cli_toposcore_options_refused_with_glasso(tmp_path):
    _files(tmp_path)
    r = subprocess.run([sys.executable, MAIN, "omics", "metagenomics", "-i", str(tmp_path / "ab.tsv"),
                        "-m", str(tmp_path / "meta.tsv"), "--group-col", "resp", "--cutoffs", "0.4,0.6",
                        "-o", str(tmp_path / "o")], capture_output=True, text=True)
    assert r.returncode != 0 and "--cutoffs only applies to --method toposcore" in r.stderr + r.stdout
    r = subprocess.run([sys.executable, MAIN, "omics", "metagenomics", "-i", str(tmp_path / "ab.tsv"),
                        "-m", str(tmp_path / "meta.tsv"), "--group-col", "resp", "--edge-alpha", "0.01",
                        "-o", str(tmp_path / "o")], capture_output=True, text=True)
    assert r.returncode != 0 and "--edge-alpha only applies to --method toposcore" in r.stderr + r.stdout
