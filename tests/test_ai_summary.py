"""在模型调用前检查个人总结的实际采样范围。"""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from . import read_json


def test_ai_api_verification_uses_minimal_prompt_and_summary_configuration(client, monkeypatch):
    from src.config import Config
    from src.ai_summarizer import AISummarizer

    monkeypatch.setattr(Config, "OPENAI_API_KEY", "offline-test-only")
    monkeypatch.setattr(Config, "OPENAI_API_BASE", "https://offline.invalid")
    monkeypatch.setattr(Config, "OPENAI_MODEL", "deepseek-flash")
    monkeypatch.setattr(Config, "OPENAI_REQUEST_TIMEOUT", 420)
    monkeypatch.setattr(Config, "OPENAI_REASONING_EFFORT", "high")
    monkeypatch.setattr(Config, "DEFAULT_CONTEXT_BUDGET", 512_000)
    monkeypatch.setattr(Config, "DEFAULT_OUTPUT_TOKENS", 65_536)

    fake = Mock()
    fake.chat.completions.create.return_value = iter([
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=" OK \n"))])
    ])
    initialized = {}

    def create_client(self, api_key=None, base_url=None):
        initialized.update(
            model=self.model,
            max_tokens=self.max_tokens,
            context_budget=self.context_budget,
            timeout=self.timeout,
            reasoning_effort=self.reasoning_effort,
            api_key=api_key,
            base_url=base_url,
        )
        return fake

    monkeypatch.setattr(AISummarizer, "_create_custom_client", create_client)
    response = client.post("/api/ai/verify", json={
        "max_tokens": 2_048, "context_budget": 100_000,
    })

    assert response.status_code == 200
    assert response.get_json()["ok"] is True
    assert response.get_json()["reply"] == "OK"
    assert initialized == {
        "model": "deepseek-flash",
        "max_tokens": 2_048,
        "context_budget": 100_000,
        "timeout": 420,
        "reasoning_effort": "high",
        "api_key": "offline-test-only",
        "base_url": "https://offline.invalid",
    }
    options = fake.chat.completions.create.call_args.kwargs
    assert options["messages"] == [
        {"role": "system", "content": "只回复OK"},
        {"role": "user", "content": "只回复OK"},
    ]
    assert options["max_tokens"] == 2_048
    assert options["reasoning_effort"] == "high"
    assert options["stream"] is True


def test_ai_api_verification_rejects_context_budget_over_model_window(client, monkeypatch):
    from src.config import Config

    monkeypatch.setattr(Config, "OPENAI_MODEL_CONTEXT_WINDOW", 1_000)
    response = client.post("/api/ai/verify", json={
        "max_tokens": 800, "context_budget": 300,
    })

    assert response.status_code == 400
    assert "超过模型上下文窗口" in response.get_json()["error"]


def test_ai_api_verification_requires_configured_key(client):
    response = client.post("/api/ai/verify", json={})

    assert response.status_code == 503
    assert response.get_json()["connected"] is not True


def test_ai_defaults_forward_reasoning_effort_without_sampling_parameters(client, monkeypatch):
    from src.config import Config
    from src.ai_summarizer import AISummarizer

    monkeypatch.setattr(Config, "OPENAI_API_KEY", "offline-test-only")
    monkeypatch.setattr(Config, "OPENAI_API_BASE", "https://offline.invalid")
    monkeypatch.setattr(Config, "OPENAI_MODEL", "deepseek-flash")
    monkeypatch.setattr(Config, "OPENAI_REQUEST_TIMEOUT", 420)
    monkeypatch.setattr(Config, "OPENAI_REASONING_EFFORT", "high")
    monkeypatch.setattr(Config, "OPENAI_MODEL_CONTEXT_WINDOW", 1_000_000)
    monkeypatch.setattr(Config, "DEFAULT_CONTEXT_BUDGET", 512_000)
    monkeypatch.setattr(Config, "DEFAULT_OUTPUT_TOKENS", 65_536)

    fake = Mock()
    fake.chat.completions.create.return_value = iter(())
    monkeypatch.setattr(AISummarizer, "_create_custom_client", lambda *a, **kw: fake)

    status = client.get("/api/ai/status").get_json()
    assert status["defaults"] == {
        "max_tokens": 65_536,
        "context_budget": 512_000,
        "reasoning_effort": "high",
        "model_context_window": 1_000_000,
        "prompt_reserve_tokens": 5_000,
    }

    response = client.post("/api/ai/summary/stream", json={
        "type": "group", "filename": "demo.json", "temperature": 0.2, "top_p": 0.1,
    }, buffered=True)
    assert response.status_code == 200
    options = fake.chat.completions.create.call_args.kwargs
    assert options["max_tokens"] == 65_536
    assert options["reasoning_effort"] == "high"
    assert "temperature" not in options and "top_p" not in options


@pytest.mark.parametrize("via_cache", [False, True], ids=["direct", "cached"])
def test_personal_prompt_scope(client, monkeypatch, via_cache):
    from src.config import Config
    from src.ai_summarizer import AISummarizer

    # 走与网页相同的流式路由，所有模型请求由本地 Mock 接收。
    fake = Mock()
    send = fake.chat.completions.create
    send.return_value = iter(())
    monkeypatch.setattr(Config, "OPENAI_API_KEY", "offline-test-only")
    monkeypatch.setattr(Config, "OPENAI_API_BASE", "https://offline.invalid")
    monkeypatch.setattr(AISummarizer, "_create_custom_client", lambda *a, **kw: fake)
    if via_cache:
        stats = read_json(client.get("/api/personal/u_11111?file=demo.json"))["data"]
        assert stats["total_messages"] == 2 and stats["participant_id"] == "u_11111"
        result = read_json(client.post("/api/analysis/save", json={
            "filename": "demo.json", "type": "personal", "qq": "11111",
            "nickname": "新名", "data": {"stats": stats},
        }))
        request = {"type": "personal", "cache_id": result["cache_id"]}
    else:
        request = {"type": "personal", "filename": "demo.json", "qq": "u_11111"}
    resp = client.post("/api/ai/summary/stream", json=request, buffered=True)
    assert resp.status_code == 200
    send.assert_called_once()
    prompt = send.call_args.kwargs["messages"][-1]["content"]
    assert "松林甲一" in prompt and "松林甲二" in prompt
    assert not any(s in prompt for s in ("海棠乙一", "竹园丙一", "海棠乙二", "竹园丙二"))


@pytest.mark.parametrize(
    "case", ["missing_id", "blank_id", "source_removed", "old_sample", "direct_uin", "group"]
)
def test_personal_compatibility(client, monkeypatch, case):
    from src.ai_summarizer import AISummarizer

    mock = Mock()
    monkeypatch.setattr(AISummarizer, "_create_custom_client", lambda *a, **kw: mock)
    name = "demo.json"
    if case == "direct_uin":
        payload = {"type": "personal", "filename": name, "qq": "11111"}
    elif case == "group":
        payload = {"type": "group", "filename": name}
    else:
        stats = read_json(client.get("/api/personal/u_11111?file=demo.json"))["data"]
        if case == "missing_id":
            del stats["participant_id"]
        if case == "blank_id":
            stats["participant_id"] = "   "
        saved = read_json(client.post("/api/analysis/save", json={
            "filename": name, "type": "personal", "qq": "11111",
            "data": {"stats": stats, "chat_sample": "旧样本中混入了其他人的发言"},
        }))
        payload = {"type": "personal", "cache_id": saved["cache_id"]}
        if case == "source_removed":
            # 仅操作测试夹具在临时目录中生成的文件。
            Path("texts/demo.json").rename("texts/synthetic_source_unavailable.json")

    response = client.post("/api/ai/summary", json={**payload, "export_prompt_only": True})
    mock.chat.completions.create.assert_not_called()
    if case in ("missing_id", "blank_id"):
        assert response.status_code == 400
        assert "成员" in response.get_json()["error"]
        return
    export = Path(read_json(response)["export_path"])
    prompt = json.loads(export.read_text(encoding="utf-8"))["messages"][1]["content"]
    assert "旧样本中混入了其他人的发言" not in prompt
    if case == "source_removed":
        assert "聊天记录（用于分析说话风格）" not in prompt
        assert "新名" in prompt
    elif case == "group":
        assert "松林甲一" in prompt and "海棠乙一" in prompt
    else:
        assert "松林甲一" in prompt and "海棠乙一" not in prompt


def test_personal_prompt_without_member_rejected(monkeypatch):
    from src.ai_summarizer import AISummarizer

    monkeypatch.setattr(AISummarizer, "_create_custom_client", lambda *a, **kw: None)
    summarizer = AISummarizer(base_url="https://offline.invalid")
    with pytest.raises(ValueError, match="成员"):
        summarizer.build_prompts(
            summary_type="personal", messages=[{"qq": "other", "content_raw": "其他成员"}],
            chat_sample="未经筛选的群聊记录",
        )


def test_merged_ai_cache_requires_matching_source_and_types(client):
    from src.services.ai_context import load_ai_cached_data

    group_id = read_json(client.post("/api/analysis/save", json={
        "filename": "demo.json", "type": "group", "data": {"group_stats": {"total_messages": 6}},
    }))['cache_id']
    network_id = read_json(client.post("/api/analysis/save", json={
        "filename": "demo.json", "type": "network", "data": {"network_stats": {"total_edges": 2}},
    }))['cache_id']
    kind, filename, cached = load_ai_cached_data({
        "group_cache_id": group_id, "network_cache_id": network_id,
    })
    assert (kind, filename) == ("group_and_network", "demo.json")
    assert cached['group_stats']['total_messages'] == 6
    assert cached['network_stats']['total_edges'] == 2

    other_id = read_json(client.post("/api/analysis/save", json={
        "filename": "demo.txt", "type": "network", "data": {"network_stats": {"total_edges": 9}},
    }))['cache_id']
    _, _, mismatched = load_ai_cached_data({"group_cache_id": group_id, "network_cache_id": other_id})
    assert mismatched is None
