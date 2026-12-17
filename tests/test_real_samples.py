"""有本机 JSON 样本时运行全栈回归，不复制或读取原文进入断言。"""

from pathlib import Path
from urllib.parse import quote

import pytest

from src.importers import read_chat


def test_all_local_json_samples_through_analysis_routes():
    files = sorted(Path("texts").glob("*.json"), key=lambda path: path.name)
    if len(files) < 3:
        pytest.skip("本机没有三个 JSON 回归样本")

    from app import app

    client = app.test_client()
    for path in files[:3]:
        chat = read_chat(path)
        assert chat.message_count_raw > 0
        assert chat.participants
        assert all(message.timestamp_ms > 0 for message in chat.messages)
        assert any(message.text for message in chat.messages)
        assert all(message.message_type != "KMSGTYPEUNKNOWN" for message in chat.messages)

        loaded = client.post("/api/load", json={"filename": path.name})
        assert loaded.status_code == 200
        assert loaded.get_json()["message_count"] == chat.message_count_raw

        group = client.get("/api/group", query_string={"file": path.name})
        assert group.status_code == 200
        group_data = group.get_json()["data"]
        assert group_data["total_messages"] == chat.message_count_raw
        assert group_data["total_members"] == len(chat.participants)
        assert group_data["element_totals"]

        trends = client.get("/api/topics/trends", query_string={"file": path.name})
        assert trends.status_code == 200
        points = trends.get_json()["data"]["points"]
        assert points and 0 < sum(p["total"] for p in points) <= chat.message_count_raw
        assert all(0 <= p["count"] <= p["total"] for p in points)
        relays = client.get("/api/topics/relays", query_string={"file": path.name})
        assert relays.status_code == 200
        data = relays.get_json()["data"]
        assert len(data["items"]) == min(6, data["total"])
        for discussion in data["items"]:
            assert 3 <= len(discussion["turns"]) <= 30
            assert discussion["people"] >= 2 and discussion["words"]

        personal = client.get(
            f"/api/personal/{quote(chat.participants[0].participant_id, safe='')}",
            query_string={"file": path.name},
        )
        assert personal.status_code == 200
        assert personal.get_json()["data"]["total_messages"] > 0

        preview = client.get(f"/api/preview/{quote(path.name, safe='')}?page_size=1")
        assert preview.status_code == 200
        assert preview.get_json()["total"] == chat.message_count_raw
        assert len(preview.get_json()["records"]) == 1

        network = client.get("/api/network", query_string={"file": path.name})
        assert network.status_code == 200
        graph = network.get_json()["data"]
        assert graph["total_nodes"] and graph["total_edges"]

    diff = client.get("/api/compare", query_string={
        "left": files[0].name, "right": files[1].name, "include_network": 0,
    })
    assert diff.status_code == 200
    assert "diff" in diff.get_json()
