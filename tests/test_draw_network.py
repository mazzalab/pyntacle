"""draw_network writes the network figure with cairo when igraph can use it,
and with matplotlib otherwise.

pip installs cairocffi, which loads the cairo library of the system; where that
library is missing, igraph alone stops with "Plotting not available; please
install pycairo or cairocffi" and the command writes no figure.
"""
import igraph as ig
import pytest

from pyntacle import GraphTacle
from pyntacle.GraphTacle import draw_network


@pytest.fixture
def no_cairo(monkeypatch):
    monkeypatch.setattr(GraphTacle, "cairo_available", lambda: False)


@pytest.mark.parametrize("directed", [False, True])
@pytest.mark.parametrize("fmt", ["svg", "png", "pdf"])
def test_matplotlib_fallback_writes_the_figure(tmp_path, no_cairo, directed, fmt):
    g = ig.Graph.Ring(8, directed=directed)
    g.add_edge(0, 0)  # loops are not drawn, and are not an error
    g.vs["name"] = [f"n{i}" for i in range(g.vcount())]
    path = str(tmp_path / f"net.{fmt}")
    returned = draw_network(g, path, bbox=(300, 300), opacity=0.7, edge_width=0.8, vertex_size=15,
                            vertex_label=g.vs["name"], vertex_color=["green"] + ["red"] * 7)
    assert returned == path
    assert (tmp_path / f"net.{fmt}").stat().st_size > 0


@pytest.mark.parametrize("n", [0, 3])
def test_matplotlib_fallback_draws_networks_without_edges(tmp_path, no_cairo, n):
    path = tmp_path / f"empty{n}.png"
    draw_network(ig.Graph(n), str(path))
    assert path.stat().st_size > 0


def test_matplotlib_fallback_reads_the_label_attribute(tmp_path, no_cairo):
    g = ig.Graph.Ring(4)
    g.vs["label"] = ["A", "B", "C", "D"]
    path = tmp_path / "labels.svg"
    draw_network(g, str(path), vertex_label_size=2.5)
    svg = path.read_text()
    assert all(f"<!-- {label} -->" in svg for label in "ABCD")


@pytest.mark.skipif(not GraphTacle.cairo_available(), reason="no cairo binding with a cairo library")
def test_cairo_draws_the_figure(tmp_path):
    g = ig.Graph.Ring(8)
    path = tmp_path / "net.svg"
    draw_network(g, str(path), bbox=(300, 300))
    # cairo's SVG, not matplotlib's
    assert "Matplotlib" not in path.read_text()


def test_cairo_found_after_igraph_is_not_used(tmp_path):
    """igraph binds cairo when imported: a cairo module importable only later
    must not make draw_network call ig.plot, which would raise "Plotting not
    available"."""
    import os
    import subprocess
    import sys
    code = (
        "import sys\n"
        "sys.modules['cairo'] = None\n"      # igraph finds no cairo binding
        "sys.modules['cairocffi'] = None\n"
        "import igraph\n"
        "del sys.modules['cairo'], sys.modules['cairocffi']\n"
        "from pyntacle.GraphTacle import cairo_available, draw_network\n"
        "assert not cairo_available()\n"
        "draw_network(igraph.Graph.Ring(5), sys.argv[1])\n"
    )
    path = tmp_path / "late.svg"
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    subprocess.run([sys.executable, "-c", code, str(path)], check=True, cwd=repo_root, timeout=120)
    assert path.stat().st_size > 0


@pytest.mark.parametrize("preset", [None, "/somewhere/lib"])
def test_macos_cairo_search_restores_the_environment(tmp_path, monkeypatch, preset):
    import sys
    from pyntacle import _cairo
    monkeypatch.setattr(_cairo, "PREFIXES", (str(tmp_path),))
    monkeypatch.setitem(sys.modules, "cairo", None)       # no pycairo
    monkeypatch.setitem(sys.modules, "cairocffi", None)   # and cairocffi fails to load
    if preset is None:
        monkeypatch.delenv("DYLD_FALLBACK_LIBRARY_PATH", raising=False)
    else:
        monkeypatch.setenv("DYLD_FALLBACK_LIBRARY_PATH", preset)
    _cairo.load_macos_cairo()
    import os
    assert os.environ.get("DYLD_FALLBACK_LIBRARY_PATH") == preset
