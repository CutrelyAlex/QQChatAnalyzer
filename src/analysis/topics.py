"""热词与话题接力共用的时间顺序和词项索引，不持有聊天原文。"""

from array import array
from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta
from heapq import nlargest
from sys import getsizeof

from src.domain.models import Conversation
from src.txt_process import clean_message_content, word_tokenizer


@dataclass(slots=True)
class TopicIndex:
    # order 指回原消息。每条消息的去重词编号连续存放在 terms 中。
    order: array = field(default_factory=lambda: array("I"))
    offsets: array = field(default_factory=lambda: array("I", [0]))
    terms: array = field(default_factory=lambda: array("I"))
    ids: dict[str, int] = field(default_factory=dict)
    words: list[str] = field(default_factory=list)
    frequency: array = field(default_factory=lambda: array("I"))

    def tokens(self, i):
        return self.terms[self.offsets[i]:self.offsets[i + 1]]

    def size_bytes(self):
        return (sum(map(getsizeof, (self.order, self.offsets, self.terms, self.words,
                                    self.ids, self.frequency)))
                + sum(map(getsizeof, self.words)) + len(self.words) * getsizeof(0))


def build_index(chat: Conversation) -> TopicIndex:
    index = TopicIndex()
    tokens = word_tokenizer(name for p in chat.participants for name in p.display_name_history)
    rows = chat.messages
    valid = (i for i, m in enumerate(rows)
             if not m.is_recalled and not m.is_system and m.text.strip())
    for i in sorted(valid, key=lambda j: rows[j].timestamp_ms):
        text = clean_message_content(rows[i].text)
        if not text:
            continue
        index.order.append(i)
        for word in dict.fromkeys(w.casefold() for w in tokens(text)):
            if len(word) > 32 or not word.isalnum() or word.isnumeric() or (len(set(word)) < 2 and not word.isascii()):
                continue
            term = index.ids.setdefault(word, len(index.words))
            if term == len(index.words):
                index.words.append(word)
                index.frequency.append(0)
            index.terms.append(term)
            index.frequency[term] += 1
        index.offsets.append(len(index.terms))
    return index


def period_start(day, period):
    if period == "week":
        return day - timedelta(days=day.weekday())
    if period == "month":
        return day.replace(day=1)
    return day


def _changes(index, previous, current):
    before, after = previous["total"], current["total"]

    def counts(point):
        start = point["offset"]
        return Counter(index.terms[index.offsets[start]:index.offsets[start + point["total"]]])

    left, right = counts(previous), counts(current)
    up, down = [], []
    for term in left.keys() | right.keys():
        a, b = left[term], right[term]
        # 交叉相乘，避免将总发言量变化或浮点尾差误判为词频升降。
        change = b * before - a * after
        if not change or max(a, b) < 3:
            continue
        (up if change > 0 else down).append({
            "word": index.words[term], "before": a, "after": b,
            "delta": round(1000 * change / (before * after), 4),
        })

    def top(items):
        return nlargest(8, items, key=lambda r: (abs(r["delta"]), r["before"] + r["after"], r["word"]))

    return top(up), top(down)


def excerpt(message, word=""):
    text = message.text
    if len(text) > 360:
        start = max(0, text.casefold().find(word) - 100)
        text = ("…" if start else "") + text[start:start + 360] + ("…" if start + 360 < len(text) else "")
    return {"sender": message.sender_name, "timestamp": message.time, "content": text}


def trends(chat, index, period, word, selected):
    """按有文本的自然周期比较提及率，同一条消息的同一词最多计一次。"""
    if period not in {"day", "week", "month"}:
        raise ValueError("请选择按日、周或月统计")
    points = []
    last = None
    for i, pos in enumerate(index.order):
        day = chat.messages[pos].parsed_time.date()
        if day != last:
            last = day
            label = period_start(day, period).isoformat()
            if not points or points[-1]["start"] != label:
                points.append(dict(start=label, offset=i, total=0, count=0))
        points[-1]["total"] += 1
    if not points:
        return {"points": []}
    target = len(points) - 1
    if selected:
        target = next((i for i, point in enumerate(points) if point["start"] == selected), -1)
        if target < 0:
            raise ValueError("所选周期没有可分析的文本")
    up, down = _changes(index, points[target - 1], points[target]) if target else ([], [])
    popular = [index.words[i] for i in nlargest(16, range(len(index.words)), key=index.frequency.__getitem__)]
    if not word:
        word = up[0]["word"] if up else next(iter(popular), "")
    term = index.ids.get(word)
    examples = []
    for point in points:
        start = point.pop("offset")
        for i in range(start, start + point["total"]):
            m = chat.messages[index.order[i]]
            matched = term in index.tokens(i) if term is not None else word and word in m.text.casefold()
            if matched:
                point["count"] += 1
                if point is points[target] and len(examples) < 5:
                    examples.append(excerpt(m, word))
        point["rate"] = round(point["count"] * 1000 / point["total"], 4)
    return {
        "word": word, "period": period, "literal": term is None,
        "points": points, "target": target, "rising": up, "falling": down,
        "popular": popular, "examples": examples,
    }
