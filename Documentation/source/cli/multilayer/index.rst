multilayer
==========

Analyzes two or three networks on the same nodes as one multilayer network. Each
input file is a layer: for example, patients joined by similar mutations, by
similar expression and by similar microbiota. Nodes are matched by name; a node
absent from a layer file is isolated in that layer. The definitions behind every
number are in :doc:`/multilayer/multilayer`.

Specific usage
--------------
.. code-block:: console

   pyntacle multilayer describe    -t {fileType} -i1 {layer1} -i2 {layer2} [-i3 {layer3}]
   pyntacle multilayer versatility -t {fileType} -i1 {layer1} -i2 {layer2} [-i3 {layer3}]
   pyntacle multilayer keyplayer   -t {fileType} -i1 {layer1} -i2 {layer2} [-i3 {layer3}] [-k {k-size} | -n {node-list}]
   pyntacle multilayer communities -t {fileType} -i1 {layer1} -i2 {layer2} [-i3 {layer3}] [--scan]
   pyntacle multilayer percolation -t {fileType} -i1 {layer1} -i2 {layer2} [-i3 {layer3}]

Subcommand summary
------------------

describe
  Each layer (edges, density, diameter, transitivity, entropy, largest
  eigenvalue), each pair of layers (edges in common, correlation of degrees
  and of distances, spectral distance), structural reducibility, and the
  coupling ω* above which the layers behave as one network.

versatility
  One row per node: degree in each layer, overlapping degree, participation
  coefficient, eigenvector/Katz/PageRank versatility, eigenvector versatility
  at ω*, harmonic closeness on the multilayer distance, neighbors shared by
  two or more layers. Warns when eigenvector versatility follows a single
  layer.

keyplayer
  The ``-k`` nodes whose removal most raises the distance fragmentation dF,
  computed on the multilayer distance (``-a brute_force`` scores every set and
  reports all tied optima; ``-a greedy`` adds the best node one at a time), or
  the dF of a given set (``-n``). The report also gives the dF of each layer
  and of the aggregate before and after removal.

communities
  Communities of the replicas by the multilayer modularity of Mucha et al.,
  optimized by Louvain. ``--scan`` repeats it over ω from 0.01 to 10.

percolation
  Removes nodes by eigenvector versatility, overlapping degree, aggregate
  degree and at random (``--runs`` orders), and follows the largest component
  of every layer, of the aggregate and the largest viable cluster (nodes
  connected to each other in every layer at once).

The coupling and the multilayer distance
----------------------------------------

``--omega`` (default 1)
  Weight of the link between the replicas of a node in the supra-adjacency
  matrix, used by versatility, communities and the λ₂ curve. ω* is computed
  and printed on every run: below it the layers behave as separate networks,
  above it as one.

``-c`` / ``--switch-cost`` (default 1)
  Length of a change of layer in the multilayer distance. ``0`` merges the
  layers (the distance on their union); ``inf`` forbids changing layer (the
  shortest of the layer distances).

``--normalize lmax``
  Divides each layer by its largest eigenvalue before coupling. Without it,
  the leading eigenvector of the supra-matrix concentrates on the layer with
  the largest eigenvalue, and eigenvector versatility ranks nodes as that layer
  alone would. ``versatility`` warns when the Spearman correlation with one
  layer exceeds 0.9.

Weights
-------

With ``-w``, the weights are read as in every other command (see
:doc:`/weights`). Spectral measures (versatility, λ₂, entropy, modularity) read
the tie strength; the multilayer distance reads the edge length. All layers
share ``-t``, ``-s``, ``-nh``, ``-w``, ``-wt`` and ``-dt``.

Synopsis
--------
.. code-block:: console

   pyntacle multilayer <subcommand> [OPTIONS]


Options
-------
.. list-table::
   :header-rows: 1
   :widths: 18 8 12 12 14 36

   * - Option
     - Required
     - Type
     - Default
     - Choices
     - Help
   * - ``subcommand``
     - Yes
     - str
     - \ 
     - describe, versatility, keyplayer, communities, percolation
     - Select the analysis
   * - ``-t``, ``--fileType``
     - Yes
     - str
     - \ 
     - matrix, edgelist, sif, dot
     - File type of the layers (all layers share it)
   * - ``-i1``, ``--input1``
     - Yes
     - \ 
     - \ 
     - \ 
     - First layer
   * - ``-i2``, ``--input2``
     - Yes
     - \ 
     - \ 
     - \ 
     - Second layer
   * - ``-i3``, ``--input3``
     - No
     - \ 
     - \ 
     - \ 
     - Third layer
   * - ``--names``
     - No
     - \ 
     - \ 
     - \ 
     - Comma-separated layer names, one per layer (default L1,L2,L3)
   * - ``-s``, ``--sep``
     - No
     - str
     - \ 
     - \ 
     - Column separator of the input files (ex. ','); detected automatically if omitted
   * - ``-nh``, ``--NoHeader``
     - No
     - bool
     - False
     - \ 
     - Use this flag if your files don't have a header
   * - ``-w``, ``--weight``
     - No
     - bool
     - False
     - \ 
     - Use this flag if your layers are weighted
   * - ``-wt``, ``--weight-type``
     - No
     - str
     - distance
     - distance, affinity, signed
     - With -w, what the weights are: distance (a length, the default), affinity (a tie strength) or signed (a signed strength: the magnitude is used). Spectral measures read the strength, distances the length
   * - ``-dt``, ``--distance-transform``
     - No
     - str
     - inverse
     - inverse, one-minus, neglog
     - With -w and an affinity or signed weight type, how a strength a becomes a length: inverse 1/a (default), one-minus 1-a or neglog -ln(a)
   * - ``--omega``
     - No
     - float
     - 1
     - \ 
     - Coupling between the replicas of a node in the supra-adjacency matrix (default=1); omega* is always reported
   * - ``-c``, ``--switch-cost``
     - No
     - float
     - 1
     - \ 
     - Length of a change of layer in the multilayer distance: 0 merges the layers, inf forbids changing layer (default=1)
   * - ``--normalize``
     - No
     - str
     - none
     - none, lmax
     - lmax divides each layer by its largest eigenvalue before coupling, so that no layer dominates the spectral measures (default=none)
   * - ``-k``, ``--k_size``
     - No
     - int
     - 2
     - \ 
     - Size of the node set to search (default=2)
   * - ``-n``, ``--nodes``
     - No
     - \ 
     - \ 
     - \ 
     - Comma-separated node set to score instead of searching
   * - ``-a``, ``--algorithm``
     - No
     - str
     - brute_force
     - brute_force, greedy
     - Search algorithm (default=brute_force)
   * - ``--max-ties``
     - No
     - int
     - 100
     - \ 
     - How many equally-scoring node sets the brute-force report lists; the count of optimal sets is exact (default=100)
   * - ``--gamma``
     - No
     - float
     - 1
     - \ 
     - Resolution of the multilayer modularity (default=1)
   * - ``--runs``
     - No
     - int
     - \ 
     - \ 
     - Louvain restarts (communities, default 20) or random removal orders (percolation, default 50)
   * - ``--scan``
     - No
     - bool
     - False
     - \ 
     - Also run the communities over a grid of omega from 0.01 to 10
   * - ``--seed``
     - No
     - int
     - \ 
     - \ 
     - Random seed (Louvain, random removal orders, greedy ties)
   * - ``-np``, ``--nprocs``
     - No
     - int
     - 1
     - \ 
     - Threads of the compiled multilayer distance kernel (default=1)
   * - ``--engine``
     - No
     - str
     - cython
     - cython, python
     - Distance engine: the compiled kernel (default) or the pure-Python reference
   * - ``--no-plot``
     - No
     - bool
     - False
     - \ 
     - Skip the interactive HTML report; only the TSV report is written
   * - ``-o``, ``--outdir``
     - No
     - str
     - \ 
     - \ 
     - Select where to store the output (default: the directory of -i1)

Outputs
-------

Every run writes, in ``-o`` (default: the directory of ``-i1``):

- ``report_<name>_multilayer_<subcommand>.tsv``: the Pyntacle report. It
  starts with the layers, their files, edges and absent nodes, then ω, ω*,
  ``-c`` and the normalization, then one titled table per result.
- ``<name>_multilayer_<subcommand>.html``: an interactive page (skipped with
  ``--no-plot``). It has the network on a layout shared by the layers, a
  layer selector, and sortable tables. The network is drawn up to 2000
  nodes.

``<name>`` is the file name of ``-i1`` without its extension.

Examples
--------

Three layers on the same nodes, from ``examples/multilayer`` (run from the root of the repository); compare them and find ω*:

.. code-block:: bash

   pyntacle multilayer describe -t edgelist \
       -i1 examples/multilayer/layer_A.tsv -i2 examples/multilayer/layer_B.tsv \
       -i3 examples/multilayer/layer_C.tsv --names A,B,C -o out/

Versatility with each layer given the same weight:

.. code-block:: bash

   pyntacle multilayer versatility -t edgelist \
       -i1 examples/multilayer/layer_A.tsv -i2 examples/multilayer/layer_B.tsv \
       -i3 examples/multilayer/layer_C.tsv --names A,B,C \
       --normalize lmax -o out/

The best pair of key players on the multilayer distance, 4 threads, with a change
of layer forbidden:

.. code-block:: bash

   pyntacle multilayer keyplayer -t edgelist \
       -i1 examples/multilayer/layer_A.tsv -i2 examples/multilayer/layer_B.tsv \
       -i3 examples/multilayer/layer_C.tsv -k 2 -c inf -np 4 -o out/

Communities at the default coupling and over a scan of ω:

.. code-block:: bash

   pyntacle multilayer communities -t edgelist \
       -i1 examples/multilayer/layer_A.tsv -i2 examples/multilayer/layer_B.tsv \
       -i3 examples/multilayer/layer_C.tsv --scan --seed 1 -o out/
