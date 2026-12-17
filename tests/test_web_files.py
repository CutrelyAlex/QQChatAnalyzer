"""文件库和预览只操作临时目录中的合成文件。"""
from io import BytesIO
from pathlib import Path

import pytest

from src.config import Config
from src.repositories.conversation_repository import cache_info
from . import read_json


def upload(client, name, data, **options):
    return client.post("/api/files/import", data={"file": (BytesIO(data), name)}, **options)


@pytest.mark.parametrize("ext", ["json", "txt"])
def test_upload_and_open(client, ext):
    name = f"测试 & 计划 #1.{ext}"
    source = Path(f"texts/demo.{ext}").read_bytes()
    assert upload(client, name, source).status_code == 201
    assert cache_info()["files"] == 1
    assert name in {entry["name"] for entry in read_json(client.get("/api/files"))["files"]}
    assert read_json(client.post("/api/load", json={"filename": name}))["message_count"] > 0
    assert upload(client, name, b"duplicate").status_code == 409
    assert Path("texts", name).read_bytes() == source


@pytest.mark.parametrize("name", ["a.html", "a.json", "a.txt", "../x.txt", "CON.txt", "a:x.json"])
def test_no_partial_import(client, name):
    assert upload(client, name, b"invalid chat").status_code == 400
    assert sorted(p.name for p in Path("texts").iterdir()) == ["demo.json", "demo.txt"]


def test_upload_limit_and_origin(client, monkeypatch):
    monkeypatch.setattr(Config, "MAX_FILE_SIZE_MB", 1)
    assert upload(client, "a.txt", b"a" * (1024**2 + 1)).status_code == 413
    assert upload(client, "a.txt", b"abc", headers={"Origin": "https://other.invalid"}).status_code == 403
    assert not Path("texts/a.txt").exists()


def test_combined_preview(client):
    url = "/api/preview/demo.txt"
    query = dict(member="11111", date="2025-01-08", keyword="图片")
    assert read_json(client.get(url, query_string=query))["total"] == 1
    for field, value in [("keyword", "明天"), ("date", "2025-01-09"), ("member", "22222")]:
        assert read_json(client.get(url, query_string={**query, field: value}))["total"] == 0
    assert read_json(client.get("/api/group?file=demo.txt"))["data"]["daily_trend"] == {"2025-01-08": 2}
