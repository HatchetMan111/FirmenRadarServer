from __future__ import annotations

from firmenradar import network


def _companies():
    return [
        {"id": 1, "name": "Alpha GmbH", "seat": "Hamburg", "state": "Hamburg", "status": "aktuell", "legal_form": "GmbH"},
        {"id": 2, "name": "Beta AG", "seat": "Berlin", "state": "Berlin", "status": "aktuell", "legal_form": "AG"},
        {"id": 3, "name": "Gamma KG", "seat": "Hamburg", "state": "Hamburg", "status": "aktuell", "legal_form": "KG"},
        {"id": 4, "name": "Delta GmbH", "seat": "München", "state": "Bayern", "status": "aktuell", "legal_form": "GmbH"},
        {"id": 5, "name": "Allein GmbH", "seat": "Köln", "state": "Nordrhein-Westfalen", "status": "aktuell", "legal_form": "GmbH"},
    ]


def _relations():
    return [
        {"id": 1, "company_id": 1, "related_company_id": 2, "related_name": "", "relation_type": "subsidiary", "share_percent": 100},
        {"id": 2, "company_id": 1, "related_company_id": None, "related_name": "Extern GmbH", "relation_type": "supplier"},
        {"id": 3, "company_id": 4, "related_company_id": 2, "related_name": "", "relation_type": "partner"},
    ]


def _people():
    return [
        {"id": 1, "company_id": 1, "name": "Erika Muster", "role": "Geschäftsführung"},
        {"id": 2, "company_id": 3, "name": "Erika Muster", "role": "Aufsichtsrat"},
        {"id": 3, "company_id": 4, "name": "Max Beispiel", "role": "Geschäftsführung"},
    ]


def test_build_graph_global_nodes_edges():
    graph = network.build_graph(_companies(), _relations(), _people())
    ids = {n["id"] for n in graph["nodes"]}
    assert {"c:1", "c:2", "c:3", "c:4", "c:5", "e:extern gmbh", "p:erika muster", "p:max beispiel"} <= ids
    kinds = {n["id"]: n["kind"] for n in graph["nodes"]}
    assert kinds["c:1"] == "company"
    assert kinds["e:extern gmbh"] == "external"
    assert kinds["p:erika muster"] == "person"
    labels = {(e["source"], e["target"]): e["label"] for e in graph["edges"]}
    assert labels[("c:1", "c:2")] == "Beteiligung"
    assert labels[("c:1", "e:extern gmbh")] == "Lieferant"
    assert labels[("c:1", "p:erika muster")] == "Geschäftsführung"


def test_build_graph_focus_depth_and_valid_edges():
    graph = network.build_graph(_companies(), _relations(), _people(), focus_company_id=1, depth=1)
    node_ids = {n["id"] for n in graph["nodes"]}
    assert "c:1" in node_ids
    assert "c:2" in node_ids  # direkte Beteiligung
    assert "e:extern gmbh" in node_ids
    assert "p:erika muster" in node_ids
    assert "c:4" not in node_ids
    assert all(e["source"] in node_ids and e["target"] in node_ids for e in graph["edges"])
    focus = next(n for n in graph["nodes"] if n["id"] == "c:1")
    assert focus["symbolSize"] == 66


def test_build_graph_focus_depth_two_adds_neighbors_of_neighbors():
    graph = network.build_graph(_companies(), _relations(), _people(), focus_company_id=1, depth=2)
    ids = {n["id"] for n in graph["nodes"]}
    assert "c:4" in ids
    assert "c:3" in ids  # über Person Erika Muster
    assert all(e["source"] in ids and e["target"] in ids for e in graph["edges"])


def test_build_graph_focus_unknown_company_empty():
    graph = network.build_graph(_companies(), _relations(), _people(), focus_company_id=999)
    assert graph["nodes"] == []
    assert graph["edges"] == []


def test_shortest_path_company_chain():
    graph = network.build_graph(_companies(), _relations(), _people())
    path = network.shortest_path(graph, 1, 4)
    assert path["connected"] is True
    assert path["hops"] == 2
    assert [n["id"] for n in path["nodes"]] == ["c:1", "c:2", "c:4"]
    assert path["steps"][0]["label"] == "Beteiligung"


def test_shortest_path_via_shared_person_warm_intro():
    graph = network.build_graph(_companies(), [], _people())
    path = network.shortest_path(graph, 1, 3)
    assert path["connected"] is True
    assert path["hops"] == 2
    assert path["warm_intro"] == "Erika Muster"
    assert "Warm-Intro" in path["message"]
    assert path["nodes"][1]["kind"] == "person"


def test_shortest_path_same_and_unconnected():
    graph = network.build_graph(_companies(), _relations(), _people())
    same = network.shortest_path(graph, 1, 1)
    assert same["connected"] is True and same["hops"] == 0
    disconnected = network.shortest_path(graph, 1, 5)
    assert disconnected["connected"] is False
    assert disconnected["nodes"] == []
    missing = network.shortest_path(graph, 1, 999)
    assert missing["connected"] is False
