import pandas as pd
from .key_player import *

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


def call_greedy(graph,k_size,operation,distance_type="min",mdist=None,seed=None):

    node_names = graph.vs()["name"]
    node_indices =  graph.iNodes
    df_tmp=pd.DataFrame({"name":node_names,"indices":node_indices})

    # shuffle keeping names aligned with indices; the seed makes the starting
    # set, and so the local optimum reached, reproducible
    shuffled_df = df_tmp.sample(frac=1.0, random_state=seed)

    selected=shuffled_df.iloc[:k_size]
    sorted_df=selected.sort_values(by="indices")

    S_names = list(sorted_df["name"])
    S_indices = list(sorted_df["indices"])

    # in node order, not set order: the walk then depends on the seed alone
    notS = [x for x in node_names if x not in S_names]

    optimization_score=operation_selector(graph,operation,S_names,distance_type,mdist)
    nodeSet_score_history = {tuple(S_names): optimization_score}
    
    optimal_set_found = False

    while not optimal_set_found:
        nodeSet_score = {}

        for si in S_names:
            temp_node_set = S_names.copy()
            temp_node_set.remove(si)

            for notsi in notS:
                temp_node_set.append(notsi)
                temp_node_set.sort()
                temp_node_set_tuple = tuple(temp_node_set)

                if temp_node_set_tuple in nodeSet_score_history:
                    nodeSet_score[temp_node_set_tuple] = nodeSet_score_history[temp_node_set_tuple]
                else:
                    temp_node_func_value = operation_selector(graph,operation,temp_node_set,distance_type,mdist)
                    nodeSet_score[temp_node_set_tuple] = temp_node_func_value
                    nodeSet_score_history[temp_node_set_tuple] = temp_node_func_value

                temp_node_set.remove(notsi)

        maxNode = max(nodeSet_score, key=nodeSet_score.get)
        max_nodeScore = nodeSet_score[maxNode]

        if max_nodeScore > optimization_score:
            S_names = list(maxNode)
            notS = [x for x in node_names if x not in S_names]
            optimization_score = max_nodeScore
        else:
            optimal_set_found = True

    return S_names, optimization_score




def call_all_greedy(graph,k_size,operation,distance_type="min",mdist=None,function=None,seed=None):

    results=[]
    if function=="groupcentrality":
        for oper in ["degree","closeness","betweenness"]:
            results.append(call_greedy(graph,k_size,oper,distance_type,mdist,seed))
    elif function=="keyplayer":
        for oper in ["F","dF","dR","mreach"]:
            results.append(call_greedy(graph,k_size,oper,distance_type,mdist,seed))
    else:
        raise KeyError(u"choose the correct function keyplayer | groupcentrality")

    return results
