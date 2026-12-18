from src.services.report_network import report_network


def test_report_network_uses_display_names_and_caps_default_focus():
    stats = {
        "nodes": [{"id": "private-111", "label": "小青"}, {"id": "private-222", "label": "小青"},
                  {"id": "private-333", "label": "小白"}],
        "edges": [{"from": "private-111", "to": "private-222", "value": 9},
                  {"from": "private-111", "to": "private-333", "value": 4},
                  {"from": "private-222", "to": "private-333", "value": 2}],
        "original_nodes_count": 3, "original_edges_count": 3,
        "most_popular_user": {"qq": "private-111", "name": "小青", "centrality": .7},
        "degree_centrality": {"private-111": 1, "private-222": .8, "private-333": .4},
        "betweenness_centrality": {"private-111": .5},
        "communities": [["private-111", "private-222"], ["private-333"]],
    }

    result = report_network(stats)

    assert result["available"] is True
    assert result["people"][0]["name"] == "小青"
    assert result["people"][1]["name"] == "小青"
    assert result["links"] == [[0, 1, 9], [0, 2, 4], [1, 2, 2]]
    assert len(result["focus"]) <= 12
    assert {0, 1, 2}.issubset(result["focus"])
    assert result["center"] == "小青"
    assert all(not user_id.startswith("private-") for person in result["people"]
               for user_id in person.values() if isinstance(user_id, str))


def test_report_network_marks_missing_relationships_unavailable():
    result = report_network({"nodes": [], "edges": [], "original_nodes_count": 0,
                             "original_edges_count": 0})

    assert result["available"] is False
    assert result["people"] == []
    assert result["links"] == []
