Multilayer networks
===================

A **multilayer network** describes the same nodes through several kinds of
relation, one network per relation (a *layer*). For example, a set of patients
can be joined once by similar mutations, once by similar expression and once by
similar microbiota. The ``multilayer`` command (:doc:`../cli/multilayer/index`)
analyzes two or three layers together. It uses the formalism of
`De Domenico et al. (2013)`_, in which each node has one *replica* per layer and
every replica of a node is coupled to its other replicas (categorical coupling).

This page defines every quantity the command reports, with the reference behind
each one.

.. _`De Domenico et al. (2013)`: https://doi.org/10.1103/PhysRevX.3.041022

.. contents::
   :local:
   :depth: 2

Notation
--------

The command uses the following notation:

- There are :math:`n` nodes, which is the union of the node names in the layer
  files, and :math:`L` layers.
- :math:`A^{[l]}` is the :math:`n \times n` matrix of layer :math:`l`. Its
  entries are the tie strengths (1 for an unweighted edge). With ``-w``, the
  strengths and the edge lengths follow :doc:`/weights`.
- A node missing from a layer file has no edge in that layer.

The **supra-adjacency matrix** puts the layers on the diagonal and the coupling
:math:`\omega` between the replicas of each node:

.. math::
  \mathcal{A}(\omega) = \bigoplus_{l=1}^{L} A^{[l]} \;+\; \omega\,(J_L - I_L) \otimes I_n

Here :math:`J_L` is the :math:`L \times L` matrix of ones. Its Laplacian is
:math:`\mathcal{L}(\omega) = \mathcal{D} - \mathcal{A}(\omega)`, where
:math:`\mathcal{D}` is the diagonal matrix of row sums.

**Layer normalization.** With ``--normalize lmax``, every :math:`A^{[l]}` is
divided by its largest eigenvalue :math:`\lambda_{\max}^{[l]}` before coupling.
After this, no layer dominates the spectrum because it is denser or has
stronger hubs.

Comparing the layers (``describe``)
-----------------------------------

Per layer
"""""""""

For each layer the command reports:

- edges, density, mean degree and components;
- diameter and average path length, which use the edge lengths;
- transitivity;
- the largest eigenvalue;
- the **von Neumann entropy** of the density matrix
  :math:`\rho = \mathcal{L}^{[l]} / \operatorname{tr}\mathcal{L}^{[l]}`, which is
  :math:`h = -\operatorname{tr}(\rho \log \rho)` (`De Domenico et al. 2015a`_).

Per pair of layers
""""""""""""""""""

For each pair of layers the command reports:

- the number of edges in common and their **Jaccard** index;
- the Pearson and Spearman correlation of the node degrees;
- the Spearman correlation of the node-to-node distances (pairs connected in
  both layers);
- the **spectral distance**, which is the square root of the Jensen-Shannon
  divergence between the two density matrices:
  :math:`\sqrt{h(\tfrac{\rho_a+\rho_b}{2}) - \tfrac{h(\rho_a)+h(\rho_b)}{2}}`
  (`De Domenico et al. 2015a`_).

Two layers that are copies of one another have a Jaccard index of 1 and a
spectral distance of 0.

Structural reducibility
"""""""""""""""""""""""

The quality of a set of layers is

.. math::
  q = 1 - \frac{\overline{h}}{h_{\text{agg}}}

where :math:`\overline{h}` is the mean entropy of the layers and
:math:`h_{\text{agg}}` is the entropy of the aggregate (the sum of the layers;
`De Domenico et al. 2015a`_). The command merges the two closest layers by
spectral distance, recomputes the distances, and repeats until one layer is
left. The table gives :math:`q` at each step. The number of layers with the
highest :math:`q` is the most informative grouping.

Coupling: the structural transition :math:`\omega^*`
""""""""""""""""""""""""""""""""""""""""""""""""""""

For connected layers, the algebraic connectivity :math:`\lambda_2` of
:math:`\mathcal{L}(\omega)` behaves differently on each side of a threshold
(`Radicchi and Arenas 2013`_):

- **For small** :math:`\omega`, :math:`\lambda_2` equals :math:`L\,\omega`.
  The slowest mode of the system is then the separation of the layers, which
  behave as distinct networks.
- **Above a threshold** :math:`\omega^*`, :math:`\lambda_2` stops following
  that line. It approaches :math:`\lambda_2` of the mean Laplacian
  :math:`\tfrac{1}{L}\sum_l \mathcal{L}^{[l]}`, and the system behaves as one
  network.

Pyntacle finds :math:`\omega^*` by bisection on :math:`\log\omega` and prints
it on every run. ``describe`` also draws the curve :math:`\lambda_2(\omega)`.

The transition exists only when every layer is connected. A node without edges
in a layer, including a node absent from that layer's file, is a piece of its
own there, and any piece cut off in one layer keeps :math:`\lambda_2` below
:math:`L\,\omega` for every :math:`\omega`. In that case the report gives
:math:`\omega^*` as not defined and names the layers that are not connected. To
compute it, keep only the nodes connected in every layer.

Central nodes (``versatility``)
-------------------------------

Per-layer degrees
"""""""""""""""""

For a node :math:`i`:

- :math:`k_i^{[l]}` is its degree in layer :math:`l`;
- :math:`o_i = \sum_l k_i^{[l]}` is its **overlapping degree**;
- the **participation coefficient** (`Battiston et al. 2014`_) is

.. math::
  P_i = \frac{L}{L-1}\left[1 - \sum_{l} \left(\frac{k_i^{[l]}}{o_i}\right)^2\right]

:math:`P_i` is 1 when the edges of the node are spread evenly over the
layers, and 0 when they all sit in one layer. **Multiplexity** is the share of
layers in which the node has at least one edge.

**Shared neighbors** counts the neighbors that are linked to the node in at
least two layers.

Versatility
"""""""""""

**Versatility** is the centrality of a node computed on
:math:`\mathcal{A}(\omega)` and summed over the replicas of the node
(`De Domenico et al. 2015b`_). Pyntacle reports three versions, each divided
by its maximum:

- **eigenvector**: the leading eigenvector of :math:`\mathcal{A}`;
- **Katz**: :math:`(I - \alpha\mathcal{A})^{-1}\mathbf{1}` with
  :math:`\alpha = 0.99/\lambda_{\max}(\mathcal{A})`;
- **PageRank**: damping 0.85 on the row-normalized :math:`\mathcal{A}`.

Eigenvector versatility is reported at ``--omega`` and at :math:`\omega^*`.

.. note::

   The leading eigenvector of :math:`\mathcal{A}` concentrates on the layer
   with the largest :math:`\lambda_{\max}^{[l]}`, and the effect is strongest
   for small :math:`\omega`. Eigenvector versatility can then rank the nodes
   as that layer alone would.

   Pyntacle reports the Spearman correlation of eigenvector versatility with
   the eigenvector centrality of each layer and of the aggregate. It warns when
   the correlation with one layer exceeds 0.9. ``--normalize lmax`` removes
   the effect.

Multilayer distance and closeness
"""""""""""""""""""""""""""""""""

The **multilayer distance** :math:`d_c(i,j)` is the length of the shortest path
from any replica of :math:`i` to any replica of :math:`j`:

- edges inside a layer have their edge length;
- moving between two replicas of the same node costs :math:`c`
  (``-c/--switch-cost``);
- with :math:`c=0` the layers merge, and :math:`d_0` is the distance on their
  union;
- with :math:`c=\infty` a path cannot change layer, and :math:`d_\infty` is the
  shortest of the layer distances.

Pyntacle computes :math:`d_c` with a compiled Dijkstra that starts from all
replicas of a node at once, in parallel with ``-np``.

**Harmonic closeness** is

.. math::
  C_i = \frac{1}{n-1}\sum_{j \ne i} \frac{1}{d_c(i,j)}

with :math:`1/\infty = 0`.

Key players (``keyplayer``)
---------------------------

The score of a set :math:`K` is Borgatti's distance fragmentation
(:ref:`kpp-neg`, `Borgatti 2006`_) of the nodes left after removing every
replica of the nodes in :math:`K`, computed on :math:`d_c`:

.. math::
  dF_c(K) = 1 - \frac{2\sum_{i>j,\; i,j \notin K} 1/d_c(i,j)}{(n-k)(n-k-1)}

There are two search algorithms:

- ``-a brute_force`` scores every set of ``-k`` nodes and reports every set
  tied at the optimum (listed up to ``--max-ties``; the count is exact).
- ``-a greedy`` adds, one node at a time, the node that raises
  :math:`dF_c` the most. Ties are broken at random, reproducibly with
  ``--seed``.

With ``-n``, the command scores the given set instead of searching.

For each reported set, the report also gives :math:`dF` of each layer alone
and of the aggregate (:math:`c = 0`), before and after removal. This shows
which layer the set fragments.

Communities (``communities``)
-----------------------------

Communities of the replicas maximize the multilayer modularity of
`Mucha et al. (2010)`_:

.. math::
  Q = \frac{1}{2\mu}\sum_{il,\,jr}\left[\left(A^{[l]}_{ij} - \gamma\frac{k_i^{[l]}k_j^{[l]}}{2m_l}\right)\delta_{lr} + \delta_{ij}\,\omega\,(1-\delta_{lr})\right]\delta(g_{il}, g_{jr})

where :math:`2\mu` is the total strength of the supra-graph and :math:`\gamma`
is the resolution (``--gamma``).

Pyntacle maximizes :math:`Q` with Louvain (`Blondel et al. 2008`_) on the
modularity matrix. It keeps the best of ``--runs`` restarts and numbers the
communities by size.

A node is **coherent** when all of its replicas fall in the same community.
``--scan`` repeats the analysis over :math:`\omega` from 0.01 to 10 and
reports, at each value:

- the number of communities;
- the share of coherent nodes;
- :math:`Q`.

The modularity matrix is dense, so the command accepts up to 6000 replicas
(:math:`L \times n`).

Percolation (``percolation``)
-----------------------------

Nodes are removed one at a time in four orders:

- decreasing eigenvector versatility;
- decreasing overlapping degree;
- decreasing aggregate degree;
- a random order, averaged over ``--runs`` orders.

After each removal, Pyntacle records:

- the largest component of each layer;
- the largest component of the aggregate;
- the **largest viable cluster**, the largest set of nodes connected to each
  other in every layer at once (`Baxter et al. 2012`_).

The critical fraction :math:`f_c` is the first removed fraction at which a
cluster holds less than half of the nodes still present.

Requiring connection in every layer makes a multilayer system more fragile
than its aggregate. A gap between the :math:`f_c` of the viable cluster and
the :math:`f_c` of the aggregate measures that fragility.

References
----------

- Baxter, G. J., Dorogovtsev, S. N., Goltsev, A. V., and Mendes, J. F. F. 2012.
  Avalanche collapse of interdependent networks. *Phys Rev Lett* 109:248701.
  https://doi.org/10.1103/PhysRevLett.109.248701
- Battiston, F., Nicosia, V., and Latora, V. 2014. Structural measures for
  multiplex networks. *Phys Rev E* 89:032804. https://doi.org/10.1103/PhysRevE.89.032804
- Blondel, V. D., Guillaume, J.-L., Lambiotte, R., and Lefebvre, E. 2008. Fast
  unfolding of communities in large networks. *J Stat Mech* P10008.
  https://doi.org/10.1088/1742-5468/2008/10/P10008
- Borgatti, S. P. 2006. Identifying sets of key players in a social network.
  *Comput Math Organ Theory* 12:21–34. https://doi.org/10.1007/s10588-006-7084-x
- De Domenico, M., et al. 2013. Mathematical formulation of multilayer networks.
  *Phys Rev X* 3:041022. https://doi.org/10.1103/PhysRevX.3.041022
- De Domenico, M., Nicosia, V., Arenas, A., and Latora, V. 2015a. Structural
  reducibility of multilayer networks. *Nat Commun* 6:6864. https://doi.org/10.1038/ncomms7864
- De Domenico, M., Solé-Ribalta, A., Omodei, E., Gómez, S., and Arenas, A. 2015b.
  Ranking in interconnected multilayer networks reveals versatile nodes.
  *Nat Commun* 6:6868. https://doi.org/10.1038/ncomms7868
- Mucha, P. J., Richardson, T., Macon, K., Porter, M. A., and Onnela, J.-P. 2010.
  Community structure in time-dependent, multiscale, and multiplex networks.
  *Science* 328:876–878. https://doi.org/10.1126/science.1184819
- Radicchi, F., and Arenas, A. 2013. Abrupt transition in the structural
  formation of interconnected networks. *Nat Phys* 9:717–720. https://doi.org/10.1038/nphys2761

.. _`De Domenico et al. 2015a`: https://doi.org/10.1038/ncomms7864
.. _`De Domenico et al. 2015b`: https://doi.org/10.1038/ncomms7868
.. _`Radicchi and Arenas 2013`: https://doi.org/10.1038/nphys2761
.. _`Battiston et al. 2014`: https://doi.org/10.1103/PhysRevE.89.032804
.. _`Borgatti 2006`: https://doi.org/10.1007/s10588-006-7084-x
.. _`Mucha et al. (2010)`: https://doi.org/10.1126/science.1184819
.. _`Blondel et al. 2008`: https://doi.org/10.1088/1742-5468/2008/10/P10008
.. _`Baxter et al. 2012`: https://doi.org/10.1103/PhysRevLett.109.248701
