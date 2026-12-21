# Pyntacle

[![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-brightgreen)](https://mazzalab.github.io/pyntacle/)

<p align="center">
  <img src="https://raw.githubusercontent.com/mazzalab/pyntacle/master/Documentation/source/_static/pyntacle_workflow.png" width="900"
       alt="Pyntacle workflow: network files or omics profiles are read into the Graphtacle object, analyzed by the commands and written as TSV reports, figures and interactive HTML">
</p>

Pyntacle is a command-line toolkit for network analysis. It finds the groups
of nodes that matter most in a network — key players and central groups — and
computes local, global and mesoscale metrics, communities and percolation
dynamics, on a single network or on a multilayer network whose layers share
the same nodes. The `omics` command builds the networks themselves from raw
transcriptomics or microbiome data. The compute-heavy searches run in
parallel, compiled code.

## Features

| Command | What it does |
|---|---|
| `local`, `global` | node-level and whole-network metrics |
| `keyplayer` | key-player indices (F, dF, dR, m-reach) for a node set, or the best set of size *k* (brute force, greedy, gradient descent) |
| `groupcentrality` | group degree, closeness and betweenness, or the best group of size *k* |
| `mesoscale` | topological overlap (GTOM) and topological importance |
| `communities` | fastgreedy, infomap, leading eigenvector, random walk, percolation |
| `percolation` | spreading dynamics with per-edge thresholds, with an interactive report |
| `multilayer` | 2 or 3 layers on the same nodes: layer comparison and the coupling ω\* above which they behave as one network, versatility, key players on the multilayer distance, multilayer communities (Mucha et al. 2010), percolation |
| `omics` | association networks (partial correlations) from RNA-seq counts or microbiome abundances; samples scored with a published TOPOSCORE microbiome signature (Derosa et al. 2024), with the co-occurrence network of the signature taxa built by the paper's method, with `metagenomics --method toposcore --signature FILE` |
| `set`, `convert`, `extract`, `generate` | set operations between networks, format conversion, components, random graphs |

Edge weights can be declared as distances, affinities or signed associations:
each metric reads the view it needs.

Coming from Pyntacle 1.3.2? Version 2.0 has a new command line and a few
metrics give different values: [CHANGELOG.md](https://github.com/mazzalab/pyntacle/blob/master/CHANGELOG.md) lists every change.

## Documentation

The full documentation is at <https://mazzalab.github.io/pyntacle/>.

## Installation

Pyntacle runs on Linux and macOS. `pip` compiles its extensions with the
system's C compiler: gcc on Linux, the Xcode Command Line Tools on macOS
(`xcode-select --install`).

### From PyPI

```bash
pip install pyntacle            # or "pyntacle[omics]" for the omics command
pyntacle --help
```

igraph draws the network figures with the cairo library of the system,
through cairocffi, which pip installs with Pyntacle. Most Linux systems have
cairo (`libcairo2`); on macOS run `brew install cairo`. Without cairo the
figures are drawn with matplotlib. On macOS, `brew install libomp` before
installing lets the compiled searches run on several threads (`-np`).

### From the repository, with conda

The [conda](https://docs.conda.io/en/latest/miniconda.html) environment
provides Python and every dependency, pycairo included.

```bash
git clone https://github.com/mazzalab/pyntacle.git
cd pyntacle
conda env create -f environment.yml
conda activate pyntacle
conda install llvm-openmp     # macOS only
pip install .
pyntacle --help
```

On macOS, `llvm-openmp` lets the compiled searches run on several threads
(`-np`); without it they run on one.

## Quick start

From the root of the repository:

```bash
# per-node metrics
pyntacle local -t edgelist -i examples/figure_8.egl -o out/

# the best pair of key players for every index, greedy search
pyntacle keyplayer kp-finder -t edgelist -i examples/figure_8.egl -k 2 -oper all -a greedy -o out/

# one network per sample group from microbiome abundances, then its key players
pyntacle omics metagenomics -i examples/omics/relabund.tsv -m examples/omics/samples.tsv --group-col condition -o nets/
pyntacle keyplayer kp-finder -t edgelist -w -wt signed -i nets/relabund_tumor.tsv -k 2 -oper all -a greedy -o kp/
```

Every analysis writes a TSV report and, unless `--no-plot` is given, a figure
and an interactive HTML report.

[examples/README.md](https://github.com/mazzalab/pyntacle/blob/master/examples/README.md) has a command for every analysis.

## Documentation

The documentation covers installation, a tutorial, every command and the
definition of every metric. Build it with:

```bash
pip install -r Documentation/requirements.txt
cd Documentation && make html
# open Documentation/build/html/index.html
```

## Tests

```bash
python setup.py build_ext --inplace
pytest tests
```

GitHub Actions runs the same steps, and builds the documentation, on every
push (`.github/workflows/tests.yml`).

## Citation

If you use Pyntacle, please cite:

> Parca L, Truglio M, Biagini T, Castellana S, Petrizzelli F, Capocefalo D,
> Jordán F, Carella M, Mazza T. Pyntacle: a parallel computing-enabled framework
> for large-scale network biology analysis. *GigaScience* 2020;9(10):giaa115.
> [doi:10.1093/gigascience/giaa115](https://doi.org/10.1093/gigascience/giaa115)

The citation of this release is in [CITATION.cff](https://github.com/mazzalab/pyntacle/blob/master/CITATION.cff).

## License

GNU General Public License v3.0 — see [LICENSE](https://github.com/mazzalab/pyntacle/blob/master/LICENSE).
