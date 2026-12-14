
from pathlib import Path
import json
import pickle

import networkx as nx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fraudgraph.config import settings
from fraudgraph.reporting.taxonomy import TYPES, classify


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="FraudGraph Investigator Dashboard",
    page_icon="🔍",
    layout="wide",
)

st.title("🔍 Syndicated Fraud Detection")
st.caption("Deep Graph Network Analytics — Investigator Dashboard")


# --------------------------------------------------
# LOAD PROJECT ARTIFACTS
# --------------------------------------------------

ARTIFACTS = settings.artifacts_dir


@st.cache_data
def load_tables():
    scores = pd.read_csv(ARTIFACTS / "scores.csv")
    features = pd.read_csv(ARTIFACTS / "features.csv")
    communities = pd.read_csv(ARTIFACTS / "communities.csv")
    community_table = pd.read_csv(ARTIFACTS / "community_table.csv")
    ranking = pd.read_csv(ARTIFACTS / "ranking.csv")
    round_trip = pd.read_csv(ARTIFACTS / "round_trip.csv")

    cycles = json.loads(
        (ARTIFACTS / "cycles.json").read_text(encoding="utf-8")
    )

    return (
        scores,
        features,
        communities,
        community_table,
        ranking,
        round_trip,
        cycles,
    )


@st.cache_resource
def load_graph():
    with open(ARTIFACTS / "graph.pkl", "rb") as file:
        graph_data = pickle.load(file)

    return graph_data["undirected"], graph_data["transfers"]


try:
    (
        scores,
        features,
        communities,
        community_table,
        ranking,
        round_trip,
        cycles,
    ) = load_tables()

    graph, transfer_graph = load_graph()

except Exception as error:
    st.error(f"Unable to load project artifacts: {error}")
    st.stop()


# --------------------------------------------------
# PREPARE DATA
# --------------------------------------------------

scores = scores.set_index("id")
features = features.set_index("id")
communities = communities.set_index("id")
ranking = ranking.set_index("id")

entity_data = scores.join(features, how="left")
entity_data = entity_data.join(communities, how="left")
entity_data = entity_data.join(ranking, how="left")

entity_data["kind"] = [
    graph.nodes[node].get("kind", "unknown")
    for node in entity_data.index
]


# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------

st.sidebar.title("Investigation Controls")

page = st.sidebar.radio(
    "Select Section",
    [
        "Overview",
        "Entity Investigation",
        "Community Explorer",
        "Fraud Taxonomy",
    ],
)


# --------------------------------------------------
# OVERVIEW
# --------------------------------------------------

if page == "Overview":

    st.header("Fraud Network Overview")

    total_entities = len(scores)
    total_nodes = graph.number_of_nodes()
    total_edges = graph.number_of_edges()
    total_communities = communities["community"].nunique()

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Scored Entities", f"{total_entities:,}")
    col2.metric("Graph Nodes", f"{total_nodes:,}")
    col3.metric("Graph Edges", f"{total_edges:,}")
    col4.metric("Communities", f"{total_communities:,}")

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("Risk Score Distribution")

        fig = go.Figure(
            data=[
                go.Histogram(
                    x=scores["risk"],
                    nbinsx=30,
                    name="Risk scores",
                )
            ]
        )

        fig.update_layout(
            xaxis_title="Risk Score",
            yaxis_title="Number of Entities",
            template="plotly_white",
        )

        st.plotly_chart(fig, use_container_width=True)

    with right:
        st.subheader("Entity Types")

        kind_counts = entity_data["kind"].value_counts()

        fig = go.Figure(
            data=[
                go.Pie(
                    labels=kind_counts.index,
                    values=kind_counts.values,
                    hole=0.45,
                )
            ]
        )

        fig.update_layout(template="plotly_white")

        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Highest-Risk Entities")

    top_entities = entity_data.sort_values(
        "risk", ascending=False
    ).head(10)

    st.dataframe(
        top_entities[
            ["kind", "risk", "community", "degree", "betweenness"]
        ],
        use_container_width=True,
    )

    st.caption(
        "Risk scores are model outputs from the generated synthetic dataset. "
        "They are investigation signals, not proof of fraud."
    )


# --------------------------------------------------
# ENTITY INVESTIGATION
# --------------------------------------------------

elif page == "Entity Investigation":

    st.header("Entity Investigation")

    entity_id = st.text_input(
        "Enter User or Account ID",
        placeholder="Example: U00000",
    ).strip()

    if entity_id:

        if entity_id not in entity_data.index:
            st.error("Entity not found in the scored entity records.")

        else:
            entity = entity_data.loc[entity_id]

            col1, col2, col3 = st.columns(3)

            col1.metric("Entity ID", entity_id)
            col2.metric("Risk Score", f"{entity['risk']:.4f}")
            col3.metric("Entity Type", entity["kind"].upper())

            st.subheader("Entity Details")

            details = {
                "Community": entity["community"],
                "Degree": entity["degree"],
                "Betweenness": entity["betweenness"],
                "Clustering Coefficient": entity["clustering"],
                "Community Size": entity["comm_size"],
                "Device Sharing": entity["max_device_share"],
                "IP Sharing": entity["max_ip_share"],
                "Cycle Count": entity["n_cycles"],
                "Round Trip Ratio": entity["round_trip_ratio"],
            }

            st.json(details)

            st.subheader("Connected Neighbors")

            neighbors = list(graph.neighbors(entity_id))

            neighbor_records = []

            for neighbor in neighbors:
                neighbor_records.append(
                    {
                        "Entity ID": neighbor,
                        "Type": graph.nodes[neighbor].get("kind", "unknown"),
                        "Risk Score": (
                            float(scores.loc[neighbor, "risk"])
                            if neighbor in scores.index
                            else None
                        ),
                    }
                )

            st.dataframe(
                pd.DataFrame(neighbor_records),
                use_container_width=True,
            )


# --------------------------------------------------
# COMMUNITY EXPLORER
# --------------------------------------------------

elif page == "Community Explorer":

    st.header("Community Explorer")

    community_ids = sorted(
        community_table["community"].unique().tolist()
    )

    selected_community = st.selectbox(
        "Select Community",
        community_ids,
    )

    members = communities[
        communities["community"] == selected_community
    ].index.tolist()

    member_set = set(members)

    selected_graph = graph.subgraph(member_set).copy()

    community_info = community_table[
        community_table["community"] == selected_community
    ]

    if not community_info.empty:

        info = community_info.iloc[0]

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Nodes", len(members))
        col2.metric("Edges", selected_graph.number_of_edges())
        col3.metric("Accounts", int(info["n_accounts"]))
        col4.metric("Fraud Rate", f"{info['fraud_rate']:.2%}")

    st.subheader("Community Network")

    max_nodes = 100

    if len(members) > max_nodes:
        st.warning(
            f"This community has {len(members)} nodes. "
            f"The visualization displays a sample of up to {max_nodes} nodes."
        )

        selected_members = members[:max_nodes]
        selected_graph = graph.subgraph(selected_members).copy()

    if selected_graph.number_of_nodes() > 0:

        positions = nx.spring_layout(
            selected_graph,
            seed=42,
            k=0.5,
        )

        edge_x = []
        edge_y = []

        for source, target in selected_graph.edges():

            x0, y0 = positions[source]
            x1, y1 = positions[target]

            edge_x.extend([x0, x1, None])
            edge_y.extend([y0, y1, None])

        edge_trace = go.Scatter(
            x=edge_x,
            y=edge_y,
            mode="lines",
            line=dict(width=0.6, color="#999999"),
            hoverinfo="none",
        )

        node_x = []
        node_y = []
        node_text = []
        node_colors = []

        for node in selected_graph.nodes():

            x, y = positions[node]

            node_x.append(x)
            node_y.append(y)

            kind = graph.nodes[node].get("kind", "unknown")

            risk = (
                float(scores.loc[node, "risk"])
                if node in scores.index
                else 0.0
            )

            node_text.append(
                f"ID: {node}<br>Type: {kind}<br>Risk: {risk:.4f}"
            )

            node_colors.append(risk)

        node_trace = go.Scatter(
            x=node_x,
            y=node_y,
            mode="markers",
            hovertext=node_text,
            hoverinfo="text",
            marker=dict(
                size=10,
                color=node_colors,
                colorscale="YlOrRd",
                colorbar=dict(title="Risk Score"),
                showscale=True,
                line=dict(width=0.5, color="white"),
            ),
        )

        fig = go.Figure(
            data=[edge_trace, node_trace]
        )

        fig.update_layout(
            template="plotly_white",
            showlegend=False,
            height=600,
            margin=dict(l=10, r=10, t=20, b=10),
            xaxis=dict(visible=False),
            yaxis=dict(visible=False),
        )

        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Community Members")

    member_table = entity_data[
        entity_data.index.isin(members)
    ].sort_values("risk", ascending=False)

    st.dataframe(
        member_table[
            ["kind", "risk", "degree", "betweenness"]
        ],
        use_container_width=True,
    )


# --------------------------------------------------
# FRAUD TAXONOMY
# --------------------------------------------------

elif page == "Fraud Taxonomy":

    st.header("Fraud Taxonomy Analysis")

    st.caption(
        "Clusters are classified using the existing graph-based heuristic rules."
    )

    for code, (name, description) in TYPES.items():

        with st.expander(name):

            st.markdown(f"**Classification:** `{code}`")
            st.write(description)

    selected_community = st.selectbox(
        "Select Community for Classification",
        sorted(community_table["community"].unique().tolist()),
        key="taxonomy_community",
    )

    members = set(
        communities[
            communities["community"] == selected_community
        ].index
    )

    try:

        classification, statistics = classify(
            graph,
            transfer_graph,
            members,
            cycles,
        )

        name, description = TYPES[classification]

        st.subheader("Classification Result")

        st.metric("Detected Pattern", name)

        st.write(description)

        st.subheader("Supporting Graph Statistics")

        st.json(statistics)

    except ValueError as error:

        st.error(f"Classification failed: {error}")

    st.warning(
        "These are heuristic structural classifications on synthetic data. "
        "They should not be treated as confirmed real-world fraud findings."
    )


# --------------------------------------------------
# FOOTER
# --------------------------------------------------

st.divider()

st.caption(
    "FraudGraph | Deep Graph Network Analytics for Syndicated Fraud Detection"
)
