A community (or module) is a group of nodes with more edges, or stronger
edges, among themselves than towards the rest of the network.
``pyntacle communities`` finds them with one of five algorithms, chosen as the
subcommand. Four of them place every node in exactly one community; clique
percolation lets communities overlap and can leave nodes out.

Algorithms
^^^^^^^^^^

.. list-table::
   :header-rows: 1
   :widths: 18 42 22 18

   * - Subcommand
     - How it works
     - Number of communities
     - Edge weights
   * - ``fastgreedy``
     - Starts with every node on its own and repeatedly merges the two
       communities whose union raises modularity most (`Clauset et al. 2004`_).
     - dendrogram cut at the highest modularity, or at ``-nc``
     - strengths
   * - ``leading-eigenvector``
     - Splits the network in two with the leading eigenvector of the
       modularity matrix, then splits each part again (`Newman 2006`_).
     - splitting stops when modularity no longer increases; ``-nc`` is an
       upper limit
     - strengths
   * - ``random-walk`` (Walktrap)
     - Two nodes are close when short random walks (``-steps``, default 4)
       started from them reach the same nodes with similar probabilities; the
       closest communities are merged step by step (`Pons and Latapy 2006`_).
     - dendrogram cut at the highest modularity, or at ``-nc``
     - strengths
   * - ``infomap``
     - Looks for the partition that describes the path of a random walker
       most compactly, the map equation (`Rosvall and Bergstrom 2008`_).
       Pyntacle asks igraph for 10 attempts.
     - set by the algorithm; ``-nc`` is ignored
     - strengths
   * - ``percolation`` (clique percolation)
     - Two cliques of *k* nodes (``-k``, default 3) are adjacent when they
       share *k* − 1 nodes; a community is the union of a chain of adjacent
       cliques (`Palla et al. 2005`_).
     - set by the algorithm; ``-nc`` is ignored
     - ignored

Infomap starts from random states: two runs on the same network can return
different partitions, and the command has no seed option.

Number of communities
^^^^^^^^^^^^^^^^^^^^^

Without ``-nc``, fastgreedy and random-walk cut their dendrogram where
modularity is highest, and leading-eigenvector keeps splitting while modularity
increases. With ``-nc``, fastgreedy and random-walk return exactly that many
communities, and leading-eigenvector returns at most that many. No community
spans two components, so ``-nc`` must lie between the number of components and
the number of nodes; ``-g`` keeps only the largest component.

Edge weights
^^^^^^^^^^^^

Community detection groups strongly tied nodes, so with ``-w`` every algorithm
except percolation reads tie strengths (:doc:`/weights`): 1/*w* for
``distance`` weights, *w* for ``affinity`` weights and \|*w*\| for ``signed``
weights. A strong negative weight, such as an anti-correlation, therefore ties
two nodes into the same community as much as a strong positive one. Clique
percolation uses only the presence of an edge.

Network preparation
^^^^^^^^^^^^^^^^^^^

Communities are searched on the undirected version of the network. A directed
pair of reciprocal edges (A→B and B→A) becomes one edge whose strength is the
sum of the two. ``-r`` removes nodes before the search, and ``-g`` restricts it
to the largest component; without ``-g`` every component is analysed.

Clique percolation
^^^^^^^^^^^^^^^^^^

A node that belongs to no *k*-clique belongs to no community and is missing
from the report. A node can belong to several communities: its ``Community``
cell lists them all and ``Clique`` lists the cliques that put it there. Every
node of a (*k* + 1)-clique also lies in a *k*-clique, so raising *k* can only
shrink the set of nodes assigned to a community. When *k* = 3 joins most of the
network into one community, try *k* = 4.

Filters and output
^^^^^^^^^^^^^^^^^^

``-n`` and ``-N`` keep the communities within a size range, ``-c`` and ``-C``
those whose nodes form a given number of connected components. Filtered
communities keep their numbers. The numbers follow the order in which the
algorithm returns the communities and do not rank them by size. The report
lists each node with its community; each community of at most 20 nodes is also
drawn in a figure (see :doc:`/cli/communities/index`).

.. _`Clauset et al. 2004`: https://doi.org/10.1103/PhysRevE.70.066111
.. _`Newman 2006`: https://doi.org/10.1073/pnas.0601602103
.. _`Pons and Latapy 2006`: https://doi.org/10.7155/jgaa.00124
.. _`Rosvall and Bergstrom 2008`: https://doi.org/10.1073/pnas.0706851105
.. _`Palla et al. 2005`: https://doi.org/10.1038/nature03607
