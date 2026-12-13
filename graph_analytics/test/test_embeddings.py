import numpy as np

from fraudgraph.analytics import embeddings


def test_node2vec_returns_expected_shape_and_nodes(graphs):
    _, undirected, _ = graphs

    result = embeddings.node2vec(
        undirected,
        dim=4,
        num_walks=2,
        walk_len=8,
        window=3,
        seed=42,
    )

    assert result.shape == (undirected.number_of_nodes(), 4)
    assert set(result.index) == set(undirected.nodes)


def test_node2vec_returns_valid_embedding_columns(graphs):
    _, undirected, _ = graphs

    result = embeddings.node2vec(
        undirected,
        dim=3,
        num_walks=2,
        walk_len=8,
        window=3,
        seed=42,
    )

    assert list(result.columns) == [
        "emb_0",
        "emb_1",
        "emb_2",
    ]
    assert np.isfinite(result.to_numpy()).all()
