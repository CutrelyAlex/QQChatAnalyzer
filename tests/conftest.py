"""测试只读写临时目录中的合成聊天记录和分析结果。"""
import json

import pytest


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    from app import app
    from src.config import Config
    from src.web.services import conversation_loader
    from src.web.routes import hotwords

    monkeypatch.setattr(Config, "OPENAI_API_KEY", "")
    monkeypatch.setitem(app.config, "TESTING", True)
    # 旧缓存的键只有文件名和选项，隔离各测试的相同文件名。
    monkeypatch.setattr(conversation_loader, "_CONV_CACHE", {}, raising=False)
    monkeypatch.setattr(hotwords, "_CHAT_EXAMPLES_CACHE", {}, raising=False)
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
            "timestamp": 1700000000 + i,
            "messageId": str(i),
            "sender": {"uid": f"u_{uid}", "uin": str(uid), "name": name},
            "content": {"text": content},
            "rawMessage": {
                "sendMemberName": name,
                "elements": [{"elementType": 1, "textElement": {"atType": 0, "content": content}}],
            },
            "isRecalled": i == 5, "isSystemMessage": i == 6,
        })
    (d / "demo.json").write_text(json.dumps({
        "chatInfo": {"type": "group", "name": "合成群聊"}, "messages": rows,
    }), encoding="utf-8")
    (d / "demo.txt").write_text(
        "2025-01-08 10:10:10 甲(11111)\n你好[图片]\n"
        "2025-01-08 10:11:11 乙(22222)\n明天见\n", encoding="utf-8")
    return app.test_client()
