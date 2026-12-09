import igraph as ig
from itertools import combinations
from collections import defaultdict
from typing import List

from pyntacle.utility import *


def _strength(graph):
    """Community detection groups strongly tied nodes: it needs tie strengths,
	not the distances held in es["weight"]."""
    if "affinity" in graph.es.attributes():
        return graph.es["affinity"]
    return graph.es["weight"]


def undirected_copy(graph):
    """Undirected copy of the network with one edge per pair of nodes.

	Communities are searched without edge directions. Dropping the direction
	of reciprocal edges (A->B and B->A) leaves two parallel A-B edges, which
	fastgreedy refuses. The pair becomes one edge whose strength is the sum of
	the two, the symmetrized adjacency A + A^T. The other algorithms accepted
	the parallel edges, but walktrap does not read two parallel edges as one of
	summed strength: below the cut of highest modularity its dendrogram can
	differ from the one it built before. A network without parallel edges is
	copied as it is.

	The length of a joined edge (es["weight"]) is 1/strength whatever the
	distance transform (-dt): one-minus and neglog would give a negative
	length to a summed strength above 1. The algorithms read the strengths
	only, so the lengths do not change any community.
	"""
    und = plain_copy(graph, directed=False)
    if und.has_multiple():
        und.es["affinity"] = list(_strength(und))
        und.simplify(multiple=True, loops=False, combine_edges={"affinity": "sum", None: "ignore"})
        und.es["weight"] = [1.0 / a for a in und.es["affinity"]]
    return und


def fastgreedy(graph, n=None):
    modules = graph.community_fastgreedy(weights=_strength(graph))
    modules = modules.as_clustering(n=n)
    return modules.subgraphs()

def infomap(graph):
    modules=graph.community_infomap(edge_weights=_strength(graph), vertex_weights=None, trials=10)
    return modules.subgraphs()

def leading_eigenvector(graph,n):
    modules=graph.community_leading_eigenvector(clusters=n, weights=_strength(graph))
    return modules.subgraphs()

def random_walk(graph, n, steps=4):
    modules=graph.community_walktrap(weights=_strength(graph),steps=steps)
    modules=modules.as_clustering(n)
    return modules.subgraphs()

def percolation(g: ig.Graph, k: int = 3) -> List[ig.Graph]:

 
    if k < 2:
        raise ValueError("-k must be at least 2")

    # --- Preconditioning: undirected + simple graph on a working copy
    work = g.copy()
    if work.is_directed():
        try:
            work = work.as_undirected(mode="collapse")
        except TypeError:
            work = work.as_undirected()
    try:
        work.simplify(multiple=True, loops=True)
    except TypeError:
        work.simplify()

    # find all cliques of size k 
    k_cliques_sets = [frozenset(c) for c in work.cliques(min=k, max=k)]

    # clique-graph via (k-1)-subset bucketing (connect cliques sharing k-1 vertices)
    buckets = defaultdict(list)  # key: (k-1)-tuple -> list of clique indices containing it
    for idx, c in enumerate(k_cliques_sets):
        for sig in combinations(sorted(c), k - 1):
            buckets[sig].append(idx)

    edge_set = set()

    for idxs in buckets.values():
        if len(idxs) < 2:
            continue
        for i in range(len(idxs)):
            for j in range(i + 1, len(idxs)):
                a, b = idxs[i], idxs[j]
                if a > b:
                    a, b = b, a
                edge_set.add((a, b))
                
    clique_graph = ig.Graph(n=len(k_cliques_sets), edges=list(edge_set), directed=False)
    
    # add the actual nodes that compose each clique, by name when the graph has names
    names = work.vs["name"] if "name" in work.vs.attributes() else list(range(work.vcount()))
    clique_graph.vs["label"] = [sorted(names[i] for i in clique_set) for clique_set in k_cliques_sets]

    # retrieve the connected components of the clique-graph => CPM communities
    modules = clique_graph.components().subgraphs()

    return modules


def communities(graph, algorithm, n, giant, steps=4, communitySize=3):
    """Detect communities in a graph using a chosen algorithm.

	Args:
		graph: A Graphtacle (igraph.Graph subclass) object.
		algorithm (str): One of fastgreedy, infomap, leading-eigenvector,
			random-walk, percolation.
		n: Target number of communities (fastgreedy/leading-eigenvector).
			Pass None to let the algorithm choose.
		giant (bool): If True, run only on the largest connected component.
		steps (int): Random-walk length (random-walk only). Default 4.
		communitySize (int): Clique size k for percolation method. Default 3.

	Returns:
		list[igraph.Graph]: List of subgraphs, one per detected community.

	Raises:
		TypeError: If algorithm is not a recognized option.
	"""

    subgraph = get_connected_subgraph(undirected_copy(graph), giant)

    if algorithm in ("infomap", "percolation"):
        if n:
            print(f"-nc is ignored by {algorithm}, which finds the number of communities itself")
        n = None
    elif n:
        n = int(n)
        if n > subgraph.vcount():
            raise ValueError(f"-nc must be at most the number of nodes ({subgraph.vcount()})")
        # no algorithm joins two components into one community: the dendrogram
        # of fastgreedy and random-walk has no merge for it, and
        # leading-eigenvector returned one community per component anyway
        parts = len(subgraph.components())
        if n < parts:
            raise ValueError(f"-nc must be at least the number of components ({parts}); "
                             "-g keeps only the largest component")
    elif algorithm == "leading-eigenvector":
        print("No -nc given: communities are split while modularity increases")
    else:
        print("No -nc given: the dendrogram is cut where modularity is highest")

    if algorithm == "fastgreedy":
        modules = fastgreedy(subgraph,n)
    elif algorithm == "infomap":
        modules = infomap(subgraph)
    elif algorithm == "leading-eigenvector":
        modules = leading_eigenvector(subgraph,n)
    elif algorithm == "random-walk":
        modules = random_walk(subgraph, n, int(steps))
    elif algorithm == "percolation":
        modules = percolation(subgraph, communitySize)
    else:
        raise TypeError(u"'fastgreedy | infomap | leading-eigenvector | random-walk | percolation' are the available options") 

    return modules
        


def communities_filtering(modules, min_nodes=None,max_nodes=None,min_components=None,max_components=None):
    
    if not all(x is None for x in [min_nodes, max_nodes, min_components, max_components]):

        modules = list(filter(lambda x: x.vcount() >= int(min_nodes) if min_nodes is not None else x, modules))
        modules = list(filter(lambda x: x.vcount() <= int(max_nodes) if max_nodes is not None else x, modules))
        modules = list(filter(lambda x: len(x.components()) >= int(min_components) if min_components is not None else x, modules))
        modules = list(filter(lambda x: len(x.components()) <= int(max_components) if max_components is not None else x, modules))


    return modules

def communities_to_df(modules, subcommand, ids=None) -> pd.DataFrame:
    """One row per node and the community it belongs to; `ids` numbers the
	communities (default 1, 2, ...) so a filtered list keeps its numbers."""
    if ids is None:
        ids = range(1, len(modules) + 1)

    if subcommand == "percolation":
        df = {'Node':{}, 'Community':[], 'Clique':[]} 
        for idx, comp in zip(ids, modules):
            for v in comp.vs:
                for node in v["label"]:
                    if node not in df['Node']:
                        df['Node'][node] = len(df['Node']) # assign to use later to extend community and clique lists
                        df['Community'].append([idx])
                        df['Clique'].append([list(v["label"])])
                    else:
                        df['Community'][df['Node'][node]].extend([idx])
                        df['Clique'][df['Node'][node]].extend([list(v["label"])])

        df['Community'] = [list(set(x)) for x in df['Community']]
        df['Node'] = list(df['Node'].keys())

    else:

        df = {'Node':[], 'Community':[]} 
        for idx, comp in zip(ids, modules):
            for v in comp.vs:
                df['Node'].append(v["name"])
                df['Community'].append(idx)


    return pd.DataFrame(df).sort_values(by="Node").reset_index(drop=True)