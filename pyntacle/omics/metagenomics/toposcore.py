"""TOPOSCORE: species-interacting groups (SIGs) and a per-sample score.

Derosa L, Iebba V, Silva CAC et al. Custom scoring based on ecological
topology of gut microbiota associated with cancer immunotherapy outcome.
Cell 187:3373-3389 (2024), doi:10.1016/j.cell.2024.05.029. Every step and
default value below comes from its STAR Methods ("Building intestinal
communities (SIGs)", "Scoring system for each individual") and Figure 2C,
except where marked PYNTACLE: there the paper leaves a choice open or made
it by hand, and the rule used here is Pyntacle's.

build()   abundances + outcome -> filter -> co-occurrence network -> Ward
          clusters -> SIG1/SIG2 -> S score, cut-offs, TOPOSCORE class
score()   abundances + an existing signature and cut-offs -> S score, class
write()   the result of either, as files
"""
import os
import re
import warnings
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from .. import covariates as cov
from . import panel

# The paper's values
HR_BAND = (0.80, 1.25)            # taxa with HR <= 0.80 or >= 1.25 are kept
EDGE_ALPHA = 0.05                 # Bonferroni-corrected Fisher p of an edge
N_CLUSTERS = 7                    # Ward clusters, Manhattan distance
LANDMARK = 12.0                   # OS12: the endpoint of the cut-offs
EXCLUDE = ("Akkermansia muciniphila", "Alistipes senegalensis", "Bacteroides caccae")
RESCUE_TAXON = "Akkermansia muciniphila"
RESCUE_RANGE = (0.0, 4.8)         # percent; LOW < Akk < HIGH turns the gray zone into SIG2+
# PYNTACLE: the paper builds the SIGs from clusters chosen by inspection
PURITY = 0.90
# PYNTACLE: prevalence filter before the screen
PREVALENCE = 0.025

SIGNATURES = ("SIG1", "SIG2")


def taxon_key(name):
    """Comparable taxon name: rank prefix dropped, underscores as spaces, lower
    case ("s__Akkermansia_muciniphila" -> "akkermansia muciniphila")."""
    name = re.sub(r"^[a-z]__", "", str(name).strip())
    return re.sub(r"\s+", " ", name.replace("_", " ")).strip().lower()


def match_taxa(names, features):
    """{name: feature id} for the names found among the features, exact id
    first, then by taxon_key."""
    by_key = {}
    for f in features:
        by_key.setdefault(taxon_key(f), f)
    found = {}
    for n in names:
        if n in features:
            found[n] = n
        elif taxon_key(n) in by_key:
            found[n] = by_key[taxon_key(n)]
    return found


# ---------------------------------------------------------------- outcome
@dataclass
class Outcome:
    """Survival (time, event) or two groups (unfavourable flag)."""
    kind: str                               # "survival" or "groups"
    time: pd.Series = None
    event: pd.Series = None
    unfavourable: pd.Series = None          # bool, groups only
    groups: tuple = ()                      # (unfavourable, favourable) labels
    landmark: float = LANDMARK

    def samples(self):
        return (self.time if self.kind == "survival" else self.unfavourable).index

    def subset(self, ids):
        ids = set(ids)
        keep = [s for s in self.samples() if s in ids]
        if self.kind == "groups":
            return replace(self, unfavourable=self.unfavourable.loc[keep])
        return replace(self, time=self.time.loc[keep], event=self.event.loc[keep])

    def describe(self):
        if self.kind == "groups":
            n = int(self.unfavourable.sum())
            return "groups: {} (unfavourable) n={}, {} n={}".format(
                self.groups[0], n, self.groups[1], len(self.unfavourable) - n)
        return "survival: n={}, {} events, landmark {:g}".format(
            len(self.time), int(self.event.sum()), self.landmark)

    def endpoint(self):
        """1 = unfavourable, 0 = favourable, NaN = not evaluable. Survival: an
        event before the landmark is 1, a time at or past it is 0, a sample
        censored before it is NaN (PYNTACLE: left out of the cut-offs and the
        AUC only)."""
        if self.kind == "groups":
            return self.unfavourable.astype(float)
        y = pd.Series(np.nan, index=self.time.index)
        y[(self.time < self.landmark) & self.event] = 1.0
        y[self.time >= self.landmark] = 0.0
        return y

    def columns(self):
        if self.kind == "groups":
            return pd.DataFrame({"group": np.where(self.unfavourable, self.groups[0], self.groups[1])},
                                index=self.unfavourable.index)
        return pd.DataFrame({"time": self.time, "event": self.event.astype(int)})


# ---------------------------------------------------------------- filter
def dichotomise(rel):
    """High = above the taxon's median relative abundance. When the median is
    0 this is present (> 0) versus absent, the paper's coding for taxa absent
    from most samples; the coding is returned for the report."""
    med = rel.median(axis=0)
    return rel.gt(med, axis=1), pd.Series(np.where(med > 0, "median", "presence"), index=rel.columns)


def _cox(x, outcome, design):
    from statsmodels.duration.hazard_regression import PHReg
    exog = x.astype(float).to_frame("taxon")
    if design is not None:
        exog = pd.concat([exog, design.drop(columns="intercept")], axis=1)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fit = PHReg(outcome.time.values, exog.values, status=outcome.event.values.astype(int),
                    ties="efron").fit()
    b, se, p = float(fit.params[0]), float(fit.bse[0]), float(fit.pvalues[0])
    if not np.isfinite(b) or not np.isfinite(se):
        raise ValueError("non-finite estimate")
    note = "; ".join(sorted({str(w.message).split("\n")[0] for w in caught}))
    return np.exp(b), np.exp(b - 1.959964 * se), np.exp(b + 1.959964 * se), p, note


def _fisher_groups(x, outcome):
    from scipy.stats import fisher_exact
    from scipy.stats.contingency import odds_ratio
    bad = outcome.unfavourable.values
    t = np.array([[np.sum(x & bad), np.sum(x & ~bad)], [np.sum(~x & bad), np.sum(~x & ~bad)]])
    est, p = fisher_exact(t)
    if np.isnan(est):
        raise ValueError("odds ratio undefined")
    lo, hi = odds_ratio(t, kind="sample").confidence_interval(0.95)
    return float(est), float(lo), float(hi), float(p), ""


def screen(high, outcome, band=HR_BAND, design=None):
    """One model per taxon: Cox proportional hazards of the dichotomised taxon
    (Efron ties) for survival, Fisher's exact test against the two groups
    otherwise. Kept: effect <= band[0] or >= band[1]; there is no p-value
    threshold, as in the paper."""
    rows = []
    for taxon in high.columns:
        x = high[taxon].values
        try:
            effect, lo, hi, p, note = (_cox(high[taxon], outcome, design) if outcome.kind == "survival"
                                       else _fisher_groups(x, outcome))
        except Exception as exc:                       # singular, separated, undefined
            rows.append({"taxon": taxon, "effect": np.nan, "ci_low": np.nan, "ci_high": np.nan,
                         "p_value": np.nan, "direction": "not estimable", "note": str(exc)[:120]})
            continue
        direction = "risk" if effect >= band[1] else "protective" if effect <= band[0] else "neutral"
        rows.append({"taxon": taxon, "effect": effect, "ci_low": lo, "ci_high": hi, "p_value": p,
                     "direction": direction, "note": note})
    return pd.DataFrame(rows).set_index("taxon")


# ---------------------------------------------------------------- network
def cooccurrence(present, alpha=EDGE_ALPHA):
    """Fisher's exact test on the presence/absence 2x2 table of every pair,
    scored -log10(p) x sign(OR - 1): positive for co-occurrence, negative for
    co-exclusion. Kept when p x (number of pairs) <= alpha (Bonferroni). The
    sign of the sample odds ratio used here equals that of R's conditional
    estimate (both exceed 1 exactly when ad > bc)."""
    from scipy.stats import fisher_exact
    taxa = list(present.columns)
    P = present.values.astype(bool)
    n = P.shape[0]
    m = len(taxa) * (len(taxa) - 1) // 2
    cache, rows, floored = {}, [], 0
    for i in range(len(taxa)):
        for j in range(i + 1, len(taxa)):
            a = int(np.sum(P[:, i] & P[:, j]))
            b = int(P[:, i].sum()) - a
            c = int(P[:, j].sum()) - a
            d = n - a - b - c
            key = (a, b, c, d)
            if key not in cache:
                cache[key] = fisher_exact([[a, b], [c, d]])
            odds, p = cache[key]
            if min(p * m, 1.0) > alpha or a * d == b * c:
                continue
            if p == 0.0:
                p, floored = np.finfo(float).tiny, floored + 1
            rows.append({"source": taxa[i], "target": taxa[j],
                         "score": -np.log10(p) * np.sign(a * d - b * c),
                         "odds_ratio": float(odds), "p_value": float(p),
                         "p_bonferroni": min(float(p) * m, 1.0), "n_copresent": a})
    cols = ["source", "target", "score", "odds_ratio", "p_value", "p_bonferroni", "n_copresent"]
    return pd.DataFrame(rows, columns=cols), m, floored


def ward_clusters(edges, k=N_CLUSTERS):
    """Ward's method on the Manhattan distances between the rows of the signed
    score matrix of the connected taxa (PYNTACLE: the paper does not name the
    matrix it clusters). scipy's Ward update on given dissimilarities is R's
    hclust(method = "ward.D2") (Murtagh & Legendre 2014). Clusters are
    numbered C1, C2, ... in dendrogram order."""
    from scipy.cluster.hierarchy import fcluster, leaves_list, linkage
    from scipy.spatial.distance import pdist
    taxa = sorted(set(edges["source"]) | set(edges["target"]))
    if len(taxa) < 2:
        return pd.Series(dtype=object), 0
    idx = {t: i for i, t in enumerate(taxa)}
    M = np.zeros((len(taxa), len(taxa)))
    for s, t, w in zip(edges["source"], edges["target"], edges["score"]):
        M[idx[s], idx[t]] = M[idx[t], idx[s]] = w
    Z = linkage(pdist(M, "cityblock"), method="ward")
    k = min(k, len(taxa))
    raw = fcluster(Z, t=k, criterion="maxclust")
    order = {}
    for leaf in leaves_list(Z):
        order.setdefault(raw[leaf], len(order) + 1)
    return pd.Series(["C{}".format(order[c]) for c in raw], index=taxa, name="cluster"), k


def assign_signatures(clusters, screened, purity=PURITY):
    """A cluster joins SIG1 when at least `purity` of its taxa are risk taxa,
    SIG2 when at least `purity` are protective (PYNTACLE: in the paper SIG1 is
    the two clusters 95% made of taxa with HR >= 1.25, SIG2 the three clusters
    made only of taxa with HR <= 0.80, chosen by inspection)."""
    rows = []
    for c, members in clusters.groupby(clusters, sort=False):
        d = screened.loc[members.index, "direction"]
        share_r, share_p = float((d == "risk").mean()), float((d == "protective").mean())
        sig = "SIG1" if share_r >= purity else "SIG2" if share_p >= purity else ""
        rows.append({"cluster": c, "n_taxa": len(members), "n_risk": int((d == "risk").sum()),
                     "n_protective": int((d == "protective").sum()), "share_risk": share_r,
                     "share_protective": share_p, "signature": sig})
    table = pd.DataFrame(rows).set_index("cluster")
    table = table.loc[sorted(table.index, key=lambda c: int(c[1:]))]
    signature = clusters.map(table["signature"]).loc[lambda s: s != ""]
    return table, signature


# ---------------------------------------------------------------- score
def s_score(rel, signature):
    """S = (#SIG2 present / |SIG2| - #SIG1 present / |SIG1| + 1) / 2, in [0, 1];
    present = relative abundance > 0. A signature taxon missing from the table
    counts as absent."""
    out = pd.DataFrame(index=rel.index)
    for sig in SIGNATURES:
        taxa = [t for t in signature.index[signature == sig] if t in rel.columns]
        out["n_" + sig] = (rel[taxa] > 0).sum(axis=1) if taxa else 0
    n1, n2 = int((signature == "SIG1").sum()), int((signature == "SIG2").sum())
    out["S"] = (out["n_SIG2"] / n2 - out["n_SIG1"] / n1 + 1) / 2
    return out


def youden(S, y):
    """Youden's J = sensitivity + specificity - 1 at every observed S, a sample
    being called unfavourable when S <= threshold. The paper's cut-offs are two
    local maxima of J; PYNTACLE: the two highest local maxima (after merging
    runs of equal J), lower one first."""
    keep = y.notna()
    S, y = S[keep], y[keep].astype(int)
    bad, good = S[y == 1].values, S[y == 0].values
    th = np.unique(S.values)
    if len(bad) == 0 or len(good) == 0:
        return pd.DataFrame(columns=["threshold", "sensitivity", "specificity", "youden", "local_max"]), None
    sens = np.array([(bad <= c).mean() for c in th])
    spec = np.array([(good > c).mean() for c in th])
    curve = pd.DataFrame({"threshold": th, "sensitivity": sens, "specificity": spec,
                          "youden": sens + spec - 1})
    J = curve["youden"].round(12).values
    runs = [0] + [i for i in range(1, len(J)) if J[i] != J[i - 1]]        # first index of each run
    peaks = [r for k, r in enumerate(runs)
             if (k == 0 or J[r] > J[runs[k - 1]]) and (k == len(runs) - 1 or J[r] > J[runs[k + 1]])]
    curve["local_max"] = False
    curve.loc[peaks, "local_max"] = True
    top = sorted(sorted(peaks, key=lambda i: (-J[i], th[i]))[:2])
    return curve, (float(th[top[0]]), float(th[top[-1]])) if top else None


def classify(scores, cutoffs, rescue_pct=None, rescue_range=RESCUE_RANGE):
    """Zone SIG1 if S <= low, SIG2 if S >= high, gray otherwise; the gray zone
    becomes SIG2+ when LOW < rescue taxon % < HIGH and SIG1+ otherwise (Figure
    2C of the paper: 0 < Akk <= 4.799 against Akk = 0 or >= 4.8). Without a
    rescue taxon the gray zone stays gray."""
    low, high = cutoffs
    S = scores["S"]
    zone = pd.Series(np.where(S <= low, "SIG1", np.where(S >= high, "SIG2", "gray")), index=S.index)
    cls = zone.map({"SIG1": "SIG1+", "SIG2": "SIG2+", "gray": "gray"})
    if rescue_pct is not None:
        normal = (rescue_pct > rescue_range[0]) & (rescue_pct < rescue_range[1])
        gray = zone == "gray"
        cls[gray] = np.where(normal[gray], "SIG2+", "SIG1+")
    return zone, cls


def auc(S, y):
    """Probability that a favourable sample has a higher S than an unfavourable
    one (ties count one half): the ROC area of S as a predictor."""
    from scipy.stats import mannwhitneyu
    keep = y.notna()
    good, bad = S[keep & (y == 0)], S[keep & (y == 1)]
    if len(good) == 0 or len(bad) == 0:
        return None
    return float(mannwhitneyu(good, bad).statistic / (len(good) * len(bad)))


# ---------------------------------------------------------------- pipelines
def _shares(X):
    """Samples x taxa, as a share of each sample's total (any input unit)."""
    A = X.T.astype(float)
    if (A.values < 0).any():
        raise SystemExit("ERROR: negative values in the table: it looks log- or CLR-transformed. "
                         "Pass relative abundances or counts.")
    return A.div(A.sum(axis=1).where(lambda t: t > 0), axis=0).fillna(0.0)


def _record(prov, step, params, user_set):
    for name, value in params.items():
        prov.record(step, name, value, "user" if name in user_set else "default")


def _rescue(rel, prov, rescue_taxon, rescue_range):
    if rescue_taxon is None:
        prov.record("score", "rescue_taxon", "none", "user", "the gray zone is not split")
        return None, None
    hit = match_taxa([rescue_taxon], list(rel.columns)).get(rescue_taxon)
    if hit is None:
        prov.warn("rescue taxon {!r} not in the table: the gray zone stays gray".format(rescue_taxon))
        return None, None
    prov.record("score", "rescue_feature", hit, "data-driven",
                "range {}-{}% of the sample total".format(*rescue_range))
    return hit, 100 * rel[hit]


def _finish(rel, signature, cutoffs, outcome, prov, rescue_taxon, rescue_range, result):
    scores = s_score(rel, signature)
    _, pct = _rescue(rel, prov, rescue_taxon, rescue_range)
    if pct is not None:
        scores["rescue_percent"] = pct
    if cutoffs is not None:
        scores["zone"], scores["toposcore"] = classify(scores, cutoffs, pct, rescue_range)
        for cls, n in scores["toposcore"].value_counts().items():
            prov.record("score", "n_" + cls, int(n), "data-driven")
    if outcome is not None:
        y = outcome.endpoint().reindex(scores.index)
        scores = scores.join(outcome.columns())
        scores["endpoint"] = y
        a = auc(scores["S"], y)
        if a is not None:
            prov.record("score", "auc_S", round(a, 4), "data-driven",
                        "ROC area of S for the endpoint; {} evaluable samples".format(int(y.notna().sum())))
    result["scores"] = scores
    return result


def build(X, outcome, *, prov, prevalence=PREVALENCE, band=HR_BAND, exclude=EXCLUDE,
          edge_alpha=EDGE_ALPHA, n_clusters=N_CLUSTERS, purity=PURITY, cutoffs=None,
          rescue_taxon=RESCUE_TAXON, rescue_range=RESCUE_RANGE, meta=None, covariates=None,
          user_set=frozenset()):
    """X: taxa x samples (the samples of `outcome`)."""
    prov.record("parameters", "method", "toposcore", "user",
                "Derosa et al. 2024, Cell 187:3373-3389")
    params = {"prevalence": prevalence, "hr_band": "{},{}".format(*band),
              "exclude": ",".join(exclude) or "none", "edge_alpha": edge_alpha, "clusters": n_clusters,
              "purity": purity, "rescue_range": "{},{}".format(*rescue_range)}
    if outcome.kind == "survival":
        params["landmark"] = outcome.landmark
    _record(prov, "parameters", params, user_set)
    if covariates:
        prov.record("parameters", "covariates", ",".join(covariates), "user", "in every Cox model")
    rel = _shares(X)
    result = {"stages": {}}

    # panel and screen
    pr = panel.prevalence(rel)
    taxa = sorted(pr.index[pr >= prevalence])
    excluded = sorted(match_taxa(exclude, taxa).values())
    taxa = [t for t in taxa if t not in excluded]
    prov.record("panel", "n_taxa_in_table", rel.shape[1], "data-driven")
    prov.record("panel", "n_taxa_screened", len(taxa), "data-driven",
                "prevalence >= {}; excluded: {}".format(prevalence, ", ".join(excluded) or "none"))
    if len(taxa) < 2:
        raise SystemExit("ERROR: prevalence {} leaves {} taxa to screen; TOPOSCORE needs at least 2"
                         .format(prevalence, len(taxa)))
    high, coding = dichotomise(rel[taxa])
    result["stages"]["high"] = high.astype(int)
    design = cov.design_matrix(meta.loc[rel.index], covariates) if covariates else None
    screened = screen(high, outcome, band, design)
    screened.insert(0, "coding", coding)
    screened.insert(1, "prevalence", pr.loc[taxa])
    screened.insert(screened.columns.get_loc("direction") + 1, "kept",
                    screened["direction"].isin(["risk", "protective"]))
    result["filter"] = screened
    result["effect_name"] = "HR" if outcome.kind == "survival" else "OR"
    model = "Cox, Efron ties" if outcome.kind == "survival" else "Fisher's exact test against the groups"
    for d, n in screened["direction"].value_counts().items():
        prov.record("filter", "n_" + d.replace(" ", "_"), int(n), "data-driven", model)
    kept = list(screened.index[screened["kept"]])
    if len(kept) < 2:
        raise SystemExit("ERROR: {} taxa have an effect outside --hr-band {},{}; the network needs at "
                         "least 2".format(len(kept), *band))

    # network, clusters, signatures
    edges, n_tests, floored = cooccurrence(rel[kept] > 0, edge_alpha)
    prov.record("network", "n_pairs_tested", n_tests, "data-driven", "Bonferroni denominator")
    prov.record("network", "edges", len(edges), "data-driven",
                "{} positive (co-occurrence), {} negative (co-exclusion)".format(
                    int((edges["score"] > 0).sum()), int((edges["score"] < 0).sum())))
    if floored:
        prov.warn("{} edge p-value(s) below the smallest double were set to {:.3g} before -log10"
                  .format(floored, np.finfo(float).tiny))
    clusters, k_used = ward_clusters(edges, n_clusters)
    prov.record("clusters", "n_connected_taxa", len(clusters), "data-driven")
    if len(clusters) < 2:
        raise SystemExit("ERROR: the co-occurrence network has {} connected taxa; there is nothing "
                         "to cluster (a larger --edge-alpha keeps more edges)".format(len(clusters)))
    if k_used < n_clusters:
        prov.warn("{} connected taxa: --clusters {} lowered to {}".format(len(clusters), n_clusters, k_used))
    table, signature = assign_signatures(clusters, screened, purity)
    result.update(edges=edges, clusters=table, membership=clusters, signature=signature)
    for sig in SIGNATURES:
        members = table.index[table["signature"] == sig]
        prov.record("signature", sig, int((signature == sig).sum()), "data-driven",
                    "taxa of clusters {}".format(", ".join(members) or "none"))
    result["nodes"] = screened.loc[clusters.index, ["effect", "direction", "prevalence"]].assign(
        cluster=clusters, signature=signature.reindex(clusters.index).fillna(""))
    if not all((signature == s).any() for s in SIGNATURES):
        prov.warn("no cluster reaches --purity {} for {}: no score is computed (a lower --purity or "
                  "another --clusters may help)".format(
                      purity, " and ".join(s for s in SIGNATURES if not (signature == s).any())))
        return result

    # score and cut-offs
    if cutoffs is None:
        curve, cutoffs = youden(s_score(rel, signature)["S"], outcome.endpoint())
        curve["selected"] = curve["threshold"].isin(cutoffs or ())
        result["curve"] = curve
        if cutoffs is None:
            prov.warn("the endpoint has a single class among the evaluable samples: no cut-off, "
                      "no TOPOSCORE class")
        else:
            prov.record("score", "cutoffs", "{:.4f},{:.4f}".format(*cutoffs), "data-driven",
                        "two highest local maxima of Youden's J")
            if cutoffs[0] == cutoffs[1]:
                prov.warn("Youden's J has a single local maximum: the two cut-offs coincide and "
                          "there is no gray zone")
    else:
        prov.record("score", "cutoffs", "{:.4f},{:.4f}".format(*cutoffs), "user")
    result["cutoffs"] = cutoffs
    return _finish(rel, signature, cutoffs, outcome, prov, rescue_taxon, rescue_range, result)


def read_signature(path, sep=None):
    """Two columns, taxon and signature (SIG1 or SIG2), as written by build()."""
    from ..loader import read_table
    t = read_table(path, sep)
    if "signature" not in t.columns:
        raise SystemExit("ERROR: {} has no 'signature' column (expected: taxon, signature)".format(path))
    sig = t["signature"].astype(str).str.strip()
    bad = sorted(set(sig) - set(SIGNATURES))
    if bad:
        raise SystemExit("ERROR: {}: signature values must be SIG1 or SIG2, found {}".format(path, ", ".join(bad)))
    for s in SIGNATURES:
        if not (sig == s).any():
            raise SystemExit("ERROR: {} lists no {} taxon".format(path, s))
    sig.index = sig.index.astype(str)
    return sig


def score(X, signature, cutoffs, *, prov, outcome=None, rescue_taxon=RESCUE_TAXON,
          rescue_range=RESCUE_RANGE, user_set=frozenset()):
    """X: taxa x samples; signature: Series taxon -> SIG1/SIG2."""
    prov.record("parameters", "method", "toposcore (score only)", "user",
                "Derosa et al. 2024, Cell 187:3373-3389")
    prov.record("score", "cutoffs", "{:.4f},{:.4f}".format(*cutoffs), "user")
    _record(prov, "parameters", {"rescue_range": "{},{}".format(*rescue_range)}, user_set)
    rel = _shares(X)
    found = match_taxa(list(signature.index), list(rel.columns))
    for s in SIGNATURES:
        names = signature.index[signature == s]
        hit = [n for n in names if n in found]
        prov.record("signature", s, len(names), "user",
                    "{} found in the table; the others count as absent".format(len(hit)))
        if len(hit) < len(names):
            prov.warn("{} of {} {} taxa are not in the table and count as absent in every sample: {}"
                      .format(len(names) - len(hit), len(names), s,
                              ", ".join(n for n in names if n not in found)[:300]))
    mapped = pd.Series(signature.values, index=[found.get(n, n) for n in signature.index])
    return _finish(rel, mapped, cutoffs, outcome, prov, rescue_taxon, rescue_range, {"stages": {}})


def write(result, outdir, prefix, save_stages=False):
    """Files <prefix>_toposcore_*.tsv and the network; returns their paths."""
    from ..export import write_network
    os.makedirs(outdir, exist_ok=True)
    stem = os.path.join(outdir, prefix + "_toposcore")
    written = {}

    def table(df, suffix, index_label=None):
        path = "{}_{}.tsv".format(stem, suffix)
        df.to_csv(path, sep="\t", index=index_label is not None, index_label=index_label,
                  float_format="%.6g")
        written[suffix] = path

    effect = {"effect": result.get("effect_name", "effect")}
    if "filter" in result:
        table(result["filter"].rename(columns=effect), "filter", "taxon")
    if "edges" in result:
        net = write_network(result["edges"], result["nodes"].rename(columns=effect), outdir, prefix,
                            "toposcore", weight="score", edge_attrs=("odds_ratio", "p_value", "p_bonferroni"))
        written.update(network=net["edgelist"], graphml=net["graphml"])
        table(result["clusters"], "clusters", "cluster")
        sig = result["signature"]
        table(pd.DataFrame({"signature": sig, "cluster": result["membership"].reindex(sig.index),
                            effect["effect"]: result["filter"]["effect"].reindex(sig.index)})
              .sort_values(["signature", "cluster"]), "signature", "taxon")
    if "curve" in result:
        table(result["curve"], "cutoffs")
    if "scores" in result:
        table(result["scores"], "scores", "sample")
    if save_stages:
        for name, df in result["stages"].items():
            path = "{}_{}.tsv.gz".format(stem, name)
            df.T.to_csv(path, sep="\t")
            written[name] = path
    return written
