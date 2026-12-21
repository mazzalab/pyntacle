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
