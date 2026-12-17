"""解析聊天记录，保留原始统计，并按需生成消息视图。"""

from __future__ import annotations

from dataclasses import replace
from itertools import compress
from pathlib import Path

from .importers import load_conversation_from_json, load_conversation_from_txt
from .schema import Conversation, LoadResult


def _compute_time_range(conversation: Conversation) -> None:
    ts = [m.timestamp_ms for m in conversation.messages if m.timestamp_ms]
    conversation.time_range = {"startTsMs": min(ts), "endTsMs": max(ts)} if ts else None


def message_selection(conversation: Conversation, options: dict[str, bool] | None) -> bytearray | None:
    """None 表示无需筛选。按位置选择，兼容没有 message_id 的 TXT 消息。"""
    options = options or {}
    include_system = options.get("includeSystem", True)
    include_recalled = options.get("includeRecalled", True)
    if include_system and include_recalled:
        return None
    return bytearray(
        (include_system or not m.is_system) and (include_recalled or not m.is_recalled)
        for m in conversation.messages
    )


def select_messages(conversation: Conversation, selection: bytearray) -> Conversation:
    """成员和原始条数属于源文件，时间范围随筛选后的消息变化。"""
    selected = replace(conversation, messages=list(compress(conversation.messages, selection)))
    _compute_time_range(selected)
    return selected


def load_chat_file(file_path: str, options: dict[str, bool] | None = None) -> LoadResult:
    ext = Path(file_path).suffix.lower()
    if ext == ".json":
        conversation, warnings = load_conversation_from_json(file_path)
    elif ext == ".txt":
        conversation, warnings = load_conversation_from_txt(file_path)
    else:
        raise ValueError(f"不支持的文件类型: {ext}")

    conversation.message_count_raw = len(conversation.messages)
    selection = message_selection(conversation, options)
    if selection is None:
        _compute_time_range(conversation)
    else:
        conversation = select_messages(conversation, selection)
    return LoadResult(conversation=conversation, warnings=warnings)
