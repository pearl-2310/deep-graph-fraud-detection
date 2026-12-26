"""Tests for graph metrics, community detection, embeddings and PageRank variants."""
import networkx as nx

from fraudgraph.analytics import communities, embeddings, metrics, ranking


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


def test_embeddings_shape_and_sanity(graphs):
    _, u, _ = graphs
    emb = embeddings.node2vec(u, dim=16, num_walks=4, walk_len=15)
    assert emb.shape == (u.number_of_nodes(), 16)
    assert embeddings.embedding_sanity(emb, u, n_pairs=300)["passes"]


def test_ppr_ranks_seed_neighbourhood_higher():
    g = nx.path_graph(10)
    nx.set_edge_attributes(g, 1, "weight")
    pr = ranking.personalized_pagerank(g, [0])
    assert pr[1] > pr[9]
