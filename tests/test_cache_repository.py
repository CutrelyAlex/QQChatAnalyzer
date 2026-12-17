"""分析缓存只读取受版本约束的 JSON 数据。"""

import json
from pathlib import Path

import pytest

from src.repositories.analysis_cache import CACHE_VERSION, delete_cache, list_caches, load_cache, save_cache


def test_versioned_cache_round_trip_and_delete(tmp_path, monkeypatch):
    import src.repositories.analysis_cache as cache

    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "analysis")
    cache_id, content = save_cache({
        "type": "group", "filename": "demo.json",
        "data": {"group_stats": {"total_messages": 4}, "chat_sample": "本地内容"},
    })
    assert len(cache_id) == 24
    assert content["schema_version"] == CACHE_VERSION
    assert load_cache(cache_id)["data"]["chat_sample"] == "本地内容"
    assert list_caches()[0]["id"] == cache_id
    assert delete_cache(cache_id)
    assert load_cache(cache_id) is None


def test_cache_ignores_pickle_and_rejects_unknown_versions(tmp_path, monkeypatch):
    import src.repositories.analysis_cache as cache

    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path)
    (tmp_path / "old.pkl").write_bytes(b"not loaded")
    (tmp_path / ("a" * 24 + ".json")).write_text(json.dumps({"schema_version": 99}), encoding="utf-8")
    assert list_caches() == []
    with pytest.raises(ValueError, match="标识无效"):
        load_cache("../bad")


@pytest.mark.parametrize("payload", [
    {"type": "legacy", "filename": "demo.json", "data": {}},
    {"type": "group", "filename": "../demo.json", "data": {}},
    {"type": "group", "filename": "demo.json", "data": []},
])
def test_cache_rejects_invalid_payload(tmp_path, monkeypatch, payload):
    import src.repositories.analysis_cache as cache

    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path)
    with pytest.raises(ValueError):
        save_cache(payload)


def test_cache_rejects_invalid_json_and_schema(tmp_path, monkeypatch):
    import src.repositories.analysis_cache as cache

    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path)
    (tmp_path / ("a" * 24 + ".json")).write_text("{", encoding="utf-8")
    assert load_cache("a" * 24) is None

    (tmp_path / ("b" * 24 + ".json")).write_text(json.dumps({
        "schema_version": CACHE_VERSION, "type": "group", "filename": "../demo.json", "data": {},
    }), encoding="utf-8")
    assert load_cache("b" * 24) is None
