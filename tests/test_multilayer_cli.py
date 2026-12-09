"""`pyntacle multilayer` from the command line: every subcommand writes its report
and page in -o, bad input stops with one line."""
import os
import subprocess
import sys

import pytest

from conftest import REPO_ROOT

PYTHON = sys.executable
SUBS = ["describe", "versatility", "keyplayer", "communities", "percolation"]

# two kites on 8 nodes, a ring, and a dense layer (a 5-clique with a tail) holding a node x
# the others lack; the clique gives layer 3 the largest leading eigenvalue
L1 = "N1\tN2\n" + "".join(f"{a}\t{b}\n" for a, b in [("a", "b"), ("a", "c"), ("b", "c"), ("c", "d"), ("d", "e"),
                                                        ("e", "f"), ("d", "f"), ("f", "g"), ("g", "h"), ("h", "e")])
L2 = "N1\tN2\n" + "".join(f"{a}\t{b}\n" for a, b in zip("abcdefgh", "bcdefgha"))
L3 = "N1\tN2\n" + "".join(f"{a}\t{b}\n" for a, b in [(a, b) for i, a in enumerate("abcde") for b in "abcde"[i + 1:]]
                             + [("e", "f"), ("f", "g"), ("g", "h"), ("a", "x")])


def run(*argv):
    return subprocess.run([PYTHON, "-m", "pyntacle", "multilayer", *argv], capture_output=True, text=True,
                          cwd=REPO_ROOT)


@pytest.fixture
def layers(tmp_path):
    paths = []
    for i, text in enumerate((L1, L2, L3), 1):
        p = tmp_path / f"layer{i}.tsv"
        p.write_text(text)
        paths.append(str(p))
    return paths


def args(layers, out, *extra, three=True):
    a = ["-t", "edgelist", "-i1", layers[0], "-i2", layers[1]]
    if three:
        a += ["-i3", layers[2]]
    return a + ["-o", str(out), "--seed", "1", *extra]


@pytest.mark.parametrize("sub", SUBS)
def test_every_subcommand_writes_report_and_html(layers, tmp_path, sub):
    out = tmp_path / "out"
    extra = ["--runs", "3"] if sub in ("communities", "percolation") else []
    proc = run(sub, *args(layers, out, *extra))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = out / f"report_layer1_multilayer_{sub}.tsv"
    assert report.exists()
    text = report.read_text()
    assert text.startswith("Pyntacle report\t") and f"Analysis type\tmultilayer {sub}" in text
    assert "Omega*\t" in text
    assert (out / f"layer1_multilayer_{sub}.html").exists()


def test_no_plot_writes_no_html(layers, tmp_path):
    out = tmp_path / "out"
    proc = run("versatility", *args(layers, out, "--no-plot"))
    assert proc.returncode == 0, proc.stderr
    assert not any(f.endswith(".html") for f in os.listdir(out))


def test_two_layers_and_names(layers, tmp_path):
    out = tmp_path / "out"
    proc = run("describe", *args(layers, out, "--names", "kite,ring", three=False))
    assert proc.returncode == 0, proc.stderr
    text = (out / "report_layer1_multilayer_describe.tsv").read_text()
    assert "kite\t" in text and "ring\t" in text


def test_absent_nodes_are_reported(layers, tmp_path):
    proc = run("describe", *args(layers, tmp_path / "out", "--no-plot"))
    assert "1 nodes absent" in proc.stdout     # x only in layer 3


def test_names_must_match_the_layers(layers, tmp_path):
    proc = run("describe", *args(layers, tmp_path / "out", "--names", "a,b"))
    assert proc.returncode != 0
    assert "ERROR" in proc.stdout + proc.stderr and "--names" in proc.stdout + proc.stderr


def test_missing_file_is_one_line(layers, tmp_path):
    proc = run("describe", "-t", "edgelist", "-i1", layers[0], "-i2", str(tmp_path / "nope.tsv"))
    assert proc.returncode != 0
    assert "input file not found" in proc.stdout + proc.stderr
    assert "Traceback" not in proc.stderr


def test_k_too_large(layers, tmp_path):
    proc = run("keyplayer", *args(layers, tmp_path / "out", "-k", "8"))
    assert proc.returncode != 0 and "-k is at most 7" in proc.stdout + proc.stderr


def test_unknown_node_in_set(layers, tmp_path):
    proc = run("keyplayer", *args(layers, tmp_path / "out", "-n", "a,zz"))
    assert proc.returncode != 0 and "zz" in proc.stdout + proc.stderr


def test_info_scores_a_given_set(layers, tmp_path):
    out = tmp_path / "out"
    proc = run("keyplayer", *args(layers, out, "-n", "d,x", "--no-plot"))
    assert proc.returncode == 0, proc.stderr
    assert "d,x" in (out / "report_layer1_multilayer_keyplayer.tsv").read_text()


@pytest.mark.parametrize("cost", ["0", "0.5", "inf"])
def test_switch_cost_values(layers, tmp_path, cost):
    proc = run("keyplayer", *args(layers, tmp_path / "out", "-c", cost, "--no-plot"))
    assert proc.returncode == 0, proc.stderr


def test_negative_switch_cost_refused(layers, tmp_path):
    proc = run("keyplayer", *args(layers, tmp_path / "out", "-c", "-1"))
    assert proc.returncode != 0


def test_engines_give_the_same_report(layers, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    assert run("keyplayer", *args(layers, a, "--no-plot")).returncode == 0
    assert run("keyplayer", *args(layers, b, "--no-plot", "--engine", "python")).returncode == 0
    ta = (a / "report_layer1_multilayer_keyplayer.tsv").read_text().split("Key-player sets")[1]
    tb = (b / "report_layer1_multilayer_keyplayer.tsv").read_text().split("Key-player sets")[1]
    assert ta == tb


def test_dominance_warning_and_normalize(layers, tmp_path):
    # weakly coupled, the leading eigenvector of the supra-matrix sits on the clique of layer 3
    proc = run("versatility", *args(layers, tmp_path / "a", "--no-plot", "--omega", "0.05"))
    assert proc.returncode == 0, proc.stderr
    assert "follows layer L3" in proc.stdout
    proc = run("versatility", *args(layers, tmp_path / "b", "--no-plot", "--omega", "0.05", "--normalize", "lmax"))
    assert "follows layer" not in proc.stdout


def test_the_british_normalise_still_works_and_is_hidden(layers, tmp_path):
    proc = run("versatility", *args(layers, tmp_path / "uk", "--no-plot", "--omega", "0.05", "--normalise", "lmax"))
    assert proc.returncode == 0, proc.stderr
    assert "follows layer" not in proc.stdout
    report = (tmp_path / "uk" / "report_layer1_multilayer_versatility.tsv").read_text()
    assert "Layer normalization\tlmax" in report
    assert "--normalise" not in run("--help").stdout


def test_weighted_affinity_layers(tmp_path):
    p1, p2 = tmp_path / "w1.tsv", tmp_path / "w2.tsv"
    p1.write_text("N1\tN2\tw\na\tb\t2\nb\tc\t1\nc\ta\t4\nc\td\t1\n")
    p2.write_text("N1\tN2\tw\na\td\t1\nd\tb\t3\nb\tc\t1\n")
    out = tmp_path / "out"
    proc = run("versatility", "-t", "edgelist", "-i1", str(p1), "-i2", str(p2), "-w", "-wt", "affinity",
               "-o", str(out), "--no-plot")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    text = (out / "report_w1_multilayer_versatility.tsv").read_text()
    assert "Strength L1" in text and "affinity" in text


def test_omega_star_is_not_defined_when_a_layer_is_not_connected(layers, tmp_path):
    # node x has edges only in layer 3, so in L1 and L2 its replica is a component of its own
    out = tmp_path / "out"
    proc = run("describe", *args(layers, out, "--no-plot"))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "structural transition omega* =" not in proc.stdout
    assert "omega* is not defined: layers L1, L2 are not connected" in proc.stdout
    text = (out / "report_layer1_multilayer_describe.tsv").read_text()
    assert "Omega*\tnot defined (layers L1, L2 are not connected)" in text


def test_scan_adds_the_omega_table(layers, tmp_path):
    out = tmp_path / "out"
    proc = run("communities", *args(layers, out, "--scan", "--runs", "2", "--no-plot"))
    assert proc.returncode == 0, proc.stderr
    assert "Omega scan" in (out / "report_layer1_multilayer_communities.tsv").read_text()


@pytest.mark.parametrize("omega, coherent", [("0.1", "20 of 30"), ("1", "30 of 30")])
def test_the_example_layers_give_the_result_examples_readme_states(tmp_path, omega, coherent):
    # below omega* = 0.13 layer C keeps its two groups and n11-n20 change community in it;
    # at omega = 1 the coupling imposes one partition on the three layers
    ex = os.path.join(REPO_ROOT, "examples", "multilayer")
    proc = run("communities", "-t", "edgelist", *[x for i, L in enumerate("ABC", 1)
                                                  for x in (f"-i{i}", os.path.join(ex, f"layer_{L}.tsv"))],
               "--names", "A,B,C", "--omega", omega, "--seed", "1", "--no-plot", "-o", str(tmp_path))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    text = (tmp_path / "report_layer_A_multilayer_communities.tsv").read_text()
    assert "Omega*\t0.1314" in text and "Communities\t3" in text
    assert f"Coherent nodes\t{coherent}" in text
    if omega == "0.1":
        incoherent = sorted(l.split("\t")[0] for l in text.splitlines() if l.endswith("\tFalse"))
        assert incoherent == [f"n{i}" for i in range(11, 21)]
