"""一次遍历汇总群聊。成员排行只统计真人，通知仍计入时间分布。"""

from collections import Counter, defaultdict
from collections.abc import Iterable

from src.domain.elements import ElementType as E, element_fields
from src.domain.models import Message
from src.txt_process import EMOJI_PATTERN, cut_words, has_link


WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
MEDIA = {E.PIC: "image", E.FILE: "file", E.PTT: "audio", E.VIDEO: "video",
         E.FACE: "emoji", E.MFACE: "emoji", E.MULTIFORWARD: "forward"}
RANKINGS = ("recaller", "image_sender", "emoji_sender", "file_sender", "wallet_sender",
            "reply_sender", "mention_sender", "forward_sender", "media_sender")


def _member_groups(members):
    n = len(members)
    core = max(1, int(n * .1))
    active = max(core + 1, int(n * .4))
    normal = max(active + 1, int(n * .8))
    return {
        "core_members": members[:core], "active_members": members[core:active],
        "normal_members": members[active:normal], "lurkers": members[normal:],
    }


def analyze_group(messages: Iterable[Message], *, with_words: bool = True) -> dict:
    names, nicknames, days = {}, set(), Counter()
    members, months, hours, weekdays, heatmap = (Counter() for _ in range(5))
    by_hour, by_day, by_element = (defaultdict(Counter) for _ in range(3))
    elements, media, typed, emojis = (Counter() for _ in range(4))
    rankings = {key: Counter() for key in RANKINGS}
    lines = []
    total = systems = recalls = replies = mentions = attachments = 0

    for m in messages:
        total += 1
        dt, pid, counts = m.parsed_time, m.sender_participant_id, m.element_counts
        days[dt.date()] += 1
        months[dt.strftime("%Y-%m")] += 1
        hours[dt.hour] += 1
        weekdays[dt.weekday()] += 1
        heatmap[dt.weekday() * 24 + dt.hour] += 1
        elements.update(counts)
        systems += m.is_system
        recalls += m.is_recalled
        if m.is_system:
            continue

        members[pid] += 1
        names[pid] = m.sender_name
        nicknames.add(m.sender_name)
        by_hour[dt.hour][pid] += 1
        by_day[dt.weekday()][pid] += 1
        for code, count in counts.items():
            by_element[code][pid] += count
        if m.is_recalled:
            rankings["recaller"][pid] += 1
        if m.mentions:
            mentions += 1
            rankings["mention_sender"][pid] += 1
        if m.is_reply:
            replies += 1
            rankings["reply_sender"][pid] += 1

        kinds = {MEDIA[code] for code in counts if code in MEDIA}
        if has_link(m.text):
            kinds.add("link")
        if kinds:
            attachments += 1
            media.update(kinds)
            rankings["media_sender"][pid] += 1
        if m.is_recalled:
            continue

        for category, amount in (
            ("image", counts.get(E.PIC, 0)), ("file", counts.get(E.FILE, 0)),
            ("emoji", counts.get(E.FACE, 0) + counts.get(E.MFACE, 0)),
            ("forward", counts.get(E.MULTIFORWARD, 0)), ("wallet", counts.get(E.WALLET, 0)),
        ):
            if amount:
                rankings[category + "_sender"][pid] += amount

        # 每条消息只占一个比例分类，混合消息的全部元素另行统计。
        if "image" in kinds:
            typed["image"] += 1
        elif "emoji" in kinds:
            typed["emoji"] += 1
        elif "link" in kinds:
            typed["link"] += 1
        elif "forward" in kinds:
            typed["forward"] += 1
        elif kinds or E.WALLET in counts or E.ARK in counts:
            typed["other"] += 1
        elif m.text or m.message_type == "text":
            typed["text"] += 1
        else:
            typed["other"] += 1
        if with_words:
            if m.text:
                lines.append(m.text)
            emojis.update(e for e in EMOJI_PATTERN.findall(m.content_text)
                          if "表情" not in e and "图" not in e)

    def member(pid, count):
        return {"qq": pid, "name": names[pid], "count": count}

    def top(counter):
        return member(*counter.most_common(1)[0]) if counter else None

    peak, peak_count = hours.most_common(1)[0] if hours else (None, 0)
    words = cut_words(lines, 50, list(nicknames))[1] if lines else []
    return {
        "total_messages": total, "total_members": len(members),
        "daily_average": round(total / len(days), 2) if days else 0,
        "daily_trend": {d.isoformat(): days[d] for d in sorted(days)},
        "monthly_trend": dict(sorted(months.items())), "hourly_peak": peak_count,
        "peak_hour": peak, "peak_hours": sorted(h for h, n in hours.items() if n >= peak_count * .8),
        "heatmap": dict(heatmap),
        "member_message_count": {pid: {"name": names[pid], "count": n} for pid, n in members.items()},
        **_member_groups([member(*pair) for pair in members.most_common()]),
        **{key + "_ratio": round(typed[key] / (typed.total() or 1), 4)
           for key in ("text", "image", "emoji", "link", "forward", "other")},
        "system_messages": systems, "recalled_messages": recalls, "reply_messages": replies,
        "mention_messages": mentions, "media_messages": attachments, "media_breakdown": dict(media),
        "hot_words": [{"word": w, "count": count} for w, count in words],
        "hot_emojis": [{"emoji": e, "count": count} for e, count in emojis.most_common(10)],
        "hourly_top_users": {h: top(c) for h, c in by_hour.items()},
        "weekday_top_users": {d: {"weekday_name": WEEKDAYS[d], **top(c)} for d, c in by_day.items()},
        "weekday_totals": {d: {"weekday_name": name, "count": weekdays[d]}
                           for d, name in enumerate(WEEKDAYS)},
        **{"top_" + key: top(c) for key, c in rankings.items()},
        "element_totals": dict(elements), **element_fields(elements),
        "top_element_senders": {
            str(int(kind)): {**top(by_element[kind]), "kind": kind.name.lower()}
            for kind in E if kind in by_element
        },
    }
