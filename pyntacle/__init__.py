"""Pyntacle: network analysis for biological and omics networks."""
import sys

__version__ = "2.0.1"

if sys.platform == "darwin" and "igraph" not in sys.modules:
    # before igraph, which looks for cairo once, when it is imported
    from pyntacle._cairo import load_macos_cairo
    load_macos_cairo()
