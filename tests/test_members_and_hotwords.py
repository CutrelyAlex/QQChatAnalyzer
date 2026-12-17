"""覆盖重名、改名与热词示例的分页边界。"""
import json
from pathlib import Path

import pytest

from . import read_json


def test_json_member_name_history(client):
    users = read_json(client.get("/api/personal/list/demo.json"))["users"]
    member = next(u for u in users if u["id"] == "u_11111")
    assert member["name"] == "新名"
    assert member["names"] == ["初名", "新名"]
    stats = read_json(client.get("/api/personal/初名?file=demo.json"))["data"]
    assert stats["participant_id"] == member["id"]


def test_member_search_also_returns_cards_and_nickname(client):
    path = Path("texts/demo.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["messages"][0]["sender"].update(groupCard="旧名片", nickname="个人昵称")
    data["messages"][3]["sender"].update(groupCard="新名片")
    path.write_text(json.dumps(data), encoding="utf-8")
    users = read_json(client.get("/api/personal/list/demo.json"))["users"]
    member = next(u for u in users if u["id"] == "u_11111")
    assert member["names"] == ["初名", "新名"]
    assert member["aliases"] == ["旧名片", "新名片", "个人昵称"]


def test_same_name_keeps_members_separate(client):
    path = Path("texts/demo.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    for row in data["messages"]:
        if row["sender"]["uid"] == "u_22222":
            row["sender"]["name"] = "新名"
    path.write_text(json.dumps(data), encoding="utf-8")
    users = read_json(client.get("/api/personal/list/demo.json"))["users"]
    assert {u["id"]: u["names"] for u in users if u["name"] == "新名"} == {
        "u_11111": ["初名", "新名"], "u_22222": ["新名"],
    }
    assert client.get("/api/personal/新名?file=demo.json").status_code == 404
    stats = read_json(client.get("/api/personal/22222?file=demo.json"))["data"]
    assert stats["participant_id"] == "u_22222"


def test_txt_keeps_nickname_changes(client):
    with Path("texts/demo.txt").open("a", encoding="utf-8") as f:
        for i, name in enumerate(["旧友", "旧友", "甲"]):
            f.write(f"2025-01-08 10:12:0{i} {name}(11111)\n你好\n")
    users = read_json(client.get("/api/personal/list/demo.txt"))["users"]
    user = next(u for u in users if u["id"] == "11111")
    assert user["name"] == "甲"
    assert user["names"] == ["甲", "旧友", "甲"]
    stats = read_json(client.get("/api/personal/旧友?file=demo.txt"))["data"]
    assert stats["display_name"] == user["name"]


@pytest.mark.parametrize("offset,limit,expected,more", [
    (0, 1, ["松林甲一"], True),
    (1, 1, ["松林甲二"], False),
    (0, 2, ["松林甲一", "松林甲二"], False),
    (0, 4, ["松林甲一", "松林甲二"], False),
    (2, 1, [], False),
])
def test_example_pages(client, offset, limit, expected, more):
    page = read_json(client.get("/api/chat-examples", query_string={
        "file": "demo.json", "word": "松林", "limit": limit, "offset": offset,
    }))
    assert [example["content"] for example in page["examples"]] == expected
    assert page["next_offset"] == offset + len(expected)
    assert page["has_more"] is more


def test_example_lookahead_applies_member_filter(client):
    page = read_json(client.get("/api/chat-examples", query_string={
        "file": "demo.json", "word": "一", "limit": 1, "qq": "u_11111",
    }))
    assert [example["content"] for example in page["examples"]] == ["松林甲一"]
    assert page["has_more"] is False
