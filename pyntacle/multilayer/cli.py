"""`pyntacle multilayer`: read 2 or 3 layers, run one analysis, write the TSV report
and the HTML page."""
import math
import os
import time

import numpy as np
import pandas as pd
from colorama import Style

from pyntacle.utility import round_report, warn, describe_weights
from pyntacle.multilayer.layers import Multilayer
from pyntacle.multilayer import metrics as M

# Spearman above which eigenvector versatility is said to follow one layer
DOMINANCE = 0.9
# omega grid of the lambda2 curve (describe) and of the community scan (--scan)
LAMBDA_GRID = np.logspace(-3, 2, 41)
SCAN_GRID = np.logspace(-2, 1, 13)


def layer_files(args):
    return [p for p in (args.input1, args.input2, getattr(args, "input3", None)) if p]


def layer_names(args, k):
    if not args.names:
        return [f"L{i + 1}" for i in range(k)]
    names = [x.strip() for x in args.names.split(",")]
    if len(names) != k or any(not x for x in names):
        raise ValueError(f"--names gives {len(names)} names for {k} layers")
    return names


def load(args):
    """Read the layer files with the usual -t/-s/-nh/-w/-wt/-dt options."""
    from pyntacle.main import read_network
    sep = str(args.sep) if args.sep else None
    weight_type = args.weightType if args.weight else None
    graphs = [read_network(p, args, sep, not args.NoHeader, False, bool(args.weight),
                           weight_type=weight_type, distance_transform=args.distanceTransform)
              for p in layer_files(args)]
    ml = Multilayer.from_graphs(graphs, layer_names(args, len(graphs)))
    info = graphs[0].weight_info if args.weight else None
    return ml, info


def write_report(path, sub, header, sections):
    """Pyntacle report layout: header lines, then one titled table per section."""
    with open(path, "w") as f:
        f.write(f"Pyntacle report\t{os.path.basename(path)}\n")
        f.write(f"Analysis type\tmultilayer {sub}\n")
        for key, value in header:
            # a key with no value is a section title, preceded by a blank line
            f.write(f"\n{key}\n" if value is None else f"{key}\t{value}\n")
        for title, df in sections:
            f.write(f"\n{title}\n")
            f.write(round_report(df).to_csv(sep="\t", index=False))


def fmt(x):
    return "inf" if isinstance(x, float) and math.isinf(x) else f"{x:g}"


def run_multilayer(args):
    from pyntacle.main import fail, show_table
    from pyntacle._ext.multilayer_metrics import OPENMP

    files = layer_files(args)
    outdir = args.outdir or os.path.dirname(args.input1) or "."
    os.makedirs(outdir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(args.input1))[0]
    sub = args.subcommand
    engine = args.engine
    nprocs = int(args.nprocs)

    print(Style.BRIGHT + f"pyntacle multilayer {sub}" + Style.RESET_ALL)
    if engine == "python" and nprocs > 1:
        warn(f"--engine python is single-threaded; -np {nprocs} will be ignored")
    elif not OPENMP and nprocs > 1:
        warn(f"this Pyntacle was compiled without OpenMP; -np {nprocs} will be ignored")

    try:
        ml, weight_info = load(args)
    except ValueError as err:
        fail(err)
    for name, path in zip(ml.layer_names, files):
        print(f"Layer {name}: {path}")
    print(f"Output directory: {os.path.abspath(outdir)}")
    print(f"Nodes: {ml.n} (union of the layers); layers: {ml.L}")
    missing = ml.missing()
    lt = M.layer_table(ml)
    for (_, row), name in zip(lt.iterrows(), ml.layer_names):
        absent = f", {missing[name]} nodes absent (isolated here)" if missing[name] else ""
        print(f"  {name}: {row['Edges']} edges{absent}")
    if args.weight:
        print(f"Edge weights: {describe_weights(weight_info)}")
    print("")

    omega, c, normalize = float(args.omega), float(args.switch_cost), args.normalize
    t0 = time.time()
    # omega* exists only when every layer is connected (a node without edges in a layer cuts it)
    cut = [name for name, k in M.layer_components(ml).items() if k > 1]
    star_note = ""
    if cut:
        star_note = (f"layers {', '.join(cut)} are not connected" if len(cut) > 1
                     else f"layer {cut[0]} is not connected")
        om_star = float("nan")
    else:
        try:
            om_star = M.omega_star(ml, normalize)
        except Exception as err:      # eigensolver failures: report, carry on without omega*
            warn(f"omega* could not be computed ({err})")
            om_star = float("nan")
    header = [("Layers", None)]
    header += [(name, f"{path}\t{row['Edges']} edges\t{missing[name]} nodes absent")
               for (_, row), name, path in zip(lt.iterrows(), ml.layer_names, files)]
    header += [("Network Overview", None), ("Number of nodes", ml.n), ("Edge weights", describe_weights(weight_info)),
               ("Omega", fmt(omega)),
               ("Omega*", f"not defined ({star_note})" if star_note else f"{om_star:.4g}"),
               ("Switch cost c", fmt(c)), ("Layer normalization", normalize)]
    if star_note:
        warn(f"omega* is not defined: {star_note}, and a node without edges in a layer counts as a "
             "piece of its own.\nThe structural transition exists only when every layer is connected: "
             "keep the nodes connected in every layer to compute it.")
    elif np.isfinite(om_star):
        if omega > om_star:
            print(f"Coupling omega = {fmt(omega)} is above the structural transition omega* = {om_star:.4g}: "
                  "the layers behave as one network.")
        else:
            print(f"Coupling omega = {fmt(omega)} is below the structural transition omega* = {om_star:.4g}: "
                  "the layers behave as separate networks.")

    report = os.path.join(outdir, f"report_{stem}_multilayer_{sub}.tsv")
    html = os.path.join(outdir, f"{stem}_multilayer_{sub}.html")
    payload = {"layers": ml.layer_names, "files": [os.path.basename(p) for p in files], "n": ml.n,
               "omega": omega, "omega_star": om_star, "omega_star_note": star_note,
               "c": "inf" if math.isinf(c) else c,
               "normalize": normalize, "weights": describe_weights(weight_info),
               "missing": missing, "layer_table": lt}

    try:
        if sub == "describe":
            pt = M.pair_table(ml)
            red = M.reducibility(ml)
            curve = M.lambda2_curve(ml, LAMBDA_GRID, normalize)
            lam_bar = M.lambda2_mean(ml, normalize)
            qt = pd.DataFrame({"Layers": list(range(ml.L, 0, -1)), "q": red["q"],
                               "Merged": [""] + [m["Merged"] for m in red["merges"]],
                               "Sqrt JSD": [np.nan] + [m["Sqrt JSD"] for m in red["merges"]]})
            ct = pd.DataFrame(curve, columns=["Omega", "Lambda2"])
            ct["L x omega"] = ml.L * ct["Omega"]
            header += [("Lambda2 of the mean Laplacian", f"{lam_bar:.4g}"),
                       ("Aggregate entropy", f"{red['aggregate_entropy']:.4g}")]
            show_table(round_report(lt))
            print("")
            show_table(round_report(pt))
            write_report(report, sub, header, [("Layers", lt), ("Layer pairs", pt),
                                               ("Reducibility", qt), ("Structural transition", ct)])
            payload.update(pairs=pt, reducibility=qt, curve=ct, lambda2_mean=lam_bar)

        elif sub == "versatility":
            from pyntacle.multilayer.distance import physical_distances
            D = physical_distances(ml, c, engine, nprocs)
            nt, vers = M.node_table(ml, omega, normalize, D=D,
                                    omega_s=om_star if np.isfinite(om_star) else None)
            dom = M.layer_dominance(ml, vers["eigenvector"], normalize)
            header += [("Eigenvector versatility vs eigenvector (Spearman)",
                        ", ".join(f"{k} {v:.3f}" for k, v in dom.items()))]
            nt = nt.sort_values("Eigenvector versatility", ascending=False, kind="stable")
            show_table(round_report(nt))
            top = max(ml.layer_names, key=lambda k: dom[k] if np.isfinite(dom[k]) else -2)
            if normalize == "none" and dom[top] > DOMINANCE:
                lm = dict(zip(ml.layer_names, ml.lmax()))
                warn(f"eigenvector versatility follows layer {top} (Spearman {dom[top]:.2f} with its "
                     f"eigenvector): {top} has the largest leading eigenvalue ("
                     + ", ".join(f"{k} {v:.3g}" for k, v in lm.items())
                     + "). Use --normalize lmax to give every layer the same weight.")
                header += [("Warning", f"eigenvector versatility follows layer {top}; see --normalize lmax")]
            write_report(report, sub, header, [("Nodes", nt)])
            payload.update(nodes=nt, dominance=dom, layout=_layout(ml), edges=_edges(ml))

        elif sub == "keyplayer":
            from pyntacle.multilayer.keyplayer import finder, info, per_layer_df, node_indices
            if args.nodes:
                nodes = list(dict.fromkeys(x.strip() for x in args.nodes.split(",") if x.strip()))
                node_indices(ml, nodes)
                score = info(ml, nodes, c, engine, nprocs)
                res = {"sets": [nodes], "n_optimal": 1, "score": score}
                mode = "info"
                print(f"dF_c of the set {', '.join(nodes)} removed: {score:.4g}")
            else:
                if args.k_size > ml.n - 2:
                    fail(f"-k is at most {ml.n - 2} here: the set must leave at least 2 of the {ml.n} nodes outside it")
                print(f"Search: {args.algorithm}, k = {args.k_size}, switch cost c = {fmt(c)}"
                      + (f", {nprocs} threads" if nprocs > 1 and engine != "python" else ""))
                res = finder(ml, args.k_size, args.algorithm, c, engine, nprocs, args.max_ties, args.seed)
                mode = args.algorithm
                if args.algorithm == "brute_force":
                    header += [("Optimal sets", f"{res['n_optimal']} (showing {len(res['sets'])})")]
            sets = pd.DataFrame({"SetID": range(1, len(res["sets"]) + 1),
                                 "Key-players": [",".join(s) for s in res["sets"]],
                                 "dF_c": res["score"]})
            rows = []
            for i, s in enumerate(res["sets"], 1):
                for name, (before, after) in per_layer_df(ml, s, engine, nprocs).items():
                    rows.append({"SetID": i, "Network": name, "dF before": before, "dF after": after})
            per = pd.DataFrame(rows)
            header += [("Search", mode), ("dF_c with no node removed", f"{_df_none(ml, c, engine, nprocs):.4g}")]
            show_table(round_report(sets))
            write_report(report, sub, header, [("Key-player sets", sets), ("dF of each layer", per)])
            payload.update(sets=sets, per_layer=per, layout=_layout(ml), edges=_edges(ml), mode=mode)

        elif sub == "communities":
            from pyntacle.multilayer.communities import mucha, omega_scan
            r = mucha(ml, omega, args.gamma, args.runs, args.seed, normalize)
            ct = pd.DataFrame({"Node": ml.names})
            for l, name in enumerate(ml.layer_names):
                ct[f"Community {name}"] = r["membership"][l]
            ct["Coherent"] = r["coherent"]
            header += [("Resolution gamma", f"{args.gamma:g}"), ("Louvain runs", args.runs),
                       ("Modularity Q", f"{r['Q']:.4g}"), ("Communities", r["n_communities"]),
                       ("Coherent nodes", f"{int(r['coherent'].sum())} of {ml.n}")]
            print(f"{r['n_communities']} communities, Q = {r['Q']:.4g}; "
                  f"{int(r['coherent'].sum())} of {ml.n} nodes have every replica in one community")
            sections = [("Communities", ct)]
            scan = None
            if args.scan:
                scan = omega_scan(ml, SCAN_GRID, args.gamma, args.runs, args.seed, normalize)
                sections.append(("Omega scan", scan))
                show_table(round_report(scan))
            write_report(report, sub, header, sections)
            payload.update(communities=ct, Q=r["Q"], scan=scan, layout=_layout(ml), edges=_edges(ml))

        elif sub == "percolation":
            vers = M.versatility(ml, omega, normalize)["eigenvector"]
            p = M.percolation(ml, vers, args.runs, args.seed)
            rows = []
            for order, curves in p["curves"].items():
                for t in range(ml.n + 1):
                    rows.append({"Order": order, "Removed": t, "Fraction removed": t / ml.n,
                                 **{k: v[t] for k, v in curves.items()}})
            cv = pd.DataFrame(rows)
            header += [("Random orders", args.runs), ("fc", "first removed fraction at which the cluster "
                                                            "holds less than half of the surviving nodes")]
            show_table(round_report(p["fc"]))
            write_report(report, sub, header, [("Critical fractions", p["fc"]), ("Removal curves", cv)])
            payload.update(fc=p["fc"], curves=p["curves"],
                           orders={k: [ml.names[i] for i in v] for k, v in p["orders"].items()})
    except ValueError as err:
        fail(err)

    print(f"\nReport: {report}")
    if not args.no_plot:
        from pyntacle.multilayer.report_html import write_html
        write_html(sub, payload, ml, html)
        print(f"HTML report: {html}")
    print(f"Elapsed: {time.time() - t0:.1f} s")


def _df_none(ml, c, engine, nprocs):
    from pyntacle.multilayer.distance import df_of_sets
    return float(df_of_sets(ml, np.zeros((1, 0), dtype=np.int32), c, engine, nprocs)[0])


def _layout(ml):
    """Shared 2-D positions from the aggregate, in [0, 1]."""
    import igraph as ig
    agg = ml.aggregate_binary()
    g = ig.Graph.Adjacency(agg.astype(int).tolist(), mode="undirected")
    xy = np.array(g.layout_fruchterman_reingold(niter=500, seed=np.random.default_rng(1).random((ml.n, 2)).tolist()).coords)
    xy -= xy.min(0)
    span = xy.max(0)
    span[span == 0] = 1
    return (xy / span).round(4).tolist()


def _edges(ml):
    return [e.tolist() for e in ml.edges]
