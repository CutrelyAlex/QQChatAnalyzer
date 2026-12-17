from datetime import datetime, timedelta
from itertools import combinations

import pytest

from src.analysis.network.core import NetworkAnalyzer
from src.analysis.network.text import calc_pair_similarity
from src.domain.models import Message


def message(when, who, text, **kwargs):
    return Message(int(when.timestamp() * 1000), when, who, who, text, text, "text", **kwargs)


@pytest.mark.slow
@pytest.mark.parametrize("first,second", [("z", "a"), ("a", "z")])
def test_network_parallel_matches_sequential(first, second, monkeypatch):
    """15 名成员产生 105 组候选，对调发言顺序后仍应合并同一条无向边。"""
    rows = [(0, first), (10, second), (20, first), (80, second)]
    rows += [
        row
        for n in range(13)
        for row in ((150 + 60 * n, f"other{n}"), (151 + 60 * n, f"other{n}"))
    ]
    base = datetime(2025, 1, 1)
    messages = [message(base + timedelta(minutes=m), who, "same words") for m, who in rows]

    def edges(parallel):
        analyzer = NetworkAnalyzer(enable_parallel=parallel)
        analyzer.load_messages(messages)
        return analyzer.analyze().interaction_matrix

    sequential = edges(False)
    assert sequential == {"a_z": pytest.approx(1.34)}
    # 防止并行计算报错后静默退回串行，造成一致性测试假通过。
    def fail_fallback(*args):
        pytest.fail("并行分析意外回退到了串行路径")

    monkeypatch.setattr(NetworkAnalyzer, "_analyze_similarity_sequential", fail_fallback)
    assert edges(True) == sequential


def test_interaction_weight_ratio_prioritizes_conversation_evidence():
    analyzer = NetworkAnalyzer(enable_parallel=False)
    combined = analyzer._calculate_interaction_weights(
        {("a", "b"): 2.0}, {("a", "b"): 0.5}
    )
    similarity_only = analyzer._calculate_interaction_weights(
        {}, {("a", "b"): 1.0}
    )

    assert combined == {("a", "b"): pytest.approx(1.775)}
    assert similarity_only == {}


def test_conversations_use_epoch_without_reparsing(monkeypatch):
    base = datetime(2025, 1, 1)
    messages = [
        message(base + timedelta(seconds=15 * i), "" if i % 31 == 0 else f"user{i % 4}",
                f"message {i}", is_system=i % 37 == 0, is_recalled=i % 41 == 0)
        for i in range(240)
    ]
    analyzer = NetworkAnalyzer(enable_parallel=False)
    analyzer.load_messages(reversed(messages))
    reference = {}
    for index, first in enumerate(messages):
        if first.is_system or first.is_recalled or not first.sender_participant_id:
            continue
        for second in messages[index + 1:index + 51]:
            if second.is_system or second.is_recalled or not second.sender_participant_id:
                continue
            if first.sender_participant_id == second.sender_participant_id:
                continue
            diff = (second.parsed_time - first.parsed_time).total_seconds() / 60
            if diff > analyzer.conversation_window:
                break
            pair = tuple(sorted((first.sender_participant_id, second.sender_participant_id)))
            score = analyzer._calculate_conversation_score(first, second, diff)
            reference[pair] = reference.get(pair, 0.0) + score

    def fail_display_time(_):
        pytest.fail("网络分析不应生成时间字符串")

    monkeypatch.setattr(Message, "time", property(fail_display_time))
    assert analyzer._extract_conversations() == pytest.approx(reference)


def test_similarity_candidates_match_full_pair_scan_and_skip_disjoint_users(monkeypatch):
    contents = {
        "delta": ["shared apples", "shared pears"],
        "alpha": ["shared apples", "unique orange"],
        "single": ["shared apples"],
        "empty": ["x!", "..."],
        "beta": ["other pears", "other apples"],
        "gamma": ["shared pears", "shared apples"],
    }
    expected = {}
    all_pairs = list(combinations(contents, 2))
    for pair in all_pairs:
        candidate, score = calc_pair_similarity(pair, contents)
        if score > 0.1:
            expected[candidate] = score

    analyzer = NetworkAnalyzer(enable_parallel=False)
    analyzer.messages = [
        message(datetime(2025, 1, 1), qq, content)
        for qq, messages in contents.items()
        for content in messages
    ]
    actual_calls = []
    import src.analysis.network.core as network_core
    original = network_core.calc_pair_similarity

    def counted_similarity(pair, user_contents, user_word_sets=None):
        actual_calls.append(pair)
        return original(pair, user_contents, user_word_sets)

    monkeypatch.setattr(network_core, "calc_pair_similarity", counted_similarity)
    actual = analyzer._analyze_content_similarity()
    assert actual == pytest.approx(expected)
    assert actual_calls
    assert len(actual_calls) < len(all_pairs)
    assert all(pair in actual for pair in actual_calls)
