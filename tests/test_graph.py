import networkx as nx

from mathkg.graph import break_cycles, descendant_counts, generations


def test_descendant_counts_match_networkx():
    g = nx.gnp_random_graph(300, 0.015, directed=True, seed=3)
    dag = nx.DiGraph([(u, v) for u, v in g.edges if u < v])
    dc = descendant_counts(dag, words=2)  # 128 sources per pass -> several passes
    assert all(dc[n] == len(nx.descendants(dag, n)) for n in dag)


def test_descendant_counts_diamond_counts_once():
    dag = nx.DiGraph([("a", "b"), ("a", "c"), ("b", "d"), ("c", "d")])
    assert descendant_counts(dag)["a"] == 3


def test_generations_longest_chain():
    dag = nx.DiGraph([("a", "b"), ("b", "c"), ("a", "c")])
    assert generations(dag).to_dict() == {"a": 0, "b": 1, "c": 2}


def test_break_cycles_prefers_implausible_edge():
    g = nx.DiGraph([("old", "young"), ("young", "old")])
    nx.set_node_attributes(g, {"old": 1800, "young": 1850}, "birth_year")
    dag, removed = break_cycles(g)
    assert nx.is_directed_acyclic_graph(dag)
    assert removed == [("young", "old")]  # a 'student' born 50 years earlier is the error
