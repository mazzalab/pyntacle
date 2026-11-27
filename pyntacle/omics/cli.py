"""`pyntacle omics` arguments -> pipeline -> files."""
import functools
import os
import sys

import pandas as pd

from . import require
from .export import PYNTACLE_FLAGS, safe_name, write_network
from .loader import COMPRESSED, check_groups, check_matrix, load_inputs, read_metadata, read_table
from .provenance import Provenance

# options whose explicit use is recorded as "user" rather than "default"
_TX = ("gate_alpha", "gate_top", "gate_min_genes", "fdr", "n_perm", "seed")
_MG = ("stars_beta", "n_sub", "max_iter", "seed")
# metagenomics --method toposcore: options of the method, and the report names
# of those whose explicit use is recorded as "user"
_TP = ("time", "event", "landmark", "hr_band", "exclude", "edge_alpha", "clusters", "purity",
       "cutoffs", "rescue_taxon", "rescue_range", "signature")
_TP_PARAMS = ("prevalence", "hr_band", "exclude", "edge_alpha", "clusters", "purity", "landmark",
              "rescue_range")
_TP_BUILD = ("prevalence", "hr_band", "exclude", "edge_alpha", "clusters", "purity", "covariates")
# options that belong to one pipeline only
_ONLY = {"transcriptomics": ("input_scale", "tcga", "tcga_types", "biotype", "drop_sex_genes",
                             "gate_alpha", "gate_top", "gate_min_genes", "fdr", "n_perm"),
         "metagenomics": ("rank", "prevalence", "stars_beta", "n_sub", "max_iter", "method") + _TP}
_TABLE_EXT = (".tsv", ".csv", ".txt", ".tab")


def _given(argv):
    """Long option names the user typed, as argparse dests."""
    return frozenset(a[2:].split("=")[0].replace("-", "_") for a in argv if a.startswith("--"))


def _flag(dest):
    return "--" + dest.replace("_", "-")


def _refuse(wrong, what):
    if wrong:
        raise SystemExit("ERROR: {} only appl{} to {}".format(
            ", ".join(wrong), "ies" if len(wrong) == 1 else "y", what))


def _toposcore(args):
    return args.subcommand == "metagenomics" and args.method == "toposcore"


def _check_toposcore(args, given):
    """Outcome and mode of --method toposcore: build (an outcome) or score
    (--signature with --cutoffs)."""
    _refuse([_flag(d) for d in ("stars_beta", "n_sub", "max_iter", "seed") if d in given],
            "--method glasso (TOPOSCORE fits no graphical lasso and has no random step)")
    if args.prevalence == "auto":
        raise SystemExit("ERROR: --prevalence auto applies to --method glasso; give a threshold in (0, 1] "
                         "(TOPOSCORE default 0.025)")
    survival = bool(args.time or args.event)
    if survival and not (args.time and args.event):
        raise SystemExit("ERROR: --time and --event go together")
    if survival and args.group_col:
        raise SystemExit("ERROR: --time/--event (survival) and --group-col (two groups) are two different "
                         "outcomes: give one")
    if args.groups and not args.group_col:
        raise SystemExit("ERROR: --groups needs --group-col")
    if args.group_col and (not args.groups or len(args.groups.split(",")) != 2):
        raise SystemExit("ERROR: with --method toposcore, --groups names the two outcome groups, the "
                         "unfavourable one first: --groups UNFAVOURABLE,FAVOURABLE")
    if (survival or args.group_col) and not args.metadata:
        raise SystemExit("ERROR: the outcome columns need --metadata")
    if "landmark" in given and not survival:
        raise SystemExit("ERROR: --landmark needs --time and --event")
    if args.covariates and not survival:
        raise SystemExit("ERROR: with --method toposcore, --covariates enter the Cox models: "
                         "they need --time and --event")
    if args.signature:
        _refuse([_flag(d) for d in _TP_BUILD if d in given],
                "building a signature, not to --signature")
        if args.cutoffs is None:
            raise SystemExit("ERROR: --signature needs --cutoffs LOW,HIGH (the run that built the signature "
                             "reports them as 'cutoffs' in <prefix>_report.tsv)")
    elif not args.metadata or not (survival or args.group_col):
        raise SystemExit("ERROR: --method toposcore builds a signature from an outcome: give --metadata with "
                         "--time and --event, or with --group-col and --groups UNFAVOURABLE,FAVOURABLE "
                         "(or --signature to score with an existing signature)")


def _check_options(args, given):
    """Conflicts argparse cannot see, refused before any file is read."""
    for pipeline, dests in _ONLY.items():
        if args.subcommand != pipeline:
            _refuse([_flag(d) for d in dests if d in given], pipeline)
    if args.subcommand == "metagenomics":
        if _toposcore(args):
            return _check_toposcore(args, given)
        _refuse([_flag(d) for d in _TP if d in given], "--method toposcore")
    if args.tcga:
        if args.group_col:
            raise SystemExit("ERROR: --group-col does not apply with --tcga: "
                             "the groups come from the barcodes (--tcga-types)")
        if args.metadata and not args.covariates:
            raise SystemExit("ERROR: with --tcga, -m is read only for --covariates")
    elif "tcga_types" in given:
        raise SystemExit("ERROR: --tcga-types needs --tcga")
    elif not args.metadata or not args.group_col:
        raise SystemExit("ERROR: --metadata and --group-col are required"
                         + (" (or --tcga)" if args.subcommand == "transcriptomics" else ""))
    if args.covariates and not args.metadata:
        raise SystemExit("ERROR: --covariates needs --metadata")
    if args.drop_sex_genes and not args.biotype:
        raise SystemExit("ERROR: --drop-sex-genes needs gene symbols: pass --biotype")


def _metadata(args):
    return read_metadata(args.metadata, args.sep)


def _prefix(path):
    """Input file name without its table and compression extensions."""
    name = os.path.basename(path)
    for exts in (COMPRESSED, _TABLE_EXT):
        for ext in exts:
            if name.lower().endswith(ext):
                name = name[: -len(ext)]
                break
    return name


def _tcga_inputs(args, given, groups, covariates, prov):
    from .transcriptomics.tcga import orient_barcodes, parse_types, tcga_groups
    codes = parse_types(args.tcga_types)
    if groups:
        unknown = set(groups) - set(codes.values())
        if unknown:
            raise SystemExit("ERROR: --groups not among the --tcga groups ({}): {}".format(
                ", ".join(codes.values()), ", ".join(sorted(unknown))))
    X = orient_barcodes(read_table(args.inputFile, args.sep))
    X.columns = X.columns.astype(str)
    labels, dropped = tcga_groups(list(X.columns), codes)
    if groups:
        labels = labels[labels.isin(groups)]
    try:
        X = X[labels.index].astype(float)
    except ValueError:
        raise SystemExit("ERROR: non-numeric values in the matrix columns of the samples")
    check_matrix(X)
    kept = "/".join(codes)
    prov.record("input", "tcga_types", args.tcga_types, "user" if "tcga_types" in given else "default")
    prov.record("input", "tcga_dropped_other_type", len(dropped["other_type"]), "data-driven",
                "sample types other than " + kept)
    prov.record("input", "tcga_dropped_duplicate", len(dropped["duplicate"]), "data-driven",
                "extra aliquots of the same patient")
    meta = None
    if covariates:
        meta = _metadata(args)
        missing = [s for s in labels.index if s not in meta.index]
        if missing:
            raise SystemExit("ERROR: {} sample(s) missing from the metadata, needed for --covariates: {}"
                             .format(len(missing), ", ".join(missing[:5])))
    return X, labels, meta


def run_omics(args, argv=None):
    require()
    given = _given(sys.argv if argv is None else argv)
    _check_options(args, given)
    prov = Provenance(args.subcommand)
    if _toposcore(args):
        return _run_toposcore(args, given, prov)
    groups = args.groups.split(",") if args.groups else None
    covariates = args.covariates.split(",") if args.covariates else None

    if args.subcommand == "transcriptomics" and args.tcga:
        X, labels, meta = _tcga_inputs(args, given, groups, covariates, prov)
    else:
        features = None
        if args.subcommand == "metagenomics":
            from .metagenomics.taxonomy import select_rank
            features = functools.partial(select_rank, rank=args.rank, prov=prov)
        X, labels = load_inputs(args.inputFile, args.metadata, args.group_col, groups, args.sep, prov,
                                features=features)
        meta = _metadata(args) if covariates else None
    if covariates:
        missing = [c for c in covariates if c not in meta.columns]
        if missing:
            raise SystemExit("ERROR: --covariates not in metadata: " + ", ".join(missing))
    check_groups(labels)
    files = {}
    for g in labels.unique():
        files.setdefault(safe_name(g), []).append(g)
    clash = [" / ".join(v) for v in files.values() if len(v) > 1]
    if clash:
        raise SystemExit("ERROR: groups that would write the same file: " + "; ".join(clash))
    for g, n in labels.value_counts().items():
        prov.record("input", "n_" + str(g), int(n), "data-driven")

    if args.subcommand == "transcriptomics":
        from . import transcriptomics
        from .transcriptomics import select
        annotation = None
        if args.biotype == "mygene":
            annotation = select.query_mygene(X.index)
        elif args.biotype:
            annotation = select.load_annotation(args.biotype)
        result = transcriptomics.run(
            X, labels, prov=prov, meta=meta, input_scale=args.input_scale, annotation=annotation,
            drop_sex_genes=args.drop_sex_genes, covariates=covariates, gate_alpha=args.gate_alpha,
            gate_top=args.gate_top, gate_min_genes=args.gate_min_genes, fdr=args.fdr,
            n_perm=args.n_perm, seed=20260731 if args.seed is None else args.seed,
            user_set=frozenset(k for k in _TX if k in given))
    else:
        from . import metagenomics
        result = metagenomics.run(
            X, labels, prov=prov, meta=meta, prevalence="auto" if args.prevalence is None else args.prevalence,
            covariates=covariates,
            stars_beta=args.stars_beta, n_sub=args.n_sub, max_iter=args.max_iter, seed=0 if args.seed is None else args.seed,
            user_set=frozenset(k for k in _MG if k in given))

    prefix = args.prefix or _prefix(args.inputFile)
    os.makedirs(args.outdir, exist_ok=True)
    written = {}
    for g, res in result.items():
        written[g] = write_network(res["edges"], res["nodes"], args.outdir, prefix, g)
        print("{}: {} nodes, {} edges -> {}".format(g, written[g]["n_nodes"], written[g]["n_edges"],
                                                    written[g]["edgelist"]))
        if args.save_stages:
            for name, df in res["stages"].items():
                df.to_csv(os.path.join(args.outdir, "{}_{}_{}.tsv.gz".format(
                    prefix, safe_name(g), name)), sep="\t")
    prov.write(args.outdir, prefix)
    for w in prov.warnings:
        print("WARNING: " + w)
    print("Report: " + os.path.join(args.outdir, prefix + "_report.tsv"))
    print("Weights are signed partial correlations; analyse the networks with "
          "`pyntacle <command> -t edgelist -i <network>.tsv {}`".format(PYNTACLE_FLAGS))
    return written


def _outcome(args, meta):
    """Survival (--time, --event) or two groups (--group-col, --groups) of the
    samples that have it."""
    from .metagenomics.toposcore import Outcome
    if args.time:
        missing = [c for c in (args.time, args.event) if c not in meta.columns]
        if missing:
            raise SystemExit("ERROR: not in metadata columns: " + ", ".join(missing))
        sub = meta[[args.time, args.event]].dropna()
        time = pd.to_numeric(sub[args.time], errors="coerce")
        if time.isna().any() or (time < 0).any():
            raise SystemExit("ERROR: --time {!r} must hold non-negative numbers".format(args.time))
        ev = sub[args.event]
        if ev.dtype == bool:
            event = ev
        else:
            values = set(pd.to_numeric(ev, errors="coerce").dropna()) if pd.api.types.is_numeric_dtype(ev) else set()
            if not pd.api.types.is_numeric_dtype(ev) or not values <= {0, 1}:
                raise SystemExit("ERROR: --event {!r} must be 1/0 or True/False; found {}".format(
                    args.event, ", ".join(map(str, sorted(set(ev.astype(str)))[:6]))))
            event = ev.astype(int) == 1
        if not event.any():
            raise SystemExit("ERROR: no event in --event {!r}: the Cox models need at least one".format(args.event))
        return Outcome("survival", time=time, event=event, landmark=args.landmark), len(meta) - len(sub)
    if args.group_col not in meta.columns:
        raise SystemExit("ERROR: --group-col {!r} not in metadata columns: {}".format(
            args.group_col, ", ".join(map(str, meta.columns[:20]))))
    groups = tuple(g.strip() for g in args.groups.split(","))
    labels = meta[args.group_col].dropna().astype(str)
    unknown = [g for g in groups if g not in set(labels)]
    if unknown:
        raise SystemExit("ERROR: --groups not found in column {!r}: {} (values: {})".format(
            args.group_col, ", ".join(unknown), ", ".join(sorted(set(labels))[:10])))
    kept = labels[labels.isin(groups)]
    return Outcome("groups", unfavourable=kept == groups[0], groups=groups), len(meta) - len(kept)


def _run_toposcore(args, given, prov):
    from .metagenomics import toposcore as tp
    from .metagenomics.taxonomy import select_rank
    from .loader import load_matrix
    meta = _metadata(args) if args.metadata else None
    outcome, n_without = (_outcome(args, meta) if meta is not None and (args.time or args.group_col)
                          else (None, 0))
    samples = meta if outcome is None else meta.loc[outcome.samples()]
    X = load_matrix(args.inputFile, samples, args.sep, prov,
                    features=functools.partial(select_rank, rank=args.rank, prov=prov))
    if outcome is not None:
        outcome = outcome.subset(X.columns)
        X = X[list(outcome.samples())]
        prov.record("input", "outcome", outcome.describe(), "user",
                    "{} metadata row(s) without it".format(n_without))
        y = outcome.endpoint()
        prov.record("input", "endpoint", "{} unfavourable, {} favourable, {} not evaluable".format(
            int((y == 1).sum()), int((y == 0).sum()), int(y.isna().sum())), "data-driven",
            "event before --landmark / follow-up reaching it / censored before it"
            if outcome.kind == "survival" else "the two --groups")
        if outcome.kind == "groups":
            check_groups(outcome.columns()["group"])
    if args.covariates:
        missing = [c for c in args.covariates.split(",") if c not in meta.columns]
        if missing:
            raise SystemExit("ERROR: --covariates not in metadata: " + ", ".join(missing))
    exclude = (tp.EXCLUDE if args.exclude is None else
               () if args.exclude.strip().lower() == "none" else
               tuple(t.strip() for t in args.exclude.split(",") if t.strip()))
    rescue = None if args.rescue_taxon.strip().lower() == "none" else args.rescue_taxon
    user = frozenset(k for k in _TP_PARAMS if k in given)
    if args.signature:
        result = tp.score(X, tp.read_signature(args.signature), args.cutoffs, prov=prov, outcome=outcome,
                          rescue_taxon=rescue, rescue_range=args.rescue_range, user_set=user)
    else:
        result = tp.build(X, outcome, prov=prov,
                          prevalence=tp.PREVALENCE if args.prevalence is None else args.prevalence,
                          band=args.hr_band, exclude=exclude, edge_alpha=args.edge_alpha,
                          n_clusters=args.clusters, purity=args.purity, cutoffs=args.cutoffs,
                          rescue_taxon=rescue, rescue_range=args.rescue_range, meta=meta,
                          covariates=args.covariates.split(",") if args.covariates else None,
                          user_set=user)
    prefix = args.prefix or _prefix(args.inputFile)
    written = tp.write(result, args.outdir, prefix, save_stages=args.save_stages)
    prov.write(args.outdir, prefix)
    print(_toposcore_summary(result))
    for path in written.values():
        print("  " + path)
    for w in prov.warnings:
        print("WARNING: " + w)
    print("Report: " + os.path.join(args.outdir, prefix + "_report.tsv"))
    if "network" in written:
        print("Weights are -log10(p) x sign(OR - 1); analyse the network with "
              "`pyntacle <command> -t edgelist -i {} {}`".format(written["network"], PYNTACLE_FLAGS))
    return written


def _toposcore_summary(result):
    parts = []
    if "filter" in result:
        f = result["filter"]
        parts.append("{} taxa screened, {} kept".format(len(f), int(f["kept"].sum())))
    if "edges" in result:
        parts.append("{} edges, {} connected taxa in {} clusters".format(
            len(result["edges"]), len(result["membership"]), len(result["clusters"])))
        sig = result["signature"]
        parts.append("SIG1 {} taxa, SIG2 {} taxa".format(int((sig == "SIG1").sum()), int((sig == "SIG2").sum())))
    if "scores" in result:
        sc = result["scores"]
        parts.append("{} samples scored".format(len(sc)))
        if "toposcore" in sc:
            parts.append(", ".join("{} {}".format(k, v) for k, v in sc["toposcore"].value_counts().sort_index().items()))
    return "TOPOSCORE: " + "; ".join(parts)
