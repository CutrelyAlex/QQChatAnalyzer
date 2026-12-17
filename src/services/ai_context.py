from __future__ import annotations

from src.config import Config
from src.repositories.conversation_repository import get_conversation, safe_chat_path
from src.services import analysis


def clamp_float(value, *, default: float, min_value: float, max_value: float) -> float:
    try:
        v = float(value)
    except Exception:
        return float(default)
    if v < min_value:
        return float(min_value)
    if v > max_value:
        return float(max_value)
    return float(v)


def normalize_ai_summary_type(t: str) -> str:
    """把各种前端/缓存传入的 type 归一为后端内部类型。"""
    s = (t or '').strip().lower()
    if s == 'personal':
        return 'personal'
    # group/network/group_and_network 统一为融合报告
    if s in ('group', 'network', 'group_and_network'):
        return 'group_and_network'
    return s or 'personal'


def load_ai_cached_data(data: dict) -> tuple[str, str | None, dict | None]:
    from src.repositories.analysis_cache import load_cache

    summary_type = normalize_ai_summary_type(data.get("type", "personal"))
    filename = data.get("filename")
    group_id, network_id = data.get("group_cache_id"), data.get("network_cache_id")
    if group_id and network_id:
        group_cache, network_cache = load_cache(group_id), load_cache(network_id)
        if not group_cache or not network_cache:
            return summary_type, filename, None
        if group_cache.get("type") != "group" or network_cache.get("type") != "network":
            return summary_type, filename, None
        group_filename, network_filename = group_cache.get("filename"), network_cache.get("filename")
        if not group_filename or group_filename != network_filename:
            return summary_type, filename, None
        group_data, network_data = group_cache.get("data") or {}, network_cache.get("data") or {}
        if not isinstance(group_data, dict) or not isinstance(network_data, dict):
            return summary_type, filename, None
        filename = group_filename
        return "group_and_network", filename, {
            "group_stats": group_data.get("group_stats", group_data),
            "network_stats": network_data.get("network_stats", network_data),
            "chat_sample": max((group_data.get("chat_sample", ""), network_data.get("chat_sample", "")), key=len),
        }
    cache_id = data.get("cache_id")
    if cache_id:
        cache = load_cache(cache_id)
        if cache:
            return normalize_ai_summary_type(cache.get("type", summary_type)), cache.get("filename") or filename, cache.get("data")
    return summary_type, filename, None


def prepare_ai_summary_context(data: dict) -> dict:
    """解析请求 -> 解析缓存 -> 加载消息 -> 得到 stats/group/network dict。"""

    # 输出长度与采样预算
    max_tokens = data.get('max_tokens', Config.DEFAULT_OUTPUT_TOKENS)
    context_budget = data.get('context_budget', Config.DEFAULT_CONTEXT_BUDGET)

    temperature = clamp_float(
        data.get('temperature', Config.DEFAULT_TEMPERATURE),
        default=Config.DEFAULT_TEMPERATURE,
        min_value=0.0,
        max_value=2.0,
    )
    top_p = clamp_float(
        data.get('top_p', data.get('topP', Config.DEFAULT_TOP_P)),
        default=Config.DEFAULT_TOP_P,
        min_value=0.0,
        max_value=1.0,
    )

    summary_type, filename, cached_data = load_ai_cached_data(data)
    summary_type = normalize_ai_summary_type(summary_type)

    if any(data.get(k) for k in ("cache_id", "group_cache_id", "network_cache_id")) and not cached_data:
        raise ValueError("保存的分析不存在或不匹配，请重新选择")
    if not filename and cached_data is None:
        raise ValueError('未指定文件或缓存')

    conv = None
    messages = []
    if filename:
        source = safe_chat_path(filename)
        if source.exists():
            conv = get_conversation(filename)
            messages = conv.messages
        elif cached_data is None:
            raise FileNotFoundError("文件不存在")

    # 基于缓存/实时分析得到 stats
    qq = data.get('qq')
    stats_dict = None
    group_stats_dict = None
    network_stats_dict = None
    chat_sample = ''

    if cached_data:
        if summary_type == 'personal':
            stats_dict = (cached_data.get('stats') or {}) if isinstance(cached_data, dict) else {}
        else:
            chat_sample = (cached_data.get('chat_sample') or '') if isinstance(cached_data, dict) else ''
            group_stats_dict = (cached_data.get('group_stats') or {}) if isinstance(cached_data, dict) else {}
            network_stats_dict = (cached_data.get('network_stats') or {}) if isinstance(cached_data, dict) else {}
    else:
        if conv is None:
            raise FileNotFoundError('文件不存在')

        if summary_type == 'personal':
            if not qq:
                raise ValueError('个人总结需要指定成员（QQ号/昵称）')
            stats_dict = analysis.personal(conv, str(qq))
        else:
            group_stats_dict = analysis.group(conv)
            network_stats_dict = analysis.network(conv)

    if summary_type == 'personal':
        # 缓存请求通常只带 cache_id。用统计对象的稳定 ID，避免按昵称或空值采样。
        participant_id = stats_dict.get('participant_id') if isinstance(stats_dict, dict) else None
        if not isinstance(participant_id, str) or not participant_id.strip():
            raise ValueError('个人分析缺少成员标识，请重新进行个人分析')
        qq = participant_id.strip()

    return {
        'summary_type': summary_type,
        'filename': filename,
        'qq': qq,
        'max_tokens': max_tokens,
        'context_budget': context_budget,
        'temperature': temperature,
        'top_p': top_p,
        'messages': messages,
        'chat_sample': chat_sample,
        'stats': stats_dict,
        'group_stats': group_stats_dict,
        'network_stats': network_stats_dict,
    }
