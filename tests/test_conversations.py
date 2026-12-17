"""确认各入口复用同一份导入结果，筛选只影响当前请求。"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest

from src.chat_import import load_chat_file
from src.config import Config
from src.web.services import conversation_loader as loader

from . import read_json


def test_txt_preview(client):
    page = read_json(client.get("/api/preview/demo.txt?page=1&page_size=1"))
    assert (page["total"], page["total_pages"]) == (2, 2)
    assert page["records"][0]["content"] == "你好"
    assert page["records"][0]["qq"] == "11111"


def test_preview_and_compare(client):
    preview = read_json(client.get("/api/preview/demo.json"))
    result = read_json(client.get("/api/compare?left=demo.json&right=demo.txt&include_network=0"))
    assert preview["total"] == result["left"]["group"]["total_messages"] == 6
    assert result["diff"]["fields"]["total_messages"]["delta"] == -4


def test_json_import_reads_messages_before_metadata(client):
    source = json.loads(Path("texts/demo.json").read_text(encoding="utf-8"))
    reordered = {
        "messages": source["messages"],
        "statistics": {"totalMessages": 6, "messageTypes": {"image": 3}},
        "chatInfo": source["chatInfo"],
    }
    path = Path("texts/metadata-after-messages.json")
    path.write_text(json.dumps(reordered), encoding="utf-8")

    result = load_chat_file(str(path))
    assert result.conversation.title == "合成群聊"
    assert result.conversation.source_stats["chatInfo"]["name"] == "合成群聊"
    assert result.conversation.source_stats["trusted_statistics"]["messageTypes"] == {"image": 3}
    assert len(result.conversation.messages) == 6


@pytest.mark.parametrize("content,expected_error", [
    ("[]", "JSON 根节点不是对象"),
    ("{}", "缺少 messages 列表"),
    ('{"messages": {}}', "缺少 messages 列表"),
])
def test_json_streaming_keeps_root_validation(client, content, expected_error):
    path = Path("texts/invalid.json")
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=expected_error):
        load_chat_file(str(path))


def test_txt_streaming_preserves_each_messages_sender_name(client):
    path = Path("texts/name-history.txt")
    path.write_text(
        "2025-01-08 10:10:10 旧名(11111)\n第一条\n"
        "2025-01-08 10:11:10 新名(11111)\n第二条\n",
        encoding="utf-8",
    )

    conversation = load_chat_file(str(path)).conversation
    assert [message.sender_name for message in conversation.messages] == ["旧名", "新名"]
    assert conversation.participants[0].display_name == "新名"
    assert conversation.participants[0].display_name_history == ("旧名", "新名")


@pytest.mark.parametrize("system,recall,expected", [
    (1, 1, (6, 1, 1)), (0, 1, (5, 0, 1)), (1, 0, (5, 1, 0)), (0, 0, (4, 0, 0)),
])
def test_group_filters(client, system, recall, expected):
    stats = read_json(client.get("/api/group", query_string={
        "file": "demo.json", "include_system": system, "include_recalled": recall,
    }))["data"]
    assert (stats["total_messages"], stats["system_messages"], stats["recalled_messages"]) == expected
    assert read_json(client.get("/api/preview/demo.json"))["total"] == 6


def test_default_options_share_import(client):
    with patch.object(loader, "load_chat_file", wraps=loader.load_chat_file) as imports:
        read_json(client.get("/api/preview/demo.json"))
        read_json(client.get("/api/group?file=demo.json"))
        read_json(client.get("/api/network?file=demo.json&limit_compute=1"))
        read_json(client.get("/api/group?file=demo.json&include_system=0&include_recalled=0"))
        read_json(client.get("/api/preview/demo.json"))
    assert imports.call_count == 1


def test_filtered_conversation_and_rows_agree(client):
    options = {"includeSystem": False, "includeRecalled": False}
    direct = load_chat_file("texts/demo.json", options=options).conversation
    conv, rows, _ = loader.load_conversation_and_messages("demo.json", options=options)
    assert conv == direct
    assert conv.message_count_raw == 6
    assert conv.time_range == {"startTsMs": 1700000001000, "endTsMs": 1700000004000}
    assert [m.message_id for m in conv.messages] == [row["message_id"] for row in rows] == ["1", "2", "3", "4"]
    result = read_json(client.get(
        "/api/compare?left=demo.json&right=demo.txt&include_system=0&include_recalled=0"
    ))
    assert result["left"]["conversation"]["messageCountRaw"] == 6
    assert result["left"]["group"]["total_messages"] == 4
    assert result["diff"]["fields"]["total_messages"]["delta"] == -2


def test_group_analysis_uses_imported_timestamps_without_reparsing(client, monkeypatch):
    from src.group_analyzer import GroupAnalyzer
    import src.group_analyzer as group_module

    # The JSON display mode uses UTC clock fields. On a non-UTC host, reparsing
    # the formatted value as local time would shift the weekday or hour.
    monkeypatch.setattr(Config, "JSON_TIMESTAMP_MODE", "wysiwyg")
    source = load_chat_file("texts/demo.json")
    messages = loader._adapt_messages(source.conversation, use_utc_time=True)
    assert messages[0]["_parsed_time"].strftime("%Y-%m-%d %H:%M:%S") == messages[0]["time"]

    analyzer = GroupAnalyzer()
    analyzer.load_messages(messages)

    def fail_timestamp_parse(_value):
        pytest.fail("已导入的时间戳又被解析为字符串")

    monkeypatch.setattr(group_module, "parse_timestamp", fail_timestamp_parse)
    stats = analyzer.analyze()
    assert stats.weekday_totals[1]["count"] == 6
    assert stats.hourly_top_users[22]["count"] == 2


def test_txt_filter_without_message_ids(client):
    Path("texts/withdrawn.txt").write_text(
        "2025-01-08 10:10:10 甲(11111)\n撤回了一条消息\n", encoding="utf-8",
    )
    conv, rows, _ = loader.load_conversation_and_messages(
        "withdrawn.txt", options={"includeRecalled": False}
    )
    assert conv.message_count_raw == 1
    assert conv.messages == rows == []
    assert conv.time_range is None
    assert read_json(client.get("/api/preview/withdrawn.txt"))["total"] == 1


def test_file_change_with_same_mtime_invalidates_cache(client):
    p = Path("texts/demo.txt")
    stat = p.stat()
    assert read_json(client.get("/api/preview/demo.txt"))["total"] == 2
    with p.open("a", encoding="utf-8") as f:
        f.write("2025-01-08 10:15:00 甲(11111)\n再见\n")
    os.utime(p, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert read_json(client.get("/api/preview/demo.txt"))["total"] == 3


def test_json_time_mode_invalidates_cache(client, monkeypatch):
    with patch.object(loader, "load_chat_file", wraps=loader.load_chat_file) as imports:
        for mode in ("wysiwyg", "utc_to_local"):
            monkeypatch.setattr(Config, "JSON_TIMESTAMP_MODE", mode)
            loader.load_conversation_and_messages("demo.json")
            loader.load_conversation_and_messages("demo.txt")
    assert imports.call_count == 3


def test_concurrent_access_shares_one_import(client):
    with patch.object(loader, "load_chat_file", wraps=loader.load_chat_file) as imports:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(loader.load_conversation_and_messages, ["demo.json", "./demo.json"] * 4))
    assert imports.call_count == 1
    assert all(len(rows) == 6 for _, rows, _ in results)


def test_least_recently_used_file_is_evicted(client, monkeypatch):
    monkeypatch.setattr(loader, "_CACHE_LIMIT", 2)
    Path("texts/other.txt").write_text("", encoding="utf-8")
    with patch.object(loader, "load_chat_file", wraps=loader.load_chat_file) as imports:
        for path in ("demo.json", "demo.txt", "demo.json", "other.txt", "demo.json"):
            loader.load_conversation_and_messages(path)
        assert imports.call_count == 3
        loader.load_conversation_and_messages("demo.txt")
        assert imports.call_count == 4
