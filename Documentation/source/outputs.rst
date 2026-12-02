Output File Formats
===================

Every Pyntacle command writes a TSV (tab-separated) report file plus one or more
image files. This page documents every column and section in those reports.

.. contents::
   :local:
   :depth: 2

Common Report Header
---------------------

All TSV reports share a common header block:

.. code-block:: text

   Pyntacle report    <filename>
   Analysis type      <command>

   Network Overview
   Removed nodes      <None | list of node names>
   Number of components   <int>
   Number of Nodes    <int>
   Number of Edges    <int>
   Edge weights       <unweighted | distance | affinity, distance = 1/w | signed, distance = 1/|w| | ...>

``Edge weights`` states how ``-w``, ``--weight-type`` and
``--distance-transform`` read the weights (see :doc:`weights`).

Scores are rounded to 3 decimals; values below 0.1 keep 3 significant
digits instead (``0.0155``), so the density of a large sparse network reads,
for example, ``0.000667`` rather than ``0.001``. Values below 1e-10 are
floating-point noise and are written as 0. The percolation report is written
unrounded.

Local Metrics Report
---------------------

**Filename pattern:** ``report_<graph>_local.tsv``

**Command:** ``pyntacle local``

The data section is a tab-separated table with one row per node:

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Column
     - Description
   * - ``Node Name``
     - Node identifier (label from the input file)
   * - ``Degree``
     - Number of edges incident to the node
   * - ``Betweenness``
     - Sum, over the pairs of other nodes, of the share of their shortest paths
       that pass through the node (not normalized)
   * - ``Closeness``
     - Reciprocal of the mean distance to the nodes the node reaches; 0 for a
       node that reaches none
   * - ``Radiality``
     - Sum over the nodes it reaches of (diameter + 1 − distance), divided by
       N − 1; on a connected network, (diameter + 1) minus the mean distance.
       Nodes it cannot reach add nothing, so a node in a small component scores low
   * - ``Radiality reach``
     - Radiality computed inside the node's component, times the share of nodes
       in that component. Equals Radiality on a connected network
   * - ``Clustering Coefficient``
     - Local clustering coefficient: fraction of node's neighbors that are also
       neighbors of each other (``mode="zero"`` for isolated nodes). Edge
       directions are ignored: on a directed network a reciprocal pair
       (A->B, B->A) counts as one tie, whose strength under ``-w`` is the sum
       of the two
   * - ``Eccentricity``
     - Maximum shortest-path distance from this node to any other node
   * - ``Eigenvector (Scaled)``
     - Eigenvector centrality, normalized so the maximum value equals 1
   * - ``Pagerank``
     - Google PageRank score (stationary distribution of a random walk)

**Example:**

.. code-block:: text

   Node Name  Degree  Betweenness  Closeness  Radiality  Radiality reach  Clustering Coefficient  Eccentricity  Eigenvector (Scaled)  Pagerank
   KR         9       36.417       0.265      6.226      6.226            0.472                   8.0           1.0                  0.0564
   BM         6       251.0        0.36       7.226      7.226            0.133                   5.0           0.0304               0.065

Global Metrics Report
----------------------

**Filename pattern:** ``report_<graph>_global.tsv``

**Command:** ``pyntacle global``

The data section is a two-column ``Measure / Score`` table (one metric per row):

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Measure
     - Description
   * - ``Average shortest path length``
     - Mean over the node pairs that reach each other, in hops
   * - ``Median shortest path length``
     - Median over the node pairs that reach each other, in hops
   * - ``Diameter``
     - Longest shortest path between two nodes that reach each other, in hops
   * - ``Weighted diameter``
     - Weighted networks only: the longest shortest path as a sum of edge
       lengths, the diameter used by radiality. A single weak edge (short
       strength, long length) can make it large
   * - ``Components``
     - Number of connected components
   * - ``Radius``
     - Minimum eccentricity over all nodes, in hops
   * - ``Density``
     - Fraction of possible edges that are present
   * - ``pi``
     - Edge count divided by the diameter in hops (a compactness proxy)
   * - ``Average clustering coefficient``
     - Mean local clustering coefficient of the nodes of degree 2 or more,
       ignoring weights; 0 when there is none
   * - ``Global clustering coefficient``
     - Transitivity: 3 × triangles / connected triples; ignores edge weights and
       direction; 0 when there is no connected triple
   * - ``Average degree``
     - Mean degree over all nodes
   * - ``Average Closeness``
     - Mean of the ``Closeness`` column of the local report (edge lengths)
   * - ``Average Eccentricity``
     - Mean eccentricity over all nodes, in hops
   * - ``Average Radiality``
     - Mean of the ``Radiality`` column of the local report
   * - ``Average Radiality Reach``
     - Mean of the ``Radiality reach`` column of the local report
   * - ``Completeness Naive``
     - Present edges over absent node pairs (self-pairs excluded); 1 for a complete graph
   * - ``Completeness``
     - Mazza–Capocefalo completeness, from the zeros of the adjacency matrix
       (see :ref:`localMetrics/localMetrics:Global Topology`)
   * - ``Compactness``
     - Reciprocal of the Randić–DeAlba product; above 1 for dense graphs, below 1 for sparse ones

Key-Player Report
------------------

**Filename pattern:** ``report_<graph>_keyplayer_finder_<operation>_<algorithm>.tsv``
(``kp-finder``) or ``report_<graph>_keyplayer_info_<operation>.tsv`` (``kp-info``)

**Command:** ``pyntacle keyplayer kp-finder`` or ``kp-info``

For ``--operation all``, the data section has three columns:

.. list-table::
   :header-rows: 1
   :widths: 20 25 55

   * - Column
     - Values
     - Description
   * - ``Operation``
     - ``F``, ``dF``, ``dR``, ``mreach``
     - Which KPP metric this row reports
   * - ``Key-player``
     - ``['NodeA', 'NodeB']``
     - The optimal (or best-found) node set of size k
   * - ``Score``
     - float or count
     - Metric score for that node set. F ∈ [0,1]; dF and dR ∈ [0,1] when every edge length is at least 1 (see :doc:`weights`); mreach is a raw count.

**Example (greedy, k=2, operation=all, --seed 1):**

.. code-block:: text

   Operation  Key-player    Score
   F          ['HA', 'HB']  0.706
   dF         ['HB', 'WD']  0.815
   dR         ['KR', 'HB']  0.641
   mreach     ['WD', 'SR']  23.0

For a single ``--operation``, the ``kp-finder`` table has two columns:
``Key-player`` and the operation name (e.g., ``F``). With ``-a brute_force``,
every set that reaches the optimum is listed, numbered in a ``SetID`` column,
and the report header states how many optimal sets exist.

``kp-info`` scores the node set given with ``-n``. Its table always has the
columns ``Operation``, ``Key-player`` and ``Score``, one row per operation
(four rows with ``-oper all``, one otherwise):

.. code-block:: text

   Operation  Key-player    Score
   F          ['HS', 'BR']  0.0
   dF         ['HS', 'BR']  0.646
   dR         ['HS', 'BR']  0.365
   mreach     ['HS', 'BR']  10.0

Group Centrality Report
------------------------

**Filename pattern:** ``report_<graph>_groupcentrality_finder_<operation>_<algorithm>.tsv``
(``gc-finder``) or ``report_<graph>_groupcentrality_info_<operation>.tsv`` (``gc-info``)

**Command:** ``pyntacle groupcentrality gc-finder`` or ``gc-info``

Same structure as the key-player report but the metric names are:
``degree``, ``closeness``, ``betweenness``, scored in [0, 1] on a connected
network; a group on every shortest path between the other nodes has
betweenness 1 (releases up to 1.3.2 reported half of it). On a split network, group closeness is scaled by the share of nodes
the set reaches, so a set inside a small component scores low. The ``gc-info``
table has the columns ``Operation``, ``Node-set`` and ``Score``, one row per
operation; the ``gc-finder`` set column is ``Group Centrality``.

Mesoscale Report
-----------------

**Filename pattern:** ``report_<graph>_mesoscale.tsv``

**Command:** ``pyntacle mesoscale``

The report contains three concatenated sections:

1. **Topological Importance (k steps)** — an n×n matrix where row i, column j gives
   the averaged k-step effect of node i on node j, plus a summary column ``TI_k``.
2. **Weighted Topological Importance** (if ``-w`` flag was used) — same structure, ``WI_k``.
3. **Topological Overlap Measure (k steps)** — an n×n GTOM similarity matrix.

Percolation Report
------------------

**Filename pattern:** ``report_<graph>_percolation.tsv``

**Command:** ``pyntacle percolation``

The report has one row per node:

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Column
     - Description
   * - ``Node``
     - Node name
   * - ``Activation_time``
     - Step at which the node was infected; empty if it never was
   * - ``Recovery_time``
     - Step at which the node recovered; empty if it was never infected
   * - ``State_at_t<t>``
     - Only with ``--snapshotInfected`` or ``--snapshotNode``: ``susceptible``,
       ``infected`` or ``recovered`` at the snapshot step *t*

**Example** (``-n SR -P 0.7 --seed 3 --snapshotInfected 5``):

.. code-block:: text

   Node  Activation_time  Recovery_time  State_at_t2
   HS    7.0              11.0           susceptible
   PS    6.0              10.0           susceptible
   LR                                    susceptible

The run summary is printed on screen, not written to the report:

.. list-table::
   :header-rows: 1
   :widths: 35 65

   * - Field
     - Description
   * - ``Random seed``
     - Seed of the run; ``--seed`` with this value repeats it
   * - ``Seed node``
     - Starting node index and label
   * - ``P*``
     - Global infectivity used
   * - ``τ_r``
     - Recovery time used
   * - ``Edges: blocked``
     - Edges with threshold above P* (never transmit)
   * - ``Edges: eligible-but-slow``
     - Open edges not used because recovery intervened
   * - ``Edges: usable``
     - Edges that actually transmitted infection
   * - ``Final reached``
     - Number (and %) of nodes ever infected
   * - ``Peak infectious I_max``
     - Maximum number of simultaneously infected nodes and the time step
   * - ``End time``
     - Simulation step at which the last node recovered
   * - ``Infection tree depth``
     - Maximum hop-distance from seed to any infected node

The infected, susceptible and recovered counts over time are plotted in the HTML report.

Image Outputs
--------------

Every command that produces a graph visualization writes a file named
``<graph>_<command>[_<subcommand>].<format>`` (default: ``.svg``).

- Use ``-f png`` to switch to PNG output.

Three of these commands also write a standalone interactive HTML report,
each self-contained (no external files, D3 loaded from the one JS include
each needs) and each with three size-tiered rendering modes chosen
automatically from node/edge count: a **live** force-simulation view for
small graphs, a **static** (pre-settled, still pan/zoom/search-able) view for
mid-sized graphs, and a **table-only fallback** with a warning banner for
graphs too large to render as a network at all.

- ``local`` writes ``<graph>_local.html``: search, label/edge toggles, a
  node-click popup with that node's computed metrics, a min/max metric range
  filter, and SVG/PNG export of the currently filtered view.
- ``keyplayer`` (both ``kp-finder`` and ``kp-info``) writes
  ``<graph>_keyplayer.html``: a metric dropdown auto-highlights that
  metric's key-player node set with its score. When brute force finds
  several optimal sets, the report says how many and lets you step through
  them. Search, edge-toggle, and SVG/PNG export are also available.
- ``groupcentrality`` (both ``gc-finder`` and ``gc-info``) writes
  ``<graph>_groupcentrality.html``, with the same metric-select-highlight/
  search/edge-toggle/export pattern as the keyplayer report
  (degree/closeness/betweenness instead of the four KPP metrics).
- ``percolation`` writes ``<graph>_percolation.html``: a different kind of
  report (Plotly, not D3) since it visualizes a *time-evolving* process
  rather than a single static/optimal state — an animated network view
  driven by a time slider (play/pause/step/speed) with the S/I/R epidemic
  curve below it, in the same page layout as the other reports: live state
  counts, node search with per-node infection details, display switches
  (cumulative infection edges, other edges, labels), outcome and parameter
  panels, PNG export. See
  :doc:`cli/percolation/index` for the ``-mxs/--maxSteps`` flag that caps
  how many steps the underlying simulation (and therefore the animation)
  runs for.

Set and Extract Reports
------------------------

**Commands:** ``pyntacle set``, ``pyntacle extract``

Both commands write a network back out, in the input format, next to a TSV
report. The report has the common header (computed on the resulting network)
and one row per node of the result:

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Column
     - Description
   * - ``Node``
     - Node name
   * - ``Component``
     - Connected component of the result the node belongs to, 1 being the
       largest; components of equal size are numbered in input order
   * - ``Degree``
     - Number of edges of the node in the result

File names:

- ``set``: ``<first>_<subcommand>_<second>.<ext>`` and
  ``report_<first>_<subcommand>_<second>_set.tsv``;
- ``extract``: ``<input>_extract_<selection>.<ext>`` and
  ``report_<input>_extract_<selection>.tsv``.

``<ext>`` follows the input format: ``.tsv`` (edge list), ``.sif``, ``.dot``
or ``.txt`` (adjacency matrix).
