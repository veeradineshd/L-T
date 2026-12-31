from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.database.models import ProvenanceEdge, ProvenanceNode


def add_node(
    db: Session,
    *,
    org_id: str,
    asset_id: str,
    node_type: str,
    label: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> ProvenanceNode:
    node = ProvenanceNode(
        org_id=org_id,
        asset_id=asset_id,
        node_type=node_type,
        label=label,
        node_metadata=metadata or {},
    )
    db.add(node)
    db.flush()
    return node


def add_edge(
    db: Session,
    *,
    org_id: str,
    asset_id: str,
    source_id: str,
    target_id: str,
    relationship: str,
    evidence_ref: Optional[str] = None,
    inferred: bool = False,
) -> ProvenanceEdge:
    edge = ProvenanceEdge(
        org_id=org_id,
        asset_id=asset_id,
        source_id=source_id,
        target_id=target_id,
        relationship=relationship,
        evidence_ref=evidence_ref,
        inferred=inferred,
    )
    db.add(edge)
    db.flush()
    return edge


def build_react_flow_graph(
    db: Session,
    org_id: str,
    asset_id: str,
    relation_filter: str = "",
) -> Dict[str, Any]:
    """Return provenance graph formatted for React Flow (`nodes`, `edges`)."""
    nodes = (
        db.query(ProvenanceNode)
        .filter(ProvenanceNode.org_id == org_id, ProvenanceNode.asset_id == asset_id)
        .order_by(ProvenanceNode.created_at.asc())
        .all()
    )
    edges_q = db.query(ProvenanceEdge).filter(
        ProvenanceEdge.org_id == org_id,
        ProvenanceEdge.asset_id == asset_id,
    )
    if relation_filter:
        edges_q = edges_q.filter(ProvenanceEdge.relationship == relation_filter)
    edges = edges_q.order_by(ProvenanceEdge.created_at.asc()).all()

    # Deterministic layered layout for React Flow
    rf_nodes: List[Dict[str, Any]] = []
    for idx, n in enumerate(nodes):
        col = idx % 3
        row = idx // 3
        rf_nodes.append(
            {
                "id": n.id,
                "type": "default",
                "position": {"x": 80 + col * 280, "y": 80 + row * 140},
                "data": {
                    "label": n.label,
                    "node_type": n.node_type,
                    "asset_id": n.asset_id,
                    "metadata": n.node_metadata or {},
                    "created_at": n.created_at.isoformat(),
                },
            }
        )

    rf_edges = [
        {
            "id": e.id,
            "source": e.source_id,
            "target": e.target_id,
            "label": e.relationship,
            "data": {
                "relationship": e.relationship,
                "evidence_ref": e.evidence_ref,
                "inferred": e.inferred,
                "created_at": e.created_at.isoformat(),
            },
        }
        for e in edges
    ]

    return {
        "asset_id": asset_id,
        "nodes": rf_nodes,
        "edges": rf_edges,
        "node_count": len(rf_nodes),
        "edge_count": len(rf_edges),
    }
