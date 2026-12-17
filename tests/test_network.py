from datetime import datetime, timedelta

import pytest

from src.network_analyzer import NetworkAnalyzer


@pytest.mark.slow
@pytest.mark.parametrize("first,second", [("z", "a"), ("a", "z")])
def test_network_parallel_matches_sequential(first, second, monkeypatch):
    """15 名成员产生 105 组候选，对调发言顺序后仍应合并同一条无向边。"""
    rows = [(0, first), (10, second), (20, first), (80, second)]
    rows += [(150 + 60 * n, f"other{n}") for n in range(13)]
    base = datetime(2025, 1, 1)
    messages = [{"qq": who, "sender": who, "content": "same words",
                 "time": str(base + timedelta(minutes=m))} for m, who in rows]

    def edges(parallel):
        analyzer = NetworkAnalyzer(enable_parallel=parallel)
        analyzer.load_messages(messages)
        return analyzer.analyze().interaction_matrix

    sequential = edges(False)
    assert sequential == {"a_z": pytest.approx(1.28)}
    # 防止多进程报错后静默退回串行，造成一致性测试假通过。
    def fail_fallback(*args):
        pytest.fail("并行分析意外回退到了串行路径")

    monkeypatch.setattr(NetworkAnalyzer, "_analyze_similarity_sequential", fail_fallback)
    assert edges(True) == sequential
