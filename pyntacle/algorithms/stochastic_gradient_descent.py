import random
import pandas as pd
from .key_player import *
import time

def operation_selector(graph,operation,node_names,distance_type="min",mdist=None):
    if operation=="degree":		
        result=graph.group_degree(node_names)
    elif operation=="closeness":
        result=graph.group_closeness(np_paths=None,nodes=node_names, distance_type=distance_type)
    elif operation=="betweenness":
        result=graph.group_betweenness(node_names)
    elif operation=="F":
        temp_grafo = prune_graph(graph, node_names)

        if temp_grafo.ecount() == 0:
            result=1
        else:
            result=fragmentation(temp_grafo)
    elif operation=="dF":
        temp_grafo = prune_graph(graph, node_names)

        if temp_grafo.ecount() == 0:
            result=1
        else:
            result=distance_fragmentation(temp_grafo)
    elif operation=="dR":
        node_indices = [graph.vs.find(name=name).index for name in node_names]            
        result=distance_weighted_reach(graph, nodes=node_indices)
    elif operation=="mreach":
        node_indices = [graph.vs.find(name=name).index for name in node_names] 
        result=reachability(graph, mdist, nodes=node_indices)
    else:
        raise KeyError(u"choose the correct function")

    return result



def call_stochastic_gradient_descent(graph,k_size,operation,distance_type="min",mdist=None,probability=0,tolerance=0,maxsec=120,seed=None,scorer=None):
    """Gradient descent over node sets of size k_size.

	Random single-node swaps of the current set: a swap is taken when it raises
	the score by more than `tolerance`, or, with `probability`, when it lowers
	it. The search stops at a local optimum (every swap of the current set
	tried without a move) or after `maxsec` seconds, and returns the best set
	met. `scorer(node_names, operation)` scores a set; without it the
	pure-Python metrics are used.
	"""
    if scorer is None:
        scorer = lambda names, oper: operation_selector(graph, oper, names, distance_type, mdist)

    start_time = time.time()

    if seed is not None:
        random.seed(seed)

    node_names = graph.vs()["name"]
    node_indices =  graph.iNodes
    df_tmp=pd.DataFrame({"name":node_names,"indices":node_indices})

    # shuffle keeping names aligned with indices
    shuffled_df = df_tmp.sample(frac=1.0, random_state=seed)

    selected=shuffled_df.iloc[:k_size]
    sorted_df=selected.sort_values(by="indices")

    S_names = list(sorted_df["name"])

    # in node order, not set order: the walk then depends on the seed alone
    notS = [x for x in node_names if x not in S_names]

    optimization_score=scorer(S_names,operation)
    nodeSet_score_history = {tuple(sorted(S_names)): optimization_score}
    best_names, best_score = S_names, optimization_score
    # swaps of the current set tried without a move; all of them tried means a local optimum
    tried = set()
    n_swaps = len(S_names) * len(notS)

    while time.time() - start_time < maxsec and len(tried) < n_swaps:
        si=random.choice(S_names)
        notsi=random.choice(notS)

        temp_node_set = S_names.copy()
        temp_node_set.remove(si)
        temp_node_set.append(notsi)
        temp_node_set.sort()
        temp_node_set_tuple = tuple(temp_node_set)

        if temp_node_set_tuple in nodeSet_score_history:
            curr_score = nodeSet_score_history[temp_node_set_tuple]
        else:
            curr_score = scorer(temp_node_set,operation)
            nodeSet_score_history[temp_node_set_tuple] = curr_score

        if curr_score > optimization_score + tolerance or (curr_score < optimization_score and random.uniform(0, 1) < probability):
            S_names = temp_node_set
            notS = [x for x in node_names if x not in S_names]
            optimization_score = curr_score
            tried.clear()
            if optimization_score > best_score:
                best_names, best_score = S_names, optimization_score
        else:
            tried.add(temp_node_set_tuple)

    return list(best_names), best_score



def call_all_sgd(graph,k_size,operation,distance_type="min",mdist=None,probability=0,tolerance=0,maxsec=120,function=None,seed=None,scorer=None):

    results=[]
    if function=="groupcentrality":
        for oper in ["degree","closeness","betweenness"]:
            results.append(call_stochastic_gradient_descent(graph,k_size,oper,distance_type,mdist,probability,tolerance,maxsec,seed,scorer))
    elif function=="keyplayer":
        for oper in ["F","dF","dR","mreach"]:
            results.append(call_stochastic_gradient_descent(graph,k_size,oper,distance_type,mdist,probability,tolerance,maxsec,seed,scorer))
    else:
        raise KeyError(u"choose the correct function keyplayer | groupcentrality")

    return results