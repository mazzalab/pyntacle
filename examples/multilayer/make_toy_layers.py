"""Writes the toy multilayer of this directory: layer_A.tsv, layer_B.tsv, layer_C.tsv.

Three unweighted layers on the same 30 nodes (n01 ... n30), as edge lists.
The layers are simulated as planted partitions: an edge joins two nodes of
the same group with probability P_IN and two nodes of different groups with
probability P_OUT. Layers A and B share three groups (n01-n10, n11-n20,
n21-n30), B with more noise; layer C splits the nodes in two other groups
(n01-n15, n16-n30).

    python make_toy_layers.py
"""
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
N_NODES, SEED = 30, 7
NODES = ["n{:02d}".format(i + 1) for i in range(N_NODES)]

#           groups (first node of each)   P_IN  P_OUT
LAYERS = {"A": ((0, 10, 20), 0.50, 0.03),
          "B": ((0, 10, 20), 0.40, 0.06),
          "C": ((0, 15), 0.35, 0.03)}


def layer(rng, starts, p_in, p_out):
    group = np.searchsorted(starts, np.arange(N_NODES), side="right")
    edges = []
    for i in range(N_NODES):
        for j in range(i + 1, N_NODES):
            if rng.random() < (p_in if group[i] == group[j] else p_out):
                edges.append((NODES[i], NODES[j]))
    return edges


def main():
    rng = np.random.default_rng(SEED)
    for name, (starts, p_in, p_out) in LAYERS.items():
        with open(os.path.join(HERE, f"layer_{name}.tsv"), "w") as fh:
            fh.write("N1\tN2\n")
            fh.writelines(f"{u}\t{v}\n" for u, v in layer(rng, starts, p_in, p_out))


if __name__ == "__main__":
    main()
