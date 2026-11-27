omics
=====

``omics`` turns a raw omics matrix and its sample metadata into one network per
sample group, written in the format that every other Pyntacle command reads.
It runs the preprocessing and inference of the colorectal cancer case study
on any dataset. For microbiome profiles it also implements TOPOSCORE, a
signature and a per-sample score derived from a co-occurrence network.

Two pipelines are available:

* **transcriptomics**: bulk RNA-seq counts → median-of-ratios normalisation →
  data-driven gene selection → expression gate → Ledoit–Wolf partial
  correlations → permutation FDR;
* **metagenomics**: relative abundances or read counts → prevalence panel →
  closure, multiplicative zero replacement, centred log-ratio → graphical
  lasso with the penalty chosen by StARS (``--method glasso``, the default).
  With ``--method toposcore``: TOPOSCORE (`Derosa et al. 2024`_), from an
  outcome (survival, or two groups) to a co-occurrence network, two
  species-interacting groups (SIG1, SIG2), a score *S* and a class (SIG1+ or
  SIG2+) for every sample; or, with ``--signature``, the score and class of
  new samples from an existing signature.

Each step, and the reference behind it, is described in
:doc:`../../omics/omics`.

.. note::

   ``omics`` needs scikit-learn and statsmodels, which the rest of Pyntacle
   does not use. ``environment.yml`` installs both; in another environment:

   .. code-block:: console

      pip install scikit-learn statsmodels      # add mygene for --biotype mygene

   Without them, the other commands work unchanged and ``omics`` stops with
   the install command.

Synopsis
--------
.. code-block:: console

   pyntacle omics transcriptomics -i counts.tsv -m metadata.tsv --group-col condition -o out/ [OPTIONS]
   pyntacle omics transcriptomics -i counts.tsv --tcga -o out/ [OPTIONS]
   pyntacle omics metagenomics    -i abundances.tsv -m metadata.tsv --group-col condition -o out/ [OPTIONS]
   pyntacle omics metagenomics --method toposcore -i abundances.tsv -m metadata.tsv \
       (--time os --event death | --group-col response --groups NR,R) -o out/ [OPTIONS]
   pyntacle omics metagenomics --method toposcore -i abundances.tsv \
       --signature out/abundances_toposcore_signature.tsv --cutoffs LOW,HIGH -o scored/ [OPTIONS]

Input
-----

* **Matrix**: features (genes or taxa) × samples, first column = feature id,
  tab-separated (comma-separated if the name ends in ``.csv``), optionally
  compressed (``.gz``, ``.bz2``, ``.xz``, ``.zip``). The transposed layout is
  accepted: the orientation is taken from the axis that carries the sample
  ids. Every feature id must be unique and no value may be missing.
* **Metadata**: one row per sample, first column = sample id, one column with
  the group (``--group-col``). Each sample id must appear once. Samples
  missing from either table, or without a group, are left out and counted in
  the report. Every group needs at least 5 samples.
* **Transcriptomics values**: raw counts, or ``log2(count + 1)`` as
  distributed by UCSC Xena; the scale is detected. Normalised values (TPM,
  FPKM, their logarithms, z-scores) are refused.
* **Metagenomics values**: relative abundances, as fractions or percentages,
  or read counts; closure makes them equivalent. Log- or CLR-transformed
  tables (negative values) are refused: the pipeline applies the CLR itself.
* **TOPOSCORE outcome**: survival, as a time column (``--time``, any unit,
  the same as ``--landmark``) and an event column (``--event``: 1/0 or
  True/False, 1 = event); or two groups of one column (``--group-col`` and
  ``--groups UNFAVOURABLE,FAVOURABLE``). Samples without the outcome are left
  out and counted in the report. ``--group-col`` here names the outcome, not
  the groups of separate networks: TOPOSCORE builds one network on all
  samples.
* **TOPOSCORE signature** (``--signature``): a table with the columns
  ``taxon`` and ``signature`` (``SIG1`` or ``SIG2``), as written by an earlier
  run (``<prefix>_toposcore_signature.tsv``). Taxa are matched to the matrix
  by id, then by name with the rank prefix dropped, underscores read as
  spaces and case ignored (``Akkermansia muciniphila`` matches
  ``s__Akkermansia_muciniphila``). Without ``-m`` the matrix must have taxa
  in rows, as profilers write it, and every numeric column is a sample.

Microbiome profilers
~~~~~~~~~~~~~~~~~~~~

The metagenomics pipeline reads the tables of the common profilers as they
are written:

.. list-table::
   :header-rows: 1
   :widths: 22 38 40

   * - Profiler
     - File
     - What ``omics`` does with it
   * - MetaPhlAn 3 and 4
     - Table merged with ``merge_metaphlan_tables.py``
     - Skips the database line, ignores the ``NCBI_tax_id`` column, and keeps
       the rank given with ``--rank`` (required: the table holds every rank).
       ``UNCLASSIFIED`` is left out. Taxa are named by their last level, such
       as ``g__Bacteroides``.
   * - QIIME 2
     - Feature table exported to TSV:
       ``qiime tools export`` then ``biom convert --to-tsv``
     - Skips the ``# Constructed from biom file`` line and ignores a
       ``taxonomy`` column. A table collapsed to one level
       (``qiime taxa collapse``) is detected as that rank; ``Unassigned`` is
       left out.
   * - QIIME 2
     - Metadata file
     - Reads ``sample-id`` or ``#SampleID`` as the id column and skips the
       ``#q2:types`` row.
   * - Any other tool
     - Taxa × samples table
     - Used as it is; ``--rank`` applies only if the feature ids are
       lineages (``k__…|p__…`` or ``d__…;p__…``).

``.qza`` and ``.biom`` files are binary: ``omics`` stops and prints the
command that exports them. The sample names of a merged MetaPhlAn table come
from the profile file names and must match the metadata ids. A table of
amplicon sequence variants (ASVs) works, but its many sparse features are
better collapsed to genus first, so that the network links taxa that can be
interpreted.

Options
-------
.. list-table::
   :header-rows: 1
   :widths: 20 8 7 14 14 37

   * - Option
     - Required
     - Type
     - Default
     - Pipeline
     - Help
   * - ``-i``, ``--inputFile``
     - Yes
     - str
     - \ 
     - both
     - Feature × sample matrix (sample × feature is detected from the sample ids)
   * - ``-m``, ``--metadata``
     - Yes [1]_
     - str
     - \ 
     - both
     - Sample metadata table; first column = sample id
   * - ``--group-col``
     - Yes [1]_
     - str
     - \ 
     - both
     - Metadata column with the sample group; one network is built per group. With ``--method toposcore``: the column of the two outcome groups
   * - ``--groups``
     - No
     - str
     - all
     - both
     - Comma-separated groups to keep (with ``--tcga``: the group names of ``--tcga-types``). With ``--method toposcore``: exactly two, the unfavourable one first
   * - ``-o``, ``--outdir``
     - Yes
     - str
     - \ 
     - both
     - Output directory (created if missing)
   * - ``--prefix``
     - No
     - str
     - input file name
     - both
     - Prefix of every output file; the default drops the table and compression extensions
   * - ``--sep``
     - No
     - str
     - ``,`` for .csv, tab otherwise
     - both
     - Field separator of the matrix and the metadata
   * - ``--covariates``
     - No
     - str
     - \ 
     - both
     - Comma-separated metadata columns (numeric or categorical) regressed out of every feature, within each group. With ``--method toposcore``: added to every Cox model (needs ``--time`` and ``--event``)
   * - ``--seed``
     - No
     - int
     - 20260731 / 0
     - both
     - Random seed of the permutations (transcriptomics) or of the StARS subsamples (metagenomics); between 0 and 2\ :sup:`32` − 1. Refused by ``--method toposcore``, which has no random step
   * - ``--save-stages``
     - No
     - bool
     - False
     - both
     - Also write the intermediate matrices (TOPOSCORE: the dichotomised taxa)
   * - ``--input-scale``
     - No
     - str
     - auto
     - transcriptomics
     - ``auto``, ``counts`` or ``log2p1``; ``auto`` detects it (UCSC Xena STAR counts are log2(count + 1))
   * - ``--tcga``
     - No
     - bool
     - False
     - transcriptomics
     - Groups from the TCGA barcodes, one sample per patient and type; replaces ``-m`` and ``--group-col`` (``-m`` is still read for ``--covariates``)
   * - ``--tcga-types``
     - No
     - str
     - ``01:tumor,11:normal``
     - transcriptomics
     - With ``--tcga``: sample type codes to keep and their group names, e.g. ``01:primary,06:metastatic``
   * - ``--biotype``
     - No
     - str
     - \ 
     - transcriptomics
     - ``mygene`` (online query) or an annotation file with columns ``gene,symbol,type_of_gene``: keep protein-coding and ncRNA genes
   * - ``--drop-sex-genes``
     - No
     - bool
     - False
     - transcriptomics
     - Remove 16 sex-linked genes (XIST, RPS4Y1, …); needs ``--biotype`` for symbols
   * - ``--gate-alpha``
     - No
     - float
     - 0.05
     - transcriptomics
     - Significance of the expression-bias test that stops the gate; in (0, 1)
   * - ``--gate-top``
     - No
     - int
     - 100
     - transcriptomics
     - Strongest edges inspected by the gate; lower it for panels of a few hundred genes
   * - ``--gate-min-genes``
     - No
     - int
     - 300
     - transcriptomics
     - Stop raising the gate below this many genes
   * - ``--fdr``
     - No
     - float
     - 0.001
     - transcriptomics
     - False discovery rate of the edges; in (0, 1)
   * - ``--n-perm``
     - No
     - int
     - 3
     - transcriptomics
     - Permutations of the null distribution
   * - ``--rank``
     - No [2]_
     - str
     - \ 
     - metagenomics
     - ``kingdom``, ``phylum``, ``class``, ``order``, ``family``, ``genus``, ``species`` or ``strain``: rank analysed when the feature ids are lineages
   * - ``--prevalence``
     - No
     - str
     - auto (glasso), 0.025 (toposcore)
     - metagenomics
     - Prevalence threshold of the taxon panel, in (0, 1], or ``auto`` (glasso only)
   * - ``--stars-beta``
     - No
     - float
     - 0.10
     - metagenomics
     - StARS instability bound; in (0, 0.5)
   * - ``--n-sub``
     - No
     - int
     - 50
     - metagenomics
     - StARS subsamples
   * - ``--max-iter``
     - No
     - int
     - 200
     - metagenomics
     - Iteration limit of each graphical lasso fit; the fits that reach it are counted in the report
   * - ``--method``
     - No
     - str
     - glasso
     - metagenomics
     - ``glasso``: one network per group; ``toposcore``: TOPOSCORE signature, network and score
   * - ``--time``
     - Yes [3]_
     - str
     - \ 
     - toposcore
     - Metadata column with the survival time; with ``--event``, every taxon is screened with a Cox model
   * - ``--event``
     - Yes [3]_
     - str
     - \ 
     - toposcore
     - Metadata column with the event indicator, 1/0 or True/False (1 = event)
   * - ``--landmark``
     - No
     - float
     - 12
     - toposcore
     - Time of the endpoint of the cut-offs, in the unit of ``--time``: event before it = unfavourable, follow-up reaching it = favourable, censored before it = not evaluable. 12 is the paper's 12 months
   * - ``--hr-band``
     - No
     - float pair
     - 0.80,1.25
     - toposcore
     - ``LOW,HIGH``: taxa with HR (OR with two groups) ≤ LOW are protective, ≥ HIGH risk, and kept; 0 < LOW ≤ 1 ≤ HIGH
   * - ``--exclude``
     - No
     - str
     - the paper's three species
     - toposcore
     - Comma-separated taxa kept out of the screen, or ``none``; default Akkermansia muciniphila, Alistipes senegalensis, Bacteroides caccae
   * - ``--edge-alpha``
     - No
     - float
     - 0.05
     - toposcore
     - Bonferroni-corrected p-value of Fisher's exact test at or below which a co-occurrence edge is kept; in (0, 1)
   * - ``--clusters``
     - No
     - int
     - 7
     - toposcore
     - Number of Ward clusters (lowered, with a warning, when fewer taxa are connected)
   * - ``--purity``
     - No
     - float
     - 0.90
     - toposcore
     - Share of risk (protective) taxa that makes a cluster part of SIG1 (SIG2); in (0.5, 1]
   * - ``--cutoffs``
     - No [4]_
     - float pair
     - two highest local maxima of Youden's J
     - toposcore
     - ``LOW,HIGH``: SIG1 zone if S ≤ LOW, SIG2 zone if S ≥ HIGH, gray zone between; 0 ≤ LOW ≤ HIGH ≤ 1
   * - ``--rescue-taxon``
     - No
     - str
     - Akkermansia muciniphila
     - toposcore
     - Taxon whose relative abundance splits the gray zone, or ``none`` (the gray zone stays gray)
   * - ``--rescue-range``
     - No
     - float pair
     - 0,4.8
     - toposcore
     - ``LOW,HIGH`` in percent of the sample's total: gray-zone samples with LOW < % < HIGH are SIG2+, the others SIG1+
   * - ``--signature``
     - No
     - str
     - \ 
     - toposcore
     - Signature file (columns ``taxon``, ``signature``): score the samples with it instead of building a signature

.. [1] Not with ``transcriptomics --tcga``, where the groups come from the barcodes, nor with ``metagenomics --method toposcore``: there ``-m`` is required to build a signature and optional with ``--signature``, and ``--group-col`` is one of the two forms of the outcome.
.. [2] Required when the table lists several ranks, as a merged MetaPhlAn table does.
.. [3] To build a TOPOSCORE signature, give either ``--time`` and ``--event`` (survival) or ``--group-col`` and ``--groups`` (two groups).
.. [4] Required with ``--signature``; the run that built the signature reports its cut-offs as ``cutoffs`` in ``<prefix>_report.tsv``.

An option of the other pipeline, an option that conflicts with another (such
as ``--group-col`` with ``--tcga``) or a value out of range stops the command
before any file is read. With ``--method toposcore`` the same holds for the
options of the graphical lasso (``--stars-beta``, ``--n-sub``, ``--max-iter``,
``--seed``, ``--prevalence auto``), for two outcomes at once (``--time`` with
``--group-col``), for ``--covariates`` or ``--landmark`` without a survival
outcome, and for the options that only build a signature (``--prevalence``,
``--hr-band``, ``--exclude``, ``--edge-alpha``, ``--clusters``, ``--purity``,
``--covariates``) given with ``--signature``. The options of ``toposcore``
are refused with ``--method glasso``.

What is data-driven
-------------------

The pipelines are not free of parameters. Each value in the report is
labelled with where it came from:

.. list-table::
   :header-rows: 1
   :widths: 30 20 50

   * - Value
     - Kind
     - How it is chosen
   * - Input scale
     - data-driven
     - integers → counts; non-integers ≤ 50 that transform back to integers → log2(count + 1)
   * - Taxonomic rank
     - data-driven
     - the only rank of the table (``user`` with ``--rank``)
   * - Expressed / highly variable genes
     - data-driven
     - two-component Gaussian mixtures (no threshold)
   * - Expression gate
     - data-driven
     - first mean-expression quantile at which the strongest edges are no longer enriched in weakly expressed genes
   * - Shrinkage intensity
     - data-driven
     - Ledoit–Wolf analytical estimate
   * - Prevalence threshold
     - data-driven
     - lowest threshold (0.05 to 0.95, step 0.05) leaving fewer taxa than samples in the smallest group (``user`` with ``--prevalence``)
   * - Graphical lasso penalty
     - data-driven
     - StARS, largest stable network under the instability bound; the closest larger penalty if the network fit fails there
   * - FDR, permutations, StARS bound, iteration limit, seeds
     - default
     - conventional values, overridable by flag
   * - TOPOSCORE coding of each taxon
     - data-driven
     - above against at or below its median; present against absent when the median is 0
   * - TOPOSCORE signatures
     - data-driven
     - clusters with at least ``--purity`` risk (SIG1) or protective (SIG2) taxa
   * - TOPOSCORE cut-offs
     - data-driven
     - the two highest local maxima of Youden's J of S for the endpoint (``user`` with ``--cutoffs``)
   * - TOPOSCORE band, Bonferroni level, clusters, purity, landmark, excluded and rescue taxa
     - default
     - the values of the paper, except ``--purity`` (Pyntacle's rule), overridable by flag

Output
------

For every group ``<g>`` (lower-case, with each run of other characters than
letters and digits replaced by ``_``):

``<prefix>_<g>.tsv``
   Edge list with header ``N1 N2 Weight``. **Weight is the signed partial
   correlation** *r*. Read it with ``-t edgelist -w -wt signed``: \|r\| is the
   strength of the tie, 1/\|r\| the length used by shortest-path measures,
   and the sign is kept (see :doc:`/weights`). Nodes without edges are not
   written; a group with no edge gives a file with the header only.

``<prefix>_<g>.graphml``
   The same edges with the attributes ``assoc_weight`` (signed partial
   correlation), ``abs_r``, ``q_value`` (transcriptomics) and
   ``n_copresent`` (metagenomics: the samples of the group in which both
   taxa are present). Node
   attributes: ``mean_log2_expr``, plus ``symbol`` and ``biotype`` with
   ``--biotype`` (transcriptomics); ``mean_rel_abundance`` (mean share
   of the sample total, 0–1, whatever the input unit) and ``prevalence``
   (metagenomics).

``<prefix>_report.tsv`` and ``<prefix>_report.json``
   Every value used, with its kind (data-driven / default / user), the
   diagnostics behind the data-driven choices (gate table, StARS instability
   curve with the failed fits and the fits stopped at ``--max-iter`` at every
   penalty, prevalence grid, size factors), warnings, and package versions.
   Metagenomics also records, per group, the counts of failed and stopped
   subsample fits (over the whole path, and up to the selected penalty) and
   the solver, iterations and convergence of the network fit.

With ``--save-stages``, the intermediate matrices ``<prefix>_<g>_<stage>.tsv.gz``:
``log_norm`` and ``final`` (transcriptomics), ``clr`` (metagenomics).

TOPOSCORE output
~~~~~~~~~~~~~~~~

``--method toposcore`` writes one network for all samples and the tables of
each step. ``HR`` is ``OR`` when the outcome is two groups.

``<prefix>_toposcore_filter.tsv``
   One row per screened taxon: ``coding`` (``median`` or ``presence``),
   ``prevalence``, ``HR`` with ``ci_low`` and ``ci_high`` (95%), ``p_value``,
   ``direction`` (``risk``, ``protective``, ``neutral`` or ``not estimable``),
   ``kept`` and ``note`` (warnings of the fit, or why it failed).

``<prefix>_toposcore.tsv`` and ``<prefix>_toposcore.graphml``
   The co-occurrence network. **Weight is** −log\ :sub:`10`\ (*p*) ×
   sign(OR − 1), read with ``-t edgelist -w -wt signed``; its magnitude
   exceeds 1, so path lengths are below 1 (see :doc:`/omics/omics`). GraphML
   edge attributes: ``assoc_weight`` (the weight), ``abs_score``,
   ``odds_ratio``, ``p_value``, ``p_bonferroni``, ``n_copresent`` (samples
   in which both taxa are present); node attributes: ``HR``, ``direction``,
   ``prevalence``, ``cluster`` and ``signature``.

``<prefix>_toposcore_clusters.tsv``
   One row per Ward cluster: ``n_taxa``, ``n_risk``, ``n_protective``, their
   shares and the ``signature`` it joins (empty for none).

``<prefix>_toposcore_signature.tsv``
   The signature: ``taxon``, ``signature`` (``SIG1`` or ``SIG2``),
   ``cluster`` and ``HR``. This file is the input of ``--signature``.

``<prefix>_toposcore_cutoffs.tsv``
   Youden's J at every observed S: ``threshold``, ``sensitivity``,
   ``specificity``, ``youden``, ``local_max`` and ``selected``. Not written
   with ``--cutoffs`` or ``--signature``.

``<prefix>_toposcore_scores.tsv``
   One row per sample: ``n_SIG1``, ``n_SIG2`` (signature taxa present),
   ``S``, ``rescue_percent`` (the rescue taxon, % of the sample's total),
   ``zone`` (``SIG1``, ``gray``, ``SIG2``) and ``toposcore`` (``SIG1+``,
   ``SIG2+``, or ``gray`` without a rescue taxon); with an outcome, ``time``
   and ``event`` or ``group``, and ``endpoint`` (1 unfavourable, 0
   favourable, empty when not evaluable).

``<prefix>_report.tsv`` and ``<prefix>_report.json``
   As for the other pipelines, with the counts of every step (taxa screened
   and kept per direction, pairs tested, edges by sign, connected taxa,
   signature sizes and their clusters, samples per class), the cut-offs and
   their origin, the AUC of S for the endpoint, and, with ``--signature``,
   the signature taxa missing from the table.

With ``--save-stages``, ``<prefix>_toposcore_high.tsv.gz``: the dichotomised
taxa (1 = above the median, or present).

Examples
--------

A generic dataset, then the key players of the tumour network:

.. code-block:: console

   pyntacle omics metagenomics -i relabund.tsv -m samples.tsv \
       --group-col condition -o nets/
   pyntacle keyplayer kp-finder -t edgelist -w -wt signed \
       -i nets/relabund_tumor.tsv -k 2 -oper all -a greedy -o kp/

A merged MetaPhlAn table, analysed at genus rank:

.. code-block:: console

   merge_metaphlan_tables.py profiles/*.txt > merged_abundance_table.txt
   pyntacle omics metagenomics -i merged_abundance_table.txt -m samples.tsv \
       --group-col condition --rank genus -o nets/

A QIIME 2 feature table collapsed to genus (level 6):

.. code-block:: console

   qiime taxa collapse --i-table table.qza --i-taxonomy taxonomy.qza \
       --p-level 6 --o-collapsed-table genus.qza
   qiime tools export --input-path genus.qza --output-path genus/
   biom convert -i genus/feature-table.biom -o genus.tsv --to-tsv
   pyntacle omics metagenomics -i genus.tsv -m sample-metadata.tsv \
       --group-col condition -o nets/

TCGA metastatic melanoma against primary tumours:

.. code-block:: console

   pyntacle omics transcriptomics -i TCGA-SKCM.star_counts.tsv --tcga \
       --tcga-types 01:primary,06:metastatic -o skcm/

TOPOSCORE as in the paper: a merged MetaPhlAn 4 table at species rank and
overall survival in months; then the key players of the co-occurrence network:

.. code-block:: console

   pyntacle omics metagenomics --method toposcore -i merged_abundance_table.txt \
       --rank species -m clinical.tsv --time os_months --event death -o topo/
   pyntacle keyplayer kp-finder -t edgelist -i topo/merged_abundance_table_toposcore.tsv \
       -k 2 -oper all -a greedy -o kp/

The same method with responders and non-responders as the outcome:

.. code-block:: console

   pyntacle omics metagenomics --method toposcore -i merged_abundance_table.txt \
       --rank species -m clinical.tsv --group-col response --groups NR,R -o topo_resp/

Scoring a validation cohort with the signature and cut-offs of the first run
(the report of that run gives the cut-offs, e.g. ``0.5351,0.7911``):

.. code-block:: console

   pyntacle omics metagenomics --method toposcore -i validation_table.txt --rank species \
       --signature topo/merged_abundance_table_toposcore_signature.tsv \
       --cutoffs 0.5351,0.7911 -m validation_clinical.tsv --time os_months --event death \
       -o validation/

Adjusting for covariates (age and a categorical batch):

.. code-block:: console

   pyntacle omics transcriptomics -i counts.tsv -m samples.tsv \
       --group-col condition --covariates age,batch -o nets/

The colorectal cancer case study (TCGA-COAD from UCSC Xena, TCMA microbiome):

.. code-block:: console

   # transcriptome: 1,715 nodes / 3,148 edges (tumour), 824 / 3,371 (normal)
   pyntacle omics transcriptomics -i TCGA-COAD.star_counts.tsv --tcga \
       --biotype mygene_biotype_cache_hvg.csv --drop-sex-genes -o coad/ --prefix coad

   # microbiome, genus: the automatic prevalence threshold is 0.15
   pyntacle omics metagenomics -i bacteria.sample.relabund.genus.txt \
       -m sample_metadata_genus.txt --group-col Definition \
       --groups "Primary Solid Tumor,Solid Tissue Normal" -o tcma/ --prefix genus

   # microbiome, family: same threshold as genus, applied uniformly
   pyntacle omics metagenomics -i bacteria.sample.relabund.family.txt \
       -m sample_metadata_family.txt --group-col Definition \
       --groups "Primary Solid Tumor,Solid Tissue Normal" -o tcma/ --prefix family \
       --prevalence 0.15

.. tip::

   Analysing the same samples at several taxonomic ranks? Let the automatic
   rule choose the threshold on one rank and pass it with ``--prevalence`` to
   the others, so that all ranks share one threshold.

.. _`Derosa et al. 2024`: https://doi.org/10.1016/j.cell.2024.05.029
