"""TOPOSCORE: the per-sample score of a published signature.

Derosa L, Iebba V, Silva CAC et al. Custom scoring based on ecological
topology of gut microbiota associated with cancer immunotherapy outcome.
Cell 187:3373-3389 (2024), doi:10.1016/j.cell.2024.05.029. The score, the
cut-offs and the Akkermansia rule below come from its STAR Methods ("Scoring
system for each individual") and Figure 2C, except where marked PYNTACLE:
there the paper leaves a choice open and the rule used here is Pyntacle's.

Pyntacle scores samples with a signature given as a file (the published one);
it does not build a new signature.

score()   abundances + a signature and cut-offs -> S score, TOPOSCORE class,
          and the network of the samples (PYNTACLE, not in the paper)
write()   the scores, the network and its figure, as files
"""
import os
import re
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

# The paper's values
PAPER_CUTOFFS = (0.5351, 0.7911)  # S <= 0.5351: SIG1, S >= 0.7911: SIG2, gray zone between
LANDMARK = 12.0                   # OS12: the endpoint of the cut-offs, here of the AUC of S
RESCUE_TAXON = "Akkermansia muciniphila"
RESCUE_RANGE = (0.0, 4.8)         # percent; LOW < Akk < HIGH turns the gray zone into SIG2+
# PYNTACLE: the network of the samples, the rule of the paper's patient networks
NETWORK_PREVALENCE = 0.15         # taxa present in at least 15% of the samples
KNN = 5                           # each sample joined to its 5 nearest samples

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
    """Survival (time, event) or two groups (unfavorable flag)."""
    kind: str                               # "survival" or "groups"
    time: pd.Series = None
    event: pd.Series = None
    unfavorable: pd.Series = None          # bool, groups only
    groups: tuple = ()                      # (unfavorable, favorable) labels
    landmark: float = LANDMARK

    def samples(self):
        return (self.time if self.kind == "survival" else self.unfavorable).index

    def subset(self, ids):
        ids = set(ids)
        keep = [s for s in self.samples() if s in ids]
        if self.kind == "groups":
            return replace(self, unfavorable=self.unfavorable.loc[keep])
        return replace(self, time=self.time.loc[keep], event=self.event.loc[keep])

    def describe(self):
        if self.kind == "groups":
            n = int(self.unfavorable.sum())
            return "groups: {} (unfavorable) n={}, {} n={}".format(
                self.groups[0], n, self.groups[1], len(self.unfavorable) - n)
        return "survival: n={}, {} events, landmark {:g}".format(
            len(self.time), int(self.event.sum()), self.landmark)

    def endpoint(self):
        """1 = unfavorable, 0 = favorable, NaN = not evaluable. Survival: an
        event before the landmark is 1, a time at or past it is 0, a sample
        censored before it is NaN (PYNTACLE: left out of the AUC only)."""
        if self.kind == "groups":
            return self.unfavorable.astype(float)
        y = pd.Series(np.nan, index=self.time.index)
        y[(self.time < self.landmark) & self.event] = 1.0
        y[self.time >= self.landmark] = 0.0
        return y

    def columns(self):
        if self.kind == "groups":
            return pd.DataFrame({"group": np.where(self.unfavorable, self.groups[0], self.groups[1])},
                                index=self.unfavorable.index)
        return pd.DataFrame({"time": self.time, "event": self.event.astype(int)})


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
    """Probability that a favorable sample has a higher S than an unfavorable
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


def _finish(rel, signature, cutoffs, outcome, prov, rescue_taxon, rescue_range):
    scores = s_score(rel, signature)
    _, pct = _rescue(rel, prov, rescue_taxon, rescue_range)
    if pct is not None:
        scores["rescue_percent"] = pct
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
    return {"scores": scores}


def read_signature(path, sep=None):
    """Two columns, taxon and signature (SIG1 or SIG2): the published signature."""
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


def score(X, signature, cutoffs=PAPER_CUTOFFS, *, prov, outcome=None, rescue_taxon=RESCUE_TAXON,
          rescue_range=RESCUE_RANGE, prevalence=NETWORK_PREVALENCE, knn=KNN, user_set=frozenset()):
    """X: taxa x samples; signature: Series taxon -> SIG1/SIG2; cutoffs: LOW, HIGH
    (default the paper's). knn=None skips the network of the samples."""
    prov.record("parameters", "method", "toposcore", "user",
                "Derosa et al. 2024, Cell 187:3373-3389")
    prov.record("score", "cutoffs", "{:.4f},{:.4f}".format(*cutoffs),
                "user" if "cutoffs" in user_set else "default",
                "S <= LOW: SIG1, S >= HIGH: SIG2" + ("" if "cutoffs" in user_set else "; the paper's values"))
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
    result = _finish(rel, mapped, cutoffs, outcome, prov, rescue_taxon, rescue_range)
    if knn is not None:
        result["network"] = sample_network(rel, prov, prevalence, knn, user_set)
    return result


# ---------------------------------------------------------------- network of the samples
def _nearest(Z, k, block=512):
    """Indices of the k nearest rows of Z (Euclidean) for every row, itself
    excluded; ties go to the lower index. Blocks of rows keep the memory at
    block x n."""
    n = len(Z)
    sq = (Z ** 2).sum(axis=1)
    out = np.empty((n, k), dtype=int)
    dist = np.empty((n, k))
    for a in range(0, n, block):
        b = min(a + block, n)
        D = np.sqrt(np.maximum(sq[a:b, None] + sq[None, :] - 2 * Z[a:b] @ Z.T, 0.0))
        D[np.arange(b - a), np.arange(a, b)] = np.inf
        order = np.argsort(D, axis=1, kind="stable")[:, :k]
        out[a:b] = order
        dist[a:b] = np.take_along_axis(D, order, axis=1)
    return out, dist


def sample_network(rel, prov, prevalence=NETWORK_PREVALENCE, knn=KNN, user_set=frozenset()):
    """PYNTACLE: the rule of the paper's patient networks. Taxa present in at
    least `prevalence` of the samples; closure, multiplicative replacement of
    the zeros and CLR (Aitchison 1982); each sample joined to its `knn` nearest
    samples by Aitchison distance d (the Euclidean distance of the CLR
    coordinates), union of the neighbor lists; weight 1/(1 + d) rescaled to
    0.1-1, an affinity. Returns the edges (source, target, weight, distance)."""
    from . import coda, panel
    prov.record("network", "prevalence", prevalence, "user" if "prevalence" in user_set else "default",
                "PYNTACLE: taxa of the network, present in at least this share of the samples")
    prov.record("network", "knn", knn, "user" if "knn" in user_set else "default",
                "PYNTACLE: each sample joined to its nearest samples by Aitchison distance")
    pr = panel.prevalence(rel)
    taxa = list(pr.index[pr >= prevalence])
    prov.record("network", "n_taxa", len(taxa), "data-driven",
                "all the taxa of the table above the prevalence, the signature taxa included")
    sub, empty = coda.drop_allzero(rel[taxa]) if len(taxa) >= 2 else (rel.iloc[:0], [])
    if empty:
        prov.warn("{} sample(s) carry none of the {} network taxa and are left out of the network: {}"
                  .format(len(empty), len(taxa), ", ".join(map(str, empty))[:300]))
    if len(taxa) < 2 or len(sub) < 3:
        prov.warn("the network of the samples needs at least 2 taxa and 3 samples; it is not written "
                  "(a lower --prevalence keeps more taxa)")
        return None
    k = min(knn, len(sub) - 1)
    if k < knn:
        prov.warn("{} samples: --knn {} lowered to {}".format(len(sub), knn, k))
    Z = coda.coda_transform(sub).values
    order, dist = _nearest(Z, k)
    names = list(sub.index)
    pairs = {}
    for i in range(len(names)):
        for j, d in zip(order[i], dist[i]):
            pairs[(min(i, j), max(i, j))] = d
    d = np.array(list(pairs.values()))
    w = 1.0 / (1.0 + d)
    w = (w - w.min()) / (w.max() - w.min()) * 0.9 + 0.1 if w.max() > w.min() else np.ones_like(w)
    edges = pd.DataFrame({"source": [names[i] for i, _ in pairs], "target": [names[j] for _, j in pairs],
                          "weight": w, "distance": d})
    edges.attrs["caption"] = ("Each sample joined to its {} nearest samples by Aitchison distance "
                              "({} taxa present in at least {:g}% of the samples)".format(k, len(taxa), 100 * prevalence))
    prov.record("network", "n_samples", len(names), "data-driven")
    prov.record("network", "edges", len(edges), "data-driven",
                "weight 1/(1 + d) rescaled to 0.1-1: an affinity")
    return edges


def _node_table(scores):
    """S, zone and class of every sample; rescued: a gray-zone sample that
    the rescue taxon turned into SIG1+ or SIG2+."""
    t = scores[["S", "zone", "toposcore"]].copy()
    t["rescued"] = np.where((t["zone"] == "gray") & (t["toposcore"] != "gray"), "yes", "no")
    return t


CLASS_COLORS = {"SIG1+": "#D55E00", "SIG2+": "#0072B2", "gray": "#BBBBBB"}   # Okabe-Ito


def draw_network(edges, scores, path_stem, formats=("svg", "png")):
    """The network of the samples, each colored by its TOPOSCORE class; a gray
    ring marks the gray-zone samples the rescue taxon reassigned."""
    import igraph as ig
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.collections import LineCollection
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    names = sorted(set(edges["source"]) | set(edges["target"]))
    idx = {n: i for i, n in enumerate(names)}
    g = ig.Graph(n=len(names), edges=[(idx[a], idx[b]) for a, b in zip(edges["source"], edges["target"])])
    start = np.random.default_rng(0).random((len(names), 2)).tolist()
    xy = np.array(g.layout_fruchterman_reingold(weights=edges["weight"].tolist(), niter=1000, seed=start).coords)
    nodes = _node_table(scores).reindex(names)
    fig = Figure(figsize=(8, 8.6))
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0.02, 0.1, 0.96, 0.88))
    ax.set_axis_off()
    ax.add_collection(LineCollection([xy[[a, b]] for a, b in g.get_edgelist()], colors="#B0B0B0",
                                     linewidths=0.5, alpha=0.6, zorder=1))
    ax.autoscale_view()
    size = float(np.clip(12000 / max(len(names), 1), 12, 110))
    rescued = (nodes["rescued"] == "yes").values
    for cls, color in CLASS_COLORS.items():
        m = (nodes["toposcore"] == cls).values
        if m.any():
            ax.scatter(*xy[m].T, s=size, c=color, edgecolors="#1A1A1A", linewidths=0.4, zorder=2)
    if rescued.any():      # a ring around the node, so that its color stays visible
        ax.scatter(*xy[rescued].T, s=size * 2.8, facecolors="none", edgecolors="#7F7F7F",
                   linewidths=1.3, zorder=3)
    counts = nodes["toposcore"].value_counts()
    handles = [Line2D([], [], marker="o", ls="", markersize=8, markerfacecolor=CLASS_COLORS[c],
                      markeredgecolor="#1A1A1A", label="{} ({}, n = {})".format(c, lab, int(counts[c])))
               for c, lab in (("SIG1+", "unfavorable"), ("SIG2+", "favorable"), ("gray", "gray zone"))
               if c in counts]
    if rescued.any():
        handles.append(Line2D([], [], marker="o", ls="", markersize=11, markerfacecolor="none",
                              markeredgecolor="#7F7F7F", markeredgewidth=1.3,
                              label="ring: gray zone, class set by the rescue taxon (n = {})".format(int(rescued.sum()))))
    fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False, fontsize=9)
    if edges.attrs.get("caption"):
        fig.text(0.5, 0.995, edges.attrs["caption"], ha="center", va="top", fontsize=8.5, color="#4D4D4D")
    written = {}
    for fmt in formats:
        path = "{}.{}".format(path_stem, fmt)
        fig.savefig(path, dpi=200 if fmt == "png" else None, facecolor="white")
        written["figure_" + fmt] = path
    return written


def write(result, outdir, prefix):
    """<prefix>_toposcore_scores.tsv and, when there is one, the network of
    the samples (<prefix>_toposcore_samples.tsv/.graphml/.svg/.png); returns
    the paths."""
    from ..export import write_network
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, prefix + "_toposcore_scores.tsv")
    result["scores"].to_csv(path, sep="\t", index_label="sample", float_format="%.6g")
    written = {"scores": path}
    edges = result.get("network")
    if edges is not None:
        net = write_network(edges, _node_table(result["scores"]), outdir, prefix, "toposcore_samples",
                            weight="weight", edge_attrs=("distance",))
        written.update(network=net["edgelist"], graphml=net["graphml"])
        written.update(draw_network(edges, result["scores"],
                                    os.path.join(outdir, prefix + "_toposcore_samples")))
    return written
