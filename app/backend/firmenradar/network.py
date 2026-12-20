"""Netzwerk-Graph (Beteiligungen, Personen) und kürzeste Verbindungspfade."""
from __future__ import annotations

from collections import deque
from typing import Any

RELATION_TYPES: list[dict[str, str]] = [
    {"value": "subsidiary", "label": "Tochtergesellschaft / Beteiligung", "short": "Beteiligung"},
    {"value": "parent", "label": "Muttergesellschaft / Holding", "short": "Holding"},
    {"value": "shareholder", "label": "Gesellschafter", "short": "Gesellschafter"},
    {"value": "supplier", "label": "Lieferant", "short": "Lieferant"},
    {"value": "customer", "label": "Kunde", "short": "Kunde"},
    {"value": "competitor", "label": "Mitbewerber", "short": "Mitbewerber"},
    {"value": "partner", "label": "Kooperation / Partner", "short": "Partner"},
    {"value": "other", "label": "Sonstige Verbindung", "short": "Verbunden"},
]
RELATION_LABELS = {item["value"]: item["short"] for item in RELATION_TYPES}
RELATION_VALUES = set(RELATION_LABELS)

PERSON_ROLES: list[str] = [
    "Geschäftsführung",
    "Vorstand",
    "Aufsichtsrat",
    "Prokurist",
    "Gesellschafter",
    "Sonstige",
]

CATEGORIES = [{"name": "Unternehmen"}, {"name": "Personen"}, {"name": "Externe"}]


def _person_key(name: str) -> str:
    return " ".join((name or "").strip().casefold().split())


def _external_key(name: str) -> str:
    return " ".join((name or "").strip().casefold().split())


def build_graph(
    companies: list[dict[str, Any]],
    relations: list[dict[str, Any]],
    people: list[dict[str, Any]],
    *,
    focus_company_id: int | None = None,
    depth: int = 2,
) -> dict[str, Any]:
    """Baut einen Netzwerk-Graphen aus Firmen, Beziehungen und Schlüsselpersonen.

    companies: [{id, name, seat, state, status, legal_form, is_demo?}]
    relations: [{id, company_id, related_company_id, related_name, relation_type, share_percent, since, notes}]
    people: [{id, company_id, name, role, since, until, notes}]
    """
    company_by_id = {int(c["id"]): c for c in companies}
    node_map: dict[str, dict[str, Any]] = {}
    node_order: list[str] = []
    edges: list[dict[str, Any]] = []
    seen_edges: set[str] = set()

    def add_node(node_id: str, kind: str, label: str, **extra: Any) -> None:
        if node_id in node_map:
            return
        data: dict[str, Any] = {
            "id": node_id,
            "name": label,
            "label": label,
            "kind": kind,
            "category": {"company": 0, "person": 1, "external": 2}.get(kind, 2),
            "symbolSize": 52 if kind == "company" else (38 if kind == "person" else 34),
        }
        data.update(extra)
        node_map[node_id] = data
        node_order.append(node_id)

    def add_edge(source: str, target: str, label: str, **extra: Any) -> None:
        key = f"{source}|{target}|{label}"
        if source == target or key in seen_edges:
            return
        seen_edges.add(key)
        edges.append({"source": source, "target": target, "label": label, **extra})

    for company in companies:
        cid = int(company["id"])
        add_node(
            f"c:{cid}",
            "company",
            company["name"],
            company_id=cid,
            seat=company.get("seat", ""),
            state=company.get("state", ""),
            status=company.get("status", ""),
            legal_form=company.get("legal_form", ""),
            is_demo=bool(company.get("is_demo")),
        )

    for rel in relations:
        try:
            cid = int(rel.get("company_id"))
        except (TypeError, ValueError):
            continue
        if cid not in company_by_id:
            continue
        source = f"c:{cid}"
        related_id = rel.get("related_company_id")
        try:
            related_id = int(related_id) if related_id not in (None, "") else None
        except (TypeError, ValueError):
            related_id = None
        if related_id is not None and related_id in company_by_id:
            target = f"c:{related_id}"
        else:
            name = (rel.get("related_name") or "").strip()
            if not name:
                continue
            target = f"e:{_external_key(name)}"
            add_node(target, "external", name)
        label = RELATION_LABELS.get(rel.get("relation_type", "other"), "Verbunden")
        extra = {
            "relation_type": rel.get("relation_type", "other"),
            "kind": "relation",
            "relation_id": rel.get("id"),
        }
        if rel.get("share_percent") is not None:
            extra["share_percent"] = rel.get("share_percent")
        add_edge(source, target, label, **extra)

    for person in people:
        try:
            cid = int(person.get("company_id"))
        except (TypeError, ValueError):
            continue
        pname = (person.get("name") or "").strip()
        if cid not in company_by_id or not pname:
            continue
        source = f"c:{cid}"
        target = f"p:{_person_key(pname)}"
        add_node(target, "person", pname)
        add_edge(
            source,
            target,
            person.get("role") or "Person",
            relation_type="person",
            kind="person",
            person_id=person.get("id"),
        )

    if focus_company_id is not None:
        focus_id = int(focus_company_id)
        focus_node = f"c:{focus_id}"
        if focus_node in node_map:
            depth = max(1, min(4, int(depth or 2)))
            adjacency: dict[str, set[str]] = {}
            for edge in edges:
                adjacency.setdefault(edge["source"], set()).add(edge["target"])
                adjacency.setdefault(edge["target"], set()).add(edge["source"])
            visited = {focus_node: 0}
            queue: deque[str] = deque([focus_node])
            while queue:
                current = queue.popleft()
                dist = visited[current]
                if dist >= depth:
                    continue
                for neighbor in sorted(adjacency.get(current, set())):
                    if neighbor not in visited:
                        visited[neighbor] = dist + 1
                        queue.append(neighbor)
            node_order = [nid for nid in node_order if nid in visited]
            edges = [e for e in edges if e["source"] in visited and e["target"] in visited]
            node_map[focus_node]["symbolSize"] = 66
        else:
            node_order = []
            edges = []

    return {
        "focus_company_id": int(focus_company_id) if focus_company_id is not None else None,
        "nodes": [node_map[nid] for nid in node_order],
        "edges": edges,
        "categories": CATEGORIES,
    }


def _node_kind_label(node: dict[str, Any]) -> str:
    kind = node.get("kind")
    if kind == "company":
        return "Unternehmen"
    if kind == "person":
        return "Schlüsselperson"
    return "Externe Organisation"


def shortest_path(graph: dict[str, Any], from_company_id: int, to_company_id: int) -> dict[str, Any]:
    """Findet den kürzesten Weg zwischen zwei Unternehmen im (ungerichteten) Graphen."""
    start = f"c:{int(from_company_id)}"
    goal = f"c:{int(to_company_id)}"
    nodes_by_id = {n["id"]: n for n in graph.get("nodes", [])}
    edge_map: dict[tuple[str, str], dict[str, Any]] = {}
    adjacency: dict[str, set[str]] = {}
    for edge in graph.get("edges", []):
        s, t = edge["source"], edge["target"]
        adjacency.setdefault(s, set()).add(t)
        adjacency.setdefault(t, set()).add(s)
        edge_map[(s, t)] = edge
        edge_map[(t, s)] = edge

    if start not in nodes_by_id or goal not in nodes_by_id:
        return {
            "connected": False,
            "hops": 0,
            "nodes": [],
            "edges": [],
            "steps": [],
            "message": "Start- oder Zielunternehmen ist nicht im Netzwerk vorhanden.",
        }
    if start == goal:
        node = nodes_by_id[start]
        return {
            "connected": True,
            "hops": 0,
            "nodes": [node],
            "edges": [],
            "steps": [],
            "message": "Start und Ziel sind identisch.",
        }

    previous: dict[str, str | None] = {start: None}
    edge_used: dict[str, dict[str, Any]] = {}
    queue: deque[str] = deque([start])
    while queue:
        current = queue.popleft()
        if current == goal:
            break
        for neighbor in sorted(adjacency.get(current, set())):
            if neighbor in previous:
                continue
            previous[neighbor] = current
            edge_used[neighbor] = edge_map[(current, neighbor)]
            queue.append(neighbor)

    if goal not in previous:
        return {
            "connected": False,
            "hops": 0,
            "nodes": [],
            "edges": [],
            "steps": [],
            "message": "Keine Verbindung im gepflegten Netzwerk gefunden – Beziehungen oder Schlüsselpersonen ergänzen.",
        }

    path_ids: list[str] = []
    cur: str | None = goal
    while cur is not None:
        path_ids.append(cur)
        cur = previous.get(cur)
    path_ids.reverse()

    path_nodes = []
    for nid in path_ids:
        node = dict(nodes_by_id.get(nid, {"id": nid, "label": nid, "kind": "unknown"}))
        node["kind_label"] = _node_kind_label(node)
        path_nodes.append(node)
    path_edges: list[dict[str, Any]] = []
    steps: list[dict[str, Any]] = []
    for a, b in zip(path_ids, path_ids[1:]):
        edge = edge_used.get(b) or edge_map.get((a, b)) or {}
        clean = {
            "source": a,
            "target": b,
            "label": edge.get("label", ""),
            "relation_type": edge.get("relation_type", ""),
            "kind": edge.get("kind", ""),
            "share_percent": edge.get("share_percent"),
        }
        path_edges.append(clean)
        steps.append(
            {
                "from": nodes_by_id.get(a, {}).get("label", a),
                "to": nodes_by_id.get(b, {}).get("label", b),
                "label": clean["label"],
                "kind": clean["kind"],
            }
        )
    warm_intro = next(
        (n.get("label", n["id"][2:]) for n in path_nodes if n.get("kind") == "person"),
        None,
    )
    return {
        "connected": True,
        "hops": len(path_edges),
        "nodes": path_nodes,
        "edges": path_edges,
        "steps": steps,
        "warm_intro": warm_intro,
        "message": (
            f"{len(path_edges)} Verbindungsschritt(e) über {warm_intro} – Warm-Intro möglich."
            if warm_intro
            else f"{len(path_edges)} Verbindungsschritt(e) im Netzwerk."
        ),
    }
