
"""Generate investigator-friendly fraud taxonomy reports."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fraudgraph.reporting.taxonomy import TYPES, build_clusters


REPORT_VERSION = "1.0"

DETECTION_RULES = {
    "CIRCULAR_RING": {
        "indicators": [
            "High cycle coverage among cluster accounts",
            "Low internal transfers per account",
            "Time-ordered circular transaction paths",
        ],
        "heuristic": (
            "Cycle coverage >= 0.60 and internal transfers "
            "per account < 2.5."
        ),
    },
    "MULE_HUB": {
        "indicators": [
            "High internal incoming transaction degree at a hub",
            "High internal outgoing transaction degree at the hub",
            "Fan-in and fan-out transaction structure",
        ],
        "heuristic": (
            "Maximum internal in-degree >= 8 and the same hub's "
            "internal out-degree >= 4."
        ),
    },
    "SYNTHETIC_CLUSTER": {
        "indicators": [
            "At least six users in the cluster",
            "Multiple users sharing a device",
            "Potential coordinated identity activity",
        ],
        "heuristic": (
            "At least six users and maximum shared-device "
            "count >= 5."
        ),
    },
    "UNCLASSIFIED": {
        "indicators": [
            "Cluster passed the configured risk threshold",
            "No existing typology rule matched the cluster",
            "Requires manual investigator review",
        ],
        "heuristic": (
            "None of the defined circular-ring, mule-hub, "
            "or synthetic-cluster rules matched."
        ),
    },
}


def _json_safe(value: Any) -> Any:
    """Convert common Python and NumPy values into JSON-safe values."""
    if isinstance(value, dict):
        return {
            str(key): _json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]

    if hasattr(value, "item"):
        return _json_safe(value.item())

    if isinstance(value, Path):
        return str(value)

    if value is None or isinstance(value, (str, int, float, bool)):
        return value

    return str(value)


def _cluster_evidence(cluster: dict[str, Any]) -> dict[str, Any]:
    """Build readable evidence from the classifier's statistics."""
    evidence = {
        "member_count": len(cluster["members"]),
        "mean_risk": cluster["mean_risk"],
        "user_count": cluster.get("n_users", 0),
        "account_count": cluster.get("n_accounts", 0),
        "internal_transfers_per_account": (
            cluster.get("internal_transfers_per_account", 0.0)
        ),
        "cycle_coverage": cluster.get("cycle_coverage", 0.0),
        "maximum_internal_in_degree": cluster.get("max_in_degree", 0),
        "maximum_shared_device_count": (
            cluster.get("max_device_share", 0)
        ),
        "hub_account": cluster.get("hub_account"),
    }

    return _json_safe(evidence)


def build_taxonomy_report(
    artifacts_dir: Path,
    threshold: float | None = None,
    min_size: int = 3,
) -> dict[str, Any]:
    """Build a comprehensive taxonomy report from project artifacts."""
    clusters = build_clusters(
        artifacts_dir=artifacts_dir,
        threshold=threshold,
        min_size=min_size,
    )

    counts = Counter(cluster["type"] for cluster in clusters)

    cluster_reports = []

    for cluster in clusters:
        cluster_type = cluster["type"]
        type_name, description = TYPES[cluster_type]

        cluster_reports.append(
            {
                "cluster_id": cluster["cluster_id"],
                "classification": cluster_type,
                "classification_name": type_name,
                "description": description,
                "member_entities": cluster["members"],
                "mean_risk": cluster["mean_risk"],
                "evidence": _cluster_evidence(cluster),
                "detection_criteria": DETECTION_RULES[cluster_type],
            }
        )

    typology_summary = {}

    for code, (name, description) in TYPES.items():
        typology_summary[code] = {
            "name": name,
            "description": description,
            "cluster_count": counts.get(code, 0),
            "detection_criteria": DETECTION_RULES[code],
        }

    report = {
        "report_version": REPORT_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "report_title": "Syndicated Fraud Taxonomy Report",
        "methodology": {
            "classification_method": "Heuristic graph-based rules",
            "risk_threshold": (
                threshold
                if threshold is not None
                else "Project configured threshold"
            ),
            "minimum_cluster_size": min_size,
            "limitations": (
                "Results are based on synthetic project data and "
                "heuristic graph patterns. They are investigation "
                "signals, not proof of real-world fraud."
            ),
        },
        "summary": {
            "total_clusters": len(clusters),
            "total_classified_clusters": sum(
                count for code, count in counts.items()
                if code != "UNCLASSIFIED"
            ),
            "unclassified_clusters": counts.get("UNCLASSIFIED", 0),
            "typology_counts": {
                code: counts.get(code, 0)
                for code in TYPES
            },
        },
        "typologies": typology_summary,
        "clusters": cluster_reports,
    }

    return _json_safe(report)


def save_taxonomy_report(
    report: dict[str, Any],
    output_path: Path,
) -> Path:
    """Save a taxonomy report as formatted JSON."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_text(
        json.dumps(report, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    return output_path


def generate_taxonomy_report(
    artifacts_dir: Path,
    output_path: Path | None = None,
    threshold: float | None = None,
    min_size: int = 3,
) -> dict[str, Any]:
    """Generate a report and optionally save it to a JSON file."""
    report = build_taxonomy_report(
        artifacts_dir=artifacts_dir,
        threshold=threshold,
        min_size=min_size,
    )

    if output_path is not None:
        save_taxonomy_report(report, output_path)

    return report
