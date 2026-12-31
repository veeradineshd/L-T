import networkx as nx
from sqlalchemy import select
from app.database.models import Asset, Edge, Node
from app.database.repositories import Repo


def node(repo: Repo, node_type: str, ref_key, label: str, data: dict | None = None) -> Node:
    found = repo.db.scalar(repo.query(Node, Node.node_type == node_type, Node.ref_key == str(ref_key)))
    return found or repo.add(Node, node_type=node_type, ref_key=str(ref_key), label=label, data=data or {})


def edge(repo: Repo, source: Node, relation: str, target: Node, job_id=None) -> None:
    where = (Edge.source_id == source.id, Edge.target_id == target.id, Edge.relation == relation)
    if not repo.db.scalar(repo.query(Edge, *where)):
        repo.add(Edge, source_id=source.id, target_id=target.id, relation=relation, job_id=job_id)


def asset_node(repo: Repo, asset: Asset) -> Node:
    kind = "modified_asset" if asset.parent_asset_id else "original_asset"
    found = repo.db.scalar(repo.query(Node, Node.ref_key == str(asset.id),
                                      Node.node_type.in_(["original_asset", "modified_asset"])))
    return found or node(repo, kind, asset.id, asset.filename, {"sha256": asset.sha256})


def build(repo: Repo, asset: Asset, job, outputs: dict, evidence_id, decision) -> None:
    me = asset_node(repo, asset)
    declared = job.context or {}
    if asset.parent_asset_id:
        parent = repo.get(Asset, asset.parent_asset_id)
        edge(repo, me, "DERIVED_FROM", asset_node(repo, parent), job.id)
    if declared.get("creator"):
        edge(repo, me, "CREATED_BY", node(repo, "creator", declared["creator"], declared["creator"],
                                          {"source": "declared by uploader"}), job.id)
    if declared.get("ai_tool"):
        edge(repo, me, "GENERATED_USING", node(repo, "ai_tool", declared["ai_tool"], declared["ai_tool"],
                                               {"source": "declared by uploader"}), job.id)
    for f in outputs.get("metadata_forensics", {}).get("findings", []):
        if f["code"] == "EDITING_SOFTWARE":
            tool = f["data"]["software"]
            edge(repo, me, "MODIFIED_USING", node(repo, "ai_tool", tool, tool, {"source": "file metadata"}), job.id)
    for f in outputs.get("rights_radar", {}).get("findings", []):
        d = f["data"]
        ref = node(repo, "original_asset", "right:" + d["reference_id"], d["title"], {"similarity_is_not_proof": True})
        owner = node(repo, "copyright_owner", d["owner"], d["owner"])
        licence = node(repo, "licence", d["reference_id"], d["licence_status"])
        edge(repo, ref, "REFERENCED_BY", me, job.id)
        edge(repo, ref, "CREATED_BY", owner, job.id)
        edge(repo, licence, "LICENSED_TO", owner, job.id)
    for c in outputs.get("identity_consent", {}).get("scores", {}).get("consents", []):
        if c.get("person"):
            edge(repo, node(repo, "identity", c["consent_id"], c["person"]), "IDENTITY_USED_IN", me, job.id)
    edge(repo, me, "VERIFIED_BY", node(repo, "evidence", evidence_id, "Evidence record"), job.id)
    edge(repo, me, "VERIFIED_BY", node(repo, "compliance_decision", decision.id, decision.verdict), job.id)


def load_graph(repo: Repo) -> nx.MultiDiGraph:
    g = nx.MultiDiGraph()
    for n in repo.all(Node):
        g.add_node(str(n.id), node_type=n.node_type, label=n.label, ref_key=n.ref_key, data=n.data)
    for e in repo.db.scalars(repo.query(Edge).order_by(Edge.created_at)):
        g.add_edge(str(e.source_id), str(e.target_id), key=str(e.id), relation=e.relation,
                   created_at=e.created_at.isoformat(), analysis_id=str(e.job_id) if e.job_id else None)
    return g


def root_of(g: nx.MultiDiGraph, asset_id) -> str | None:
    return next((n for n, d in g.nodes(data=True) if d["ref_key"] == str(asset_id)), None)


def around(repo: Repo, asset_id, relation: str | None = None, depth: int = 3) -> nx.MultiDiGraph:
    g = load_graph(repo)
    root = root_of(g, asset_id)
    if root is None:
        return nx.MultiDiGraph()
    sub = nx.MultiDiGraph(g.subgraph(nx.ego_graph(g.to_undirected(as_view=True), root, radius=depth).nodes))
    if relation:
        sub.remove_edges_from([(u, v, k) for u, v, k, d in sub.edges(keys=True, data=True) if d["relation"] != relation])
        sub.remove_nodes_from([n for n in list(nx.isolates(sub)) if n != root])
    return sub


def lineage(repo: Repo, asset_id) -> dict:
    g = load_graph(repo)
    root = root_of(g, asset_id)
    derived = nx.DiGraph((u, v) for u, v, d in g.edges(data=True) if d["relation"] == "DERIVED_FROM")

    def describe(ids):
        return [{"node_id": i, "asset_id": g.nodes[i]["ref_key"], "label": g.nodes[i]["label"]} for i in sorted(ids)]

    if root is None or root not in derived:
        return {"ancestors": [], "descendants": []}
    return {"ancestors": describe(nx.descendants(derived, root)), "descendants": describe(nx.ancestors(derived, root))}


def react_flow(g: nx.MultiDiGraph) -> dict:
    layers = {n: 0 for n in g.nodes}
    for _ in range(min(len(g), 20)):  # bounded longest-path layout, safe on cycles
        for u, v in g.edges():
            layers[v] = max(layers[v], layers[u] + 1)
    rows: dict[int, int] = {}
    nodes = []
    for n, d in g.nodes(data=True):
        col = layers[n]
        rows[col] = rows.get(col, 0) + 1
        nodes.append({"id": n, "type": "default", "position": {"x": col * 260, "y": (rows[col] - 1) * 130},
                      "data": {"label": d["label"], "nodeType": d["node_type"], "refKey": d["ref_key"], **d["data"]}})
    edges = [{"id": k, "source": u, "target": v, "label": d["relation"], "data": d}
             for u, v, k, d in g.edges(keys=True, data=True)]
    return {"nodes": nodes, "edges": edges}
