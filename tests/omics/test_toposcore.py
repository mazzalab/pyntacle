"""TOPOSCORE (pyntacle omics metagenomics --method toposcore).

Each step is checked against its definition in Derosa et al. 2024 (Cell
187:3373-3389) or against the library that implements the statistic; the
pipeline is checked end to end on abundances with two planted
species-interacting groups and a survival outcome that depends on them.
"""
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")
pytest.importorskip("statsmodels")

from scipy.stats import fisher_exact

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
def test_dichotomise_is_above_median_or_presence():
    rel = pd.DataFrame({"a": [0.1, 0.2, 0.3, 0.4], "b": [0, 0, 0, 0.5]})
    high, coding = tp.dichotomise(rel)
    assert high["a"].tolist() == [False, False, True, True]          # median 0.25
    assert high["b"].tolist() == [False, False, False, True]         # median 0: present vs absent
    assert coding.to_dict() == {"a": "median", "b": "presence"}


def test_taxon_names_match_across_conventions():
    feats = ["s__Akkermansia_muciniphila", "s__Bacteroides_caccae", "g__Blautia"]
    found = tp.match_taxa(["Akkermansia muciniphila", "s__Bacteroides_caccae", "Alistipes senegalensis"], feats)
    assert found == {"Akkermansia muciniphila": "s__Akkermansia_muciniphila",
                     "s__Bacteroides_caccae": "s__Bacteroides_caccae"}


def test_cox_screen_matches_statsmodels_and_classifies_by_band():
    from statsmodels.duration.hazard_regression import PHReg
    X, meta = planted()
    high, _ = tp.dichotomise(tp._shares(X))
    out = tp.screen(high, survival(meta))
    fit = PHReg(meta["os"].values, high[["Risk_0"]].astype(float).values,
                status=meta["dead"].values, ties="efron").fit()
    assert out.loc["Risk_0", "effect"] == pytest.approx(np.exp(fit.params[0]))
    assert out.loc["Risk_0", "p_value"] == pytest.approx(fit.pvalues[0])
    assert (out.loc[[f"Risk_{i}" for i in range(8)], "direction"] == "risk").all()
    assert (out.loc[[f"Prot_{i}" for i in range(8)], "direction"] == "protective").all()
    band = out["effect"].between(0.80, 1.25, inclusive="neither")
    assert (out.loc[band, "direction"] == "neutral").all()


def test_group_screen_is_fisher_on_the_two_groups():
    X, meta = planted()
    high, _ = tp.dichotomise(tp._shares(X))
    bad = meta["resp"] == "NR"
    out = tp.screen(high, tp.Outcome("groups", unfavourable=bad, groups=("NR", "R")))
    x = high["Risk_0"].values
    t = [[np.sum(x & bad), np.sum(x & ~bad)], [np.sum(~x & bad), np.sum(~x & ~bad)]]
    odds, p = fisher_exact(t)
    assert out.loc["Risk_0", ["effect", "p_value"]].tolist() == pytest.approx([odds, p])
    assert out.loc["Risk_0", "direction"] == "risk" and out.loc["Prot_0", "direction"] == "protective"


def test_cooccurrence_score_and_bonferroni():
    present = pd.DataFrame({"a": [1, 1, 1, 1, 0, 0, 0, 0] * 5, "b": [1, 1, 1, 1, 0, 0, 0, 0] * 5,
                            "c": [0, 0, 0, 0, 1, 1, 1, 1] * 5, "d": [1, 0] * 20}).astype(bool)
    edges, m, floored = tp.cooccurrence(present)
    assert m == 6 and floored == 0
    e = {(s, t): w for s, t, w in zip(edges["source"], edges["target"], edges["score"])}
    _, p = fisher_exact([[20, 0], [0, 20]])
    assert e[("a", "b")] == pytest.approx(-np.log10(p)) and e[("a", "c")] == pytest.approx(np.log10(p))
    assert not any("d" in k for k in e)                          # independent of the others
    assert (edges["p_bonferroni"] == np.minimum(edges["p_value"] * m, 1)).all()


def test_ward_clusters_split_two_guilds_and_are_numbered_in_dendrogram_order():
    rows = []
    for g in ("x", "y"):
        members = [g + str(i) for i in range(4)]
        rows += [(a, b, 5.0) for i, a in enumerate(members) for b in members[i + 1:]]
    rows += [("x0", "y0", -5.0), ("x1", "y1", -5.0)]
    edges = pd.DataFrame(rows, columns=["source", "target", "score"])
    cl, k = tp.ward_clusters(edges, 2)
    assert k == 2 and cl.nunique() == 2
    assert cl[[f"x{i}" for i in range(4)]].nunique() == 1 and cl["x0"] != cl["y0"]
    shuffled, _ = tp.ward_clusters(edges.sample(frac=1, random_state=3), 2)
    assert shuffled.equals(cl)


def test_signatures_follow_purity():
    clusters = pd.Series(["C1"] * 10 + ["C2"] * 4, index=[f"t{i}" for i in range(14)])
    direction = ["risk"] * 9 + ["protective"] + ["protective"] * 3 + ["risk"]
    screened = pd.DataFrame({"direction": direction}, index=clusters.index)
    table, sig = tp.assign_signatures(clusters, screened, purity=0.90)
    assert table.loc["C1", "signature"] == "SIG1" and table.loc["C2", "signature"] == ""
    assert set(sig) == {"SIG1"} and len(sig) == 10
    table, _ = tp.assign_signatures(clusters, screened, purity=0.75)
    assert table.loc["C2", "signature"] == "SIG2"


def test_s_score_is_the_paper_formula():
    sig = pd.Series(["SIG1", "SIG1", "SIG2", "SIG2", "SIG2"], index=["r1", "r2", "p1", "p2", "p3"])
    rel = pd.DataFrame({"r1": [1, 1, 0], "r2": [1, 0, 0], "p1": [0, 1, 1], "p2": [0, 1, 1],
                        "p3": [0, 0, 1]}, index=["all_sig1", "mixed", "all_sig2"], dtype=float)
    s = tp.s_score(rel, sig)
    assert s["S"].tolist() == pytest.approx([0.0, (2 / 3 - 1 / 2 + 1) / 2, 1.0])
    # a signature taxon missing from the table counts as absent
    assert tp.s_score(rel.drop(columns="p3"), sig)["S"]["all_sig2"] == pytest.approx((2 / 3 + 1) / 2)


def test_youden_takes_the_two_highest_local_maxima():
    S = pd.Series([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8])
    y = pd.Series([1, 1, 0, 1, 1, 0, 0, 0])
    curve, cut = tp.youden(S, y)
    J = curve.set_index("threshold")["youden"]
    assert J[0.2] == pytest.approx(0.5) and J[0.5] == pytest.approx(0.75)
    assert cut == (0.2, 0.5) and curve["local_max"].sum() == 2
    assert tp.youden(S, pd.Series([1.0] * 8))[1] is None          # a single class: no cut-off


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


# ---------------------------------------------------------------- pipeline
def test_build_recovers_the_planted_signatures():
    X, meta = planted()
    prov = Provenance("metagenomics")
    res = tp.build(X, survival(meta), prov=prov, user_set=frozenset({"purity"}))
    sig = res["signature"]
    assert set(sig.index[sig == "SIG1"]) == {f"Risk_{i}" for i in range(8)}
    assert set(sig.index[sig == "SIG2"]) == {f"Prot_{i}" for i in range(8)}
    assert "Akkermansia_muciniphila" not in res["filter"].index          # excluded, as in the paper
    kinds = {v["name"]: v["kind"] for v in prov.values}
    assert kinds["purity"] == "user" and kinds["hr_band"] == "default" and kinds["cutoffs"] == "data-driven"
    sc = res["scores"]
    assert sc["S"].between(0, 1).all() and set(sc["toposcore"]) <= {"SIG1+", "SIG2+"}
    assert tp.auc(sc["S"], sc["endpoint"]) > 0.65


def test_score_with_a_built_signature_reproduces_the_build():
    X, meta = planted()
    built = tp.build(X, survival(meta), prov=Provenance("metagenomics"), cutoffs=(0.4, 0.6))
    again = tp.score(X, built["signature"], (0.4, 0.6), prov=Provenance("metagenomics"))["scores"]
    pd.testing.assert_series_equal(built["scores"]["S"], again["S"])
    assert (built["scores"]["toposcore"] == again["toposcore"]).all()


def test_build_without_signature_reports_and_stops_before_the_score():
    X, meta = planted()
    prov = Provenance("metagenomics")
    res = tp.build(X, survival(meta), prov=prov, purity=1.0, n_clusters=1)
    assert "scores" not in res and any("--purity" in w for w in prov.warnings)


# ---------------------------------------------------------------- command line
def _files(tmp_path):
    X, meta = planted()
    X.index = [AKK if i.startswith("Akkermansia") else LINEAGE + i for i in X.index]
    X.index.name = "clade_name"
    X.to_csv(tmp_path / "ab.tsv", sep="\t")
    meta.to_csv(tmp_path / "meta.tsv", sep="\t")


def _run(*args):
    return subprocess.run([sys.executable, MAIN, "omics", "metagenomics", "--method", "toposcore"] + list(args),
                          capture_output=True, text=True)


def test_cli_builds_then_scores_with_the_signature(tmp_path):
    _files(tmp_path)
    ab, meta, out = str(tmp_path / "ab.tsv"), str(tmp_path / "meta.tsv"), tmp_path / "out"
    r = _run("-i", ab, "-m", meta, "--time", "os", "--event", "dead", "--rank", "species", "-o", str(out))
    assert r.returncode == 0, r.stderr + r.stdout
    for f in ("filter", "clusters", "signature", "cutoffs", "scores"):
        assert (out / f"ab_toposcore_{f}.tsv").exists(), f
    assert (out / "ab_toposcore.tsv").exists() and (out / "ab_toposcore.graphml").exists()
    assert "HR" in pd.read_csv(out / "ab_toposcore_filter.tsv", sep="\t").columns
    report = pd.read_csv(out / "ab_report.tsv", sep="\t").set_index("name")
    low, high = map(float, report.loc["cutoffs", "value"].split(","))
    r = _run("-i", ab, "--signature", str(out / "ab_toposcore_signature.tsv"), "--cutoffs", f"{low},{high}",
             "--rank", "species", "-o", str(tmp_path / "scored"))
    assert r.returncode == 0, r.stderr + r.stdout
    a = pd.read_csv(out / "ab_toposcore_scores.tsv", sep="\t", index_col=0)
    b = pd.read_csv(tmp_path / "scored" / "ab_toposcore_scores.tsv", sep="\t", index_col=0)
    assert np.allclose(a["S"], b["S"]) and (a["toposcore"] == b["toposcore"]).all()


def test_cli_two_groups(tmp_path):
    _files(tmp_path)
    r = _run("-i", str(tmp_path / "ab.tsv"), "-m", str(tmp_path / "meta.tsv"), "--group-col", "resp",
             "--groups", "NR,R", "--rank", "species", "-o", str(tmp_path / "o"))
    assert r.returncode == 0, r.stderr + r.stdout
    f = pd.read_csv(tmp_path / "o" / "ab_toposcore_filter.tsv", sep="\t", index_col=0)
    assert "OR" in f.columns and f.loc["s__Risk_0", "direction"] == "risk"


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
    ([], "builds a signature from an outcome"),
    (["-m", "META", "--time", "os"], "--time and --event go together"),
    (["-m", "META", "--time", "os", "--event", "dead", "--group-col", "resp", "--groups", "NR,R"],
     "two different outcomes"),
    (["-m", "META", "--group-col", "resp"], "--groups UNFAVOURABLE,FAVOURABLE"),
    (["-m", "META", "--group-col", "resp", "--groups", "NR,R", "--covariates", "age"], "need --time and --event"),
    (["-m", "META", "--group-col", "resp", "--groups", "NR,R", "--landmark", "6"], "--landmark needs --time"),
    (["-m", "META", "--time", "os", "--event", "dead", "--n-sub", "5"], "only applies to --method glasso"),
    (["-m", "META", "--time", "os", "--event", "dead", "--seed", "1"], "only applies to --method glasso"),
    (["-m", "META", "--time", "os", "--event", "dead", "--prevalence", "auto"], "--prevalence auto applies"),
    (["--signature", "SIG"], "--signature needs --cutoffs"),
    (["--signature", "SIG", "--cutoffs", "0.4,0.6", "--clusters", "3"], "not to --signature"),
    (["-m", "META", "--time", "os", "--event", "dead", "--hr-band", "1.2,0.8"], "0 < LOW <= 1 <= HIGH"),
    (["-m", "META", "--time", "os", "--event", "dead", "--cutoffs", "0.7,1.2"], "0 <= LOW <= HIGH <= 1"),
    (["-m", "META", "--time", "os", "--event", "resp"], "must be 1/0 or True/False"),
    (["-m", "META", "--group-col", "resp", "--groups", "NR,CR"], "--groups not found in column 'resp': CR"),
])
def test_cli_refuses_wrong_options(tmp_path, extra, message):
    _files(tmp_path)
    sub = {"META": str(tmp_path / "meta.tsv"), "SIG": str(tmp_path / "sig.tsv")}
    r = _run("-i", str(tmp_path / "ab.tsv"), "--rank", "species", "-o", str(tmp_path / "o"),
             *[sub.get(a, a) for a in extra])
    assert r.returncode != 0 and message in (r.stderr + r.stdout), r.stderr + r.stdout


def test_cli_toposcore_options_refused_with_glasso(tmp_path):
    _files(tmp_path)
    r = subprocess.run([sys.executable, MAIN, "omics", "metagenomics", "-i", str(tmp_path / "ab.tsv"),
                        "-m", str(tmp_path / "meta.tsv"), "--group-col", "resp", "--clusters", "3",
                        "-o", str(tmp_path / "o")], capture_output=True, text=True)
    assert r.returncode != 0 and "--clusters only applies to --method toposcore" in r.stderr + r.stdout
