"""测试只读写临时目录中的合成聊天记录和分析结果。"""
import json

import pytest


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    from app import app
    from src.config import Config
    from src.repositories import conversation_repository

    monkeypatch.setattr(Config, "OPENAI_API_KEY", "")
    monkeypatch.setitem(app.config, "TESTING", True)
    # 每个测试独立验证缓存命中和失效。
    conversation_repository.clear_cache()
    d = tmp_path / "texts"
    d.mkdir(exist_ok=True)
    rows = []
    for i, (uid, name, content) in enumerate([
        (11111, "初名", "松林甲一"),
        (22222, "小乙", "海棠乙一"),
        (33333, "小丙", "竹园丙一"),
        (11111, "新名", "松林甲二"),
        (22222, "小乙", "海棠乙二"),
        (33333, "小丙", "竹园丙二"),
    ], 1):
        rows.append({
            "timestamp": (1700000000 + i) * 1000, "seq": str(i), "id": str(i),
            "type": "system" if i == 6 else "text",
            "sender": {"uid": f"u_{uid}", "uin": str(uid), "name": name},
            "content": {"text": content, "elements": [
                {"type": "system" if i == 6 else "text", "data": {"text": content}},
            ]},
            "recalled": i == 5, "system": i == 6,
        })
    (d / "demo.json").write_text(json.dumps({
        "chatInfo": {"type": "group", "name": "合成群聊"}, "messages": rows,
    }), encoding="utf-8")
    (d / "demo.txt").write_text(
        "2025-01-08 10:10:10 甲(11111)\n你好[图片]\n"
        "2025-01-08 10:11:11 乙(22222)\n明天见\n", encoding="utf-8")
    return app.test_client()
