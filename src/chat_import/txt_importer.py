"""TXT 导入。

目标：
- 把 TXT 聊天记录解析为 chat_import.schema.Conversation/Message
- 统一通过 elements 体系表达非文本信息：使用 element_counts (ElementType -> count)

TXT 行格式：
- 时间行：YYYY-MM-DD HH:MM:SS 昵称(QQ)
- 内容行：紧随其后一行（如果下一行不是时间行）

说明：
- TXT 没有 uid 概念，因此 participant_id 等同于 uin
- TXT 里出现的 [图片] / [表情] 等占位符，会被映射为 element_counts（图片=2，表情=6）
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from .core import participant_id_from_uid_uin
from .schema import Conversation, Mention, Message, Participant

from ..txt_process import (
    SYSTEM_QQ_NUMBERS,
    TIME_LINE_PATTERN,
    clean_message_content,
    extract_qq_mentions,
    has_link,
    parse_timestamp,
)


@dataclass
class LineData:
    """TXT 的单条消息解析结果。"""

    raw_text: str
    clean_text: str
    char_count: int
    timepat: str
    qq: str
    sender: str
    image_count: int
    emoji_count: int
    mentions: List[str]
    has_link: bool
    is_recall: bool
    parsed_time: Optional[datetime] = None

    def get_date(self) -> str:
        return self.timepat.split(' ')[0] if self.timepat else ""

    def get_time(self) -> str:
        return self.timepat.split(' ')[1] if self.timepat else ""

    def get_message_type(self) -> str:
        if self.is_recall:
            return 'recall'
        if self.image_count > 0:
            return 'image'
        if self.emoji_count > 0:
            return 'emoji'
        if self.has_link:
            return 'link'
        return 'text'


def _iter_line_data(
    file_name: str,
    mode: str,
    part_name: Optional[List[str]],
    qq_to_name_map: Dict[str, List[str]],
):
    """逐条读取 TXT 消息，只保留一行前瞻以识别相邻时间头。"""
    with open(file_name, 'r', encoding='utf-8') as f:
        lines = iter(f)
        pending_line = None

        while True:
            if pending_line is None:
                line = next(lines, None)
            else:
                line = pending_line
                pending_line = None
            if line is None:
                break

            match = TIME_LINE_PATTERN.match(line.strip())
            if not match:
                continue

            timepat, sender, qq = match.groups()
            next_line = next(lines, None)
            content = ''
            if next_line is not None:
                if TIME_LINE_PATTERN.match(next_line.strip()):
                    pending_line = next_line
                else:
                    content = next_line.strip()

            if qq in SYSTEM_QQ_NUMBERS:
                continue
            if mode == 'part' and part_name and qq not in part_name:
                continue

            mentions_pairs = extract_qq_mentions(content)
            clean_text = clean_message_content(content)
            yield LineData(
                raw_text=content,
                clean_text=clean_text,
                char_count=len(clean_text),
                timepat=timepat,
                qq=qq,
                sender=sender,
                image_count=content.count('[图片]'),
                emoji_count=content.count('[表情]'),
                mentions=[pair[1] for pair in mentions_pairs],
                has_link=has_link(content),
                is_recall='撤回了一条消息' in content,
            )

            if qq and sender:
                names = qq_to_name_map.setdefault(qq, [])
                name = sender.strip()
                if name and (not names or names[-1] != name):
                    names.append(name)


def process_lines_data(file_name: str, mode: str, part_name: Optional[List[str]] = None):
    """解析 TXT，返回兼容旧接口的 (all_lines, all_lines_data, qq_to_name_map)。"""
    all_lines: List[str] = []
    all_lines_data: List[LineData] = []
    qq_to_name_map: Dict[str, List[str]] = {}

    for line_data in _iter_line_data(file_name, mode, part_name or [], qq_to_name_map):
        all_lines.append(line_data.raw_text)
        all_lines_data.append(line_data)

    return all_lines, all_lines_data, qq_to_name_map


def load_conversation_from_txt(file_path: str) -> Tuple[Conversation, List[str]]:
    """把旧 TXT 转换为归一化 Conversation（elements 体系）。"""

    warnings: List[str] = []

    conversation_id = f"txt:{os.path.basename(file_path)}"
    title = os.path.basename(file_path)
    conv = Conversation(conversation_id=conversation_id, type="unknown", title=title)

    qq_to_name_map: Dict[str, List[str]] = {}
    participant_qq_by_id: Dict[str, str] = {}

    for idx, ld in enumerate(_iter_line_data(file_path, mode="all", part_name=[], qq_to_name_map=qq_to_name_map)):
        ts_ms = 0
        try:
            dt = parse_timestamp(ld.timepat)
            if dt:
                ts_ms = int(dt.timestamp() * 1000)
        except Exception:
            ts_ms = 0

        sender_pid = participant_id_from_uid_uin(uin=ld.qq, fallback_name=ld.sender)
        participant_qq_by_id.setdefault(sender_pid, ld.qq)

        # elements 统计
        element_counts: Dict[int, int] = {}
        if ld.image_count:
            element_counts[2] = int(ld.image_count)
        if ld.emoji_count:
            element_counts[6] = int(ld.emoji_count)

        mentions: List[Mention] = []
        for target_uin in ld.mentions or []:
            pid = participant_id_from_uid_uin(uin=target_uin)
            mentions.append(
                Mention(
                    target_participant_id=pid,
                    target_name=str(target_uin),
                    target_uin=str(target_uin),
                )
            )

        msg = Message(
            id=f"tmp:{idx}",
            message_id=None,
            message_seq=None,
            msg_random=None,
            conversation_id=conversation_id,
            timestamp_ms=ts_ms,
            sender_participant_id=sender_pid,
            sender_name=ld.sender,
            is_system=False,
            is_recalled=bool(ld.is_recall),
            message_type=ld.get_message_type(),
            text=ld.clean_text or "",
            content_text=ld.clean_text or "",
            element_counts=element_counts,
            mentions=mentions,
            reply_to=None,
        )
        conv.messages.append(msg)

    conv.participants = []
    for participant_id, qq in participant_qq_by_id.items():
        history = tuple(qq_to_name_map.get(qq, ()))
        conv.participants.append(Participant(
            participant_id=participant_id,
            uin=str(qq) if qq else None,
            uid=None,
            display_name=history[-1] if history else participant_id,
            display_name_history=history,
            member_names=tuple(dict.fromkeys(history)),
        ))
    conv.message_count_raw = len(conv.messages)

    if len(conv.participants) == 2:
        conv.type = "private"
    elif len(conv.participants) > 2:
        conv.type = "group"

    return conv, warnings
