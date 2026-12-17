"""TXT 消息格式导入。"""

from pathlib import Path

from src.domain.elements import ElementType
from src.domain.models import Conversation, Message, Participant
from src.txt_process import (
    SYSTEM_QQ_NUMBERS, TIME_LINE_PATTERN, clean_message_content,
    extract_qq_mentions, has_link, parse_timestamp,
)


def read_txt(path: Path) -> Conversation:
    title = path.name
    conversation_id = f"txt:{title}"
    participants = {}
    messages = []
    warnings = []
    with path.open("r", encoding="utf-8") as stream:
        lines = iter(stream)
        pending = None
        while True:
            line = pending if pending is not None else next(lines, None)
            pending = None
            if line is None:
                break
            match = TIME_LINE_PATTERN.match(line.strip())
            if not match:
                continue
            time_text, sender, uin = match.groups()
            content_line = next(lines, None)
            content = ""
            if content_line is not None:
                if TIME_LINE_PATTERN.match(content_line.strip()):
                    pending = content_line
                else:
                    content = content_line.strip()
            dt = parse_timestamp(time_text)
            if dt is None:
                warnings.append(f"第 {len(messages)} 条消息的时间无法解析")
                continue
            if uin in SYSTEM_QQ_NUMBERS:
                continue
            pid = uin or sender or "unknown"
            participant = participants.get(pid)
            if participant is None:
                participant = participants[pid] = Participant(pid, sender, uin=uin or "")
            participant.update(sender, card=sender)
            clean = clean_message_content(content)
            mentions = tuple(target for _name, target in extract_qq_mentions(content) if target)
            counts = {}
            images, faces = content.count("[图片]"), content.count("[表情]")
            if clean:
                counts[ElementType.TEXT] = 1
            if images:
                counts[ElementType.PIC] = images
            if faces:
                counts[ElementType.FACE] = faces
            message_type = "recall" if "撤回了一条消息" in content else (
                "image" if images else "emoji" if faces else "link" if has_link(content) else "text"
            )
            messages.append(Message(
                timestamp_ms=int(dt.timestamp() * 1000), parsed_time=dt,
                sender_participant_id=pid, sender_name=sender, text=clean,
                content_text=content, message_type=message_type, element_counts=counts,
                mentions=mentions, is_recalled=message_type == "recall",
            ))
    people = list(participants.values())
    chat_type = "private" if len(people) == 2 else "group" if len(people) > 2 else "unknown"
    return Conversation(conversation_id, chat_type, title, people, messages, warnings)
