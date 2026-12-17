"""文件级对比只计算需要展示的数字。"""

from src.repositories.conversation_repository import get_conversation
from .analysis import group, network


def _snapshot(filename, filters, options):
    chat = get_conversation(filename)
    stats = group(chat, filters, with_words=False)
    summary = {key: stats[key] for key in (
        "total_messages", "daily_average", "peak_hours", "text_ratio", "image_ratio",
        "emoji_ratio", "link_ratio", "forward_ratio", "other_ratio", "system_messages", "recalled_messages",
        "mention_messages", "reply_messages", "media_messages", "media_breakdown",
    )}
    graph = {}
    if options is not None:
        result = network(chat, filters, options)
        graph = {k: result[k] for k in ("total_nodes", "total_edges", "network_density", "average_clustering")}
    return {
        "filename": filename, "group": summary, "network": graph,
        "conversation": {"conversationId": chat.conversation_id, "type": chat.type, "title": chat.title,
                         "participants": len(chat.participants), "messageCountRaw": chat.message_count_raw},
    }, chat.warnings


def _delta(a, b):
    return {"left": a, "right": b, "delta": b - a, "deltaPct": (b - a) / a if a else None}


def compare(left_name, right_name, filters, options):
    left, warnings_l = _snapshot(left_name, filters, options)
    right, warnings_r = _snapshot(right_name, filters, options)
    fields = {}
    for section, keys in [
        ("conversation", ("participants", "messageCountRaw")),
        ("group", ("total_messages", "daily_average", "system_messages", "recalled_messages",
                   "mention_messages", "reply_messages", "media_messages")),
        ("network", left["network"]),
    ]:
        for key in keys:
            fields[key] = _delta(left[section][key], right[section][key])
    a, b = left["group"]["media_breakdown"], right["group"]["media_breakdown"]
    media = {k: _delta(a.get(k, 0), b.get(k, 0)) for k in sorted(a.keys() | b.keys())}
    return {"left": left, "right": right, "diff": {"fields": fields, "media_breakdown": media},
            "warnings": {"left": warnings_l, "right": warnings_r}}
