from datetime import datetime, timedelta
from itertools import combinations

import pytest

from src.network_analyzer import NetworkAnalyzer
from src.network_text import calc_pair_similarity
from src.txt_process import parse_timestamp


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


def test_conversation_timestamps_are_parsed_once_per_usable_message(monkeypatch):
    base = datetime(2025, 1, 1)
    messages = [
        {
            "qq": "" if index % 31 == 0 else f"user{index % 4}",
            "time": str(base + timedelta(seconds=15 * index)),
            "content": f"message {index}",
            "is_system": index % 37 == 0,
            "is_recalled": index % 41 == 0,
        }
        for index in range(240)
    ]
    analyzer = NetworkAnalyzer(enable_parallel=False)
    analyzer.load_messages(messages)

    # Preserve the original nested-scan implementation as a small correctness
    # reference for this mixed set of ordinary and skipped messages.
    reference = {}
    for index, first in enumerate(analyzer.messages):
        if first.get("is_system") or first.get("is_recalled"):
            continue
        qq1 = first.get("qq", "")
        time1 = parse_timestamp(first.get("time", ""))
        if not time1 or not qq1:
            continue
        for next_index in range(index + 1, min(index + 51, len(analyzer.messages))):
            second = analyzer.messages[next_index]
            if second.get("is_system") or second.get("is_recalled"):
                continue
            qq2 = second.get("qq", "")
            time2 = parse_timestamp(second.get("time", ""))
            if not time2 or not qq2 or qq1 == qq2:
                continue
            diff = (time2 - time1).total_seconds() / 60
            if diff > analyzer.conversation_window:
                break
            score = analyzer._calculate_conversation_score(first, second, diff)
            if score > 0:
                from src.network_text import undirected_pair
                pair = undirected_pair(qq1, qq2)
                reference[pair] = reference.get(pair, 0.0) + score

    calls = 0
    parse_time = analyzer._parse_time

    def counted_parse(value):
        nonlocal calls
        calls += 1
        return parse_time(value)

    monkeypatch.setattr(analyzer, "_parse_time", counted_parse)
    assert analyzer._extract_conversations() == pytest.approx(reference)
    assert calls == sum(
        not message.get("is_system") and not message.get("is_recalled")
        for message in analyzer.messages
    )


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
        {"qq": qq, "content": content}
        for qq, messages in contents.items()
        for content in messages
    ]
    actual_calls = []
    import src.network_analyzer_core as network_core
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
