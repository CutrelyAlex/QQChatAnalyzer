"""轻量 token 估算和均匀日期采样建议。"""

from math import ceil


def estimate_tokens(text: str) -> int:
    chinese = sum("\u4e00" <= char <= "\u9fff" for char in text)
    return ceil(chinese / 1.5 + (len(text) - chinese) / 4 + 4)


def estimate_messages(messages, max_tokens):
    if type(max_tokens) is not int or max_tokens < 1:
        raise ValueError("Token 预算必须为正整数")
    total_tokens = 0
    days = set()
    for message in messages:
        days.add(message.parsed_time.date())
        total_tokens += estimate_tokens(f"[{message.time}] {message.sender_name}: {message.content_text or message.text}")
    total = len(messages)
    num_days = len(days)
    ratio = min(1.0, max_tokens / total_tokens) if total_tokens else 1.0
    keep = min(num_days, max(1, int(num_days * ratio))) if num_days else 0
    estimate = {
        "total_tokens": total_tokens, "total_messages": total, "total_days": num_days,
        "avg_tokens_per_day": round(total_tokens / num_days, 1) if num_days else 0,
        "avg_tokens_per_message": round(total_tokens / total, 1) if total else 0,
        "needs_pruning": total_tokens > max_tokens,
        "overflow_ratio": round(max(0.0, (total_tokens - max_tokens) / max_tokens), 2) if max_tokens > 0 else 0,
    }
    strategy = {
        "retention_ratio": round(ratio, 3), "keep_days": keep, "remove_days": num_days - keep,
        "sample_step": max(1, int(num_days / keep)) if keep else 1,
        "strategy": "无需修剪，数据量在限制范围内" if ratio >= 1
                    else f"按比例均匀采样，保留约{int(ratio * 100)}%的数据",
        "estimated_tokens_after": int(total_tokens * ratio),
    }
    return estimate, strategy
