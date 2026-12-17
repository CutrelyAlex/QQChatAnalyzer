"""个人分析使用成员标识，展示名称只用于唯一匹配和结果显示。"""

from collections import Counter
from collections.abc import Iterable
from datetime import timedelta

from src.domain.elements import element_fields
from src.domain.models import Message, Participant
from src.txt_process import HTTP_PATTERN, cut_words


def resolve_member(people: list[Participant], key: str) -> Participant:
    key = key.strip()
    if not key:
        raise ValueError("请指定成员")
    for p in people:
        if key in (p.participant_id, p.uid, p.uin):
            return p
    matches = [p for p in people if p.display_name == key]
    if not matches:
        matches = [p for p in people if key in p.display_name_history or key in p.member_names or p.nick_name == key]
    if len(matches) != 1:
        raise LookupError("找不到唯一成员，请使用成员标识")
    return matches[0]


def _streak(days):
    longest = run = 0
    previous = None
    for day in sorted(days):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    return longest


def analyze_personal(messages: Iterable[Message], people: list[Participant], user: Participant) -> dict:
    names = {p.participant_id: p.display_name for p in people}
    days, lines = set(), []
    months, elements, outgoing = Counter(), Counter(), Counter()
    weekdays, periods = [0] * 7, [0] * 12
    total = incoming = replies = links = recalls = chars = texts = 0
    for m in messages:
        if m.is_system:
            continue
        if m.sender_participant_id != user.participant_id:
            incoming += m.mentions.count(user.participant_id)
            continue
        dt = m.parsed_time
        total += 1
        days.add(dt.date())
        months[dt.strftime("%Y-%m")] += 1
        weekdays[dt.weekday()] += 1
        periods[dt.hour // 2] += 1
        recalls += m.is_recalled
        elements.update(m.element_counts)
        replies += m.is_reply
        outgoing.update(m.mentions)
        links += len(HTTP_PATTERN.findall(m.text))
        if m.text:
            chars += len(m.text)
            texts += 1
            if not m.is_recalled and len(m.text) > 1:
                lines.append(m.text)
    nicknames = {name for p in people for name in (*p.display_name_history, *p.member_names)}
    words = cut_words(lines, 50, list(nicknames))[1] if lines else []
    return {
        "participant_id": user.participant_id, "uid": user.uid, "uin": user.uin,
        "display_name": user.display_name, "nickName": user.nick_name,
        "memberNames": list(dict.fromkeys(user.member_names or user.display_name_history)),
        "total_messages": total, "active_days": len(days),
        "first_message_date": min(days).isoformat() if days else None,
        "last_message_date": max(days).isoformat() if days else None,
        "monthly_messages": dict(sorted(months.items())), "weekday_messages": weekdays,
        "time_distribution_12": periods, "max_streak_days": _streak(days),
        "at_count": outgoing.total(), "being_at_count": incoming, "reply_count": replies,
        "interaction_counts": {"at": outgoing.total(), "mentioned": incoming, "reply": replies},
        "top_interactions": [(names.get(pid, pid), count) for pid, count in outgoing.most_common(10)],
        "link_count": links, "recall_count": recalls, **element_fields(elements),
        "total_clean_chars": chars, "clean_text_message_count": texts,
        "avg_clean_chars_per_message": round(chars / texts, 2) if texts else 0,
        "top_words": [{"word": w, "count": n} for w, n in words],
    }
