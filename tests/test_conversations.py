"""确认各入口复用同一份导入结果，筛选只影响当前请求。"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest

from src.importers import read_chat
from src.services.conversations import MessageFilter
from src.config import Config
from src.repositories import conversation_repository as repo

from . import read_json


def test_txt_preview(client):
    page = read_json(client.get("/api/preview/demo.txt?page=1&page_size=1"))
    assert (page["total"], page["total_pages"]) == (2, 2)
    assert page["records"][0]["content"] == "你好[图片]"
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

    result = read_chat(path)
    assert result.title == "合成群聊"
    assert result.source_stats["chatInfo"]["name"] == "合成群聊"
    assert result.source_stats["trusted_statistics"]["messageTypes"] == {"image": 3}
    assert len(result.messages) == 6


@pytest.mark.parametrize("content,expected_error", [
    ("[]", "JSON 根节点不是对象"),
    ("{}", "缺少 messages 列表"),
    ('{"messages": {}}', "缺少 messages 列表"),
])
def test_json_streaming_keeps_root_validation(client, content, expected_error):
    path = Path("texts/invalid.json")
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=expected_error):
        read_chat(path)


def test_txt_streaming_preserves_each_messages_sender_name(client):
    path = Path("texts/name-history.txt")
    path.write_text(
        "2025-01-08 10:10:10 旧名(11111)\n第一条\n"
        "2025-01-08 10:11:10 新名(11111)\n第二条\n",
        encoding="utf-8",
    )

    conversation = read_chat(path)
    assert [message.sender_name for message in conversation.messages] == ["旧名", "新名"]
    assert conversation.participants[0].display_name == "新名"
    assert conversation.participants[0].display_name_history == ["旧名", "新名"]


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
    with patch.object(repo, "read_chat", wraps=repo.read_chat) as imports:
        read_json(client.get("/api/preview/demo.json"))
        read_json(client.get("/api/group?file=demo.json"))
        read_json(client.get("/api/network?file=demo.json&limit_compute=1"))
        read_json(client.get("/api/group?file=demo.json&include_system=0&include_recalled=0"))
        read_json(client.get("/api/preview/demo.json"))
    assert imports.call_count == 1


def test_filtered_conversation_and_rows_agree(client):
    conv = repo.get_conversation("demo.json")
    rows = list(MessageFilter(False, False).select(conv))
    assert conv.message_count_raw == 6
    assert [m.message_id for m in rows] == ["1", "2", "3", "4"]
    assert rows[0] is conv.messages[0]
    result = read_json(client.get(
        "/api/compare?left=demo.json&right=demo.txt&include_system=0&include_recalled=0"
    ))
    assert result["left"]["conversation"]["messageCountRaw"] == 6
    assert result["left"]["group"]["total_messages"] == 4
    assert result["diff"]["fields"]["total_messages"]["delta"] == -2


def test_group_analysis_uses_imported_timestamps_without_reparsing(client, monkeypatch):
    from src.services.analysis import group, personal
    monkeypatch.setattr(Config, "JSON_TIMESTAMP_MODE", "wysiwyg")
    chat = repo.get_conversation("demo.json")
    assert chat.messages[0].time == "2023-11-14 22:13:21"
    stats = group(chat)
    assert stats["weekday_totals"][1]["count"] == 6
    assert stats["hourly_top_users"][22]["count"] == 2
    assert stats["top_element_senders"]["1"]["kind"] == "text"
    assert personal(chat, "11111")["time_distribution_12"][11] == 2


def test_txt_filter_without_message_ids(client):
    Path("texts/withdrawn.txt").write_text(
        "2025-01-08 10:10:10 甲(11111)\n撤回了一条消息\n", encoding="utf-8",
    )
    conv = repo.get_conversation("withdrawn.txt")
    assert conv.message_count_raw == 1
    assert list(MessageFilter(include_recalled=False).select(conv)) == []


def test_file_change_with_same_mtime_invalidates_cache(client):
    p = Path("texts/demo.txt")
    stat = p.stat()
    assert read_json(client.get("/api/preview/demo.txt"))["total"] == 2
    with p.open("a", encoding="utf-8") as f:
        f.write("2025-01-08 10:15:00 甲(11111)\n再见\n")
    os.utime(p, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert read_json(client.get("/api/preview/demo.txt"))["total"] == 3


def test_json_time_mode_invalidates_cache(client, monkeypatch):
    with patch.object(repo, "read_chat", wraps=repo.read_chat) as imports:
        for mode in ("wysiwyg", "utc_to_local"):
            monkeypatch.setattr(Config, "JSON_TIMESTAMP_MODE", mode)
            repo.get_conversation("demo.json")
            repo.get_conversation("demo.txt")
    assert imports.call_count == 3


def test_concurrent_access_shares_one_import(client):
    with patch.object(repo, "read_chat", wraps=repo.read_chat) as imports:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(repo.get_conversation, ["demo.json", "./demo.json"] * 4))
    assert imports.call_count == 1
    assert all(chat is results[0] and len(chat.messages) == 6 for chat in results)


def test_least_recently_used_file_is_evicted(client, monkeypatch):
    monkeypatch.setattr(repo, "_CACHE_BUDGET", 8704)
    Path("texts/other.txt").write_text("", encoding="utf-8")
    with patch.object(repo, "read_chat", wraps=repo.read_chat) as imports:
        for path in ("demo.json", "demo.txt", "demo.json", "other.txt", "demo.json"):
            repo.get_conversation(path)
        assert imports.call_count == 3
        repo.get_conversation("demo.txt")
        assert imports.call_count == 4


def test_load_rejects_invalid_rows_and_limits_every_entry(client, monkeypatch):
    Path("texts/bad.json").write_text('{"messages":[{}]}', encoding="utf-8")
    assert client.post("/api/load", json={"filename": "bad.json"}).status_code == 400
    assert client.get("/api/group?file=../demo.txt").status_code == 400
    assert client.get("/api/preview/absent.json").status_code == 404
    assert client.get("/api/preview/demo.json?page_size=0").status_code == 400
    assert client.get("/api/preview/demo.json").status_code == 200
    monkeypatch.setattr(Config, "MAX_FILE_SIZE_MB", 0)
    assert client.get("/api/group?file=demo.json").status_code == 413
    assert client.post("/api/load", json={"filename": "demo.json"}).status_code == 413


def test_preview_filtered_pages_and_metadata(client):
    loaded = read_json(client.post("/api/load", json={"filename": "demo.json"}))
    assert (loaded["message_count"], loaded["member_count"], loaded["warnings"]) == (6, 3, [])
    filtered = read_json(client.get("/api/preview/demo.json?filter_type=qq&filter_value=u_11111&page_size=1&page=2"))
    assert filtered["total"] == 2 and filtered["records"][0]["content"] == "松林甲二"
    assert read_json(client.get("/api/preview/demo.json?include_system=0&include_recalled=0"))["total"] == 4
    assert read_json(client.get("/api/preview/demo.json"))["total"] == 6
