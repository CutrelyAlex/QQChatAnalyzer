"""用相邻发言的实词交集推断话题延续，不使用回复引用。"""

from collections import Counter, defaultdict, deque
from datetime import date
from math import sqrt

from .topics import excerpt, period_start


def _threads(chat, index, minutes):
    """每条消息最多进入一段讨论，只与最近 30 条文本中尚未被接续的末句匹配。"""
    active = {}
    queue = deque()
    tails = defaultdict(dict)

    def remove(tail):
        path, terms = active.pop(tail)
        for term in terms:
            del tails[term][tail]
            if not tails[term]:
                del tails[term]
        return path

    messages = chat.messages
    for i, pos in enumerate(index.order):
        m = messages[pos]
        while queue:
            head = queue[0]
            old = messages[index.order[head]]
            if i - head <= 30 and m.timestamp_ms - old.timestamp_ms <= minutes * 60000:
                break
            queue.popleft()
            if head in active:
                yield remove(head)

        # 用重复出现的实词作线索，较少见的共同词优先。长粘贴文本限制候选数。
        # 语料里过于常见的词难以区分讨论主题，宽松保留小样本中的有效线索。
        common_limit = max(8, len(index.order) // 33)
        terms = [t for t in index.tokens(i)
                 if 2 <= index.frequency[t] <= common_limit][:24]
        if not terms:
            continue
        candidates = {}
        for t in terms:
            for tail in tails.get(t, ()):
                candidates.setdefault(tail, []).append(t)
        best = None
        score = 0
        for tail, shared in candidates.items():
            prev = messages[index.order[tail]]
            if prev.sender_participant_id == m.sender_participant_id:
                continue
            if prev.text.strip().casefold() == m.text.strip().casefold():
                continue
            distance = i - tail
            weight = sum(1 / sqrt(index.frequency[t]) for t in shared) / (1 + .1 * distance)
            if weight >= .07 and weight > score:
                score, best = weight, tail
        if best is not None:
            path = remove(best)
            bridge = min(candidates[best], key=index.frequency.__getitem__)
            path.append((pos, bridge))
        else:
            path = [(pos, None)]
        if len(path) == 30:
            yield path
            continue
        queue.append(i)
        active[i] = path, terms
        for t in terms:
            tails[t][i] = None
    for path, _ in active.values():
        yield path


def relays(chat, index, minutes, word, sort, page, period="week", selected=""):
    if minutes not in (3, 10, 30) or sort not in ("people", "recent", "turns") or page < 1:
        raise ValueError("请检查接力间隔、排序或页码")
    if period not in ("day", "week", "month"):
        raise ValueError("请选择按日、周或月统计")
    if selected:
        try:
            if date.fromisoformat(selected).isoformat() != selected:
                raise ValueError
        except ValueError:
            raise ValueError("所选周期日期无效") from None
    rows = chat.messages

    def includes(message):
        # 命中词与日期须来自同一条消息，仍保留跨周期的上下文。
        if selected and period_start(message.parsed_time.date(), period).isoformat() != selected:
            return False
        return not word or word in message.text.casefold()

    matches = []
    for path in _threads(chat, index, minutes):
        if len(path) < 3:
            continue
        if (word or selected) and not any(includes(rows[pos]) for pos, _ in path):
            continue
        people = len({rows[pos].sender_participant_id for pos, _ in path})
        recent = rows[path[-1][0]].timestamp_ms
        priority = {"people": people, "recent": recent, "turns": len(path)}[sort]
        matches.append(((priority, people, len(path), recent), path))
    matches.sort(key=lambda pair: pair[0], reverse=True)

    items = []
    start = (page - 1) * 6
    for (_, people, _, _), path in matches[start:start + 6]:
        keywords = Counter(index.words[t] for _, t in path[1:])
        turns = []
        for pos, t in path:
            m = rows[pos]
            bridge = index.words[t] if t is not None else ""
            turns.append({
                **excerpt(m, word if word and word in m.text.casefold() else bridge), "member": m.sender_participant_id, "bridge": bridge,
            })
        items.append({
            "people": people, "words": [term for term, _ in keywords.most_common(4)],
            "turns": turns, "duration": (rows[path[-1][0]].timestamp_ms - rows[path[0][0]].timestamp_ms) // 1000,
        })
    return {"items": items, "total": len(matches), "page": page, "pages": (len(matches) + 5) // 6}
