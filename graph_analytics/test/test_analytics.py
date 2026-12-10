

from fraudgraph.analytics import communities, metrics


def test_metrics_and_paths(graphs):
    _, u, _ = graphs
    m = metrics.node_metrics(u, betweenness_k=50)
    assert {"degree", "betweenness", "clustering"} <= set(m.columns) and len(m) == u.number_of_nodes()
    sp = metrics.shortest_path_summary(u, n_pairs=50)
    assert sp["mean_path_length"] > 1


def test_communities_cover_all_nodes(graphs):
    _, u, _ = graphs
    part = communities.louvain(u)
    assert set(part) == set(u.nodes)
    ct = communities.community_table(u, part)
    assert ct["size"].sum() == u.number_of_nodes()
