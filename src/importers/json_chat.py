"""单遍读取 QQ 导出文件。只在内存里组装当前消息，不保留资源和原始 JSON。"""

from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import ijson
from ijson.common import ObjectBuilder

from src.domain.elements import ELEMENTS
from src.domain.models import Conversation, Message, Participant


def _objects(stream):
    """只收集消息和会话元数据，允许元数据出现在消息数组之后。"""
    events = ijson.parse(stream)
    if next(events, None) != ("", "start_map", None):
        raise ValueError("JSON 根节点不是对象（dict）")
    found = False
    for prefix, event, value in events:
        if prefix == "messages" and event == "start_array":
            if found:
                raise ValueError("重复的 messages 列表")
            found = True
        if prefix not in {"chatInfo", "statistics", "messages.item"}:
            continue
        if event != "start_map":
            if prefix == "messages.item":
                raise ValueError("messages 中包含无效消息")
            continue
        builder = ObjectBuilder()
        builder.event(event, value)
        for path, kind, item in events:
            builder.event(kind, item)
            if path == prefix and kind == "end_map":
                break
        yield prefix, builder.value
    if not found:
        raise ValueError("JSON 中缺少 messages 列表")


def _string(value) -> str:
    return "" if value is None else str(value).strip()


def _target(data: dict) -> str:
    return _string(data.get("uid")) or _string(data.get("uin")) or _string(data.get("name"))


def _decode(row, participants, issues, tz):
    sender, content = row.get("sender"), row.get("content")
    mid, kind = _string(row.get("id")), _string(row.get("type"))
    if not mid or not kind or not isinstance(content, dict) or not isinstance(sender, dict):
        raise ValueError("不支持的 JSON 消息格式，需要 id、type、sender 和 content")
    if not isinstance(row.get("system", False), bool) or not isinstance(row.get("recalled", False), bool):
        raise ValueError("system 和 recalled 应为布尔值")
    try:
        stamp = int(row["timestamp"])
        dt = datetime.fromtimestamp(stamp / 1000, tz=tz).replace(tzinfo=None)
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        raise ValueError("timestamp 应为有效的毫秒时间戳") from None

    system = row.get("system", False) or kind == "system"
    uid, uin = _string(sender.get("uid")), _string(sender.get("uin"))
    pid = uid or uin
    card, nick = _string(sender.get("groupCard")), _string(sender.get("nickname"))
    name = _string(sender.get("name")) or card or nick or pid
    if system:
        # 通知的 sender 有时是系统占位符，有时是真人，均不计为个人发言。
        pid, name = "system", "系统"
    elif not pid:
        raise ValueError("发件人缺少 uid 或 uin")
    else:
        person = participants.get(pid)
        if person is None:
            person = participants[pid] = Participant(pid, name, uid, uin)
        person.uin = person.uin or uin
        person.update(name, card, nick)
        pid = person.participant_id

    raw = content.get("text") or ""
    elements = content.get("elements")
    if not isinstance(raw, str) or not isinstance(elements, list):
        raise ValueError("需要 content.text 字符串和 content.elements 列表")
    counts = {}
    parts, mentions = [], []
    reply_id = reply_uin = ""
    for element in elements:
        if not isinstance(element, dict) or not isinstance(element.get("data"), dict):
            raise ValueError("无效的 content.elements 元素")
        tag, data = element.get("type"), element["data"]
        if tag == "at":
            mentions.append(_target(data))
            continue
        code = ELEMENTS.get(tag)
        if code is None:
            issues[f"无法识别的消息元素 {tag or 'unknown'}"] += 1
            continue
        counts[code] = counts.get(code, 0) + 1
        if tag == "text":
            parts.append(str(data.get("text") or ""))
        elif tag == "reply":
            reply_id = _string(data.get("referencedMessageId") or data.get("messageId"))
            reply_uin = _string(data.get("senderUin"))
    listed = [_target(item) for item in content.get("mentions") or [] if isinstance(item, dict)]
    if listed:
        if mentions and len(listed) != len(mentions):
            issues["提及列表与元素数量不一致"] += 1
        if len(listed) >= len(mentions):
            mentions = [target or (mentions[i] if i < len(mentions) else "") for i, target in enumerate(listed)]
    text = "".join(parts).strip()
    if not elements and kind == "text" and raw:
        text = raw.strip()
        issues["缺少文本元素，使用展示文本"] += 1
    if not text and not raw and not counts and not mentions:
        issues["无可用内容的消息"] += 1
    if kind == "reply" and not reply_id:
        issues["缺少回复引用"] += 1
    return Message(
        timestamp_ms=stamp, parsed_time=dt, sender_participant_id=pid, sender_name=name,
        text=text, content_text=raw if text != raw else text, message_type=kind,
        message_id=mid, message_seq=_string(row.get("seq")), element_counts=counts,
        is_system=system, is_recalled=row.get("recalled", False),
        mentions=tuple(target for target in mentions if target),
        reply_id=reply_id, reply_sender=reply_uin,
    )


def read_json(path: Path, *, use_utc: bool = False) -> Conversation:
    participants, senders, info, stats = {}, {}, {}, {}
    messages = []
    issues = Counter()
    tz = timezone.utc if use_utc else None
    try:
        with path.open("rb") as stream:
            for key, data in _objects(stream):
                if key == "chatInfo":
                    info = data
                elif key == "statistics":
                    stats = data
                else:
                    try:
                        message = _decode(data, participants, issues, tz)
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"messages[{len(messages)}] {exc}") from None
                    if message.message_id in senders:
                        raise ValueError(f"messages[{len(messages)}] 消息 id 重复")
                    senders[message.message_id] = message.sender_participant_id
                    messages.append(message)
    except ijson.JSONError:
        raise ValueError("JSON 格式错误或文件不完整") from None

    # 回复允许指向后面的消息或导出范围外的消息。seq 在真实文件中会重复。
    by_uin = {p.uin: p.participant_id for p in participants.values() if p.uin}
    for i, m in enumerate(messages):
        if not (m.reply_id or m.reply_sender or m.mentions):
            continue
        target = senders.get(m.reply_id, "")
        if m.reply_id and not target:
            issues["原消息不在文件内的回复"] += 1
        messages[i] = replace(
            m, reply_sender=target or by_uin.get(m.reply_sender, ""),
            mentions=tuple(by_uin.get(item, item) for item in m.mentions),
        )
    if stats.get("totalMessages") is not None and str(stats["totalMessages"]) != str(len(messages)):
        issues["导出统计条数与实际消息数不一致"] += 1
    return Conversation(
        f"json:{path.name}", info.get("type") or "unknown", info.get("name") or path.name,
        list(participants.values()), messages, [f"{key}（{n}）" for key, n in issues.items()],
        {"chatInfo": {key: info.get(key) for key in ("name", "type")},
         "trusted_statistics": {key: stats[key] for key in ("totalMessages", "messageTypes") if key in stats}},
    )
