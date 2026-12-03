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
          and the co-occurrence network of the signature taxa in the scored
          samples (the paper's network method, its Figure 1)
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
EDGE_ALPHA = 0.05                 # co-occurrence network: Bonferroni-corrected Fisher p of an edge

SIGNATURES = ("SIG1", "SIG2")
PAIRS = ("SIG1-SIG1", "SIG2-SIG2", "SIG1-SIG2")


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
          rescue_range=RESCUE_RANGE, edge_alpha=EDGE_ALPHA, network=True, user_set=frozenset()):
    """X: taxa x samples; signature: Series taxon -> SIG1/SIG2; cutoffs: LOW, HIGH
    (default the paper's). network=False skips the co-occurrence network."""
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
    if network:
        result["network"] = signature_network(rel, mapped, prov, edge_alpha, user_set)
    return result


# ---------------------------------------------------------------- co-occurrence network
def cooccurrence(present, alpha=EDGE_ALPHA):
    """Fisher's exact test on the presence/absence 2x2 table of every pair of
    taxa, scored -log10(p) x sign(OR - 1): positive for co-occurrence,
    negative for co-exclusion (the paper's STAR Methods, "Building intestinal
    communities (SIGs)"). Kept when p x (number of pairs) <= alpha
    (Bonferroni). The sign of the sample odds ratio used here equals that of
    R's conditional estimate (both exceed 1 exactly when ad > bc). Returns the
    edges, the number of pairs tested and the number of p-values below the
    smallest float, scored at that floor."""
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


def sign_summary(edges, signature):
    """Edges within SIG1, within SIG2 and between the two, by sign. The paper
    reads its network this way: >= 99% of the edges within the SIGs are
    co-occurrences and 98% of those between them are co-exclusions."""
    a = edges["source"].map(signature).astype(str).values
    b = edges["target"].map(signature).astype(str).values
    kind = np.where(a == b, np.char.add(np.char.add(a, "-"), b), "SIG1-SIG2")
    rows = []
    for k in PAIRS:
        s = edges["score"].values[kind == k]
        rows.append({"pair": k, "edges": int(len(s)), "cooccurrence": int((s > 0).sum()),
                     "coexclusion": int((s < 0).sum())})
    return pd.DataFrame(rows).set_index("pair")


def signature_network(rel, signature, prov, alpha=EDGE_ALPHA, user_set=frozenset()):
    """The paper's co-occurrence network (STAR Methods, "Building intestinal
    communities (SIGs)"; Figure 1) on the signature taxa, over the scored
    samples: presence = relative abundance > 0, Fisher's exact test on every
    pair, edges kept at a Bonferroni-corrected p <= alpha. PYNTACLE: the
    paper's network joins the taxa of its survival screen, of which the
    signature is a part; here the nodes are the signature taxa detected in at
    least one sample, and no outcome is needed. Returns (edges, nodes,
    summary), or None with fewer than two such taxa."""
    sig = signature[~signature.index.duplicated()]
    taxa = [t for t in sig.index if t in rel.columns]
    present = rel[taxa] > 0
    detected = [t for t in taxa if present[t].any()]
    prov.record("cooccurrence", "edge_alpha", alpha, "user" if "edge_alpha" in user_set else "default",
                "Bonferroni-corrected Fisher p of an edge" + ("" if "edge_alpha" in user_set else "; the paper's value"))
    prov.record("cooccurrence", "n_taxa", len(detected), "data-driven",
                "signature taxa detected in at least one sample: the nodes")
    if len(detected) < len(taxa):
        prov.warn("{} signature taxa are in the table but detected in no sample, and are not in the "
                  "co-occurrence network".format(len(taxa) - len(detected)))
    if len(detected) < 2:
        prov.warn("the co-occurrence network needs at least 2 signature taxa detected; it is not written")
        return None
    edges, m, floored = cooccurrence(present[detected], alpha)
    prov.record("cooccurrence", "n_tests", m, "data-driven", "pairs of taxa tested: the Bonferroni factor")
    if floored:
        prov.warn("{} pair(s) with a Fisher p below the smallest float: scored at that floor".format(floored))
    nodes = pd.DataFrame({"signature": sig.reindex(detected).values,
                          "prevalence": present[detected].mean().values,
                          "n_present": present[detected].sum().values.astype(int)}, index=detected)
    summary = sign_summary(edges, sig)
    for k, r in summary.iterrows():
        prov.record("cooccurrence", k, int(r["edges"]), "data-driven",
                    "{} co-occurrence, {} co-exclusion".format(int(r["cooccurrence"]), int(r["coexclusion"])))
    edges.attrs.update(n_samples=len(rel), alpha=alpha)
    return edges, nodes, summary


# the colors of the paper's Figure 1: SIG1 white, SIG2 green; pink co-occurrence, blue co-exclusion
SIG_STYLE = {"SIG1": ("#FFFFFF", "#1A1A1A"), "SIG2": ("#1B7F5F", "#0E3B2C")}
EDGE_COLORS = {"co-occurrence": "#E06C9F", "co-exclusion": "#2F55D4"}


def legend_labels(edges, nodes):
    """Legend of the network figure. The nodes are the signature taxa present
    (abundance > 0) in at least one sample; the figure draws those with at
    least one edge. Each SIG gives both ("SIG1: 30 drawn / 37 present"), so
    that the two counts are not confused."""
    drawn = nodes["signature"].reindex(sorted(set(edges["source"]) | set(edges["target"]))).value_counts()
    detected = nodes["signature"].value_counts()
    pos = int((edges["score"] > 0).sum())
    return (["{}: {} drawn / {} present".format(s, int(drawn.get(s, 0)), int(detected.get(s, 0)))
             for s in SIGNATURES]
            + ["{}: {} edge{}".format(k, n, "" if n == 1 else "s")
               for k, n in (("co-occurrence", pos), ("co-exclusion", len(edges) - pos))])


def network_layout(edges):
    """The taxa with at least one edge (sorted) and their coordinates in the
    network figure: Fruchterman-Reingold on the co-occurrence edges only, from
    a fixed start, so the same edges, in any order, always give the same
    picture. Public so that the network can be redrawn elsewhere (e.g. as a
    panel of a larger figure, from the edge list the command writes) with the
    positions of the command's figure. igraph draws random numbers from
    Python's random module during the layout, not only for the start: the
    module is seeded here and its state restored after."""
    import random
    import igraph as ig
    names = sorted(set(edges["source"]) | set(edges["target"]))
    idx = {n: i for i, n in enumerate(names)}
    g = ig.Graph(n=len(names), edges=sorted(tuple(sorted((idx[a], idx[b]))) for a, b, s in
                                            zip(edges["source"], edges["target"], edges["score"]) if s > 0))
    start = np.random.default_rng(0).random((len(names), 2)).tolist()
    state = random.getstate()
    random.seed(0)
    try:
        xy = np.array(g.layout_fruchterman_reingold(niter=1000, seed=start).coords)
    finally:
        random.setstate(state)
    return names, xy


def draw_network(edges, nodes, path_stem, formats=("svg", "png"), dpi=300):
    """The co-occurrence network in the colors of the paper's Figure 1, sized
    to stay readable as a panel (4 x 4.4 in, text 8-8.5 pt). Taxa without
    edges are not drawn; the legend gives, for each SIG, the taxa drawn and
    the taxa present in at least one sample. The layout (network_layout:
    Fruchterman-Reingold) pulls together only taxa joined by a co-occurrence:
    a co-exclusion is drawn, but it is not an attraction."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.collections import LineCollection
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    names, xy = network_layout(edges)
    idx = {n: i for i, n in enumerate(names)}
    pairs = [(idx[a], idx[b]) for a, b in zip(edges["source"], edges["target"])]
    pos = (edges["score"] > 0).values
    sig = nodes["signature"].reindex(names)
    fig = Figure(figsize=(4.0, 4.4))
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0.02, 0.17, 0.96, 0.72))
    ax.set_axis_off()
    for kind, mask, z in (("co-exclusion", ~pos, 1), ("co-occurrence", pos, 2)):
        segs = [xy[list(p)] for p, k in zip(pairs, mask) if k]
        if segs:
            ax.add_collection(LineCollection(segs, colors=EDGE_COLORS[kind], linewidths=0.45, alpha=0.55, zorder=z))
    ax.autoscale_view()
    size = float(np.clip(2800 / max(len(names), 1), 10, 50))
    for s, (face, ring) in SIG_STYLE.items():
        m = (sig == s).values
        if m.any():
            ax.scatter(*xy[m].T, s=size, c=face, edgecolors=ring, linewidths=0.6, zorder=3)
    labels = legend_labels(edges, nodes)
    handles = [Line2D([], [], marker="o", ls="", markersize=5.5, markerfacecolor=SIG_STYLE[s][0],
                      markeredgecolor=SIG_STYLE[s][1], label=lab) for s, lab in zip(SIGNATURES, labels)]
    handles += [Line2D([], [], color=EDGE_COLORS[k], lw=1.6, label=lab)
                for k, lab in zip(("co-occurrence", "co-exclusion"), labels[2:])]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.035), ncol=2, frameon=False,
               fontsize=8, handlelength=1.6, handletextpad=0.4, columnspacing=0.9)
    fig.text(0.5, 0.012, "present: in at least one sample; drawn: with at least one edge", ha="center",
             va="bottom", fontsize=8, color="#4D4D4D")
    if "n_samples" in edges.attrs:
        fig.text(0.5, 0.99, "Co-occurrence of the signature taxa in {} samples\nFisher's exact test, Bonferroni "
                 "p \u2264 {:g}".format(edges.attrs["n_samples"], edges.attrs["alpha"]),
                 ha="center", va="top", fontsize=8.5, color="#4D4D4D", linespacing=1.3)
    written = {}
    for fmt in formats:
        path = "{}.{}".format(path_stem, fmt)
        fig.savefig(path, dpi=dpi if fmt == "png" else None, facecolor="white")
        written["figure_" + fmt] = path
    return written


def write(result, outdir, prefix):
    """<prefix>_toposcore_scores.tsv and, when there is one, the co-occurrence
    network of the signature taxa (<prefix>_toposcore_cooccurrence.tsv,
    .graphml, .svg, .png, and _summary.tsv with its edges by sign within and
    between the SIGs); returns the paths."""
    from ..export import write_network
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, prefix + "_toposcore_scores.tsv")
    result["scores"].to_csv(path, sep="\t", index_label="sample", float_format="%.6g")
    written = {"scores": path}
    net = result.get("network")
    if net is not None:
        edges, nodes, summary = net
        out = write_network(edges, nodes, outdir, prefix, "toposcore_cooccurrence", weight="score",
                            edge_attrs=("p_value", "p_bonferroni"))
        written.update(network=out["edgelist"], graphml=out["graphml"])
        spath = os.path.join(outdir, prefix + "_toposcore_cooccurrence_summary.tsv")
        summary.to_csv(spath, sep="\t")
        written["summary"] = spath
        if len(edges):
            written.update(draw_network(edges, nodes, os.path.join(outdir, prefix + "_toposcore_cooccurrence")))
    return written
