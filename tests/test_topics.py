"""只使用合成数据验证跨期比较、话题延续和索引失效。"""

from pathlib import Path

import pytest

from . import read_json


def write_chat(rows):
    Path("texts/topics.txt").write_text(
        "".join(f"{date} {name}({11111 + ord(name)})\n{text}\n" for date, name, text in rows),
        encoding="utf-8",
    )


def load(client, view="trends", **options):
    return read_json(client.get("/api/topics/" + view, query_string={"file": "topics.txt", **options}))["data"]


def test_calendar_rates_and_examples(client):
    rows = [
        (f"2024-12-29 12:00:0{i}", "甲", "咖啡 咖啡" if i < 3 else "露营")
        for i in range(4)
    ] + [
        (f"2025-01-01 12:00:0{i}", "乙", "露营" if i < 6 else "咖啡")
        for i in range(8)
    ]
    write_chat(rows[::-1])
    data = load(client, word="露营")
    assert data["points"] == [
        {"start": "2024-12-23", "total": 4, "count": 1, "rate": 250},
        {"start": "2024-12-30", "total": 8, "count": 6, "rate": 750},
    ]
    assert data["rising"] == [{"word": "露营", "before": 1, "after": 6, "delta": 500}]
    assert data["falling"] == [{"word": "咖啡", "before": 3, "after": 2, "delta": -500}]
    assert len(data["examples"]) == 5 and data["examples"][0]["sender"] == "乙"
    previous = load(client, word="咖啡", period="month", selected="2024-12-01")
    assert previous["target"] == 0 and not previous["rising"] and not previous["falling"]
    assert previous["examples"][0]["content"] == "咖啡 咖啡"
    assert len(load(client, period="day")["points"]) == 2


def test_constant_rate_and_custom_phrase(client):
    write_chat([("2025-03-01 01:00:00", "甲", "Coffee 露营")] * 3 +
               [("2025-03-02 01:00:00", "乙", "coffee 露营")] * 6)
    data = load(client, period="day", word="COFFEE")
    assert not data["literal"] and not data["rising"] and not data["falling"]
    assert [p["count"] for p in data["points"]] == [3, 6]
    phrase = load(client, word="Coffee 露营")
    assert phrase["literal"] and phrase["points"][0]["count"] == 9
    assert load(client, word="不在群里")["points"][0]["count"] == 0


def test_excludes_notifications_and_recalls(client):
    data = read_json(client.get("/api/topics/trends?file=demo.json&word=海棠"))["data"]
    assert sum(p["total"] for p in data["points"]) == 4
    assert sum(p["count"] for p in data["points"]) == 1
    assert [e["content"] for e in data["examples"]] == ["海棠乙一"]


def test_relay_bridges_without_replies_and_interleaved_conversation(client):
    write_chat([
        ("2025-01-01 09:05:00", "丙", "帐篷 防水"),
        ("2025-01-01 09:00:00", "甲", "周末 露营"),
        ("2025-01-01 09:01:00", "丁", "咖啡 牛奶"),
        ("2025-01-01 09:02:00", "乙", "露营 帐篷"),
        ("2025-01-01 09:19:00", "丁", "防水 背包"),
    ])
    data = load(client, "relays", word="露营")
    assert data["total"] == 1
    row = data["items"][0]
    assert row["people"] == 3 and row["duration"] == 300
    assert [t["sender"] for t in row["turns"]] == ["甲", "乙", "丙"]
    assert [t["bridge"] for t in row["turns"]] == ["", "露营", "帐篷"]
    assert load(client, "relays", minutes=30)["items"][0]["people"] == 4
    assert load(client, "relays", selected="2024-12-30")["total"] == 1
    assert load(client, "relays", period="day", selected="2025-01-01")["total"] == 1
    assert load(client, "relays", period="day", selected="2025-01-02")["total"] == 0
    assert load(client, "relays", word="咖啡")["total"] == 0


@pytest.mark.parametrize("names,phrases", [
    ("甲甲甲", ["露营 帐篷", "露营 公园", "露营 背包"]),
    ("甲乙丙", ["露营"] * 3),
    ("甲乙丙", ["露营 帐篷", "咖啡 公园", "防水 背包"]),
    ("甲乙丙", ["[图片]"] * 3),
])
def test_no_spurious_relay(client, names, phrases):
    write_chat([(f"2025-01-01 09:00:0{i}", name, phrases[i]) for i, name in enumerate(names)])
    assert not load(client, "relays")["items"]


def test_common_words_do_not_invent_discussion(client):
    write_chat([
        (f"2025-01-01 09:00:{i:02}", "甲乙丙"[i % 3], f"露营活动第{i}次")
        for i in range(30)
    ])
    assert not load(client, "relays")["items"]


def test_index_reuse_and_file_replacement(client, monkeypatch):
    from src.services import topics
    calls = []
    build = topics.build_index

    def track(chat):
        calls.append(1)
        return build(chat)

    monkeypatch.setattr(topics, "build_index", track)
    write_chat([("2025-01-01 09:00:00", "甲", "露营")])
    assert load(client, word="露营")["points"][0]["count"] == 1
    assert load(client, "relays")["total"] == 0
    assert len(calls) == 1
    write_chat([("2025-01-01 09:00:00", "甲", "咖啡和牛奶")])
    assert load(client, word="露营")["points"][0]["count"] == 0
    assert len(calls) == 2


@pytest.mark.parametrize("path", [
    "trends?period=year", "trends?selected=2001-01-01", "trends?word=" + "a" * 65,
    "relays?minutes=0", "relays?sort=bad", "relays?page=0", "relays?page=no", "relays?selected=not-a-date",
])
def test_bad_options(client, path):
    assert client.get("/api/topics/" + path + "&file=demo.json").status_code == 400
