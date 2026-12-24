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
    page_icon="FG",
    layout="wide",
)

st.title("Syndicated Fraud Detection")
st.caption("Deep Graph Network Analytics - Investigator Dashboard")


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

required_columns = {
    "scores": {"id", "risk"},
    "features": {"id"},
    "communities": {"id", "community"},
    "community_table": {"community"},
    "ranking": {"id"},
}

for table_name, required in required_columns.items():
    table = {
        "scores": scores,
        "features": features,
        "communities": communities,
        "community_table": community_table,
        "ranking": ranking,
    }[table_name]

    missing = required.difference(table.columns)
    if missing:
        st.error(
            f"{table_name}.csv is missing required columns: "
            f"{', '.join(sorted(missing))}"
        )
        st.stop()

scores = scores.set_index("id")
features = features.set_index("id")
communities = communities.set_index("id")
ranking = ranking.set_index("id")

entity_data = scores.join(features, how="left")
entity_data = entity_data.join(communities, how="left")
entity_data = entity_data.join(ranking, how="left")

entity_data["kind"] = [
    graph.nodes[node].get("kind", "unknown")
    if node in graph
    else "unknown"
    for node in entity_data.index
]

entity_data["risk"] = pd.to_numeric(
    entity_data["risk"], errors="coerce"
)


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

    # Interactive investigation filters
    st.subheader("Filter Entities")

    filter_col1, filter_col2 = st.columns(2)

    with filter_col1:
        risk_range = st.slider(
            "Risk score range",
            min_value=0.0,
            max_value=1.0,
            value=(0.0, 1.0),
            step=0.01,
        )

    available_kinds = sorted(
        entity_data["kind"].dropna().unique().tolist()
    )

    with filter_col2:
        selected_kinds = st.multiselect(
            "Entity type",
            options=available_kinds,
            default=available_kinds,
        )

    filtered_data = entity_data[
        entity_data["risk"].between(
            risk_range[0],
            risk_range[1],
            inclusive="both",
        )
        & entity_data["kind"].isin(selected_kinds)
    ].copy()

    st.metric("Entities Matching Filters", f"{len(filtered_data):,}")

    left, right = st.columns(2)

    with left:
        st.subheader("Risk Score Distribution")

        fig = go.Figure(
            data=[
                go.Histogram(
                    x=filtered_data["risk"].dropna(),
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

        kind_counts = filtered_data["kind"].value_counts()

        if not kind_counts.empty:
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
        else:
            st.info("No entities match the selected filters.")

    st.subheader("Highest-Risk Matching Entities")

    display_columns = [
        column
        for column in [
            "kind",
            "risk",
            "community",
            "degree",
            "betweenness",
        ]
        if column in filtered_data.columns
    ]

    if not filtered_data.empty:
        top_entities = filtered_data.sort_values(
            "risk",
            ascending=False,
        ).head(10)

        st.dataframe(
            top_entities[display_columns],
            use_container_width=True,
        )

        st.subheader("All Matching Entities")

        st.dataframe(
            filtered_data.sort_values(
                "risk",
                ascending=False,
            )[display_columns],
            use_container_width=True,
        )
    else:
        st.info("No entities match the selected filters.")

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
            col3.metric("Entity Type", str(entity["kind"]).upper())

            st.subheader("Entity Details")

            detail_columns = {
                "Community": "community",
                "Degree": "degree",
                "Betweenness": "betweenness",
                "Clustering Coefficient": "clustering",
                "Community Size": "comm_size",
                "Device Sharing": "max_device_share",
                "IP Sharing": "max_ip_share",
                "Cycle Count": "n_cycles",
                "Round Trip Ratio": "round_trip_ratio",
            }

            details = {
                label: entity[column]
                for label, column in detail_columns.items()
                if column in entity.index
            }

            st.json(details)

            st.subheader("Connected Neighbors")

            neighbors = list(graph.neighbors(entity_id))
            neighbor_records = []

            for neighbor in neighbors:
                neighbor_records.append(
                    {
                        "Entity ID": neighbor,
                        "Type": graph.nodes[neighbor].get(
                            "kind", "unknown"
                        ),
                        "Risk Score": (
                            float(scores.loc[neighbor, "risk"])
                            if neighbor in scores.index
                            else None
                        ),
                    }
                )

            if neighbor_records:
                neighbor_table = pd.DataFrame(neighbor_records)
                neighbor_table = neighbor_table.sort_values(
                    "Risk Score",
                    ascending=False,
                    na_position="last",
                )

                st.dataframe(
                    neighbor_table,
                    use_container_width=True,
                )
            else:
                st.info("No connected neighbors were found.")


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
    full_community_graph = graph.subgraph(member_set).copy()

    community_info = community_table[
        community_table["community"] == selected_community
    ]

    if not community_info.empty:

        info = community_info.iloc[0]

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Nodes", len(members))
        col2.metric("Edges", full_community_graph.number_of_edges())
        col3.metric("Accounts", int(info["n_accounts"]))
        col4.metric(
            "Fraud Rate",
            "N/A" if pd.isna(info["fraud_rate"]) else f"{info['fraud_rate']:.2%}",
        )

    st.subheader("Community Network")

    max_nodes = st.slider(
        "Maximum nodes to display",
        min_value=25,
        max_value=200,
        value=100,
        step=25,
    )

    if len(members) > max_nodes:
        st.info(
            f"This community contains {len(members)} members. "
            f"The graph below displays up to {max_nodes} members, "
            "prioritizing entities with the highest available risk scores."
        )

        member_risks = (
            entity_data[entity_data.index.isin(members)]["risk"]
            .dropna()
            .sort_values(ascending=False)
        )

        priority_members = member_risks.head(max_nodes).index.tolist()

        if len(priority_members) < max_nodes:
            remaining_members = [
                member
                for member in members
                if member not in set(priority_members)
            ]
            priority_members.extend(
                remaining_members[: max_nodes - len(priority_members)]
            )

        selected_members = priority_members
    else:
        selected_members = members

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
                else None
            )

            risk_label = (
                f"{risk:.4f}" if risk is not None else "Not scored"
            )

            node_text.append(
                f"ID: {node}<br>Type: {kind}<br>Risk: {risk_label}"
            )

            node_colors.append(
                risk if risk is not None else 0.0
            )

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
                cmin=0,
                cmax=1,
                colorbar=dict(title="Risk Score"),
                showscale=True,
                line=dict(width=0.5, color="white"),
            ),
        )

        fig = go.Figure(data=[edge_trace, node_trace])

        fig.update_layout(
            template="plotly_white",
            showlegend=False,
            height=600,
            margin=dict(l=10, r=10, t=20, b=10),
            xaxis=dict(visible=False),
            yaxis=dict(visible=False),
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("No graph nodes are available for this community.")

    st.subheader("Community Members")

    member_table = entity_data[
        entity_data.index.isin(members)
    ].sort_values("risk", ascending=False)

    member_columns = [
        column
        for column in ["kind", "risk", "degree", "betweenness"]
        if column in member_table.columns
    ]

    st.dataframe(
        member_table[member_columns],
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