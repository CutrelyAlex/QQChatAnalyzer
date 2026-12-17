"""用保存的群体统计和原文件中的例句生成离线报告数据。"""

from src.repositories.analysis_cache import load_cache
from src.repositories.conversation_repository import get_conversation


def _examples(chat, words):
    """只扫描一次原文，每个热词最多取五条。"""
    examples = {word: [] for word in words}
    pending = set(words)
    for message in chat.messages:
        if message.is_system or message.is_recalled or not message.text:
            continue
        for word in tuple(pending):
            if word in message.text:
                examples[word].append({
                    "sender": message.sender_name, "timestamp": message.time, "content": message.text,
                })
                if len(examples[word]) == 5:
                    pending.remove(word)
        if not pending:
            break
    return examples


def group_report(cache_id, words):
    if not isinstance(words, list) or not all(isinstance(w, str) and w.strip() for w in words):
        raise ValueError("请提供热词列表")
    words = [w.strip() for w in words]
    if len(words) != 8 or len(set(words)) != 8:
        raise ValueError("请选择 8 个不同的热词")
    cache = load_cache(cache_id)
    if cache is None:
        raise FileNotFoundError("分析结果不存在")
    stats = cache["data"].get("group_stats")
    if cache["type"] != "group" or not isinstance(stats, dict):
        raise ValueError("请选择已保存的群体分析")

    counts = {item["word"].strip(): item.get("count", 0) for item in stats.get("hot_words", [])
              if isinstance(item, dict) and isinstance(item.get("word"), str)}
    if not counts.keys() >= set(words):
        raise ValueError("所选热词不属于当前群体分析")
    chat = get_conversation(cache["filename"])
    examples = _examples(chat, words)
    speakers = [member for member in stats.get("member_message_count", {}).values()
                if isinstance(member, dict)]
    hourly = stats.get("hourly_top_users", {})

    def peak(hours):
        leaders = [dict(hourly[str(h)], hour=h) for h in hours if isinstance(hourly.get(str(h)), dict)]
        return max(leaders, key=lambda user: user.get("count", 0), default=None)

    return {
        "filename": cache["filename"], "stats": stats,
        "dates": sorted(stats.get("daily_trend", {})),
        "hotwords": [{"word": w, "count": counts[w], "examples": examples[w]} for w in words],
        "speakers": sorted(speakers, key=lambda user: user.get("count", 0), reverse=True)[:5],
        "night": peak(range(6)), "morning": peak(range(6, 10)),
    }
